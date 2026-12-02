"""Helpers shared by the A7-CP01 control modules.

All identities, tenants, topics and payloads used through these helpers are
synthetic and inert.
"""

from __future__ import annotations

import hashlib
import time
from typing import Any

import paho.mqtt.client as mqtt

from a7h import harness_support as hs
from a7h.client import MqttClient


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def start_boundary(
    boundaries,
    name: str,
    *,
    port: int,
    mode: str,
    passwords: dict[str, str],
    protocol: str = "v5",
    tls: dict[str, Any] | None = None,
    subscriptions: list[dict[str, Any]] | None = None,
    clean_start: bool = True,
    session_expiry_interval: int | None = None,
    client_id: str | None = None,
    allow_image_upload_over_mqtt: bool = False,
    principal: str = hs.BOUNDARY_PRINCIPAL,
):
    return boundaries.start(
        name,
        port=port,
        mode=mode,
        username=principal,
        password=passwords[principal],
        protocol=protocol,
        tls=tls,
        subscriptions=subscriptions,
        clean_start=clean_start,
        session_expiry_interval=session_expiry_interval,
        client_id=client_id,
        allow_image_upload_over_mqtt=allow_image_upload_over_mqtt,
    )


def connect_device(
    devices,
    *,
    client_id: str,
    port: int,
    principal: str | None,
    passwords: dict[str, str],
    protocol: str = "v5",
    tls: dict[str, Any] | None = None,
    clean_start: bool = True,
    session_expiry_interval: int | None = None,
    timeout: float = 10.0,
    password_override: str | None = None,
):
    password = password_override
    if password is None and principal is not None:
        password = passwords[principal]
    client = devices.make(
        client_id=client_id,
        port=port,
        username=principal,
        password=password,
        protocol=protocol,
        tls=tls,
        clean_start=clean_start,
        session_expiry_interval=session_expiry_interval,
    )
    observation = client.connect(timeout=timeout)
    return client, observation


def user_properties(pairs: list[tuple[str, str]]):
    props = mqtt.Properties(mqtt.PacketTypes.PUBLISH)
    props.UserProperty = list(pairs)
    return props


def publish_properties(
    *,
    user: list[tuple[str, str]] | None = None,
    message_expiry_interval: int | None = None,
):
    props = mqtt.Properties(mqtt.PacketTypes.PUBLISH)
    if user:
        props.UserProperty = list(user)
    if message_expiry_interval is not None:
        props.MessageExpiryInterval = int(message_expiry_interval)
    return props


def receiver_view(record: dict[str, Any]) -> dict[str, Any]:
    """Compact receiver record for evidence (raw bytes are summarised, not copied)."""
    decision = record.get("decision", {})
    observed = record.get("observed", {})
    return {
        "seq": record.get("seq"),
        "observed_topic": observed.get("topic"),
        "observed_qos": observed.get("qos"),
        "observed_retain": observed.get("retain"),
        "observed_dup": observed.get("dup"),
        "observed_mid": observed.get("mid"),
        "observed_user_properties": observed.get("user_properties"),
        "observed_other_properties": observed.get("other_properties"),
        "payload_len": observed.get("payload_len"),
        "payload_sha256": observed.get("payload_sha256"),
        "raw_sha256": record.get("raw_sha256"),
        "raw_len": record.get("raw_len"),
        "repeat_observation": record.get("repeat_observation"),
        "admitted": decision.get("admitted"),
        "stage": decision.get("stage"),
        "reason": decision.get("reason"),
        "f01_outcome": decision.get("f01_outcome"),
        "f01_rejection_stage": decision.get("f01_rejection_stage"),
        "f01_rejection_reason": decision.get("f01_rejection_reason"),
        "trusted": decision.get("trusted"),
        "claims": decision.get("claims"),
        "transport": decision.get("transport"),
    }


def broker_view(broker, since: int, limit: int = 14) -> list[str]:
    lines = broker.log_lines(
        r"A7-PLUGIN|Received PUBLISH|Sending PUBLISH|Denied|New client connected|"
        r"New connection from|Client .* disconnected|Sending SUBACK|Received SUBSCRIBE|"
        r"not authorised|not authorized|Refused|SSL|error|Error|warning|Warning",
        since_offset=since,
    )
    return hs.tail_lines(lines, limit)


