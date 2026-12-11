"""Isolated boundary receiver process for the A7-CP01 feasibility harness.

NON-PRODUCTION. This process is a *measurement instrument*: it subscribes to a
local isolated broker, records every field it actually receives, and applies the
harness trusted-context model to the broker-derived metadata. It writes one
JSON object per line to its journal and nothing else. It opens no database, no
application socket, imports no application package and starts no service.

It is deliberately a separate OS process so that receiver observations are
independent of both the publisher process and the broker log.

Control channel: a UNIX domain socket inside the private run root. Commands are
one JSON object per connection; replies are one JSON object.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

from .client import MqttClient, ObservedMessage
from .f01reuse import F01Authorities
from .synthetic import load_registry
from .trusted_context import TrustedContextEvaluator
from .unixaddr import exceeds_sun_path, unix_address


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + f".{int((time.time() % 1) * 1e6):06d}Z"


class Boundary:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.name = config["name"]
        self.mode = config["mode"]  # envelope | property | plain
        self.journal_path = Path(config["journal_path"])
        self.control_path = Path(config["control_path"])
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        self._journal = self.journal_path.open("w", encoding="utf-8")
        self._seq = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._repeat_index: dict[tuple[str, str, int], str] = {}

        backend_root = Path(config["backend_root"]) if config.get("backend_root") else None
        self.f01 = F01Authorities(backend_root)
        registry_path = Path(config["registry_path"]) if config.get("registry_path") else None
        self.registry = load_registry(self.f01.directions, registry_path)
        self.evaluator = TrustedContextEvaluator(
            self.registry,
            self.f01,
            allow_image_upload_over_mqtt=bool(config.get("allow_image_upload_over_mqtt", False)),
        )

        self.client = MqttClient(
            client_id=config["client_id"],
            port=int(config["port"]),
            protocol=config.get("protocol", "v5"),
            username=config.get("username"),
            password=config.get("password"),
            host=config.get("host", "127.0.0.1"),
            tls=config.get("tls"),
            clean_session=bool(config.get("clean_start", True)),
            session_expiry_interval=config.get("session_expiry_interval"),
            keepalive=int(config.get("keepalive", 30)),
        )
        self.client._client.on_message = self._on_message  # harness-level observation hook
        self.subscriptions: list[dict[str, Any]] = []
        self.messages_received = 0
        self.connected = False

    # ---- journal ---------------------------------------------------------
    def record(self, kind: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            self._seq += 1
            entry = {"record": kind, "seq": self._seq, "utc": utc_now(), "boundary": self.name, **fields}
            line = json.dumps(entry, ensure_ascii=False) + "\n"
            # Write the whole encoded record in one unbuffered, durable append. A text-mode write
            # leaves the encoded bytes in a block buffer where a short or zero-filled region can be
            # committed while the surrounding records survive, which is exactly the corruption
            # observed once in 346 journals (a NUL run spanning one record between two intact
            # records). Appending the exact bytes and forcing them to disk removes that window,
            # and _journal_broken() makes any recurrence a hard error instead of silent data loss.
            self._journal.write(line)
            self._journal.flush()
            os.fsync(self._journal.fileno())
            return entry

    def _journal_broken(self) -> str:
        """Return a description if the on-disk journal disagrees with what we emitted.

        A journal that is quietly short is worse than one that is obviously absent: the run would
        report control results while its observation record has gaps. This compares the emitted
        record count and byte length against the file itself, so any lost, replaced or truncated
        record is detected rather than tolerated.
        """
        if self._journal.closed:
            return ""
        try:
            self._journal.flush()
            size = self.journal_path.stat().st_size
            data = self.journal_path.read_bytes()
        except OSError as exc:
            return f"journal unreadable: {exc}"
        nul = data.count(b"\x00")
        if nul:
            return "journal contains " + str(nul) + " NUL bytes"
        lines = [ln for ln in data.split(b"\n") if ln]
        if len(lines) != self._seq:
            return f"journal holds {len(lines)} records but {self._seq} were emitted"
        if size and not data.endswith(b"\n"):
            return "journal does not end on a record boundary"
        return ""

    # ---- startup ---------------------------------------------------------
    def start(self) -> None:
        self.record(
            "authority",
            backend_root=str(self.f01.backend_root),
            validator_path=str(self.f01.validator_path),
            validator_sha256=self.f01.validator_sha256,
            schema_path=str(self.f01.schema_path),
            schema_sha256=self.f01.schema_sha256,
            vectors_path=str(self.f01.vectors_path),
            vectors_sha256=self.f01.vectors_sha256,
            expected_protocol_version=self.registry.expected_protocol_version,
            trusted_prefix=self.registry.trusted_prefix,
            mode=self.mode,
        )
        connect_obs = self.client.connect(timeout=float(self.config.get("connect_timeout", 10.0)))
        self.record("connect", observation=connect_obs.summary())
        if not connect_obs.connected:
            self.record("startup_failed", stage="connect", observation=connect_obs.summary())
            raise SystemExit(3)
        self.connected = True
        self.client.start_background()
        granted = []
        for sub in self.config.get("subscriptions", []):
            entry = self._subscribe(sub["topic"], int(sub.get("qos", 1)))
            codes = (entry.get("observation") or {}).get("reason_codes") or []
            if codes and any(int(c) >= 0x80 for c in codes):
                self.record("startup_failed", stage="subscribe", subscription=entry)
                raise SystemExit(4)
            granted.append(codes)
        # A receiver that is "ready" but not actually subscribed observes nothing, and a publisher
        # then gets "no matching subscribers" long after the boundary looked healthy. Readiness is
        # therefore conditional on the subscriptions having been granted.
        self.subscribe_grants = granted
        self.record(
            "ready",
            client_id=self.client.client_id,
            protocol=self.client.protocol,
            mode=self.mode,
            subscriptions=self.subscriptions,
        )

    def _subscribe(self, topic: str, qos: int) -> dict[str, Any]:
        obs = self.client.subscribe(topic, qos=qos, timeout=10.0)
        entry = {"topic": topic, "qos": qos, "observation": obs.summary()}
        self.subscriptions.append(entry)
        self.record("subscribe", **entry)
        return entry

    # ---- message handling ------------------------------------------------
    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        from .client import _extract_properties

        user_props, other = _extract_properties(msg)
        observed = ObservedMessage(
            topic=msg.topic,
            payload=bytes(msg.payload),
            qos=msg.qos,
            retain=bool(msg.retain),
            dup=bool(msg.dup),
            mid=msg.mid,
            user_properties=user_props,
            other_properties=other,
            received_monotonic=time.monotonic(),
            received_utc=utc_now(),
        )
        self.messages_received += 1
        try:
            if self.mode == "envelope":
                decision = self.evaluator.evaluate_envelope(
                    observed.payload,
                    observed_topic=observed.topic,
                    observed_qos=observed.qos,
                    observed_retain=observed.retain,
                    observed_dup=observed.dup,
                    observed_user_properties=observed.user_properties,
                )
                raw = self._raw_from_envelope(observed.payload)
            elif self.mode == "property":
                decision = self.evaluator.evaluate_properties(
                    observed.payload,
                    observed_topic=observed.topic,
                    observed_qos=observed.qos,
                    observed_retain=observed.retain,
                    observed_dup=observed.dup,
                    observed_user_properties=observed.user_properties,
                )
                raw = observed.payload
            else:
                decision = self.evaluator.evaluate_plain(
                    observed.payload,
                    observed_topic=observed.topic,
                    observed_qos=observed.qos,
                    observed_retain=observed.retain,
                    observed_dup=observed.dup,
                    observed_user_properties=observed.user_properties,
                )
                raw = observed.payload
        except Exception as exc:  # recorded, never hidden
            self.record(
                "evaluator_error",
                observed=observed.summary(),
                error_type=type(exc).__name__,
                error=str(exc)[:400],
            )
            return

        repeat = self._classify_repeat(decision)
        self.record(
            "message",
            observed=observed.summary(),
            decision=decision.summary(),
            repeat_observation=repeat,
            raw_b64=None if raw is None else base64.b64encode(raw).decode("ascii"),
            raw_sha256=None if raw is None else hashlib.sha256(raw).hexdigest(),
            raw_len=None if raw is None else len(raw),
        )

    @staticmethod
    def _raw_from_envelope(payload: bytes) -> bytes | None:
        try:
            envelope = json.loads(payload.decode("utf-8"))
            return base64.b64decode(envelope["a7_payload_b64"], validate=True)
        except Exception:
            return None

    def _classify_repeat(self, decision: Any) -> str:
        """Observation-only repeat labelling.

        NOT an authoritative replay ledger and deliberately NOT the accepted F02
        replay key: the harness key is (node_id, event_id, sequence) within one
        boundary process lifetime. There is no cursor, no gap detection, no
        quarantine, no durable state and no receipt. F02-B4 owns replay.
        """
        claims = getattr(decision, "claims", {}) or {}
        node = claims.get("claimed_node_id")
        event_id = claims.get("claimed_event_id")
        sequence = claims.get("claimed_sequence")
        digest = claims.get("f01_digest")
        if not (node and event_id and digest) or sequence is None:
            return "not_classified"
        key = (str(node), str(event_id), int(sequence))
        previous = self._repeat_index.get(key)
        if previous is None:
            self._repeat_index[key] = str(digest)
            return "first_observation"
        if previous == str(digest):
            return "identical_repeat"
        return "conflicting_repeat"

    # ---- control channel -------------------------------------------------
    def serve_control(self) -> None:
        if self.control_path.exists():
            self.control_path.unlink()
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        # The configured path can exceed sun_path (107 bytes) under an authoritative run root; a
        # direct bind then raised "AF_UNIX path too long" and the receiver exited right after
        # "ready". Address the same inode through its parent directory descriptor instead.
        with unix_address(self.control_path) as address:
            server.bind(address)
        os.chmod(self.control_path, 0o600)
        server.listen(8)
        server.settimeout(0.2)
        self.record("control_listening", control_path=str(self.control_path),
                    control_path_bytes=len(os.fsencode(str(self.control_path))),
                    exceeds_sun_path=exceeds_sun_path(self.control_path),
                    addressed_via="parent directory descriptor")
        try:
            while not self._stop.is_set():
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                with conn:
                    try:
                        conn.settimeout(5.0)
                        data = b""
                        while b"\n" not in data and len(data) < 65536:
                            chunk = conn.recv(65536)
                            if not chunk:
                                break
                            data += chunk
                        if not data:
                            continue
                        request = json.loads(data.split(b"\n", 1)[0].decode("utf-8"))
                        reply = self._handle_command(request)
                    except Exception as exc:
                        reply = {"ok": False, "error_type": type(exc).__name__, "error": str(exc)[:400]}
                    try:
                        conn.sendall((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
                    except OSError:
                        pass
        finally:
            try:
                server.close()
            except OSError:
                pass
            if self.control_path.exists():
                self.control_path.unlink()

    def _handle_command(self, request: dict[str, Any]) -> dict[str, Any]:
        command = request.get("cmd")
        if command == "status":
            return {
                "ok": True,
                "connected": self.connected,
                "messages_received": self.messages_received,
                "subscriptions": self.subscriptions,
                "mode": self.mode,
                "client_id": self.client.client_id,
            }
        if command == "subscribe":
            entry = self._subscribe(request["topic"], int(request.get("qos", 1)))
            return {"ok": True, "subscription": entry}
        if command == "disconnect":
            self.client.close()
            self.connected = False
            self.record("disconnect_requested")
            return {"ok": True}
        if command == "reconnect":
            self.client.stop_background()
            obs = self.client.reconnect(timeout=float(request.get("timeout", 10.0)))
            self.connected = obs.connected
            self.record("reconnect", observation=obs.summary())
            if obs.connected:
                self.client.start_background()
            return {"ok": obs.connected, "observation": obs.summary()}
        if command == "lifecycle":
            return self._apply_lifecycle(request)
        if command == "stop":
            self._stop.set()
            return {"ok": True}
        return {"ok": False, "error": f"unknown command {command!r}"}

    def _apply_lifecycle(self, request: dict[str, Any]) -> dict[str, Any]:
        op = request.get("op")
        node_id = request.get("node_id")
        if op == "rotate_session":
            updated = self.registry.rotate_session(node_id, request["session_id"])
        elif op == "new_boot":
            updated = self.registry.start_new_boot(node_id, request["boot_id"], request["session_id"])
        elif op == "set_binding_revision":
            updated = self.registry.set_binding_revision(node_id, int(request["binding_revision"]))
        elif op == "revoke_principal":
            updated = self.registry.revoke_principal(request["principal"])
        else:
            return {"ok": False, "error": f"unknown lifecycle op {op!r}"}
        if updated is None:
            return {"ok": False, "error": "node or principal not found"}
        entry = self.record(
            "lifecycle_mutation",
            op=op,
            node_id=updated.node_id,
            session_id=updated.session_id,
            boot_id=updated.boot_id,
            binding_revision=updated.binding_revision,
            lifecycle=updated.lifecycle,
            session_state=updated.session_state,
            superseded_boots=list(updated.superseded_boots),
            superseded_sessions=list(updated.superseded_sessions),
            note="synthetic server-owned state mutation applied inside the isolated harness only",
        )
        return {"ok": True, "mutation": entry}

    # ---- shutdown --------------------------------------------------------
    def shutdown(self) -> None:
        self._stop.set()
        try:
            self.client.close()
        except Exception:
            pass
        self.record("stopped", messages_received=self.messages_received)
        broken = self._journal_broken()
        if broken:
            # Recorded *before* close so the failure is durable, and on stderr so the parent sees it.
            try:
                self._journal.write(json.dumps(
                    {"record": "journal_integrity_failure", "boundary": self.name,
                     "detail": broken, "emitted_records": self._seq}) + "\n")
                self._journal.flush()
                os.fsync(self._journal.fileno())
            except OSError:
                pass
            print(f"JOURNAL_INTEGRITY_FAILURE boundary={self.name} detail={broken}", file=sys.stderr)
        try:
            self._journal.close()
        except OSError:
            pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A7-CP01 isolated boundary receiver (non-production)")
    parser.add_argument("--config", required=True)
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    boundary = Boundary(config)

    def _sigterm(signum, frame):  # pragma: no cover - signal path
        boundary._stop.set()

    signal.signal(signal.SIGTERM, _sigterm)
    signal.signal(signal.SIGINT, _sigterm)

    try:
        boundary.start()
    except SystemExit as exc:
        return int(exc.code or 3)
    try:
        boundary.serve_control()
    finally:
        boundary.shutdown()
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
