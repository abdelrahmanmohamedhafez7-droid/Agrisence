"""Synthetic F01-D2 structures only: no devices, storage or authorization."""
import json
from pathlib import Path

import pytest

from iot.f01_contracts import ContractRejected, Deployment, validate_message

DEPLOYMENT = Deployment("simulation", "lab-sim")
D1_FIXTURE = Path(__file__).parent / "fixtures" / "f01_d1" / "telemetry.json"


@pytest.mark.parametrize("timestamp", ["0001-01-01T00:00:00+00:01", "9999-12-31T23:59:59-00:01"])
def test_utc_unrepresentable_time_rejected(timestamp):
    import hashlib
    import rfc8785
    data = json.loads(D1_FIXTURE.read_text(encoding="utf-8"))
    data["content"]["sent_at"] = timestamp
    data["sha256"] = hashlib.sha256(rfc8785.dumps(data["content"])).hexdigest()
    with pytest.raises(ContractRejected):
        validate_message(json.dumps(data), expected_deployment=DEPLOYMENT)


import copy
import hashlib
from datetime import datetime, timezone
import rfc8785
from iot.f01_contracts import (
    Command, CommandAck, CommandResult, CaptureRequest, CaptureStatus, ImageUpload, ImageReceipt,
    correlate_command_claims, correlate_capture_claims, correlate_image_claims,
)

FIXTURES = Path(__file__).parent / "fixtures" / "f01_d2"
POSITIVE = json.loads((FIXTURES / "positive.json").read_text(encoding="utf-8"))
NEGATIVE = json.loads((FIXTURES / "negative.json").read_text(encoding="utf-8"))


def wire(message):
    return json.dumps(message, ensure_ascii=False)


def sign(message):
    message["sha256"] = hashlib.sha256(rfc8785.dumps(message["content"])).hexdigest()
    return wire(message)


def validated(name):
    return validate_message(wire(POSITIVE[name]), expected_deployment=DEPLOYMENT)


@pytest.mark.parametrize("name,body_type,direction", [
    ("command_pump", Command, "down"), ("command_window_a", Command, "down"),
    ("command_window_b", Command, "down"), ("ack", CommandAck, "up"),
    ("result", CommandResult, "up"), ("capture_request", CaptureRequest, "down"),
    ("capture_status", CaptureStatus, "up"), ("image_upload", ImageUpload, "up"),
    ("image_receipt", ImageReceipt, "down"),
])
def test_positive_synthetic_envelopes(name, body_type, direction):
    message = validated(name)
    assert isinstance(message.body, body_type)
    assert message.direction == direction and message.stream == message.kind
    assert not hasattr(message, "authenticated")


@pytest.mark.parametrize("case", NEGATIVE, ids=lambda v: v["case"])
def test_negative_synthetic_envelopes(case):
    with pytest.raises(ContractRejected):
        validate_message(wire(case["message"]), expected_deployment=DEPLOYMENT)


def test_resource_independence_and_command_correlations():
    a, b, pump = (validated(x) for x in ("command_window_a", "command_window_b", "command_pump"))
    assert a.body.resource != b.body.resource != pump.body.resource
    assert a.body.resource != pump.body.resource
    assert a.boot_id == "boot-1"  # common envelope is the target boot
    assert a.body.operation_version == 1 and a.body.operation_id == "sim-op-sim-c-a"
    ack, result = validated("ack"), validated("result")
    correlate_command_claims(a, ack)
    correlate_command_claims(a, result)
    assert ack.body.status == "received"
    assert result.body.outcome == "completed"  # a device claim, not confirmation
    assert not hasattr(ack.body, "executed") and not hasattr(result.body, "confirmed")
    with pytest.raises(ContractRejected):
        correlate_command_claims(b, result)
    with pytest.raises(ContractRejected):
        correlate_command_claims(pump, ack)


def test_command_exact_digest_and_target_correlation():
    cmd = validated("command_window_a")
    for name, field, value in [("ack", "command_sha256", "0" * 64), ("ack", "command_id", "wrong"),
                               ("result", "resource_key", 'vent_v1:["demo-farm","demo-plot","b"]')]:
        message = copy.deepcopy(POSITIVE[name]); message["content"]["body"][field] = value
        with pytest.raises(ContractRejected):
            correlate_command_claims(cmd, validate_message(sign(message), expected_deployment=DEPLOYMENT))
    for field, value in [("boot_id", "other-boot"), ("node_id", "other-node"), ("binding_revision", 4)]:
        message = copy.deepcopy(POSITIVE["ack"]); message["content"][field] = value
        with pytest.raises(ContractRejected):
            correlate_command_claims(cmd, validate_message(sign(message), expected_deployment=DEPLOYMENT))


