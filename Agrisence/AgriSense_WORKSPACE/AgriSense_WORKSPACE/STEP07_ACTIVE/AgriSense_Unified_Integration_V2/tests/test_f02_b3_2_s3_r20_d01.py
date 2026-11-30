"""R20 D01: bounded actual greenhouse water-level and prior-dose semantics.

The temporary profile used only to reach software branches is synthetic and
isolated under pytest's tmp_path. It is not a verified agronomic profile,
calibration record, production configuration, or actuation authorization.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


CONSUMER = "greenhouse_request"
AUTHORITY = (
    "direct greenhouse adapter is an advisory decision layer, not authoritative "
    "delivery or physical actuation"
)
SOURCE_SCOPE = (
    "caller-declared request context; no physical verification, persistence "
    "or calibration established"
)
TEST_PREFIX = "tests/test_f02_b3_2_s3_r20_d01.py::"

# Independently transcribed from the adapter's _reading/_decode_irrigation_state
# inputs and Rule4's _tank_state/_state_valid branches. These are exact bounded
# paths, not a claim that every greenhouse path has been enumerated.
D01_EXPECTED = {
    "args[0].readings.water_level": {
        "feature": "rule4.water_level",
        "category": "measurement",
        "family": "greenhouse_reading_water_level_reading",
        "representation": "object or Reading",
        "quantity": "continuous_water_level",
        "unit": "%",
        "applicability": "optional input; required for applicable irrigation gate",
        "validation": (
            "finite numeric value and nonempty unit via _reading/check_reading; "
            "selected rule imposes additional unit/method/age checks"
        ),
        "missing_behavior": "missing reading remains None; invalid supplied reading raises ValueError",
        "tests": (
            "test_d01_independent_greenhouse_water_and_state_contract_oracle",
            "test_d01_actual_water_level_defaults_domain_and_rule4_intersection",
            "test_d01_all_typed_evidence_rejected_at_water_and_state_paths",
        ),
    },
    "args[0].readings.water_level.value": {
        "feature": "rule4.water_level",
        "category": "measurement",
        "family": "greenhouse_reading_water_level_value",
        "representation": "finite int or float excluding bool",
        "quantity": "continuous_water_level",
        "unit": "%",
        "applicability": "required if reading supplied",
        "validation": "finite numeric value by _validate_sensor_reading; Rule4 may apply stricter range",
        "missing_behavior": "missing or invalid value raises ValueError",
        "tests": (
            "test_d01_independent_greenhouse_water_and_state_contract_oracle",
            "test_d01_actual_water_level_defaults_domain_and_rule4_intersection",
            "test_d01_all_typed_evidence_rejected_at_water_and_state_paths",
        ),
    },
    "args[0].readings.water_level.unit": {
        "feature": "rule4.reading_unit",
        "category": "reading_metadata",
        "family": "greenhouse_reading_water_level_unit",
        "representation": "nonempty string",
        "quantity": None,
        "unit": None,
        "applicability": "required if reading supplied",
        "validation": "nonempty unit by check_reading; Rule4 checks VWC-compatible or percent unit",
        "missing_behavior": "missing or empty unit raises ValueError; incompatible rule unit blocks",
        "tests": (
            "test_d01_independent_greenhouse_water_and_state_contract_oracle",
            "test_d01_actual_water_level_defaults_domain_and_rule4_intersection",
            "test_d01_all_typed_evidence_rejected_at_water_and_state_paths",
        ),
    },
    "args[0].readings.water_level.timestamp": {
        "feature": "rule4.reading_timestamp",
        "category": "timestamp",
        "family": "greenhouse_reading_water_level_timestamp",
        "representation": "aware datetime or ISO timestamp",
        "quantity": None,
        "unit": None,
        "applicability": "optional at adapter boundary",
        "validation": "supplied timestamp must be aware and no more than five seconds in future; Rule4 checks freshness",
        "missing_behavior": "missing allowed in adapter; Rule4 can block missing or stale time",
        "tests": (
            "test_d01_independent_greenhouse_water_and_state_contract_oracle",
            "test_d01_actual_water_level_defaults_domain_and_rule4_intersection",
            "test_d01_all_typed_evidence_rejected_at_water_and_state_paths",
        ),
    },
    "args[0].readings.water_level.method": {
        "feature": "rule4.reading_method",
        "category": "reading_metadata",
        "family": "greenhouse_reading_water_level_method",
        "representation": "declared method",
        "quantity": None,
        "unit": None,
        "applicability": "optional at adapter boundary",
        "validation": "forwarded to Reading; legacy tank check does not compare water-level method",
        "missing_behavior": "missing or mismatched water-level method is accepted; moisture method gate applies only to soil_moisture",
        "tests": (
            "test_d01_independent_greenhouse_water_and_state_contract_oracle",
            "test_d01_actual_water_level_defaults_domain_and_rule4_intersection",
            "test_d01_all_typed_evidence_rejected_at_water_and_state_paths",
        ),
    },
    "args[0].readings.water_level.quality": {
        "feature": "rule4.reading_quality",
        "category": "reading_metadata",
        "family": "greenhouse_reading_water_level_quality",
        "representation": "quality string or None",
        "quantity": None,
        "unit": None,
        "applicability": "optional, defaults ok",
        "validation": "check_reading accepts None, ok or good",
        "missing_behavior": "missing defaults ok; unacceptable quality raises ValueError",
        "tests": (
            "test_d01_independent_greenhouse_water_and_state_contract_oracle",
            "test_d01_actual_water_level_defaults_domain_and_rule4_intersection",
            "test_d01_all_typed_evidence_rejected_at_water_and_state_paths",
        ),
    },
    "args[0].readings.water_level.source": {
        "feature": "rule4.reading_source",
        "category": "reading_metadata",
        "family": "greenhouse_reading_water_level_source",
        "representation": "declared source",
        "quantity": None,
        "unit": None,
        "applicability": "optional, defaults sensor",
        "validation": "forwarded as declared source without authentication",
        "missing_behavior": "missing defaults sensor; no physical provenance is established",
        "tests": (
            "test_d01_independent_greenhouse_water_and_state_contract_oracle",
            "test_d01_actual_water_level_defaults_domain_and_rule4_intersection",
            "test_d01_all_typed_evidence_rejected_at_water_and_state_paths",
        ),
    },
    "args[0].config.irrigation.state.last_dose_time": {
        "feature": "rule4.state_last_dose_time",
        "category": "timestamp",
        "family": "greenhouse_state_last_dose_time",
        "representation": "nullable/omittable aware datetime or ISO-8601 timestamp with offset",
        "quantity": None,
        "unit": None,
        "applicability": "conditional on a prior-dose state in an applicable Rule4 request",
        "validation": (
            "adapter accepts an aware datetime or parses an ISO-8601 timestamp "
            "with timezone when supplied; Rule4 requires the parsed time to be no later than now"
        ),
        "missing_behavior": (
            "omitted or None means no prior dose; malformed/naive input raises "
            "ValueError; future aware time yields state_invalid"
        ),
        "tests": (
            "test_d01_independent_greenhouse_water_and_state_contract_oracle",
            "test_d01_actual_last_dose_state_wait_response_and_invalid_intersections",
            "test_d01_all_typed_evidence_rejected_at_water_and_state_paths",
        ),
    },
}


def _expected_pattern(path: str) -> str:
    return "^" + re.escape(path) + "$"


def check_d01_contract_oracle(matrix: dict) -> bool:
    """Exact independent row/alias oracle for D01's eight concrete paths."""
    from preprocessing import feature_compatibility as compat

    rows = [row for row in matrix["s3_contract_coverage"] if row["consumer"] == CONSUMER]
    aliases = [alias for alias in matrix["path_aliases"] if alias["consumer"] == CONSUMER]
    expected_patterns = {_expected_pattern(path) for path in D01_EXPECTED}

    scoped_rows = [row for row in rows if row["path_pattern"] in expected_patterns]
    scoped_aliases = [alias for alias in aliases if alias["pattern"] in expected_patterns]
    assert len(scoped_rows) == len(D01_EXPECTED), (len(scoped_rows), len(D01_EXPECTED))
    assert len(scoped_aliases) == len(D01_EXPECTED), (len(scoped_aliases), len(D01_EXPECTED))

    for path, expected in D01_EXPECTED.items():
        pattern = _expected_pattern(path)
        row_hits = [row for row in rows if re.fullmatch(row["path_pattern"], path)]
        alias_hits = [alias for alias in aliases if re.fullmatch(alias["pattern"], path)]
        assert len(row_hits) == 1, (path, row_hits)
        assert len(alias_hits) == 1, (path, alias_hits)
        row, alias = row_hits[0], alias_hits[0]
        assert row["path_pattern"] == pattern and alias["pattern"] == pattern, path
        for key in (
            "feature", "category", "contract_family", "representation", "quantity",
            "unit", "applicability", "validation", "missing_behavior",
        ):
            expected_key = "family" if key == "contract_family" else key
            assert row.get(key) == expected[expected_key], (path, key, row.get(key), expected[expected_key])
        assert row["entry_point"] == "rules.backend_adapter.evaluate_request", path
        assert row["source_method_profile_time_quality_scope"] == SOURCE_SCOPE, path
        assert row["authority_restriction"] == AUTHORITY, path
        assert matrix["contracts"][expected["feature"]]["category"] == expected["category"], path
        assert alias["feature"] == expected["feature"], path
        for node in expected["tests"]:
            assert TEST_PREFIX + node in row["test"].split("; "), (path, node, row["test"])
        assert compat._consumer_feature(CONSUMER, path) == expected["feature"], path

    # Check reverse membership for this finite D01 slice only. This deliberately
    # does not claim a reverse oracle for all greenhouse request paths.
    assert {(row["path_pattern"], row["feature"]) for row in scoped_rows} == {
        (_expected_pattern(path), expected["feature"])
        for path, expected in D01_EXPECTED.items()
    }
    assert {(alias["pattern"], alias["feature"]) for alias in scoped_aliases} == {
        (_expected_pattern(path), expected["feature"])
        for path, expected in D01_EXPECTED.items()
    }
    return True


