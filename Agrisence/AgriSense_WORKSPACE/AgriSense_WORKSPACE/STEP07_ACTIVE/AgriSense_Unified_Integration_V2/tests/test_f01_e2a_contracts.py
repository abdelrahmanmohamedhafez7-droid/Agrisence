"""F01-E2-A isolated structural claims and review regressions; no auth or I/O."""
import copy
from dataclasses import FrozenInstanceError
import hashlib
import json
from pathlib import Path

import pytest
import rfc8785

from iot.f01_contracts import (
    ContractRejected, Deployment, MAX_IMAGE_BYTES_V2, MAX_SAFE_INTEGER,
    PROTOCOL_VERSION, PROTOCOL_VERSION_V2, CommandV2, PumpRunParameters,
    PumpStopParameters, WindowStateParameters, PumpResultEvidence, WindowResultEvidence,
    correlate_command_claims, correlate_capture_claims, correlate_image_claims,
    parse_strict_json, validate_message,
)

ROOT = Path(__file__).parent / "fixtures"
V1 = json.loads((ROOT / "f01_d2" / "positive.json").read_text(encoding="utf-8"))
V2 = json.loads((ROOT / "f01_e2a" / "positive.json").read_text(encoding="utf-8"))
DEPLOYMENT = Deployment("simulation", "lab-sim")


def sign(message):
    message["sha256"] = hashlib.sha256(rfc8785.dumps(message["content"])).hexdigest()
    return message


def wire(message):
    return json.dumps(message, ensure_ascii=False, allow_nan=False)


def check(message, version=PROTOCOL_VERSION_V2, deployment=DEPLOYMENT):
    return validate_message(wire(message), expected_deployment=deployment, expected_protocol_version=version)


def mutate(name, field, value):
    m = copy.deepcopy(V2[name])
    m["content"]["body"][field] = value
    return sign(m)


def test_explicit_version_selection_no_downgrade_or_conversion():
    v1 = V1["command_window_a"]
    assert check(v1, PROTOCOL_VERSION).protocol_version == PROTOCOL_VERSION
    assert validate_message(wire(v1), expected_deployment=DEPLOYMENT).protocol_version == PROTOCOL_VERSION
    with pytest.raises(ContractRejected, match="protocol_version"):
        check(v1)
    with pytest.raises(ContractRejected, match="protocol_version"):
        validate_message(wire(V2["command_window_a"]), expected_deployment=DEPLOYMENT)
    with pytest.raises(ContractRejected, match="protocol_version"):
        check(V2["command_window_a"], PROTOCOL_VERSION)
    for selected in (None, "f01-msg/3.0", ""):
        with pytest.raises(ContractRejected, match="unsupported expected protocol_version"):
            check(V2["command_window_a"], selected)
    # Version relabel alone cannot supply the closed v2 command shape.
    x = copy.deepcopy(v1); x["content"]["protocol_version"] = PROTOCOL_VERSION_V2
    with pytest.raises(ContractRejected, match="command body: missing or unknown fields"):
        check(sign(x))


def test_v2_positive_commands_have_immutable_typed_parameters():
    pump, stop, a, b = (check(V2[k]) for k in ("command_pump", "command_pump_stop", "command_window_a", "command_window_b"))
    assert isinstance(pump.body, CommandV2)
    assert pump.body.parameters == PumpRunParameters(20.0)
    assert stop.body.parameters == PumpStopParameters()
    assert a.body.parameters == WindowStateParameters("open")
    assert b.body.parameters == WindowStateParameters("closed")
    assert pump.body.resource != a.body.resource != b.body.resource
    assert pump.boot_id == a.boot_id == b.boot_id == "boot-1"
    assert all(x.body.operation_version > 0 for x in (pump, stop, a, b))
    assert not hasattr(pump, "authenticated")
    with pytest.raises(FrozenInstanceError):
        pump.body.parameters.authorized_runtime_s = 5