def test_capture_and_image_claim_correlations():
    request, status, upload, receipt = (validated(x) for x in ("capture_request", "capture_status", "image_upload", "image_receipt"))
    correlate_capture_claims(request, status)
    correlate_capture_claims(request, upload)
    correlate_image_claims(upload, receipt)
    assert receipt.body.status == "durable" and receipt.body.receipt_id == "sim-receipt-1"
    assert not hasattr(receipt.body, "verified")
    for name, field, value in [("capture_status", "capture_id", "different"),
                               ("image_upload", "capture_id", "different")]:
        m = copy.deepcopy(POSITIVE[name]); m["content"]["body"][field] = value
        with pytest.raises(ContractRejected):
            correlate_capture_claims(request, validate_message(sign(m), expected_deployment=DEPLOYMENT))
    for field, value in [("capture_id", "different"), ("byte_length", 300), ("bytes_sha256", "0" * 64)]:
        m = copy.deepcopy(POSITIVE["image_receipt"]); m["content"]["body"][field] = value
        with pytest.raises(ContractRejected):
            correlate_image_claims(upload, validate_message(sign(m), expected_deployment=DEPLOYMENT))
    m = copy.deepcopy(POSITIVE["image_receipt"]); m["content"]["boot_id"] = "other-boot"
    with pytest.raises(ContractRejected):
        correlate_image_claims(upload, validate_message(sign(m), expected_deployment=DEPLOYMENT))


@pytest.mark.parametrize("kind,field,value", [
    ("command_pump", "command_id", ""), ("command_pump", "operation_id", "x/#"),
    ("command_pump", "operation_version", -1), ("command_pump", "operation_version", True),
    ("command_pump", "intent", " "), ("command_pump", "expires_at", "bad"),
    ("command_pump", "resource_type", "window"), ("command_pump", "resource_type", "other"),
    ("command_window_a", "resource_key", 'vent_v1:["demo-farm","demo-plot","c"]'),
    ("command_window_a", "resource_key", 'vent_v1:["Demo-Farm","demo-plot","a"]'),
    ("command_window_a", "resource_key", 'vent_v1:["demo-farm", "demo-plot", "a"]'),
    ("ack", "command_sha256", "F" * 64), ("ack", "command_sha256", "short"),
    ("ack", "status", "completed"), ("result", "outcome", "confirmed"),
    ("result", "evidence", {"source": "x", "quality": "certified"}),
    ("result", "resource_type", "pump"), ("result", "observed_at", "2026-01-02"),
    ("capture_request", "capture_id", "#"), ("capture_request", "expires_at", "unknown"),
    ("capture_status", "status", "durable"), ("image_upload", "media_type", "image/png"),
    ("image_upload", "byte_length", True), ("image_upload", "byte_length", -1),
    ("image_upload", "bytes_sha256", "x" * 64), ("image_receipt", "receipt_id", ""),
])
def test_bad_body_fields(kind, field, value):
    message = copy.deepcopy(POSITIVE[kind]); message["content"]["body"][field] = value
    with pytest.raises(ContractRejected):
        validate_message(sign(message), expected_deployment=DEPLOYMENT)


@pytest.mark.parametrize("name", list(POSITIVE))
def test_direction_stream_and_schema_are_strict(name):
    for field, value in [("direction", "sideways"), ("stream", "unknown"), ("protocol_version", "f01-msg/3.0")]:
        message = copy.deepcopy(POSITIVE[name]); message["content"][field] = value
        with pytest.raises(ContractRejected):
            validate_message(sign(message), expected_deployment=DEPLOYMENT)


@pytest.mark.parametrize("name", list(POSITIVE))
def test_missing_and_unknown_body_fields_rejected(name):
    message = copy.deepcopy(POSITIVE[name])
    first = next(iter(message["content"]["body"]))
    del message["content"]["body"][first]
    with pytest.raises(ContractRejected):
        validate_message(sign(message), expected_deployment=DEPLOYMENT)
    message = copy.deepcopy(POSITIVE[name]); message["content"]["body"]["confirmed"] = True
    with pytest.raises(ContractRejected):
        validate_message(sign(message), expected_deployment=DEPLOYMENT)