def _d01_request(tmp_path, monkeypatch):
    """Build a disposable software-branch fixture without changing profiles."""
    from rules import backend_adapter
    from test_f02_b3_2_s1_r2 import valid_request

    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    root = Path(__file__).resolve().parents[1]
    profile = json.loads((root / "config/profiles_dynamic_draft.json").read_text(encoding="utf-8"))
    threshold = profile["irrigation"]["threshold_profiles"]["peat_perlite"]
    # The checked-in threshold is provisional/unverified. A disposable copy is
    # changed only to make the legacy branches observable; this is not scientific
    # verification. Adapter structural validation is isolated from this D01 test.
    threshold["status"] = "verified"
    threshold["verified"] = True
    profile_path = tmp_path / "d01-synthetic-software-only-profile.json"
    profile_path.write_text(json.dumps(profile), encoding="utf-8")
    monkeypatch.setattr(
        backend_adapter,
        "validate_profile_file",
        lambda _path: {"valid": True, "errors": [], "warnings": []},
    )

    request = valid_request()
    request["now"] = now.isoformat()
    request["profile_file"] = str(profile_path)
    request["context"].update(
        medium="peat_perlite",
        moisture_method=threshold["method"],
        local_datetime=now.isoformat(),
    )
    request["context"]["soil_analysis"]["timestamp"] = now.isoformat()
    for reading in request["readings"].values():
        if isinstance(reading, dict) and "timestamp" in reading:
            reading["timestamp"] = now.isoformat()
    request["readings"]["soil_moisture"] = {
        "value": 20,
        "unit": "%VWC",
        "method": threshold["method"],
        "timestamp": now.isoformat(),
        "quality": "ok",
        "source": "declared-soil-test-source",
    }
    request["readings"]["water_level"] = {
        "value": 80,
        "unit": "%",
        "timestamp": now.isoformat(),
        "method": "caller-declared-tank-method-not-checked",
        "quality": "ok",
        "source": "caller-declared-tank-source",
    }
    request["config"]["irrigation"] = {
        "dose": {
            "dose_ml": 150,
            "wait_s": 300,
            "max_cycle_ml": 300,
            "max_daily_ml": 400,
            "max_run_s": 300,
            "flow_ml_per_min": 105,
            "min_response_pct": 0.5,
        },
        "state": {},
        "tank_unit": "%",
        "low_tank_pct": 5,
        "require_flow_feedback": False,
    }
    return request, now


