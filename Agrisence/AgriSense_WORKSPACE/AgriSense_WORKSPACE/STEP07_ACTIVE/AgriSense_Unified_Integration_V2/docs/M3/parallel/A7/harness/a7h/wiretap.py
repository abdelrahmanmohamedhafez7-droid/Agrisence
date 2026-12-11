"""Recording TCP tap with MQTT packet decoding for the A7-CP01 isolated harness.

The tap sits between a client and the local broker inside the private network
namespace and records, without modifying the byte stream:

  * every MQTT control packet in both directions (type, flags, packet id,
    topic, payload length and SHA-256, MQTT 5 properties),
  * connection open/close events.

It can also *withhold* a matched packet (fault injection) so that genuine
client or broker retransmission behaviour can be observed. Withheld packets are
recorded with ``dropped: true``; the retransmission that follows is real
protocol behaviour, never simulated.

Passwords are never decoded or recorded: CONNECT is parsed only far enough to
read the protocol level, client identifier and username.
"""

from __future__ import annotations

import hashlib
import json
import select
import socket
import threading
import time
from pathlib import Path
from typing import Any, Callable

TYPE_NAMES = {
    1: "CONNECT",
    2: "CONNACK",
    3: "PUBLISH",
    4: "PUBACK",
    5: "PUBREC",
    6: "PUBREL",
    7: "PUBCOMP",
    8: "SUBSCRIBE",
    9: "SUBACK",
    10: "UNSUBSCRIBE",
    11: "UNSUBACK",
    12: "PINGREQ",
    13: "PINGRESP",
    14: "DISCONNECT",
    15: "AUTH",
}

# MQTT 5 property id -> encoding
_PROP_BYTE = {1, 17, 19, 24, 25, 36, 37}
_PROP_TWO = {31, 33, 34, 39}
_PROP_FOUR = {2, 11, 18, 35}
_PROP_VARINT = {38}
_PROP_BINARY = {9, 22}
_PROP_UTF8 = {3, 8, 21, 28, 40, 41, 42, 44}
_PROP_PAIR = {26}


class ParseError(Exception):
    pass


def _varint(buf: bytes, index: int) -> tuple[int | None, int]:
    multiplier = 1
    value = 0
    consumed = 0
    while True:
        if index >= len(buf):
            return None, 0
        byte = buf[index]
        index += 1
        consumed += 1
        value += (byte & 0x7F) * multiplier
        if (byte & 0x80) == 0:
            return value, consumed
        multiplier *= 128
        if consumed > 4:
            raise ParseError("remaining length varint longer than 4 bytes")


def _utf8(buf: bytes, index: int) -> tuple[str, int]:
    if index + 2 > len(buf):
        raise ParseError("truncated UTF-8 length")
    length = int.from_bytes(buf[index:index + 2], "big")
    end = index + 2 + length
    if end > len(buf):
        raise ParseError("truncated UTF-8 value")
    return buf[index + 2:end].decode("utf-8", "replace"), end


def parse_properties(raw: bytes) -> dict[str, Any]:
    out: dict[str, Any] = {"user_properties": [], "raw_len": len(raw)}
    index = 0
    try:
        while index < len(raw):
            pid = raw[index]
            index += 1
            if pid in _PROP_BYTE:
                index += 1
            elif pid in _PROP_TWO:
                index += 2
            elif pid in _PROP_FOUR:
                value = int.from_bytes(raw[index:index + 4], "big")
                if pid == 2:
                    out["message_expiry_interval"] = value
                index += 4
            elif pid in _PROP_VARINT:
                value, consumed = _varint(raw, index)
                if value is None:
                    raise ParseError("truncated property varint")
                index += consumed
            elif pid in _PROP_BINARY:
                if index + 2 > len(raw):
                    raise ParseError("truncated binary property")
                length = int.from_bytes(raw[index:index + 2], "big")
                index += 2 + length
            elif pid in _PROP_UTF8:
                _, index = _utf8(raw, index)
            elif pid in _PROP_PAIR:
                name, index = _utf8(raw, index)
                value, index = _utf8(raw, index)
                out["user_properties"].append([name, value])
            else:
                out["parse_error"] = f"unknown property id {pid}"
                return out
            if index > len(raw):
                raise ParseError("property overruns block")
    except ParseError as exc:
        out["parse_error"] = str(exc)
    return out