@pytest.mark.parametrize("name,intent,params,reason", [
    ("command_pump", "set_state", {"desired_state":"open"}, "resource_type/intent mismatch"),
    ("command_window_a", "run", {"authorized_runtime_s":1}, "resource_type/intent mismatch"),
    ("command_window_a", "stop", {}, "resource_type/intent mismatch"),
    ("command_pump", "anything", {}, "intent: unsupported"),
    ("command_pump", "run", {}, "pump run parameters: missing or unknown"),
    ("command_pump", "run", {"authorized_runtime_s":True}, "authorized_runtime_s: finite positive"),
    ("command_pump", "run", {"authorized_runtime_s":0}, "authorized_runtime_s: finite positive"),
    ("command_pump", "run", {"authorized_runtime_s":-1}, "authorized_runtime_s: finite positive"),
    ("command_pump", "run", {"authorized_runtime_s":"1"}, "authorized_runtime_s: finite positive"),
    ("command_pump", "run", {"authorized_runtime_s":1, "dose_ml":1}, "pump run parameters: missing or unknown"),
    ("command_pump", "stop", {"other":1}, "pump stop parameters: missing or unknown"),
    ("command_window_a", "set_state", {}, "window parameters: missing or unknown"),
    ("command_window_a", "set_state", {"desired_state":"unknown"}, "desired_state: unsupported"),
    ("command_window_a", "set_state", {"desired_state":"open", "angle":90}, "window parameters: missing or unknown"),
])
def test_v2_command_discriminators_reject_specifically(name, intent, params, reason):
    x = copy.deepcopy(V2[name]); x["content"]["body"].update(intent=intent, parameters=params)
    with pytest.raises(ContractRejected, match=reason):
        check(sign(x))


@pytest.mark.parametrize("bad", [0, -1, True, 1.0, "1"])
def test_v2_operation_version_positive_integer(bad):
    with pytest.raises(ContractRejected, match="operation_version"):
        check(mutate("command_pump", "operation_version", bad))


@pytest.mark.parametrize("name,key,reason", [
    ("command_pump", 'v1:[null,"plot"]', "explicit farm and plot"),
    ("command_pump", 'v1:["farm",null]', "explicit farm and plot"),
    ("command_window_a", 'vent_v1:[null,"plot","a"]', "explicit farm and plot"),
    ("command_window_a", 'vent_v1:["farm","plot"]', "invalid resource scope"),
    ("command_window_a", 'vent_v1:["farm","plot","legacy"]', "explicit window"),
    ("result", 'vent_v1:["farm",null,"a"]', "explicit farm and plot"),
    ("result_pump", 'v1:[null,null]', "explicit farm and plot"),
])
def test_v2_explicit_resource_scope(name, key, reason):
    with pytest.raises(ContractRejected, match=reason):
        check(mutate(name, "resource_key", key))


def test_v1_nullable_scope_remains_structural_not_authority():
    message = copy.deepcopy(V1["command_pump"]); message["content"]["body"]["resource_key"] = 'v1:[null,null]'
    assert check(sign(message), PROTOCOL_VERSION).body.resource.resource_key == 'v1:[null,null]'
    assert not hasattr(check(message, PROTOCOL_VERSION), "authorized")


def test_resource_specific_results_are_claims_not_confirmation():
    pump = check(V2["result_pump"]).body.evidence
    win = check(V2["result"]).body.evidence
    assert isinstance(pump, PumpResultEvidence) and pump.delivered_ml == 25 and pump.flow_ml_per_min == 100
    assert pump.quality == "unknown" and pump.synthetic is True and pump.execution_duration_s == 15
    assert isinstance(win, WindowResultEvidence) and win.reported_state == "open" and win.reported_quality == "uncertain"
    assert win.provenance == "synthetic_fixture"
    assert not hasattr(pump, "confirmed") and not hasattr(win, "confirmed")
    for name in ("result", "result_pump"):
        for outcome in ("failed", "unknown"):
            x = copy.deepcopy(V2[name]); x["content"]["body"]["outcome"] = outcome
            x["content"]["body"]["evidence"] = {"source":"synthetic_fixture", "quality":"unknown"}
            claim = check(sign(x)); assert claim.body.outcome == outcome
            assert not hasattr(claim.body.evidence, "delivered_ml")