def _rule4_payload(request):
    from rules.backend_adapter import evaluate_request
    return evaluate_request(request)["results"]["rule4"]


def _assert_no_actuation(output: dict) -> None:
    assert output["safety"]["actuator_execution_performed"] is False
    assert output["safety"]["irrigation_state_persisted"] is False
    assert output["safety"]["pump_command_sent"] is False
    rule4 = output["results"]["rule4"]
    assert rule4["details"].get("pump_on") is False
    assert rule4["details"].get("automatic_actuation") is not True


def test_d01_independent_greenhouse_water_and_state_contract_oracle():
    from preprocessing.feature_compatibility import _feature_matrix

    assert check_d01_contract_oracle(_feature_matrix())


@pytest.mark.parametrize(
    "mutation",
    (
        "row_removed", "row_duplicated", "feature", "category", "family",
        "representation", "applicability", "validation", "missing_behavior",
        "authority", "contract_category", "alias_removed", "alias_wrong_feature",
        "alias_competing",
    ),
)
def test_d01_contract_oracle_detects_row_alias_and_semantic_mutations(monkeypatch, mutation):
    from preprocessing import feature_compatibility as compat

    matrix = copy.deepcopy(compat._feature_matrix())
    path = "args[0].readings.water_level.method"
    pattern = _expected_pattern(path)
    row = next(item for item in matrix["s3_contract_coverage"]
               if item["consumer"] == CONSUMER and item["path_pattern"] == pattern)
    alias = next(item for item in matrix["path_aliases"]
                 if item["consumer"] == CONSUMER and item["pattern"] == pattern)
    if mutation == "row_removed":
        matrix["s3_contract_coverage"].remove(row)
    elif mutation == "row_duplicated":
        matrix["s3_contract_coverage"].append(copy.deepcopy(row))
    elif mutation in ("feature", "category", "family", "representation", "applicability", "validation", "missing_behavior", "authority"):
        key = {
            "family": "contract_family",
            "authority": "authority_restriction",
        }.get(mutation, mutation)
        row[key] = "mutated D01 contract"
    elif mutation == "contract_category":
        matrix["contracts"]["rule4.reading_method"]["category"] = "measurement"
    elif mutation == "alias_removed":
        matrix["path_aliases"].remove(alias)
    elif mutation == "alias_wrong_feature":
        alias["feature"] = "rule4.water_level"
    elif mutation == "alias_competing":
        matrix["path_aliases"].append({**alias, "feature": "rule4.water_level"})
    monkeypatch.setattr(compat, "_feature_matrix", lambda: matrix)
    with pytest.raises((AssertionError, ValueError)):
        check_d01_contract_oracle(matrix)