def parse_packet(buf: bytes, proto_level: int | None) -> tuple[int, dict[str, Any]] | None:
    """Return (consumed_bytes, info) or None when more bytes are needed."""
    if len(buf) < 2:
        return None
    byte0 = buf[0]
    ptype = byte0 >> 4
    flags = byte0 & 0x0F
    try:
        remaining, vlen = _varint(buf, 1)
    except ParseError:
        raise
    if remaining is None:
        return None
    total = 1 + vlen + remaining
    if len(buf) < total:
        return None
    body = buf[1 + vlen:total]
    info: dict[str, Any] = {
        "type": TYPE_NAMES.get(ptype, f"UNKNOWN_{ptype}"),
        "type_id": ptype,
        "flags": flags,
        "remaining_length": remaining,
    }

    if ptype == 1:  # CONNECT
        name, index = _utf8(body, 0)
        if index + 4 > len(body):
            raise ParseError("truncated CONNECT variable header")
        level = body[index]
        connect_flags = body[index + 1]
        keepalive = int.from_bytes(body[index + 2:index + 4], "big")
        index += 4
        info.update(
            {
                "protocol_name": name,
                "protocol_level": level,
                "clean_start_flag": bool(connect_flags & 0x02),
                "username_flag": bool(connect_flags & 0x80),
                "password_flag": bool(connect_flags & 0x40),
                "keepalive": keepalive,
            }
        )
        if level == 5:
            plen, consumed = _varint(body, index)
            if plen is None:
                raise ParseError("truncated CONNECT properties")
            index += consumed + plen
        client_id, index = _utf8(body, index)
        info["client_id"] = client_id
        if connect_flags & 0x04:  # will
            if level == 5:
                wlen, consumed = _varint(body, index)
                if wlen is None:
                    raise ParseError("truncated will properties")
                index += consumed + wlen
            _, index = _utf8(body, index)  # will topic
            if index + 2 > len(body):
                raise ParseError("truncated will payload")
            wplen = int.from_bytes(body[index:index + 2], "big")
            index += 2 + wplen
        if connect_flags & 0x80:
            username, index = _utf8(body, index)
            info["username"] = username
        # the password is deliberately never decoded or recorded
    elif ptype == 2:  # CONNACK
        if len(body) < 2:
            raise ParseError("truncated CONNACK")
        info["session_present"] = bool(body[0] & 0x01)
        info["reason_code"] = body[1]
    elif ptype == 3:  # PUBLISH
        dup = bool(flags & 0x08)
        qos = (flags & 0x06) >> 1
        retain = bool(flags & 0x01)
        topic, index = _utf8(body, 0)
        mid = None
        if qos > 0:
            if index + 2 > len(body):
                raise ParseError("truncated PUBLISH packet id")
            mid = int.from_bytes(body[index:index + 2], "big")
            index += 2
        props: dict[str, Any] | None = None
        if proto_level == 5:
            plen, consumed = _varint(body, index)
            if plen is None:
                raise ParseError("truncated PUBLISH properties")
            index += consumed
            props = parse_properties(body[index:index + plen])
            index += plen
        payload = body[index:]
        info.update(
            {
                "dup": dup,
                "qos": qos,
                "retain": retain,
                "topic": topic,
                "mid": mid,
                "payload_len": len(payload),
                "payload_sha256": hashlib.sha256(payload).hexdigest(),
            }
        )
        if props is not None:
            info["properties"] = props
    elif ptype in (4, 5, 6, 7, 9, 11):  # PUBACK/PUBREC/PUBREL/PUBCOMP/SUBACK/UNSUBACK
        if len(body) < 2:
            raise ParseError("truncated acknowledgement")
        info["mid"] = int.from_bytes(body[0:2], "big")
        index = 2
        if ptype == 9:  # SUBACK reason codes
            if proto_level == 5:
                plen, consumed = _varint(body, index)
                if plen is None:
                    raise ParseError("truncated SUBACK properties")
                index += consumed + plen
            info["reason_codes"] = list(body[index:])
        elif proto_level == 5 and len(body) > 2:
            info["reason_code"] = body[2]
    elif ptype == 8:  # SUBSCRIBE
        if len(body) < 2:
            raise ParseError("truncated SUBSCRIBE")
        info["mid"] = int.from_bytes(body[0:2], "big")
        index = 2
        if proto_level == 5:
            plen, consumed = _varint(body, index)
            if plen is None:
                raise ParseError("truncated SUBSCRIBE properties")
            index += consumed + plen
        filters = []
        while index < len(body):
            topic, index = _utf8(body, index)
            if index >= len(body):
                raise ParseError("truncated SUBSCRIBE options")
            filters.append({"filter": topic, "options": body[index]})
            index += 1
        info["filters"] = filters
    return total, info