@pytest.mark.parametrize("name,patch,reason", [
    ("result_pump", {"delivered_ml":0}, "delivered_ml: finite positive"),
    ("result_pump", {"delivered_ml":True}, "delivered_ml: finite positive"),
    ("result_pump", {"flow_ml_per_min":-1}, "flow_ml_per_min: finite positive"),
    ("result_pump", {"quality":"verified"}, "quality: unsupported"),
    ("result_pump", {"evidence_timestamp":"bad"}, "evidence_timestamp: timestamp"),
    ("result_pump", {"calibration_provenance":"verified"}, "calibration_provenance: unsupported"),
    ("result_pump", {"synthetic":False}, "synthetic_fixture requires synthetic=true"),
    ("result_pump", {"synthetic":1}, "synthetic: boolean required"),
    ("result_pump", {"execution_duration_s":-1}, "execution_duration_s: finite nonnegative"),
    ("result_pump", {"tolerance_pct":50}, "pump result evidence: missing or unknown"),
    ("result", {"reported_state":"half"}, "reported_state: unsupported"),
    ("result", {"reported_quality":"good"}, "reported_quality: unsupported"),
    ("result", {"provenance":"verified_device"}, "provenance: unsupported"),
])
def test_v2_result_evidence_validation(name, patch, reason):
    m = copy.deepcopy(V2[name]); m["content"]["body"]["evidence"].update(patch)
    with pytest.raises(ContractRejected, match=reason):
        check(sign(m))


def test_pump_unverified_and_nonconfirmation_quality_are_structurally_valid():
    m = copy.deepcopy(V2["result_pump"]); e = m["content"]["body"]["evidence"]
    e["calibration_provenance"] = "unverified"; del e["synthetic"]; del e["execution_duration_s"]
    e["quality"] = "fault"
    claim = check(sign(m)).body.evidence
    assert claim.synthetic is None and claim.execution_duration_s is None and claim.quality == "fault"


@pytest.mark.parametrize("name", ["image_upload", "image_receipt"])
@pytest.mark.parametrize("length,valid", [(0,False), (1,True), (15728640,True), (15728641,False)])
def test_v2_image_byte_boundaries(name, length, valid):
    m = mutate(name, "byte_length", length)
    if valid:
        assert check(m).body.byte_length == length
    else:
        with pytest.raises(ContractRejected, match="byte_length"):
            check(m)


@pytest.mark.parametrize("name,field,value,reason", [
    ("image_upload", "media_type", "image/png", "media_type: unsupported"),
    ("image_receipt", "media_type", "image/png", "media_type: unsupported"),
    ("image_upload", "bytes_sha256", "F"*64, "bytes_sha256: lowercase"),
    ("image_receipt", "receipt_id", "", "receipt_id: invalid"),
    ("image_receipt", "status", "stored", "status: unsupported"),
])
def test_image_metadata_specific_reasons(name, field, value, reason):
    with pytest.raises(ContractRejected, match=reason):
        check(mutate(name, field, value))


@pytest.mark.parametrize("status", ["online", "degraded", "offline", "unknown"])
def test_v2_heartbeat_closed_status(status):
    m = mutate("heartbeat", "status", status)
    assert check(m).body.status == status


def test_v2_heartbeat_rejects_unspecified_status_but_v1_remains_compatible():
    with pytest.raises(ContractRejected, match="heartbeat status: unsupported"):
        check(mutate("heartbeat", "status", "invented"))
    m = copy.deepcopy(V1["ack"]); m["content"]["kind"] = m["content"]["stream"] = "heartbeat"; m["content"]["body"] = {"status":"invented"}
    assert check(sign(m), PROTOCOL_VERSION).body.status == "invented"


def fixture_integrity(scenario):
    stream_keys, events, commands = set(), set(), {}
    for name, frame in scenario.items():
        content = frame["content"]
        # Server issuer is the one synthetic backend; device replay key includes boot.
        epoch = content["boot_id"] if content["direction"] == "up" else "synthetic-backend"
        stream_key = (content["mode"], content["environment"], content["node_id"], content["direction"], epoch, content["stream"], content["sequence"])
        event_key = (content["mode"], content["environment"], content["node_id"], content["event_id"])
        assert stream_key not in stream_keys, f"duplicate stream identity: {name}"
        assert event_key not in events, f"duplicate event identity: {name}"
        stream_keys.add(stream_key); events.add(event_key)
        assert frame["sha256"] == hashlib.sha256(rfc8785.dumps(content)).hexdigest(), f"bad digest: {name}"
        if content["kind"] == "command":
            cid = content["body"]["command_id"]
            assert cid not in commands, f"duplicate command identity: {name}"
            commands[cid] = frame["sha256"]
    for frame in scenario.values():
        c = frame["content"]
        if c["kind"] in ("ack", "result"):
            assert commands[c["body"]["command_id"]] == c["body"]["command_sha256"]


