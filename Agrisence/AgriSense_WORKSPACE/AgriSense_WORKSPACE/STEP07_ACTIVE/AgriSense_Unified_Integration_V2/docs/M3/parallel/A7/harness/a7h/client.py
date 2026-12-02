"""MQTT client wrapper for the A7-CP01 isolated harness.

Observations are explicit and serialisable: every callback field a subscriber
actually receives is recorded, including MQTT 5 properties, so the ordinary
subscriber baseline can be reported from execution rather than from protocol
documentation.

Synchronisation is bounded and condition-based (threading.Event with timeouts).
No control depends on an arbitrary sleep as its evidence of delivery or of
rejection.
"""

from __future__ import annotations

import hashlib
import ssl
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

import paho.mqtt.client as mqtt


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + f".{int((time.time() % 1) * 1e6):06d}Z"


@dataclass(frozen=True)
class ObservedMessage:
    topic: str
    payload: bytes
    qos: int
    retain: bool
    dup: bool
    mid: int
    user_properties: tuple[tuple[str, str], ...]
    other_properties: dict[str, Any]
    received_monotonic: float
    received_utc: str

    @property
    def payload_sha256(self) -> str:
        return hashlib.sha256(self.payload).hexdigest()

    def summary(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "payload_len": len(self.payload),
            "payload_sha256": self.payload_sha256,
            "qos": self.qos,
            "retain": self.retain,
            "dup": self.dup,
            "mid": self.mid,
            "user_properties": [list(p) for p in self.user_properties],
            "other_properties": self.other_properties,
            "received_utc": self.received_utc,
        }


@dataclass
class ConnectObservation:
    connected: bool
    reason_code: int | None = None
    reason_text: str | None = None
    exception_type: str | None = None
    exception_text: str | None = None
    timed_out: bool = False
    tls: dict[str, Any] | None = None
    protocol: str = ""
    client_id: str = ""
    username: str | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "reason_code": self.reason_code,
            "reason_text": self.reason_text,
            "exception_type": self.exception_type,
            "exception_text": self.exception_text,
            "timed_out": self.timed_out,
            "tls": self.tls,
            "protocol": self.protocol,
            "client_id": self.client_id,
            "username": self.username,
        }


@dataclass
class SubObservation:
    granted: bool
    reason_codes: list[int] = field(default_factory=list)
    reason_texts: list[str] = field(default_factory=list)
    mid: int | None = None
    timed_out: bool = False

    def summary(self) -> dict[str, Any]:
        return {
            "granted": self.granted,
            "reason_codes": self.reason_codes,
            "reason_texts": self.reason_texts,
            "mid": self.mid,
            "timed_out": self.timed_out,
        }


@dataclass
class PubObservation:
    published: bool
    mid: int | None = None
    reason_code: int | None = None
    timed_out: bool = False
    exception_type: str | None = None
    exception_text: str | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "published": self.published,
            "mid": self.mid,
            "reason_code": self.reason_code,
            "timed_out": self.timed_out,
            "exception_type": self.exception_type,
            "exception_text": self.exception_text,
        }


def _extract_properties(msg: Any) -> tuple[tuple[tuple[str, str], ...], dict[str, Any]]:
    props = getattr(msg, "properties", None)
    if props is None:
        return (), {}
    user = getattr(props, "UserProperty", None) or ()
    user_pairs: list[tuple[str, str]] = []
    for item in user:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            user_pairs.append((str(item[0]), str(item[1])))
    other: dict[str, Any] = {}
    for name in (
        "ContentType",
        "ResponseTopic",
        "CorrelationData",
        "MessageExpiryInterval",
        "PayloadFormatIndicator",
        "SubscriptionIdentifier",
        "TopicAlias",
    ):
        value = getattr(props, name, None)
        if value is not None:
            if isinstance(value, bytes):
                other[name] = value.hex()
            else:
                other[name] = value
    return tuple(user_pairs), other


