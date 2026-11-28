"""Pure synthetic fixtures; no authentication, persistence or transport."""
import copy
import hashlib
import json
from pathlib import Path
import struct

import pytest
import rfc8785

from iot.f01_contracts import (
    ContractRejected, Deployment, Heartbeat, MAX_DOCUMENT_BYTES, MAX_SAFE_INTEGER,
    Measurement, parse_strict_json, validate_message,
)

FIXTURES = Path(__file__).parent / "fixtures" / "f01_d1"
DEPLOYMENT = Deployment("simulation", "lab-sim")


def fixture(name="telemetry"):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def wire(message):
    return json.dumps(message, ensure_ascii=False, allow_nan=False)


def signed(message):
    message["sha256"] = hashlib.sha256(rfc8785.dumps(message["content"])).hexdigest()
    return wire(message)


def test_f01_b_digest_example_and_immutable_structural_claim():
    raw = (FIXTURES / "telemetry.json").read_bytes()
    m = validate_message(raw, expected_deployment=DEPLOYMENT)
    assert m.content_sha256 == "1db53585947fe0422e2be13a419fcea4380f1bcfeae1d1720c6655d3e0cdddd9"
    assert (m.deployment, m.node_id, m.boot_id, m.session_id, m.event_id) == (DEPLOYMENT, "sim-main-1", "boot-1", "session-1", "evt-7")
    assert (m.protocol_version, m.direction, m.stream, m.kind, m.sequence, m.binding_revision) == ("f01-msg/1.0", "up", "telemetry", "telemetry", 7, 3)
    assert m.body == (Measurement("sim-air-t", 25, "°C", "ok", "2026-01-02T10:00:00Z", "synthetic_fixture"),)
    assert not hasattr(m, "authenticated")
    with pytest.raises((AttributeError, TypeError)):
        m.node_id = "different"


def test_heartbeat_and_session_not_in_digest():
    original = fixture("heartbeat")
    m = validate_message(wire(original), expected_deployment=DEPLOYMENT)
    assert m.body == Heartbeat("online", "sim-1")
    original["session_id"] = "session-2"
    assert validate_message(wire(original), expected_deployment=DEPLOYMENT).content_sha256 == m.content_sha256
    # Matching a deployment and digest proves neither session authenticity nor currentness.


def test_jcs_rfc8785_section_3_2_2_and_appendix_b_reference_vectors():
    # RFC 8785 §3.2.2 sample; direct library vector includes 1E30, intentionally
    # outside this contract's stricter safe-integer input policy.
    source = json.loads(r'''{"numbers":[333333333.33333329,1E30,4.50,2e-3,0.000000000000000000000000001],"string":"\u20ac$\u000F\u000aA'\u0042\u0022\u005c\\\"\/","literals":[null,true,false]}''')
    expected = '{"literals":[null,true,false],"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27],"string":"€$\\u000f\\nA\'B\\\"\\\\\\\\\\\"/"}'.encode()
    assert rfc8785.dumps(source) == expected
    for bits, expected in [("8000000000000000", b"0"), ("0000000000000001", b"5e-324"),
                           ("44b52d02c7e14af6", b"1e+23"), ("3eb0c6f7a0b5ed8d", b"0.000001"),
                           ("41b3de4355555555", b"333333333.3333333")]:
        assert rfc8785.dumps(struct.unpack(">d", bytes.fromhex(bits))[0]) == expected


@pytest.mark.parametrize("raw", [
    b'{"a":1,"a":2}', b'{"a":{"b":1,"b":2}}', b'{"a":NaN}', b'{"a":Infinity}',
    b'{"a":-Infinity}', b'{"a":9007199254740992}', b'{"a":-9007199254740992}',
    b'{"a":9007199254740992.0}', b'{"a":9.007199254740992e15}', b'{"a":1e400}',
    b'{"a":1e-9999}', b'{"a":"\\ud800"}', b'{"\\udfff":1}', b'{"a":"\xff"}',
    b'\xef\xbb\xbf{}', b'{"a":01}', b'{} {}', b'{',
])
def test_strict_json_rejects_ambiguous_or_invalid_input(raw):
    with pytest.raises(ContractRejected):
        parse_strict_json(raw)


def test_parser_bounds_and_valid_unicode():
    assert parse_strict_json(b'{"a":"\\ud83d\\ude00","n":-9007199254740991,"f":2.5}') == {"a": "😀", "n": -MAX_SAFE_INTEGER, "f": 2.5}
    with pytest.raises(ContractRejected):
        parse_strict_json('"' + 'x' * MAX_DOCUMENT_BYTES + '"')
    with pytest.raises(ContractRejected):
        parse_strict_json({"a": 1})


@pytest.mark.parametrize("field,value", [
    ("protocol_version", "f01-msg/2.0"), ("protocol_version", None),
    ("mode", "invalid"), ("mode", "physical"), ("environment", "other"),
    ("environment", "lab/sim"), ("node_id", "bad/+"), ("node_id", ""),
    ("boot_id", "boot #1"), ("event_id", None), ("sequence", -1),
    ("sequence", True), ("sequence", MAX_SAFE_INTEGER + 1), ("sequence", 1.0),
    ("binding_revision", -1), ("binding_revision", False),
    ("direction", "down"), ("stream", "heartbeat"), ("kind", "command"),
    ("sent_at", "2026-01-02T10:00:00"), ("sent_at", "2026-02-30T10:00:00Z"),
    ("sent_at", "2026-01-02T10:00:00-00:00"),
])
def test_bad_content_is_rejected_even_with_a_valid_digest(field, value):
    data = fixture()
    data["content"][field] = value
    # Unsafe integers fail strict parsing before JCS; no need to serialize with it.
    raw = wire(data) if value == MAX_SAFE_INTEGER + 1 else signed(data)
    with pytest.raises(ContractRejected):
        validate_message(raw, expected_deployment=DEPLOYMENT)