@pytest.mark.parametrize("scenario,version", [(V1, PROTOCOL_VERSION), (V2, PROTOCOL_VERSION_V2)])
def test_coherent_fixture_identity_digest_and_references(scenario, version):
    fixture_integrity(scenario)
    for frame in scenario.values():
        assert check(frame, version).content_sha256 == frame["sha256"]
    correlate_command_claims(check(scenario["command_window_a"], version), check(scenario["ack"], version))
    correlate_command_claims(check(scenario["command_window_a"], version), check(scenario["result"], version))
    correlate_capture_claims(check(scenario["capture_request"], version), check(scenario["capture_status"], version))
    correlate_capture_claims(check(scenario["capture_request"], version), check(scenario["image_upload"], version))
    correlate_image_claims(check(scenario["image_upload"], version), check(scenario["image_receipt"], version))


def test_fixture_checker_detects_conflict_without_claiming_replay_protection():
    conflicting = copy.deepcopy(V1)
    conflicting["command_window_b"]["content"]["sequence"] = conflicting["command_window_a"]["content"]["sequence"]
    sign(conflicting["command_window_b"])
    with pytest.raises(AssertionError, match="duplicate stream identity"):
        fixture_integrity(conflicting)
    duplicate_event = copy.deepcopy(V1)
    duplicate_event["command_window_b"]["content"]["event_id"] = duplicate_event["command_window_a"]["content"]["event_id"]
    sign(duplicate_event["command_window_b"])
    with pytest.raises(AssertionError, match="duplicate event identity"):
        fixture_integrity(duplicate_event)


PAIRS = [
    ("command_window_a", "ack", correlate_command_claims),
    ("command_window_a", "result", correlate_command_claims),
    ("capture_request", "capture_status", correlate_capture_claims),
    ("capture_request", "image_upload", correlate_capture_claims),
    ("image_upload", "image_receipt", correlate_image_claims),
]


@pytest.mark.parametrize("scenario,version", [(V1, PROTOCOL_VERSION), (V2, PROTOCOL_VERSION_V2)])
@pytest.mark.parametrize("left,right,correlate", PAIRS)
def test_same_boot_different_session_correlations_without_auth(scenario, version, left, right, correlate):
    old, resumed = copy.deepcopy(scenario[left]), copy.deepcopy(scenario[right])
    resumed["session_id"] = "different-session"
    assert check(resumed, version).content_sha256 == check(scenario[right], version).content_sha256
    assert check(old, version).session_id != check(resumed, version).session_id
    correlate(check(old, version), check(resumed, version))
    assert not hasattr(check(resumed, version), "authenticated")


@pytest.mark.parametrize("left,right,correlate", PAIRS)
@pytest.mark.parametrize("field,value", [("node_id", "foreign-node"), ("boot_id", "other-boot"), ("binding_revision", 4), ("environment", "other-lab"), ("mode", "physical")])
def test_correlation_target_mismatch_specific(left, right, correlate, field, value):
    m = copy.deepcopy(V2[right]); m["content"][field] = value
    target = Deployment(m["content"]["mode"], m["content"]["environment"])
    with pytest.raises(ContractRejected, match="deployment, target boot or binding mismatch"):
        correlate(check(V2[left]), check(sign(m), deployment=target))


@pytest.mark.parametrize("name,field,value,reason", [
    ("ack", "command_id", "other", "command ID or content digest mismatch"),
    ("result", "command_sha256", "0"*64, "command ID or content digest mismatch"),
    ("result", "resource_key", 'vent_v1:["demo-farm","demo-plot","b"]', "result resource mismatch"),
])
def test_command_correlation_conflicts(name, field, value, reason):
    with pytest.raises(ContractRejected, match=reason):
        correlate_command_claims(check(V2["command_window_a"]), check(mutate(name, field, value)))


@pytest.mark.parametrize("name,field,value", [("capture_status","capture_id","other"), ("image_upload","capture_id","other")])
def test_capture_correlation_conflicts(name,field,value):
    with pytest.raises(ContractRejected, match="capture ID mismatch"):
        correlate_capture_claims(check(V2["capture_request"]), check(mutate(name,field,value)))