@pytest.mark.parametrize("name,field", [("command_pump", "expires_at"), ("capture_request", "expires_at"), ("result", "observed_at")])
@pytest.mark.parametrize("timestamp", ["0001-01-01T00:00:00+00:01", "9999-12-31T23:59:59-00:01"])
def test_utc_unrepresentable_body_time_rejected(name, field, timestamp):
    message = copy.deepcopy(POSITIVE[name]); message["content"]["body"][field] = timestamp
    with pytest.raises(ContractRejected):
        validate_message(sign(message), expected_deployment=DEPLOYMENT)


@pytest.mark.parametrize("timestamp", ["0001-01-01T00:00:00Z", "9999-12-31T23:59:59.999999Z",
                                        "0001-01-01T00:00:00-00:01", "9999-12-31T23:59:59+00:01"])
def test_valid_boundary_times_can_normalize_to_utc(timestamp):
    message = copy.deepcopy(POSITIVE["command_pump"]); message["content"]["body"]["expires_at"] = timestamp
    result = validate_message(sign(message), expected_deployment=DEPLOYMENT)
    assert datetime.fromisoformat(result.body.expires_at.replace("Z", "+00:00")).astimezone(timezone.utc).tzinfo == timezone.utc


def test_envelope_digests_not_bypassed_and_cross_mode():
    message = copy.deepcopy(POSITIVE["result"]); message["content"]["body"]["outcome"] = "failed"
    with pytest.raises(ContractRejected, match="digest"):
        validate_message(wire(message), expected_deployment=DEPLOYMENT)
    with pytest.raises(ContractRejected, match="deployment mismatch"):
        validate_message(wire(POSITIVE["image_upload"]), expected_deployment=Deployment("physical", "lab-sim"))
    bad = wire(POSITIVE["ack"]).replace('"session_id": "session-1"', '"session_id": "session-1", "session_id": "other"')
    with pytest.raises(ContractRejected, match="duplicate"):
        validate_message(bad, expected_deployment=DEPLOYMENT)


def test_correlations_never_cross_deployment_or_bindings():
    command = validated("command_window_a")
    for change in ({"mode": "physical"}, {"environment": "other-lab"}):
        other = copy.deepcopy(POSITIVE["ack"]); other["content"].update(change)
        expected = Deployment(other["content"]["mode"], other["content"]["environment"])
        response = validate_message(sign(other), expected_deployment=expected)
        with pytest.raises(ContractRejected):
            correlate_command_claims(command, response)
    upload = validated("image_upload")
    receipt = copy.deepcopy(POSITIVE["image_receipt"]); receipt["content"]["binding_revision"] = 4
    with pytest.raises(ContractRejected):
        correlate_image_claims(upload, validate_message(sign(receipt), expected_deployment=DEPLOYMENT))


def test_d1_observation_timestamp_utc_overflow_rejected():
    data = json.loads(D1_FIXTURE.read_text(encoding="utf-8"))
    data["content"]["body"]["readings"][0]["observed_at"] = "0001-01-01T00:00:00+00:01"
    with pytest.raises(ContractRejected):
        validate_message(sign(data), expected_deployment=DEPLOYMENT)


def test_safe_integer_bounds_for_new_metadata():
    for name, field in [("command_pump", "operation_version"), ("image_upload", "byte_length")]:
        m = copy.deepcopy(POSITIVE[name]); m["content"]["body"][field] = 2**53
        with pytest.raises(ContractRejected):
            validate_message(wire(m), expected_deployment=DEPLOYMENT)


def test_noncanonical_and_malformed_scope_keys_rejected():
    for key in ('v1:["demo-farm", "demo-plot"]', 'v1:[" demo-farm","demo-plot"]',
                'v1:["demo-farm","demo-plot",null]', 'v1:["demo-farm",2]',
                'v1:["demo-farm","\\ud800"]'):
        message = copy.deepcopy(POSITIVE["command_pump"])
        message["content"]["body"]["resource_key"] = key
        with pytest.raises(ContractRejected):
            validate_message(sign(message), expected_deployment=DEPLOYMENT)