@pytest.mark.parametrize("field,value", [
    ("channel_id", "a/b"), ("channel_id", ""), ("value", True), ("value", "25"),
    ("unit", ""), ("quality", ""), ("quality", "verified"), ("quality", []),
    ("observed_at", "yesterday"), ("provenance", " "), ("provenance", None),
])
def test_bad_measurements_rejected(field, value):
    data = fixture()
    data["content"]["body"]["readings"][0][field] = value
    with pytest.raises(ContractRejected):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)


@pytest.mark.parametrize("field", ["channel_id", "value", "unit", "quality", "observed_at", "provenance"])
def test_required_measurement_fields(field):
    data = fixture()
    del data["content"]["body"]["readings"][0][field]
    with pytest.raises(ContractRejected):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)


def test_measurements_boundaries_and_unknown_quality():
    data = fixture()
    s = data["content"]["body"]["readings"][0]
    s.update(value=12.25, quality="unknown", observed_at="2026-01-02T12:00:00+02:00")
    data["content"]["sequence"] = MAX_SAFE_INTEGER
    m = validate_message(signed(data), expected_deployment=DEPLOYMENT)
    assert m.body[0].value == 12.25 and m.body[0].quality == "unknown"
    assert m.sequence == MAX_SAFE_INTEGER
    data["content"]["body"]["readings"].append(copy.deepcopy(s))
    with pytest.raises(ContractRejected, match="duplicate channel"):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)
    data["content"]["body"]["readings"] = []
    with pytest.raises(ContractRejected):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)


def test_strict_fields_digest_and_cross_mode():
    data = fixture()
    data["content"]["node_id"] = "other-node"
    with pytest.raises(ContractRejected, match="digest"):
        validate_message(wire(data), expected_deployment=DEPLOYMENT)
    data = fixture(); data["content"]["extra"] = True
    with pytest.raises(ContractRejected, match="unknown"):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)
    data = fixture(); data["session_id"] = "invalid/#"
    with pytest.raises(ContractRejected):
        validate_message(wire(data), expected_deployment=DEPLOYMENT)
    data = fixture(); data["sha256"] = data["sha256"].upper()
    with pytest.raises(ContractRejected):
        validate_message(wire(data), expected_deployment=DEPLOYMENT)
    with pytest.raises(ContractRejected, match="deployment mismatch"):
        validate_message(wire(fixture()), expected_deployment=Deployment("physical", "lab-sim"))
    with pytest.raises(ContractRejected):
        validate_message(wire(fixture()), expected_deployment=None)


def test_heartbeat_requires_status_no_extraneous_fields():
    data = fixture("heartbeat"); del data["content"]["body"]["status"]
    with pytest.raises(ContractRejected):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)
    data = fixture("heartbeat"); data["content"]["body"]["arbitrary"] = 1
    with pytest.raises(ContractRejected):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)


def test_no_implicit_v1_coercion_or_authentication():
    v1 = {"schema_version": "1.0", "device_id": "sim-main-1", "sequence": 1,
          "timestamp": "2026-01-02T10:00:00Z", "readings": {"Tair": {"value": 25, "unit": "°C"}}}
    with pytest.raises(ContractRejected):
        validate_message(wire(v1), expected_deployment=DEPLOYMENT)
    # Legacy validator behavior itself remains covered by test_patch_iot_base.py.


def test_legacy_v1_default_quality_and_ignored_extras_remain_unchanged():
    from datetime import datetime, timezone
    from iot.contracts import validate_telemetry
    now = datetime(2026, 1, 2, 10, tzinfo=timezone.utc)
    legacy = {"schema_version": "1.0", "device_id": " old-device ", "sequence": 1,
              "timestamp": now.isoformat(), "readings": {"Tair": {"value": 25, "unit": "°C"}},
              "boot_id": "not-authenticated"}
    result = validate_telemetry(legacy, now=now)
    assert result.device_id == "old-device"
    assert result.readings["Tair"].quality == "ok"
    assert not hasattr(result, "boot_id")


def test_physical_claim_can_be_structural_only_not_permission():
    data = fixture()
    data["content"]["mode"] = "physical"
    result = validate_message(signed(data), expected_deployment=Deployment("physical", "lab-sim"))
    assert result.deployment.mode == "physical"
    assert not hasattr(result, "authenticated")
    with pytest.raises(ContractRejected, match="deployment mismatch"):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)


def test_nested_escaped_duplicate_keys_and_bad_depth_rejected():
    with pytest.raises(ContractRejected):
        parse_strict_json(r'{"a":1,"\u0061":2}')
    with pytest.raises(ContractRejected):
        parse_strict_json('[' * 1500 + '0' + ']' * 1500)


def test_optional_heartbeat_firmware_and_strict_wrapper():
    data = fixture("heartbeat")
    del data["content"]["body"]["firmware_version"]
    assert validate_message(signed(data), expected_deployment=DEPLOYMENT).body == Heartbeat("online", None)
    data["authenticated"] = True
    with pytest.raises(ContractRejected):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)


@pytest.mark.parametrize("timestamp", ["2026-01-02T10:00:00+00:99", "2026-01-02T10:00:00+12:60"])
def test_invalid_timezone_offsets_rejected(timestamp):
    data = fixture()
    data["content"]["sent_at"] = timestamp
    with pytest.raises(ContractRejected):
        validate_message(signed(data), expected_deployment=DEPLOYMENT)