@pytest.mark.parametrize("field,value", [("capture_id","other"), ("byte_length",31), ("bytes_sha256","0"*64)])
def test_image_correlation_conflicts(field,value):
    with pytest.raises(ContractRejected, match="image receipt metadata mismatch"):
        correlate_image_claims(check(V2["image_upload"]), check(mutate("image_receipt",field,value)))


def test_correlation_rejects_cross_version_even_when_identity_matches():
    with pytest.raises(ContractRejected, match="correlation protocol version mismatch"):
        correlate_command_claims(check(V2["command_window_a"]), check(V1["ack"], PROTOCOL_VERSION))


def test_parser_integrity_schema_version_are_distinct():
    with pytest.raises(ContractRejected, match="duplicate JSON object key"):
        parse_strict_json(b'{"a":1,"a":2}')
    with pytest.raises(ContractRejected, match="invalid JSON or Unicode"):
        parse_strict_json(b'{"a":"\xff"}')
    with pytest.raises(ContractRejected, match="non-finite JSON number"):
        parse_strict_json(b'{"a":NaN}')
    with pytest.raises(ContractRejected, match="JSON integer outside interoperable safe range"):
        parse_strict_json(b'{"a":9007199254740992}')
    x = copy.deepcopy(V2["command_pump"]); x["content"]["body"]["intent"] = "stop"
    with pytest.raises(ContractRejected, match="pump stop parameters: missing or unknown"):
        check(sign(x))
    x = copy.deepcopy(V2["command_pump"]); x["sha256"] = "0" * 64
    with pytest.raises(ContractRejected, match="content digest mismatch"):
        check(x)
    x = copy.deepcopy(V2["command_pump"]); x["content"]["protocol_version"] = "f01-msg/9.0"
    with pytest.raises(ContractRejected, match="unsupported or mismatched protocol_version"):
        check(sign(x))


def test_nonfinite_json_numbers_rejected_before_canonicalization():
    for val in ("NaN", "Infinity", "-Infinity", "1e400"):
        raw = wire(V2["command_pump"]).replace('"authorized_runtime_s": 20.0', '"authorized_runtime_s": ' + val)
        with pytest.raises(ContractRejected, match="non-finite JSON number|JSON integer outside interoperable safe range|finite binary64"):
            validate_message(raw, expected_deployment=DEPLOYMENT, expected_protocol_version=PROTOCOL_VERSION_V2)


@pytest.mark.parametrize("name,fieldpath", [
    ("telemetry", ("sent_at",)), ("heartbeat", ("sent_at",)), ("command_pump", ("body", "expires_at")),
    ("capture_request", ("body", "expires_at")), ("result", ("body", "observed_at")),
    ("result_pump", ("body", "evidence", "evidence_timestamp")),
    ("result", ("body", "evidence", "evidence_timestamp")),
])
@pytest.mark.parametrize("timestamp", ["0001-01-01T00:00:00+00:01", "9999-12-31T23:59:59-00:01", "2026-01-02T10:00:00-00:00", "2026-01-02T10:00:00.1234567Z"])
def test_v2_timestamp_invalid_boundaries(name, fieldpath, timestamp):
    x = copy.deepcopy(V2[name]); loc = x["content"]
    for field in fieldpath[:-1]: loc = loc[field]
    loc[fieldpath[-1]] = timestamp
    with pytest.raises(ContractRejected, match="timestamp|timezone offset"):
        check(sign(x))


@pytest.mark.parametrize("timestamp", ["0001-01-01T00:00:00Z", "9999-12-31T23:59:59.999999Z", "0001-01-01T00:00:00-00:01", "9999-12-31T23:59:59+00:01"])
def test_v2_timestamp_valid_boundaries(timestamp):
    m = mutate("command_pump", "expires_at", timestamp)
    assert check(m).body.expires_at == timestamp


def test_v2_does_not_change_v1_camera_size_or_legacy_telemetry():
    from iot.contracts import TELEMETRY_SCHEMA_VERSION
    assert TELEMETRY_SCHEMA_VERSION == "1.0"
    m = copy.deepcopy(V1["image_upload"]); m["content"]["body"]["byte_length"] = MAX_IMAGE_BYTES_V2 + 1
    assert check(sign(m), PROTOCOL_VERSION).body.byte_length == MAX_IMAGE_BYTES_V2 + 1
    assert MAX_SAFE_INTEGER == 2**53 - 1