def test_d01_audit_gate_requires_manifest_and_specific_group_nodes(tmp_path):
    import runpy

    root = Path(__file__).resolve().parents[1]
    audit = runpy.run_path(str(root / "docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py"))
    group_name = "d01_greenhouse_water_level_and_prior_dose_state"
    suite, nodes = audit["R11_CONSUMER_GROUPS"][group_name]
    spec = {group_name: (suite, nodes)}
    result = tmp_path / "d01-audit-gate.xml"

    def write_cases(omit=None, skipped=None):
        cases = []
        for node in nodes:
            if node == omit:
                continue
            tag = "<skipped/>" if node == skipped else ""
            cases.append(f'<testcase classname="tests.{suite}" name="{node}">{tag}</testcase>')
        result.write_text("<testsuites><testsuite>" + "".join(cases) + "</testsuite></testsuites>", encoding="utf-8")

    write_cases()
    assert audit["r10_consumer_group_issues"](result, spec, required=(group_name,)) == []
    assert any("consumer proof missing" in issue for issue in
               audit["r10_consumer_group_issues"](result, {}, required=(group_name,)))
    write_cases(omit="test_d01_actual_last_dose_state_wait_response_and_invalid_intersections")
    assert any("missing test_d01_actual_last_dose_state_wait_response_and_invalid_intersections" in issue
               for issue in audit["r10_consumer_group_issues"](result, spec, required=(group_name,)))
    write_cases(skipped="test_d01_all_typed_evidence_rejected_at_water_and_state_paths")
    assert any("skipped" in issue for issue in
               audit["r10_consumer_group_issues"](result, spec, required=(group_name,)))