class MqttClient:
    """Thin, explicit wrapper around paho-mqtt with recorded observations."""

    def __init__(
        self,
        *,
        client_id: str,
        port: int,
        protocol: str = "v5",
        username: str | None = None,
        password: str | None = None,
        host: str = "127.0.0.1",
        tls: dict[str, Any] | None = None,
        clean_session: bool = True,
        session_expiry_interval: int | None = None,
        keepalive: int = 30,
    ):
        if protocol not in ("v5", "v311"):
            raise ValueError("protocol must be v5 or v311")
        self.client_id = client_id
        self.port = port
        self.host = host
        self.protocol = protocol
        self.username = username
        self._password = password
        self._tls = tls
        self._clean_session = clean_session
        self._session_expiry_interval = session_expiry_interval
        self._keepalive = keepalive
        self._background = False

        paho_protocol = mqtt.MQTTv5 if protocol == "v5" else mqtt.MQTTv311
        if protocol == "v5":
            self._client = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, protocol=paho_protocol
            )
        else:
            self._client = mqtt.Client(
                mqtt.CallbackAPIVersion.VERSION2,
                client_id=client_id,
                protocol=paho_protocol,
                clean_session=clean_session,
            )
        if username is not None:
            self._client.username_pw_set(username, password)
        if tls is not None:
            self._configure_tls(tls)

        self._connect_event = threading.Event()
        self._connect_obs: ConnectObservation | None = None
        self._sub_events: dict[int, threading.Event] = {}
        self._sub_results: dict[int, list[Any]] = {}
        self._pub_events: dict[int, threading.Event] = {}
        self._pub_results: dict[int, Any] = {}
        self._message_event = threading.Event()
        self._disconnect_event = threading.Event()
        self.messages: list[ObservedMessage] = []
        self._lock = threading.Lock()

        self._client.on_connect = self._on_connect
        self._client.on_subscribe = self._on_subscribe
        self._client.on_publish = self._on_publish
        self._client.on_message = self._on_message
        self._client.on_disconnect = self._on_disconnect

    # ---- TLS -------------------------------------------------------------
    def _configure_tls(self, tls: dict[str, Any]) -> None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.verify_mode = ssl.CERT_REQUIRED  # verification is never disabled
        context.check_hostname = True
        context.load_verify_locations(cafile=str(tls["cafile"]))
        if tls.get("client_cert"):
            context.load_cert_chain(certfile=str(tls["client_cert"]), keyfile=str(tls["client_key"]))
        self._client.tls_set_context(context)
        self._client.tls_insecure_set(False)

    def tls_info(self) -> dict[str, Any] | None:
        sock = getattr(self._client, "_sock", None)
        if sock is None or not hasattr(sock, "version"):
            return None
        cipher = sock.cipher()
        return {
            "tls_version": sock.version(),
            "cipher": cipher[0] if cipher else None,
            "cipher_protocol": cipher[1] if cipher else None,
            "verify_mode": "CERT_REQUIRED",
            "check_hostname": True,
        }

    # ---- paho callbacks --------------------------------------------------
    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        code = getattr(reason_code, "value", reason_code)
        text = str(reason_code)
        failed = bool(getattr(reason_code, "is_failure", False))
        if isinstance(code, int) and code != 0 and self.protocol == "v311":
            failed = True
        self._connect_obs = ConnectObservation(
            connected=not failed,
            reason_code=code if isinstance(code, int) else None,
            reason_text=text,
            protocol=self.protocol,
            client_id=self.client_id,
            username=self.username,
            tls=self.tls_info(),
        )
        self._connect_event.set()

    def _on_subscribe(self, client, userdata, mid, reason_code_list, properties=None):
        with self._lock:
            self._sub_results[mid] = list(reason_code_list or [])
            event = self._sub_events.get(mid)
        if event is not None:
            event.set()

    def _on_publish(self, client, userdata, mid, reason_code=None, properties=None):
        with self._lock:
            self._pub_results[mid] = reason_code
            event = self._pub_events.get(mid)
        if event is not None:
            event.set()

    def _on_message(self, client, userdata, msg):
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
            received_utc=_utc_now(),
        )
        with self._lock:
            self.messages.append(observed)
        self._message_event.set()

    def _on_disconnect(self, client, userdata, flags, reason_code=None, properties=None):
        self._disconnect_event.set()

    # ---- pumping / waiting ----------------------------------------------
    def _wait(self, event: threading.Event, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while True:
            if event.is_set():
                return True
            if self._background:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                event.wait(min(0.05, remaining))
            else:
                if time.monotonic() >= deadline:
                    return False
                try:
                    self._client.loop(timeout=0.02)
                except Exception as exc:  # surfaced to the caller as an observation
                    self._loop_exception = exc
                    return False

    def start_background(self) -> None:
        if not self._background:
            self._client.loop_start()
            self._background = True

    def stop_background(self) -> None:
        if self._background:
            self._client.loop_stop()
            self._background = False

    # ---- operations ------------------------------------------------------
    def connect(self, timeout: float = 10.0) -> ConnectObservation:
        self._loop_exception: Exception | None = None
        try:
            if self.protocol == "v5":
                props = mqtt.Properties(mqtt.PacketTypes.CONNECT)
                if self._session_expiry_interval is not None:
                    props.SessionExpiryInterval = self._session_expiry_interval
                self._client.connect(
                    self.host,
                    self.port,
                    keepalive=self._keepalive,
                    clean_start=self._clean_session,
                    properties=props,
                )
            else:
                self._client.connect(self.host, self.port, keepalive=self._keepalive)
        except Exception as exc:
            obs = ConnectObservation(
                connected=False,
                exception_type=type(exc).__name__,
                exception_text=str(exc)[:400],
                protocol=self.protocol,
                client_id=self.client_id,
                username=self.username,
            )
            self._connect_obs = obs
            return obs

        if not self._wait(self._connect_event, timeout):
            exc = getattr(self, "_loop_exception", None)
            obs = ConnectObservation(
                connected=False,
                timed_out=exc is None,
                exception_type=type(exc).__name__ if exc else None,
                exception_text=str(exc)[:400] if exc else None,
                protocol=self.protocol,
                client_id=self.client_id,
                username=self.username,
            )
            self._connect_obs = obs
            return obs
        assert self._connect_obs is not None
        return self._connect_obs

    def subscribe(self, topic: str, qos: int = 1, timeout: float = 10.0) -> SubObservation:
        result, mid = self._client.subscribe(topic, qos=qos)
        if mid is None or result != mqtt.MQTT_ERR_SUCCESS:
            return SubObservation(granted=False, reason_texts=[f"subscribe call rc={result}"])
        event = threading.Event()
        with self._lock:
            self._sub_events[mid] = event
        if not self._wait(event, timeout):
            return SubObservation(granted=False, mid=mid, timed_out=True)
        with self._lock:
            codes = self._sub_results.get(mid, [])
        values = [getattr(c, "value", c) for c in codes]
        texts = [str(c) for c in codes]
        granted = bool(values) and all(isinstance(v, int) and v < 0x80 for v in values)
        return SubObservation(granted=granted, reason_codes=values, reason_texts=texts, mid=mid)

    def publish(
        self,
        topic: str,
        payload: bytes,
        qos: int = 1,
        retain: bool = False,
        properties: Any | None = None,
        timeout: float = 10.0,
    ) -> PubObservation:
        try:
            info = self._client.publish(topic, payload, qos=qos, retain=retain, properties=properties)
        except Exception as exc:
            return PubObservation(
                published=False, exception_type=type(exc).__name__, exception_text=str(exc)[:400]
            )
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            return PubObservation(published=False, mid=info.mid, reason_code=info.rc)
        if qos == 0:
            return PubObservation(published=True, mid=info.mid, reason_code=0)
        event = threading.Event()
        with self._lock:
            self._pub_events[info.mid] = event
        if not self._wait(event, timeout):
            return PubObservation(published=False, mid=info.mid, timed_out=True)
        with self._lock:
            code = self._pub_results.get(info.mid)
        value = getattr(code, "value", code)
        return PubObservation(
            published=True, mid=info.mid, reason_code=value if isinstance(value, int) else None
        )

    def wait_message(
        self, predicate: Callable[[ObservedMessage], bool] | None = None, timeout: float = 5.0
    ) -> ObservedMessage | None:
        deadline = time.monotonic() + timeout
        index = 0
        while True:
            with self._lock:
                while index < len(self.messages):
                    candidate = self.messages[index]
                    index += 1
                    if predicate is None or predicate(candidate):
                        return candidate
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            self._message_event.clear()
            if not self._wait(self._message_event, min(remaining, 0.5)):
                continue

    def wait_disconnected(self, timeout: float = 5.0) -> bool:
        return self._wait(self._disconnect_event, timeout)

    def reconnect(self, timeout: float = 10.0) -> ConnectObservation:
        self._connect_event.clear()
        self._connect_obs = None
        try:
            self._client.reconnect()
        except Exception as exc:
            return ConnectObservation(
                connected=False,
                exception_type=type(exc).__name__,
                exception_text=str(exc)[:400],
                protocol=self.protocol,
                client_id=self.client_id,
                username=self.username,
            )
        if not self._wait(self._connect_event, timeout):
            return ConnectObservation(
                connected=False, timed_out=True, protocol=self.protocol,
                client_id=self.client_id, username=self.username,
            )
        assert self._connect_obs is not None
        return self._connect_obs

    def close(self) -> None:
        try:
            self._client.disconnect()
        except Exception:
            pass
        self.stop_background()
        try:
            self._client._sock_close()
        except Exception:
            pass