@pytest.mark.parametrize("name", list(V2))
def test_each_v2_kind_requires_exact_direction_stream_and_version(name):
    for field, value, reason in [("direction", "sideways", "direction/stream/kind mismatch"),
                                 ("stream", "wrong_stream", "direction/stream/kind mismatch"),
                                 ("protocol_version", "f01-msg/9.0", "unsupported or mismatched protocol_version")]:
        m = copy.deepcopy(V2[name]); m["content"][field] = value
        with pytest.raises(ContractRejected, match=reason):
            check(sign(m))


@pytest.mark.parametrize("name", list(V2))
@pytest.mark.parametrize("time", ["0001-01-01T00:00:00+00:01", "9999-12-31T23:59:59-00:01"])
def test_all_v2_kinds_reject_unrepresentable_sent_at(name, time):
    m = copy.deepcopy(V2[name]); m["content"]["sent_at"] = time
    with pytest.raises(ContractRejected, match="sent_at: invalid or UTC-unrepresentable timestamp"):
        check(sign(m))


def test_v2_telemetry_observed_time_and_reading_bounds():
    m = copy.deepcopy(V2["telemetry"]); r = m["content"]["body"]["readings"][0]
    r["observed_at"] = "0001-01-01T00:00:00+00:01"
    with pytest.raises(ContractRejected, match="observed_at: invalid or UTC-unrepresentable timestamp"):
        check(sign(m))
    m = copy.deepcopy(V2["telemetry"]); m["content"]["body"]["readings"] = []
    with pytest.raises(ContractRejected, match="readings: expected 1 to 64 measurements"):
        check(sign(m))
    m = copy.deepcopy(V2["telemetry"]); r = m["content"]["body"]["readings"][0]
    m["content"]["body"]["readings"].append(copy.deepcopy(r))
    with pytest.raises(ContractRejected, match="duplicate channel_id"):
        check(sign(m))


@pytest.mark.parametrize("quality", ["ok", "good", "fault", "stale", "unknown"])
def test_v2_generic_quality_labels_do_not_imply_confirmation(quality):
    for name in ("result", "result_pump"):
        m = copy.deepcopy(V2[name]); m["content"]["body"]["evidence"]["quality"] = quality
        assert check(sign(m)).body.evidence.quality == quality
    m = copy.deepcopy(V2["telemetry"]); m["content"]["body"]["readings"][0]["quality"] = quality
    assert check(sign(m)).body[0].quality == quality


@pytest.mark.parametrize("name,field,valid", [
    ("ack", "status", ["received", "rejected"]),
    ("capture_status", "status", ["capturing", "captured", "failed", "unknown"]),
    ("image_receipt", "status", ["durable"]),
])
def test_v2_closed_status_vocabularies(name, field, valid):
    for status in valid:
        assert getattr(check(mutate(name,field,status)).body, field) == status
    with pytest.raises(ContractRejected, match="status: unsupported"):
        check(mutate(name,field,"not-a-status"))


@pytest.mark.parametrize("outcome", ["failed", "unknown"])
def test_failed_or_unknown_outcomes_require_only_labeled_nonmeasurement_claim(outcome):
    for name in ("result", "result_pump"):
        m = copy.deepcopy(V2[name]); b = m["content"]["body"]
        b["outcome"] = outcome; b["evidence"] = {"source":"synthetic_fixture", "quality":"unknown"}
        assert check(sign(m)).body.outcome == outcome
        b["evidence"]["delivered_ml"] = 5
        with pytest.raises(ContractRejected, match="result evidence: missing or unknown fields"):
            check(sign(m))


def test_v2_integer_boundaries_and_exact_fields():
    m = mutate("command_pump", "operation_version", MAX_SAFE_INTEGER)
    assert check(m).body.operation_version == MAX_SAFE_INTEGER
    m = copy.deepcopy(V2["command_pump"]); m["content"]["sequence"] = MAX_SAFE_INTEGER
    assert check(sign(m)).sequence == MAX_SAFE_INTEGER
    m = copy.deepcopy(V2["command_pump"]); del m["content"]["body"]["parameters"]
    with pytest.raises(ContractRejected, match="command body: missing or unknown fields"):
        check(sign(m))
    m = copy.deepcopy(V2["command_pump"]); m["content"]["body"]["tenant"] = "claimed"
    with pytest.raises(ContractRejected, match="command body: missing or unknown fields"):
        check(sign(m))
    m = copy.deepcopy(V2["command_pump"]); m["content"]["sequence"] = MAX_SAFE_INTEGER + 1
    with pytest.raises(ContractRejected, match="JSON integer outside interoperable safe range"):
        check(m)