def test_d01_actual_water_level_defaults_domain_and_rule4_intersection(tmp_path, monkeypatch):
    from rules.backend_adapter import _reading, evaluate_request

    request, now = _d01_request(tmp_path, monkeypatch)
    result = _rule4_payload(request)
    assert result["details"]["decision"] == "irrigate_recommended"
    assert result["details"]["tank_state"] == "ok"
    assert result["details"]["dose_ml"] == 150.0
    assert result["data_sources"] == ["declared-soil-test-source", "caller-declared-tank-source"]
    assert result["details"]["pump_on"] is False
    _assert_no_actuation(evaluate_request(request))

    # The actual request boundary also preserves a rules.common.Reading root.
    from rules.common import Reading
    typed_root, typed_now = _d01_request(tmp_path, monkeypatch)
    typed_root["readings"]["water_level"] = Reading(
        80, "%", timestamp=typed_now, method="caller-claim-not-checked",
        quality="good", source="declared-Reading-source",
    )
    typed_output = evaluate_request(typed_root)
    assert typed_output["results"]["rule4"]["details"]["decision"] == "irrigate_recommended"
    assert typed_output["results"]["rule4"]["data_sources"] == [
        "declared-soil-test-source", "declared-Reading-source"
    ]
    _assert_no_actuation(typed_output)

    # _reading accepts an omitted timestamp at this boundary and supplies only
    # software defaults; Rule4's selected tank freshness gate still blocks it.
    no_metadata = _reading({"water_level": {"value": 80, "unit": "%"}}, "water_level", now)
    assert no_metadata.timestamp is None and no_metadata.quality == "ok" and no_metadata.source == "sensor"
    request_missing_time, _ = _d01_request(tmp_path, monkeypatch)
    request_missing_time["readings"]["water_level"].pop("timestamp")
    blocked = _rule4_payload(request_missing_time)
    assert blocked["details"]["decision"] == "blocked_tank"
    assert blocked["details"]["tank_state"] == "unknown"
    assert blocked["missing"] == ["water_level"]

    # The tank comparison is percentage-specific, fresh, quality-aware and
    # bounded. The exact configured low threshold is blocked; just above passes.
    for value, decision in ((5, "blocked_tank"), (5.1, "irrigate_recommended")):
        case, _ = _d01_request(tmp_path, monkeypatch)
        case["readings"]["water_level"]["value"] = value
        actual = _rule4_payload(case)
        assert actual["details"]["decision"] == decision
        assert actual["details"]["tank_state"] == "ok"
        _assert_no_actuation(evaluate_request(case))

    invalid_to_block = (
        ("missing", None),
        ("unknown top-level tank unit", {"value": 80, "unit": "%", "timestamp": now.isoformat()}),
        ("wrong reading unit", {"value": 80, "unit": "cm", "timestamp": now.isoformat(), "quality": "ok"}),
        ("stale timestamp", {"value": 80, "unit": "%", "timestamp": (now - timedelta(seconds=601)).isoformat(), "quality": "ok"}),
        ("future within adapter allowance but not Rule4 freshness", {"value": 80, "unit": "%", "timestamp": (now + timedelta(seconds=4)).isoformat(), "quality": "ok"}),
        ("out of range", {"value": 101, "unit": "%", "timestamp": now.isoformat(), "quality": "ok"}),
    )
    for label, reading in invalid_to_block:
        case, _ = _d01_request(tmp_path, monkeypatch)
        if reading is None:
            case["readings"].pop("water_level")
        else:
            case["readings"]["water_level"] = reading
        if label == "unknown top-level tank unit":
            case["config"]["irrigation"].pop("tank_unit")
        actual = _rule4_payload(case)
        assert actual["details"]["decision"] == "blocked_tank", (label, actual)
        assert actual["details"]["tank_state"] == "unknown", (label, actual)
        _assert_no_actuation(evaluate_request(case))

    for reading in (
        {"value": True, "unit": "%", "timestamp": now.isoformat()},
        {"value": 80, "timestamp": now.isoformat()},
        {"value": 80, "unit": "%", "timestamp": now.isoformat(), "quality": "fault"},
        {"value": 80, "unit": "%", "timestamp": "2026-01-01T12:00:00"},
        {"value": 80, "unit": "%", "timestamp": "not-a-timestamp"},
    ):
        case, _ = _d01_request(tmp_path, monkeypatch)
        case["readings"]["water_level"] = reading
        with pytest.raises(ValueError):
            evaluate_request(case)

    # Water-level method is carried through but is not a tank compatibility
    # gate. Source is likewise only a caller-declared output label.
    odd_method, _ = _d01_request(tmp_path, monkeypatch)
    odd_method["readings"]["water_level"]["method"] = "not-a-registered-water-method"
    assert _rule4_payload(odd_method)["details"]["decision"] == "irrigate_recommended"
    default_source, _ = _d01_request(tmp_path, monkeypatch)
    default_source["readings"]["water_level"].pop("source")
    default_source["readings"]["water_level"].pop("quality")
    defaults = _rule4_payload(default_source)
    assert defaults["details"]["decision"] == "irrigate_recommended"
    assert defaults["data_sources"] == ["declared-soil-test-source", "sensor"]


