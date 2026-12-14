"""F01 simulation contract: strict structure and digest, NOT authorization.

Only raw JSON is accepted at the boundary so duplicate keys cannot disappear
before validation. This module has no clock, transport, database or side effects.
A valid claim does not establish a principal, active session, binding, replay
status, measurement accuracy, or permission to ingest/actuate.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import hmac
import json
import math
import re
from typing import Any

import rfc8785

PROTOCOL_VERSION = "f01-msg/1.0"
PROTOCOL_VERSION_V2 = "f01-msg/2.0"
PROTOCOL_VERSION_V3 = "f01-msg/3.0"
MAX_IMAGE_BYTES_V2 = 15 * 1024 * 1024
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
        # An aware datetime at year 1/9999 can overflow when converted to UTC.
        parsed.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ContractRejected(f"{name}: invalid or UTC-unrepresentable timestamp") from exc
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
    from iot.f04_recovery_work import payload_decode
    payload_decode()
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
class Resource:
    resource_type: str
    resource_key: str


@dataclass(frozen=True)
class Command:
    command_id: str
    operation_id: str
    operation_version: int
    resource: Resource
    intent: str
    expires_at: str


@dataclass(frozen=True)
class PumpRunParameters:
    authorized_runtime_s: int | float


@dataclass(frozen=True)
class PumpStopParameters:
    pass


@dataclass(frozen=True)
class WindowStateParameters:
    desired_state: str


@dataclass(frozen=True)
class CommandV2(Command):
    parameters: PumpRunParameters | PumpStopParameters | WindowStateParameters


@dataclass(frozen=True)
class CommandAck:
    command_id: str
    command_sha256: str
    status: str


@dataclass(frozen=True)
class ResultEvidence:
    source: str
    quality: str


@dataclass(frozen=True)
class CommandResult:
    command_id: str
    command_sha256: str
    resource: Resource
    outcome: str
    observed_at: str
    evidence: ResultEvidence


@dataclass(frozen=True)
class PumpResultEvidence(ResultEvidence):
    delivered_ml: int | float
    flow_ml_per_min: int | float
    evidence_timestamp: str
    calibration_provenance: str
    synthetic: bool | None
    execution_duration_s: int | float | None


@dataclass(frozen=True)
class WindowResultEvidence(ResultEvidence):
    reported_state: str
    reported_quality: str
    evidence_timestamp: str
    provenance: str


@dataclass(frozen=True)
class PumpStateEvidence(ResultEvidence):
    reported_state: str
    evidence_timestamp: str
    provenance: str
    synthetic: bool | None


@dataclass(frozen=True)
class CommandResultV3(CommandResult):
    result_kind: str


@dataclass(frozen=True)
class OperationDeliveryEvidence:
    """Operation-level candidate, never an authorized or confirmed delivery."""
    operation_id: str
    operation_version: int
    resource: Resource
    observed_at: str
    evidence: PumpResultEvidence


@dataclass(frozen=True)
class CaptureRequest:
    capture_id: str
    expires_at: str


@dataclass(frozen=True)
class CaptureStatus:
    capture_id: str
    status: str


@dataclass(frozen=True)
class ImageUpload:
    capture_id: str
    media_type: str
    byte_length: int
    bytes_sha256: str


@dataclass(frozen=True)
class ImageReceipt:
    capture_id: str
    receipt_id: str
    media_type: str
    byte_length: int
    bytes_sha256: str
    status: str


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
    body: tuple[Measurement, ...] | Heartbeat | Command | CommandAck | CommandResult | OperationDeliveryEvidence | CaptureRequest | CaptureStatus | ImageUpload | ImageReceipt


def _body(kind: str, value: Any) -> tuple[Measurement, ...] | Heartbeat | Command | CommandAck | CommandResult | CaptureRequest | CaptureStatus | ImageUpload | ImageReceipt:
    if kind not in ("telemetry", "heartbeat"):
        return _extended_body(kind, value)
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



def _choice(value: Any, name: str, allowed: tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ContractRejected(f"{name}: unsupported value")
    return value


def _sha256(value: Any, name: str) -> str:
    if not isinstance(value, str) or not _DIGEST.fullmatch(value):
        raise ContractRejected(f"{name}: lowercase SHA-256 required")
    return value


def _resource(kind: Any, key: Any, *, require_scope: bool = False) -> Resource:
    resource_type = _choice(kind, "resource_type", ("pump", "window"))
    prefix = "v1:" if resource_type == "pump" else "vent_v1:"
    if not isinstance(key, str) or len(key) > 4096 or not key.startswith(prefix):
        raise ContractRejected("resource_key: mismatched type or invalid key")
    parts = parse_strict_json(key[len(prefix):])
    if not isinstance(parts, list) or len(parts) != (2 if resource_type == "pump" else 3):
        raise ContractRejected("resource_key: invalid resource scope")
    for scope in parts[:2]:
        if scope is None and require_scope:
            raise ContractRejected("resource_key: explicit farm and plot required")
        if scope is not None and (not isinstance(scope, str) or not scope.strip() or scope != scope.strip().lower()):
            raise ContractRejected("resource_key: noncanonical farm or plot")
    if resource_type == "window" and parts[2] not in ("a", "b"):
        raise ContractRejected("resource_key: explicit window a or b required")
    # Existing domain keys use compact ensure_ascii=False JSON, not JCS.
    if key != prefix + json.dumps(parts, ensure_ascii=False, separators=(",", ":")):
        raise ContractRejected("resource_key: noncanonical encoding")
    return Resource(resource_type, key)


def _image_fields(body: dict) -> tuple[str, str, int, str]:
    capture = _identifier(body["capture_id"], "capture_id")
    media = _choice(body["media_type"], "media_type", ("image/jpeg",))
    length = _integer(body["byte_length"], "byte_length")
    if length == 0:
        raise ContractRejected("byte_length: image must not be empty")
    digest = _sha256(body["bytes_sha256"], "bytes_sha256")
    return capture, media, length, digest


def _extended_body(kind: str, value: Any) -> Command | CommandAck | CommandResult | CaptureRequest | CaptureStatus | ImageUpload | ImageReceipt:
    if kind == "command":
        b = _object(value, "command body", {"command_id", "operation_id", "operation_version", "resource_type", "resource_key", "intent", "expires_at"})
        return Command(_identifier(b["command_id"], "command_id"), _identifier(b["operation_id"], "operation_id"),
                       _integer(b["operation_version"], "operation_version"), _resource(b["resource_type"], b["resource_key"]),
                       _text(b["intent"], "intent", 128), _timestamp(b["expires_at"], "expires_at"))
    if kind == "ack":
        b = _object(value, "ack body", {"command_id", "command_sha256", "status"})
        return CommandAck(_identifier(b["command_id"], "command_id"), _sha256(b["command_sha256"], "command_sha256"),
                          _choice(b["status"], "status", ("received", "rejected")))
    if kind == "result":
        b = _object(value, "result body", {"command_id", "command_sha256", "resource_type", "resource_key", "outcome", "observed_at", "evidence"})
        evidence = _object(b["evidence"], "result evidence", {"source", "quality"})
        return CommandResult(_identifier(b["command_id"], "command_id"), _sha256(b["command_sha256"], "command_sha256"),
                             _resource(b["resource_type"], b["resource_key"]), _choice(b["outcome"], "outcome", ("completed", "failed", "unknown")),
                             _timestamp(b["observed_at"], "observed_at"), ResultEvidence(_text(evidence["source"], "source", 128),
                             _choice(evidence["quality"], "quality", ("ok", "good", "fault", "stale", "unknown"))))
    if kind == "capture_request":
        b = _object(value, "capture_request body", {"capture_id", "expires_at"})
        return CaptureRequest(_identifier(b["capture_id"], "capture_id"), _timestamp(b["expires_at"], "expires_at"))
    if kind == "capture_status":
        b = _object(value, "capture_status body", {"capture_id", "status"})
        return CaptureStatus(_identifier(b["capture_id"], "capture_id"), _choice(b["status"], "status", ("capturing", "captured", "failed", "unknown")))
    if kind == "image_upload":
        b = _object(value, "image_upload body", {"capture_id", "media_type", "byte_length", "bytes_sha256"})
        return ImageUpload(*_image_fields(b))
    if kind == "image_receipt":
        b = _object(value, "image_receipt body", {"capture_id", "receipt_id", "media_type", "byte_length", "bytes_sha256", "status"})
        capture, media, length, digest = _image_fields(b)
        return ImageReceipt(capture, _identifier(b["receipt_id"], "receipt_id"), media, length, digest,
                            _choice(b["status"], "status", ("durable",)))
    raise ContractRejected("unsupported kind")



def _finite_measure(value: Any, name: str, *, positive: bool = False) -> int | float:
    if (isinstance(value, bool) or not isinstance(value, (int, float)) or
            not math.isfinite(value) or value < 0 or (positive and value == 0)):
        raise ContractRejected(f"{name}: finite {'positive' if positive else 'nonnegative'} number required")
    return value


def _v2_result_evidence(resource_type: str, outcome: str, raw: Any) -> ResultEvidence:
    common = {"source", "quality"}
    if outcome != "completed":
        e = _object(raw, "result evidence", common)
        return ResultEvidence(_text(e["source"], "source", 128),
                              _choice(e["quality"], "quality", ("ok", "good", "fault", "stale", "unknown")))
    if resource_type == "pump":
        e = _object(raw, "pump result evidence", common | {"delivered_ml", "flow_ml_per_min", "evidence_timestamp", "calibration_provenance"},
                    {"synthetic", "execution_duration_s"})
        provenance = _choice(e["calibration_provenance"], "calibration_provenance", ("synthetic_fixture", "unverified"))
        synthetic = e.get("synthetic")
        if "synthetic" in e and not isinstance(synthetic, bool):
            raise ContractRejected("synthetic: boolean required")
        if provenance == "synthetic_fixture" and synthetic is not True:
            raise ContractRejected("synthetic_fixture requires synthetic=true")
        duration = (_finite_measure(e["execution_duration_s"], "execution_duration_s")
                    if "execution_duration_s" in e else None)
        return PumpResultEvidence(_text(e["source"], "source", 128),
                                  _choice(e["quality"], "quality", ("ok", "good", "fault", "stale", "unknown")),
                                  _finite_measure(e["delivered_ml"], "delivered_ml", positive=True),
                                  _finite_measure(e["flow_ml_per_min"], "flow_ml_per_min", positive=True),
                                  _timestamp(e["evidence_timestamp"], "evidence_timestamp"), provenance, synthetic, duration)
    e = _object(raw, "window result evidence", common | {"reported_state", "reported_quality", "evidence_timestamp", "provenance"})
    return WindowResultEvidence(_text(e["source"], "source", 128),
                                _choice(e["quality"], "quality", ("ok", "good", "fault", "stale", "unknown")),
                                _choice(e["reported_state"], "reported_state", ("open", "closed", "unknown")),
                                _choice(e["reported_quality"], "reported_quality", ("ok", "uncertain", "unknown")),
                                _timestamp(e["evidence_timestamp"], "evidence_timestamp"),
                                _choice(e["provenance"], "provenance", ("synthetic_fixture", "user_declaration", "provider_estimate", "station_observation")))


def _body_v2(kind: str, value: Any) -> tuple[Measurement, ...] | Heartbeat | Command | CommandAck | CommandResult | CaptureRequest | CaptureStatus | ImageUpload | ImageReceipt:
    if kind == "command":
        b = _object(value, "command body", {"command_id", "operation_id", "operation_version", "resource_type", "resource_key", "intent", "parameters", "expires_at"})
        resource = _resource(b["resource_type"], b["resource_key"], require_scope=True)
        intent = _choice(b["intent"], "intent", ("run", "stop", "set_state"))
        if resource.resource_type == "pump" and intent == "run":
            params = _object(b["parameters"], "pump run parameters", {"authorized_runtime_s"})
            parsed_params = PumpRunParameters(_finite_measure(params["authorized_runtime_s"], "authorized_runtime_s", positive=True))
        elif resource.resource_type == "pump" and intent == "stop":
            _object(b["parameters"], "pump stop parameters", set())
            parsed_params = PumpStopParameters()
        elif resource.resource_type == "window" and intent == "set_state":
            params = _object(b["parameters"], "window parameters", {"desired_state"})
            parsed_params = WindowStateParameters(_choice(params["desired_state"], "desired_state", ("open", "closed")))
        else:
            raise ContractRejected("resource_type/intent mismatch")
        version = _integer(b["operation_version"], "operation_version")
        if version == 0:
            raise ContractRejected("operation_version: positive integer required")
        return CommandV2(_identifier(b["command_id"], "command_id"), _identifier(b["operation_id"], "operation_id"),
                         version, resource, intent, _timestamp(b["expires_at"], "expires_at"), parsed_params)
    if kind == "result":
        b = _object(value, "result body", {"command_id", "command_sha256", "resource_type", "resource_key", "outcome", "observed_at", "evidence"})
        resource = _resource(b["resource_type"], b["resource_key"], require_scope=True)
        outcome = _choice(b["outcome"], "outcome", ("completed", "failed", "unknown"))
        return CommandResult(_identifier(b["command_id"], "command_id"), _sha256(b["command_sha256"], "command_sha256"),
                             resource, outcome, _timestamp(b["observed_at"], "observed_at"),
                             _v2_result_evidence(resource.resource_type, outcome, b["evidence"]))
    result = _body(kind, value)
    if kind == "heartbeat":
        _choice(result.status, "heartbeat status", ("online", "degraded", "offline", "unknown"))
    if kind in ("image_upload", "image_receipt") and result.byte_length > MAX_IMAGE_BYTES_V2:
        raise ContractRejected("byte_length: exceeds v2 image limit")
    return result


def _body_v3(kind: str, value: Any):
    if kind == "operation_evidence":
        b = _object(value, "operation evidence body", {"operation_id", "operation_version", "resource_type", "resource_key", "observed_at", "evidence"})
        resource = _resource(b["resource_type"], b["resource_key"], require_scope=True)
        if resource.resource_type != "pump":
            raise ContractRejected("operation evidence: pump resource required")
        version = _integer(b["operation_version"], "operation_version")
        if version == 0:
            raise ContractRejected("operation_version: positive integer required")
        return OperationDeliveryEvidence(_identifier(b["operation_id"], "operation_id"), version, resource,
                                         _timestamp(b["observed_at"], "observed_at"),
                                         _v2_result_evidence("pump", "completed", b["evidence"]))
    if kind == "result":
        b = _object(value, "result body", {"command_id", "command_sha256", "resource_type", "resource_key", "outcome", "observed_at", "evidence", "result_kind"})
        resource = _resource(b["resource_type"], b["resource_key"], require_scope=True)
        result_kind = _choice(b["result_kind"], "result_kind", ("pump_run", "pump_stop", "window_set_state"))
        if (resource.resource_type == "pump") != (result_kind in ("pump_run", "pump_stop")):
            raise ContractRejected("result_kind/resource_type mismatch")
        outcome = _choice(b["outcome"], "outcome", ("completed", "failed", "unknown"))
        if resource.resource_type == "pump" and outcome == "completed":
            e = _object(b["evidence"], "pump state evidence", {"source", "quality", "reported_state", "evidence_timestamp", "provenance"}, {"synthetic"})
            state = _choice(e["reported_state"], "reported_state", ("running", "stopped"))
            if state != ("running" if result_kind == "pump_run" else "stopped"):
                raise ContractRejected("reported_state/result_kind mismatch")
            provenance = _choice(e["provenance"], "provenance", ("synthetic_fixture", "unverified"))
            synthetic = e.get("synthetic")
            if "synthetic" in e and not isinstance(synthetic, bool):
                raise ContractRejected("synthetic: boolean required")
            if provenance == "synthetic_fixture" and synthetic is not True:
                raise ContractRejected("synthetic_fixture requires synthetic=true")
            evidence = PumpStateEvidence(_text(e["source"], "source", 128),
                                         _choice(e["quality"], "quality", ("ok", "good", "fault", "stale", "unknown")),
                                         state, _timestamp(e["evidence_timestamp"], "evidence_timestamp"), provenance, synthetic)
        else:
            evidence = _v2_result_evidence(resource.resource_type, outcome, b["evidence"])
        return CommandResultV3(_identifier(b["command_id"], "command_id"), _sha256(b["command_sha256"], "command_sha256"),
                               resource, outcome, _timestamp(b["observed_at"], "observed_at"), evidence, result_kind)
    return _body_v2(kind, value)


def validate_message(raw: str | bytes, *, expected_deployment: Deployment,
                     expected_protocol_version: str = PROTOCOL_VERSION) -> ValidatedMessage:
    """Validate one explicitly selected structural version; no negotiation.

    The default is the historical v1 path. Callers must explicitly select v2 or v3;
    neither version nor deployment comparison authenticates or authorizes.
    """
    if not isinstance(expected_deployment, Deployment):
        raise ContractRejected("trusted expected deployment required")
    if expected_protocol_version not in (PROTOCOL_VERSION, PROTOCOL_VERSION_V2, PROTOCOL_VERSION_V3):
        raise ContractRejected("unsupported expected protocol_version")
    wrapper = _object(parse_strict_json(raw), "wrapper", {"session_id", "content", "sha256"})
    session = _identifier(wrapper["session_id"], "session_id")
    content = _object(wrapper["content"], "content", {
        "protocol_version", "mode", "environment", "node_id", "boot_id", "direction",
        "stream", "sequence", "event_id", "kind", "binding_revision", "sent_at", "body",
    })
    if content["protocol_version"] != expected_protocol_version:
        if expected_protocol_version == PROTOCOL_VERSION_V3:
            raise ContractRejected("unsupported expected protocol_version for message")
        raise ContractRejected("unsupported or mismatched protocol_version")
    deployment = Deployment(content["mode"], content["environment"])
    if deployment != expected_deployment:
        raise ContractRejected("deployment mismatch")
    node = _identifier(content["node_id"], "node_id")
    boot = _identifier(content["boot_id"], "boot_id")
    event = _identifier(content["event_id"], "event_id")
    kind = content["kind"]
    directions = {"telemetry": "up", "heartbeat": "up", "command": "down", "ack": "up",
                  "result": "up", "capture_request": "down", "capture_status": "up",
                  "image_upload": "up", "image_receipt": "down"}
    if expected_protocol_version == PROTOCOL_VERSION_V3:
        directions["operation_evidence"] = "up"
    if not isinstance(kind, str) or kind not in directions:
        raise ContractRejected("unsupported kind")
    if content["direction"] != directions[kind] or content["stream"] != kind:
        raise ContractRejected("direction/stream/kind mismatch")
    seq = _integer(content["sequence"], "sequence")
    revision = _integer(content["binding_revision"], "binding_revision")
    sent = _timestamp(content["sent_at"], "sent_at")
    body = (_body_v3(kind, content["body"]) if expected_protocol_version == PROTOCOL_VERSION_V3
            else _body_v2(kind, content["body"]) if expected_protocol_version == PROTOCOL_VERSION_V2
            else _body(kind, content["body"]))
    digest = wrapper["sha256"]
    if not isinstance(digest, str) or not _DIGEST.fullmatch(digest):
        raise ContractRejected("sha256 must be lowercase hex")
    try:
        actual = hashlib.sha256(rfc8785.dumps(content)).hexdigest()
    except rfc8785.CanonicalizationError as exc:
        raise ContractRejected("content cannot be canonicalized") from exc
    if not hmac.compare_digest(digest, actual):
        raise ContractRejected("content digest mismatch")
    return ValidatedMessage(deployment, node, boot, session, directions[kind], kind, kind, seq, event,
                            revision, sent, expected_protocol_version, actual, body)


def _matching_target(left: ValidatedMessage, right: ValidatedMessage) -> None:
    if not isinstance(left, ValidatedMessage) or not isinstance(right, ValidatedMessage):
        raise ContractRejected("validated messages required")
    if left.protocol_version != right.protocol_version:
        raise ContractRejected("correlation protocol version mismatch")
    if (left.deployment, left.node_id, left.boot_id, left.binding_revision) != (
            right.deployment, right.node_id, right.boot_id, right.binding_revision):
        raise ContractRejected("deployment, target boot or binding mismatch")


def correlate_command_claims(command: ValidatedMessage, response: ValidatedMessage) -> None:
    """Compare correlation claims only; this proves no authorization or execution."""
    _matching_target(command, response)
    if command.kind != "command" or not isinstance(command.body, Command):
        raise ContractRejected("command required")
    if response.kind not in ("ack", "result") or not isinstance(response.body, (CommandAck, CommandResult)):
        raise ContractRejected("command acknowledgment or result required")
    if (response.body.command_id != command.body.command_id or
            not hmac.compare_digest(response.body.command_sha256, command.content_sha256)):
        raise ContractRejected("command ID or content digest mismatch")
    if isinstance(response.body, CommandResult) and response.body.resource != command.body.resource:
        raise ContractRejected("result resource mismatch")
    if isinstance(response.body, CommandResultV3):
        expected = {("pump", "run"): "pump_run", ("pump", "stop"): "pump_stop",
                    ("window", "set_state"): "window_set_state"}.get((command.body.resource.resource_type, command.body.intent))
        if response.body.result_kind != expected:
            raise ContractRejected("result_kind/command intent mismatch")


def correlate_operation_evidence_with_run(command: ValidatedMessage, candidate: ValidatedMessage) -> None:
    """Compare operation and run claims only; never establishes lifecycle or delivery."""
    _matching_target(command, candidate)
    if command.kind != "command" or not isinstance(command.body, CommandV2) or command.body.intent != "run" or command.body.resource.resource_type != "pump":
        raise ContractRejected("pump run command required")
    if candidate.kind != "operation_evidence" or not isinstance(candidate.body, OperationDeliveryEvidence):
        raise ContractRejected("operation evidence required")
    if candidate.body.operation_id != command.body.operation_id or candidate.body.resource != command.body.resource:
        raise ContractRejected("operation identity or resource mismatch")
    # Issuance version and later evidence version are lifecycle snapshots; equality
    # is not assumed. Trusted state must decide current version and stop history.


def correlate_capture_claims(request: ValidatedMessage, response: ValidatedMessage) -> None:
    """Compare capture claims; does not verify a capture or authorize an upload."""
    _matching_target(request, response)
    if request.kind != "capture_request" or not isinstance(request.body, CaptureRequest):
        raise ContractRejected("capture request required")
    if response.kind not in ("capture_status", "image_upload") or not isinstance(response.body, (CaptureStatus, ImageUpload)):
        raise ContractRejected("capture status or image upload required")
    if request.body.capture_id != response.body.capture_id:
        raise ContractRejected("capture ID mismatch")


def correlate_image_claims(upload: ValidatedMessage, receipt: ValidatedMessage) -> None:
    """Compare metadata claims only; never proves byte content or durability."""
    _matching_target(upload, receipt)
    if upload.kind != "image_upload" or not isinstance(upload.body, ImageUpload):
        raise ContractRejected("image upload required")
    if receipt.kind != "image_receipt" or not isinstance(receipt.body, ImageReceipt):
        raise ContractRejected("image receipt required")
    if (upload.body.capture_id, upload.body.media_type, upload.body.byte_length, upload.body.bytes_sha256) != (
            receipt.body.capture_id, receipt.body.media_type, receipt.body.byte_length, receipt.body.bytes_sha256):
        raise ContractRejected("image receipt metadata mismatch")