def test_v2_digests_include_command_parameters_but_exclude_session():
    original = copy.deepcopy(V2["command_pump"])
    altered = copy.deepcopy(original); altered["content"]["body"]["parameters"]["authorized_runtime_s"] = 7.5
    with pytest.raises(ContractRejected, match="content digest mismatch"):
        check(altered)
    signed = check(sign(altered))
    assert signed.content_sha256 != check(original).content_sha256
    old_digest = original["sha256"]; original["session_id"] = "other-session"
    assert check(original).content_sha256 == old_digest


def test_v2_raw_metadata_document_limit_and_unicode():
    with pytest.raises(ContractRejected, match="JSON document too large"):
        validate_message('"' + 'x' * 65536 + '"', expected_deployment=DEPLOYMENT, expected_protocol_version=PROTOCOL_VERSION_V2)
    for bad,reason in [(b'{"x":"\\ud800"}', "invalid Unicode scalar value"),
                       (b'{"x":1,"x":2}', "duplicate JSON object key")]:
        with pytest.raises(ContractRejected, match=reason):
            validate_message(bad, expected_deployment=DEPLOYMENT, expected_protocol_version=PROTOCOL_VERSION_V2)


@pytest.mark.parametrize("name", ["command_pump", "result_pump"])
def test_v2_resource_type_key_conflicts_have_specific_rejection(name):
    m = mutate(name, "resource_type", "window")
    with pytest.raises(ContractRejected, match="resource_key: mismatched type or invalid key"):
        check(m)


@pytest.mark.parametrize("name,field", [
    ("result_pump", "source"), ("result_pump", "quality"), ("result_pump", "delivered_ml"),
    ("result_pump", "flow_ml_per_min"), ("result_pump", "evidence_timestamp"),
    ("result_pump", "calibration_provenance"), ("result", "source"), ("result", "quality"),
    ("result", "reported_state"), ("result", "reported_quality"),
    ("result", "evidence_timestamp"), ("result", "provenance"),
])
def test_v2_completed_result_evidence_fields_are_explicit(name, field):
    m = copy.deepcopy(V2[name]); del m["content"]["body"]["evidence"][field]
    with pytest.raises(ContractRejected, match="result evidence: missing or unknown fields"):
        check(sign(m))


@pytest.mark.parametrize("state", ["open", "closed", "unknown"])
@pytest.mark.parametrize("quality", ["ok", "uncertain", "unknown"])
def test_window_domain_reported_vocab_is_distinct_from_generic_quality(state, quality):
    m = copy.deepcopy(V2["result"]); e = m["content"]["body"]["evidence"]
    e["reported_state"] = state; e["reported_quality"] = quality; e["quality"] = "good"
    claim = check(sign(m)).body.evidence
    assert claim.reported_state == state and claim.reported_quality == quality
    assert not hasattr(claim, "confirmed")


def test_each_resource_has_independent_result_correlation():
    pump = check(V2["command_pump"]); a = check(V2["command_window_a"]); b = check(V2["command_window_b"])
    correlate_command_claims(pump, check(V2["result_pump"]))
    correlate_command_claims(a, check(V2["result"]))
    correlate_command_claims(b, check(V2["ack_window_b"]))
    correlate_command_claims(b, check(V2["result_window_b"]))
    with pytest.raises(ContractRejected, match="command ID or content digest mismatch"):
        correlate_command_claims(a, check(V2["result_window_b"]))


@pytest.mark.parametrize("name,field,value,reason", [
    ("image_upload", "capture_id", "", "capture_id: invalid"),
    ("image_receipt", "capture_id", "a/b", "capture_id: invalid"),
    ("image_receipt", "bytes_sha256", "F"*64, "bytes_sha256: lowercase"),
    ("image_receipt", "byte_length", True, "byte_length: integer out of range"),
])
def test_v2_upload_and_receipt_metadata_identity_type_and_hash(name,field,value,reason):
    with pytest.raises(ContractRejected, match=reason):
        check(mutate(name,field,value))
