"""F01 simulation contract: strict structure and digest, NOT authorization.

Only raw JSON is accepted at the boundary so duplicate keys cannot disappear
before validation. This module has no clock, transport, database or side effects.
A valid claim does not establish a principal, active session, binding, replay
status, measurement accuracy, or permission to ingest/actuate.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import hmac
import json
import math
import re
from typing import Any

import rfc8785

PROTOCOL_VERSION = "f01-msg/1.0"
MAX_SAFE_INTEGER = 2**53 - 1
MAX_DOCUMENT_BYTES = 65536
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]{0,127}\Z", re.ASCII)
_DIGEST = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)\Z", re.ASCII)


class ContractRejected(ValueError):
    """Malformed, unsupported, mismatched or digest-invalid contract input."""


def _identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise ContractRejected(f"{name}: invalid identifier")
    return value


def _text(value: Any, name: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ContractRejected(f"{name}: nonempty string required (maximum {limit})")
    return value


def _integer(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_SAFE_INTEGER:
        raise ContractRejected(f"{name}: integer out of range")
    return value


def _timestamp(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _TIMESTAMP.fullmatch(value):
        raise ContractRejected(f"{name}: timestamp with explicit offset required")
    # RFC 3339 -00:00 means unknown local offset, not an asserted UTC instant.
    if value.endswith("-00:00"):
        raise ContractRejected(f"{name}: unknown timezone offset")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.utcoffset() is None:
            raise ValueError("missing offset")
    except ValueError as exc:
        raise ContractRejected(f"{name}: invalid timestamp") from exc
    return value


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractRejected("duplicate JSON object key")
        result[key] = value
    return result


def _parse_int(text: str) -> int:
    value = int(text)
    if abs(value) > MAX_SAFE_INTEGER:
        raise ContractRejected("JSON integer outside interoperable safe range")
    return value


def _parse_float(text: str) -> float:
    try:
        exact = Decimal(text)
        if exact == exact.to_integral_value() and exact.copy_abs() > MAX_SAFE_INTEGER:
            raise ContractRejected("JSON integer outside interoperable safe range")
        value = float(text)
        if not math.isfinite(value) or (value == 0 and exact != 0):
            raise ContractRejected("JSON number outside finite binary64 range")
        # Reject rounded integer values outside the safe range as well.
        if value.is_integer() and abs(value) > MAX_SAFE_INTEGER:
            raise ContractRejected("JSON integer outside interoperable safe range")
        return value
    except (InvalidOperation, OverflowError) as exc:
        raise ContractRejected("invalid JSON number") from exc


def _constant(_: str) -> None:
    raise ContractRejected("non-finite JSON number")


def _check_unicode(value: Any) -> None:
    if isinstance(value, str):
        try:
            value.encode("utf-8", "strict")
        except UnicodeEncodeError as exc:
            raise ContractRejected("invalid Unicode scalar value") from exc
    elif isinstance(value, dict):
        for k, v in value.items():
            _check_unicode(k)
            _check_unicode(v)
    elif isinstance(value, list):
        for item in value:
            _check_unicode(item)


def parse_strict_json(raw: str | bytes) -> Any:
    """Parse one bounded UTF-8 JSON document, rejecting ambiguity before JCS."""
    try:
        if isinstance(raw, bytes):
            if len(raw) > MAX_DOCUMENT_BYTES:
                raise ContractRejected("JSON document too large")
            text = raw.decode("utf-8", "strict")
        elif isinstance(raw, str):
            if len(raw.encode("utf-8", "strict")) > MAX_DOCUMENT_BYTES:
                raise ContractRejected("JSON document too large")
            text = raw
        else:
            raise ContractRejected("raw JSON must be str or bytes")
        data = json.loads(text, object_pairs_hook=_pairs, parse_int=_parse_int,
                          parse_float=_parse_float, parse_constant=_constant)
        _check_unicode(data)
        return data
    except (UnicodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, ContractRejected):
            raise
        raise ContractRejected("invalid JSON or Unicode") from exc


def _object(value: Any, name: str, required: set[str], optional: set[str] = frozenset()) -> dict:
    if not isinstance(value, dict) or not required <= value.keys() or value.keys() - required - optional:
        raise ContractRejected(f"{name}: missing or unknown fields")
    return value


@dataclass(frozen=True)
class Deployment:
    mode: str
    environment: str

    def __post_init__(self) -> None:
        if self.mode not in ("simulation", "physical"):
            raise ContractRejected("unsupported deployment mode")
        _identifier(self.environment, "environment")


@dataclass(frozen=True)
class Measurement:
    channel_id: str
    value: int | float
    unit: str
    quality: str
    observed_at: str
    provenance: str


@dataclass(frozen=True)
class Heartbeat:
    status: str
    firmware_version: str | None


@dataclass(frozen=True)
class ValidatedMessage:
    """A structurally valid claim; not a verified identity or authorization."""
    deployment: Deployment
    node_id: str
    boot_id: str
    session_id: str
    direction: str
    stream: str
    kind: str
    sequence: int
    event_id: str
    binding_revision: int
    sent_at: str
    protocol_version: str
    content_sha256: str
    body: tuple[Measurement, ...] | Heartbeat


def _body(kind: str, value: Any) -> tuple[Measurement, ...] | Heartbeat:
    if kind == "heartbeat":
        body = _object(value, "heartbeat body", {"status"}, {"firmware_version"})
        status = _text(body["status"], "status", 64)
        firmware = _text(body["firmware_version"], "firmware_version", 128) if "firmware_version" in body else None
        return Heartbeat(status, firmware)
    body = _object(value, "telemetry body", {"readings"})
    readings = body["readings"]
    if not isinstance(readings, list) or not 1 <= len(readings) <= 64:
        raise ContractRejected("readings: expected 1 to 64 measurements")
    samples = []
    channel_ids = set()
    for raw in readings:
        sample = _object(raw, "measurement", {"channel_id", "value", "unit", "quality", "observed_at", "provenance"})
        channel = _identifier(sample["channel_id"], "channel_id")
        if channel in channel_ids:
            raise ContractRejected("duplicate channel_id")
        channel_ids.add(channel)
        number = sample["value"]
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ContractRejected("value: finite numeric measurement required")
        quality = sample["quality"]
        if not isinstance(quality, str) or quality not in ("ok", "good", "fault", "stale", "unknown"):
            raise ContractRejected("unrecognized quality")
        samples.append(Measurement(channel, number, _text(sample["unit"], "unit", 40), quality,
                                   _timestamp(sample["observed_at"], "observed_at"),
                                   _text(sample["provenance"], "provenance", 128)))
    return tuple(samples)


def validate_message(raw: str | bytes, *, expected_deployment: Deployment) -> ValidatedMessage:
    """Validate F01 telemetry/heartbeat and digest against a caller's boundary.

    The expected deployment must come from trusted configuration, not the
    message. This comparison does not authenticate or authorize the caller.
    """
    if not isinstance(expected_deployment, Deployment):
        raise ContractRejected("trusted expected deployment required")
    wrapper = _object(parse_strict_json(raw), "wrapper", {"session_id", "content", "sha256"})
    session = _identifier(wrapper["session_id"], "session_id")
    content = _object(wrapper["content"], "content", {
        "protocol_version", "mode", "environment", "node_id", "boot_id", "direction",
        "stream", "sequence", "event_id", "kind", "binding_revision", "sent_at", "body",
    })
    if content["protocol_version"] != PROTOCOL_VERSION:
        raise ContractRejected("unsupported protocol_version")
    deployment = Deployment(content["mode"], content["environment"])
    if deployment != expected_deployment:
        raise ContractRejected("deployment mismatch")
    node = _identifier(content["node_id"], "node_id")
    boot = _identifier(content["boot_id"], "boot_id")
    event = _identifier(content["event_id"], "event_id")
    kind = content["kind"]
    if not isinstance(kind, str) or kind not in ("telemetry", "heartbeat"):
        raise ContractRejected("unsupported kind")
    if content["direction"] != "up" or content["stream"] != kind:
        raise ContractRejected("direction/stream/kind mismatch")
    seq = _integer(content["sequence"], "sequence")
    revision = _integer(content["binding_revision"], "binding_revision")
    sent = _timestamp(content["sent_at"], "sent_at")
    body = _body(kind, content["body"])
    digest = wrapper["sha256"]
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        raise ContractRejected("sha256 must be lowercase hex")
    try:
        actual = hashlib.sha256(rfc8785.dumps(content)).hexdigest()
    except rfc8785.CanonicalizationError as exc:
        raise ContractRejected("content cannot be canonicalized") from exc
    if not hmac.compare_digest(digest, actual):
        raise ContractRejected("content digest mismatch")
    return ValidatedMessage(deployment, node, boot, session, "up", kind, kind, seq, event,
                            revision, sent, PROTOCOL_VERSION, actual, body)