def test_d01_actual_last_dose_state_wait_response_and_invalid_intersections(tmp_path, monkeypatch):
    from rules.backend_adapter import evaluate_request

    request, now = _d01_request(tmp_path, monkeypatch)
    # Omitted and None mean no prior dose; they do not fabricate persisted state.
    request["config"]["irrigation"].pop("state")
    no_prior = _rule4_payload(request)
    assert no_prior["details"]["decision"] == "irrigate_recommended"
    _assert_no_actuation(evaluate_request(request))
    none_state, _ = _d01_request(tmp_path, monkeypatch)
    none_state["config"]["irrigation"]["state"] = None
    assert _rule4_payload(none_state)["details"]["decision"] == "irrigate_recommended"

    # The caller-declared prior timestamp selects the wait branch; at the
    # inclusive wait boundary the feedback/response checks may run instead.
    recent, _ = _d01_request(tmp_path, monkeypatch)
    recent["config"]["irrigation"]["state"] = {
        "last_dose_time": now - timedelta(seconds=299),
        "last_dose_ml": 100,
        "prev_moisture_vwc_pct": 19,
    }
    waiting = _rule4_payload(recent)
    assert waiting["details"]["decision"] == "waiting"
    assert waiting["details"]["wait_remaining_s"] == 1.0
    _assert_no_actuation(evaluate_request(recent))

    at_wait_boundary, _ = _d01_request(tmp_path, monkeypatch)
    at_wait_boundary["config"]["irrigation"]["state"] = {
        "last_dose_time": (now - timedelta(seconds=300)).isoformat(),
        "last_dose_ml": 100,
        "prev_moisture_vwc_pct": 19,
    }
    assert _rule4_payload(at_wait_boundary)["details"]["decision"] == "irrigate_recommended"

    response_fault, _ = _d01_request(tmp_path, monkeypatch)
    response_fault["config"]["irrigation"]["state"] = {
        "last_dose_time": (now - timedelta(seconds=400)).isoformat(),
        "last_dose_ml": 100,
        "prev_moisture_vwc_pct": 20,
    }
    fault = _rule4_payload(response_fault)
    assert fault["details"]["decision"] == "flow_fault"
    assert fault["details"]["pump_on"] is False

    post_dose_equal, _ = _d01_request(tmp_path, monkeypatch)
    dose_time = now - timedelta(seconds=60)
    post_dose_equal["config"]["irrigation"]["state"] = {
        "last_dose_time": dose_time.isoformat(),
        "last_dose_ml": 100,
        "prev_moisture_vwc_pct": 19,
    }
    post_dose_equal["readings"]["soil_moisture"]["timestamp"] = dose_time.isoformat()
    blocked_response = _rule4_payload(post_dose_equal)
    assert blocked_response["details"]["decision"] == "blocked_sensor"
    assert blocked_response["missing"] == ["post_dose_moisture"]

    invalid_states = (
        ((now + timedelta(seconds=1)).isoformat(), {"last_dose_ml": 100, "prev_moisture_vwc_pct": 19}, "state_invalid"),
        ((now - timedelta(seconds=60)).isoformat(), {"prev_moisture_vwc_pct": 19}, "state_invalid"),
        ("2026-01-01T12:00:00", {"last_dose_ml": 100, "prev_moisture_vwc_pct": 19}, "ValueError"),
        ("not-a-timestamp", {"last_dose_ml": 100, "prev_moisture_vwc_pct": 19}, "ValueError"),
    )
    for timestamp, rest, disposition in invalid_states:
        case, _ = _d01_request(tmp_path, monkeypatch)
        case["config"]["irrigation"]["state"] = {"last_dose_time": timestamp, **rest}
        if disposition == "ValueError":
            with pytest.raises(ValueError):
                evaluate_request(case)
        else:
            actual = _rule4_payload(case)
            assert actual["details"]["decision"] == disposition
            assert actual["missing"] == ["state"]
            _assert_no_actuation(evaluate_request(case))


