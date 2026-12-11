"""Finite selected synthetic TLS receiver, not an authoritative runner."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import stat
import sys

from a7h import harness_support as hs
from a7h.supported_profile import UnsupportedProfile
from a7h.synthetic import FIXTURE_PATH


def validate_receiver_argv(argv: list[bytes], config_path: Path) -> None:
    expected = [os.fsencode(sys.executable), b"-m", b"a7h.boundary",
                b"--config", os.fsencode(config_path), b""]
    if argv != expected:
        raise UnsupportedProfile("receiver executable argument vector mismatch")


def verify_supported_receiver(broker, boundary) -> dict[str, object]:
    """Check actual selected broker and receiver; stop both on any failure.

    This bounded revalidation runs at explicit lifecycle checkpoints. It does
    not prevent transient same-UID substitution or watch continuously.
    """
    try:
        broker.verify_supported_live()
        path = boundary.config_path
        st = path.lstat()
        if (not stat.S_ISREG(st.st_mode) or path.is_symlink() or path.resolve(strict=True) != path
            or not path.is_relative_to(broker.root.base) or st.st_uid != os.geteuid()
            or stat.S_IMODE(st.st_mode) != 0o600):
            raise UnsupportedProfile("receiver config path or permissions invalid")
        config = json.loads(path.read_text())
        assigned_config = dict(boundary.config)
        assigned_config["journal_path"] = str(boundary.journal_path)
        assigned_config["control_path"] = str(boundary.control_path)
        if config != assigned_config:
            raise UnsupportedProfile("receiver config differs from its assigned configuration")
        expected_subscriptions = [{"topic": "a7/trusted/#", "qos": 1}]
        if (config["mode"] != "envelope" or config["protocol"] != "v5"
            or config["username"] != hs.BOUNDARY_PRINCIPAL
            or config["port"] != broker.spec.listeners[0].port
            or config["tls"] != {"cafile": str(broker.root.base / "pki" / "ca.crt")}
            or config["subscriptions"] != expected_subscriptions
            or config["registry_path"] != str(FIXTURE_PATH)
            or config["allow_image_upload_over_mqtt"]):
            raise UnsupportedProfile("receiver profile mismatch")
        if boundary.proc is None or boundary.proc.poll() is not None:
            raise UnsupportedProfile("receiver is not running")
        proc = Path(f"/proc/{boundary.proc.pid}")
        if (os.readlink(proc / "ns/net") != broker.netns
            or not os.path.samefile(proc / "exe", sys.executable)):
            raise UnsupportedProfile("receiver process identity or namespace mismatch")
        argv = (proc / "cmdline").read_bytes().split(b"\0")
        validate_receiver_argv(argv, path)
        records = boundary.journal()
        connected = [e["observation"] for e in records if e.get("record") == "connect"]
        ready = [e for e in records if e.get("record") == "ready"]
        if not connected or not ready:
            raise UnsupportedProfile("receiver connection evidence missing")
        observed = connected[-1]
        tls = observed.get("tls") or {}
        if (not observed.get("connected") or observed.get("username") != hs.BOUNDARY_PRINCIPAL
            or observed.get("client_id") != config["client_id"]
            or tls.get("verify_mode") != "CERT_REQUIRED" or tls.get("check_hostname") is not True
            or tls.get("tls_version") not in {"TLSv1.2", "TLSv1.3"}
            or len(ready[-1].get("subscriptions", [])) != 1
            or ready[-1]["subscriptions"][0].get("topic") != "a7/trusted/#"
            or not ready[-1]["subscriptions"][0]["observation"]["granted"]):
            raise UnsupportedProfile("receiver live connection or subscription mismatch")
        return {"receiver_pid": boundary.proc.pid, "receiver_netns": broker.netns,
                "receiver_username": hs.BOUNDARY_PRINCIPAL,
                "receiver_subscription": "a7/trusted/#", "tls": tls}
    except Exception:
        boundary.stop()
        broker.stop()
        raise


def start_supported_receiver(manager, broker, passwords, *, name: str):
    """Start exactly the finite selected TLS receiver, then bind actual process."""
    broker.verify_supported_live()
    boundary = None
    try:
        if not re.fullmatch(r"r1-[a-z0-9-]+", name):
            raise UnsupportedProfile("invalid supported receiver assignment")
        receiver_dir = broker.root.base / "boundaries" / name
        if os.path.lexists(receiver_dir):
            raise UnsupportedProfile("receiver assignment is not fresh")
        boundary = manager.start(
            name, port=broker.spec.listeners[0].port, mode="envelope",
            username=hs.BOUNDARY_PRINCIPAL, password=passwords[hs.BOUNDARY_PRINCIPAL],
            tls={"cafile": str(broker.root.base / "pki" / "ca.crt")},
            subscriptions=[{"topic": "a7/trusted/#", "qos": 1}],
        )
        verify_supported_receiver(broker, boundary)
        return boundary
    except Exception:
        if boundary is not None:
            boundary.stop()
        broker.stop()
        raise