def tap_view(tap, predicate=None, limit: int = 14) -> list[dict[str, Any]]:
    events = tap.events()
    if predicate is not None:
        events = [e for e in events if predicate(e)]
    compact = []
    for event in events:
        compact.append(
            {
                k: v
                for k, v in event.items()
                if k
                in (
                    "seq",
                    "conn",
                    "dir",
                    "type",
                    "dup",
                    "qos",
                    "retain",
                    "mid",
                    "topic",
                    "payload_len",
                    "payload_sha256",
                    "reason_code",
                    "reason_codes",
                    "session_present",
                    "client_id",
                    "username",
                    "clean_start_flag",
                    "dropped",
                    "event",
                    "properties",
                )
            }
        )
    return compact[-limit:]


# ---------------------------------------------------------------------------
# synthetic v3 message construction (accepted F01 authority, accepted vectors)
# ---------------------------------------------------------------------------
def synth_telemetry(
    f01,
    *,
    node_id: str,
    boot_id: str,
    session_id: str,
    binding_revision: int,
    environment: str,
    channels: list[str],
    mode: str = "simulation",
    sequence: int = 1,
    event_id: str | None = None,
    sent_at: str = "2026-01-02T10:00:00Z",
    value: float = 21.5,
    unit: str = "degC",
    quality: str = "ok",
    provenance: str = "synthetic_fixture",
) -> bytes:
    body = {
        "readings": [
            {
                "channel_id": channel,
                "value": value,
                "unit": unit,
                "quality": quality,
                "observed_at": sent_at,
                "provenance": provenance,
            }
            for channel in channels
        ]
    }
    return f01.rebuild(
        "telemetry",
        node_id=node_id,
        boot_id=boot_id,
        session_id=session_id,
        binding_revision=binding_revision,
        mode=mode,
        environment=environment,
        sequence=sequence,
        event_id=event_id or f"evt-{node_id}-telemetry-{sequence}",
        sent_at=sent_at,
        body=body,
    )


def synth_heartbeat(
    f01,
    *,
    node_id: str,
    boot_id: str,
    session_id: str,
    binding_revision: int,
    environment: str,
    mode: str = "simulation",
    sequence: int = 0,
    event_id: str | None = None,
    sent_at: str = "2026-01-02T10:00:00Z",
    status: str = "online",
    firmware_version: str = "a7-synth-1",
) -> bytes:
    return f01.rebuild(
        "heartbeat",
        node_id=node_id,
        boot_id=boot_id,
        session_id=session_id,
        binding_revision=binding_revision,
        mode=mode,
        environment=environment,
        sequence=sequence,
        event_id=event_id or f"evt-{node_id}-heartbeat-{sequence}",
        sent_at=sent_at,
        body={"status": status, "firmware_version": firmware_version},
    )


def synth_ack(
    f01,
    *,
    node_id: str,
    boot_id: str,
    session_id: str,
    binding_revision: int,
    environment: str,
    mode: str = "simulation",
    sequence: int = 2,
    event_id: str | None = None,
    sent_at: str = "2026-01-02T10:00:00Z",
    command_id: str = "synth-cmd-1",
    command_sha256: str = "7ad0f557eec64ae863d07fd6fa9aaaf0fc15378584729354218b566d6687f142",
    status: str = "received",
) -> bytes:
    return f01.rebuild(
        "ack",
        node_id=node_id,
        boot_id=boot_id,
        session_id=session_id,
        binding_revision=binding_revision,
        mode=mode,
        environment=environment,
        sequence=sequence,
        event_id=event_id or f"evt-{node_id}-ack-{sequence}",
        sent_at=sent_at,
        body={
            "command_id": command_id,
            "command_sha256": command_sha256,
            "status": status,
        },
    )


def node_message(f01, node, *, stream: str, **kwargs) -> bytes:
    """Build a synthetic message for a registry node on one of its up streams."""
    channels = kwargs.pop("channels", None)
    common = dict(
        node_id=node.node_id,
        boot_id=kwargs.pop("boot_id", node.boot_id),
        session_id=kwargs.pop("session_id", node.session_id),
        binding_revision=kwargs.pop("binding_revision", node.binding_revision),
        environment=kwargs.pop("environment", node.deployment_environment),
        mode=kwargs.pop("mode", node.deployment_mode),
    )
    common.update(kwargs)
    if stream == "telemetry":
        return synth_telemetry(f01, channels=channels or [node.channels[0]], **common)
    if stream == "heartbeat":
        return synth_heartbeat(f01, **common)
    if stream == "ack":
        return synth_ack(f01, **common)
    raise ValueError(f"no synthetic builder for stream {stream!r}")


def wait_until(predicate, timeout: float = 5.0, interval: float = 0.03) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        if predicate():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)