def test_d01_all_typed_evidence_rejected_at_water_and_state_paths(tmp_path, monkeypatch, carrier):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from rules.backend_adapter import evaluate_request
    from test_f02_b3_2_s2_r1 import all_wrappers

    kind, target = carrier
    evidence = all_wrappers()[kind]
    request, now = _d01_request(tmp_path, monkeypatch)
    if target == "water_level":
        request["readings"]["water_level"]["value"] = evidence
        expected_path = "args[0].readings.water_level.value"
        expected_feature = "rule4.water_level"
    else:
        request["config"]["irrigation"]["state"] = {
            "last_dose_time": evidence,
            "last_dose_ml": 100,
            "prev_moisture_vwc_pct": 19,
        }
        expected_path = "args[0].config.irrigation.state.last_dose_time"
        expected_feature = "rule4.state_last_dose_time"
    with pytest.raises(EvidenceNotEligible) as caught:
        evaluate_request(request)
    assert caught.value.path == expected_path
    assert caught.value.decision.evidence is evidence
    assert caught.value.decision.consumer_feature == expected_feature
    assert caught.value.decision.actuator_authorized is False
    assert caught.value.decision.physical_model_eligible is False

    if target == "water_level":
        from rules.common import Reading
        nested_request, _ = _d01_request(tmp_path, monkeypatch)
        nested_request["readings"]["water_level"] = Reading(
            evidence, "%", timestamp=now, quality="ok", source="caller-claim"
        )
        with pytest.raises(EvidenceNotEligible) as nested_caught:
            evaluate_request(nested_request)
        assert nested_caught.value.path == expected_path
        assert nested_caught.value.decision.evidence is evidence
        assert nested_caught.value.decision.consumer_feature == expected_feature
        assert nested_caught.value.decision.actuator_authorized is False


# Parametrize after definition so the independent manifest records every
# evidence-class x consumer-path case under one stable node identity.
TYPED_CARRIERS = tuple(
    (kind, target)
    for kind in ("SourceEvidence", "Quantity", "MeasurementResult", "SimulationEvidence", "DailyIntegral")
    for target in ("water_level", "last_dose_time")
)
test_d01_all_typed_evidence_rejected_at_water_and_state_paths = pytest.mark.parametrize(
    "carrier", TYPED_CARRIERS
)(test_d01_all_typed_evidence_rejected_at_water_and_state_paths)