class _Connection:
    def __init__(self, conn_id: int, client: socket.socket, target: socket.socket, peer: str):
        self.conn_id = conn_id
        self.client = client
        self.target = target
        self.peer = peer
        self.proto_level: int | None = None
        self.opaque = False
        self.c2s_buf = bytearray()
        self.s2c_buf = bytearray()
        self.s2c_held_since: float | None = None
        self.closed = False


class WireTap:
    def __init__(
        self,
        *,
        name: str,
        listen_port: int,
        target_port: int,
        journal_path: Path,
        host: str = "127.0.0.1",
        target_host: str = "127.0.0.1",
        opaque: bool = False,
    ):
        self.name = name
        self.listen_port = listen_port
        self.target_port = target_port
        self.target_host = target_host
        self.host = host
        self.journal_path = journal_path
        self.forced_opaque = opaque
        self._server: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._lock = threading.Lock()
        self._events: list[dict[str, Any]] = []
        self._seq = 0
        self._connections: dict[int, _Connection] = {}
        self._next_conn_id = 1
        self._drop_rules: list[dict[str, Any]] = []
        self._journal = journal_path.open("w", encoding="utf-8")
        self._accept_thread: threading.Thread | None = None

    # ---- journal ---------------------------------------------------------
    def _record(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._seq += 1
            event = {"seq": self._seq, "tap": self.name, "monotonic": round(time.monotonic(), 6), **event}
            self._events.append(event)
            self._journal.write(json.dumps(event, ensure_ascii=False) + "\n")
            self._journal.flush()
            return event

    def events(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._events)

    def wait_event(
        self, predicate: Callable[[dict[str, Any]], bool], timeout: float = 5.0
    ) -> dict[str, Any] | None:
        deadline = time.monotonic() + timeout
        index = 0
        while True:
            with self._lock:
                while index < len(self._events):
                    candidate = self._events[index]
                    index += 1
                    if predicate(candidate):
                        return candidate
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.02)

    def find(self, predicate: Callable[[dict[str, Any]], bool]) -> list[dict[str, Any]]:
        return [e for e in self.events() if predicate(e)]

    # ---- drop rules ------------------------------------------------------
    def add_drop_rule(
        self, *, direction: str, packet_type: str, mid: int | None = None, count: int = 1
    ) -> None:
        with self._lock:
            self._drop_rules.append(
                {"direction": direction, "type": packet_type, "mid": mid, "remaining": count}
            )

    def clear_drop_rules(self) -> None:
        with self._lock:
            self._drop_rules.clear()

    def _should_drop(self, direction: str, info: dict[str, Any]) -> bool:
        with self._lock:
            for rule in self._drop_rules:
                if rule["remaining"] <= 0:
                    continue
                if rule["direction"] != direction or rule["type"] != info.get("type"):
                    continue
                if rule["mid"] is not None and rule["mid"] != info.get("mid"):
                    continue
                rule["remaining"] -= 1
                return True
        return False

    # ---- lifecycle -------------------------------------------------------
    def start(self) -> None:
        self._server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server.bind((self.host, self.listen_port))
        self._server.listen(16)
        self._server.settimeout(0.2)
        self._running = True
        self._accept_thread = threading.Thread(target=self._accept_loop, name=f"tap-{self.name}", daemon=True)
        self._accept_thread.start()
        self._record(
            {"event": "tap_listening", "listen": f"{self.host}:{self.listen_port}",
             "target": f"{self.target_host}:{self.target_port}"}
        )

    def stop(self) -> None:
        self._running = False
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass
        for conn in list(self._connections.values()):
            self._close_connection(conn, "tap_stopped")
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=3)
        self._record({"event": "tap_stopped"})
        try:
            self._journal.close()
        except OSError:
            pass

    def cut_client_connections(self) -> int:
        cut = 0
        for conn in list(self._connections.values()):
            if not conn.closed:
                try:
                    conn.client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                self._record({"event": "client_connection_cut", "conn": conn.conn_id})
                cut += 1
        return cut

    # ---- internals -------------------------------------------------------
    def _accept_loop(self) -> None:
        while self._running:
            try:
                client, addr = self._server.accept()  # type: ignore[union-attr]
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                target = socket.create_connection((self.target_host, self.target_port), timeout=3)
            except OSError as exc:
                self._record({"event": "target_connect_failed", "error": str(exc)[:200]})
                try:
                    client.close()
                except OSError:
                    pass
                continue
            with self._lock:
                conn_id = self._next_conn_id
                self._next_conn_id += 1
            conn = _Connection(conn_id, client, target, f"{addr[0]}:{addr[1]}")
            conn.opaque = self.forced_opaque
            self._connections[conn_id] = conn
            self._record({"event": "connection_open", "conn": conn_id, "peer": conn.peer})
            threading.Thread(target=self._pump, args=(conn,), name=f"tap-{self.name}-{conn_id}", daemon=True).start()

    def _close_connection(self, conn: _Connection, reason: str) -> None:
        if conn.closed:
            return
        conn.closed = True
        for sock in (conn.client, conn.target):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        self._record({"event": "connection_close", "conn": conn.conn_id, "reason": reason})

    def _pump(self, conn: _Connection) -> None:
        conn.client.setblocking(False)
        conn.target.setblocking(False)
        try:
            while self._running and not conn.closed:
                try:
                    readable, _, _ = select.select([conn.client, conn.target], [], [], 0.1)
                except (OSError, ValueError):
                    break
                for sock in readable:
                    try:
                        data = sock.recv(65536)
                    except (BlockingIOError, InterruptedError):
                        continue
                    except OSError:
                        data = b""
                    if not data:
                        self._close_connection(conn, "eof")
                        return
                    if sock is conn.client:
                        self._handle(conn, "c2s", data)
                    else:
                        self._handle(conn, "s2c", data)
                    if conn.closed:
                        return
        finally:
            self._close_connection(conn, "pump_exit")

    def _forward(self, conn: _Connection, direction: str, data: bytes) -> None:
        if not data:
            return
        sock = conn.target if direction == "c2s" else conn.client
        try:
            sock.sendall(data)
        except OSError:
            self._close_connection(conn, "forward_failed")

    def _handle(self, conn: _Connection, direction: str, data: bytes) -> None:
        buf = conn.c2s_buf if direction == "c2s" else conn.s2c_buf
        buf.extend(data)
        if conn.opaque:
            self._forward(conn, direction, bytes(buf))
            self._record(
                {"event": "opaque_bytes", "conn": conn.conn_id, "dir": direction, "len": len(buf)}
            )
            buf.clear()
            return
        if direction == "s2c" and conn.proto_level is None:
            if conn.s2c_held_since is None:
                conn.s2c_held_since = time.monotonic()
            if time.monotonic() - conn.s2c_held_since < 2.0:
                return  # hold until the CONNECT has been decoded
            conn.opaque = True
            self._record({"event": "opaque_fallback", "conn": conn.conn_id, "dir": direction})
            self._forward(conn, direction, bytes(buf))
            buf.clear()
            return
        conn.s2c_held_since = None
        self._drain(conn, direction)

    def _drain(self, conn: _Connection, direction: str) -> None:
        buf = conn.c2s_buf if direction == "c2s" else conn.s2c_buf
        while buf and not conn.closed:
            try:
                parsed = parse_packet(bytes(buf), conn.proto_level)
            except ParseError as exc:
                conn.opaque = True
                self._record(
                    {"event": "parse_error", "conn": conn.conn_id, "dir": direction, "error": str(exc)}
                )
                self._forward(conn, direction, bytes(buf))
                buf.clear()
                return
            if parsed is None:
                return
            consumed, info = parsed
            packet = bytes(buf[:consumed])
            del buf[:consumed]
            if direction == "c2s" and info.get("type") == "CONNECT":
                conn.proto_level = info.get("protocol_level")
                if conn.proto_level not in (4, 5):
                    conn.opaque = True
                    self._record(
                        {"event": "unsupported_protocol_level", "conn": conn.conn_id,
                         "level": conn.proto_level}
                    )
                # release any server->client bytes that were held
                if conn.s2c_buf:
                    self._drain(conn, "s2c")
            dropped = self._should_drop(direction, info)
            event = {"conn": conn.conn_id, "dir": direction, "dropped": dropped, **info}
            self._record(event)
            if not dropped:
                self._forward(conn, direction, packet)
