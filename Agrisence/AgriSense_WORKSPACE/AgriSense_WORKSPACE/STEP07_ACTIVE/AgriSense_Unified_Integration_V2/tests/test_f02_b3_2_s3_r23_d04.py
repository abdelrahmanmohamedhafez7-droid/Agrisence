"""R23 D04: bounded actual ventilation hysteresis-band path proof.

The oracle covers one internal, read-only policy field and the actual
VentController boundary. It does not establish whole-consumer semantics,
physical safety, or actuator authority.
"""
from __future__ import annotations

import copy
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest


CONSUMER = "ventilation"
PATH = "policy.hysteresis_band_c"
PATTERN = r"^policy\.hysteresis_band_c$"
FEATURE = "s3.vent_policy_hysteresis_band_c"
CATEGORY = "safety_configuration"
FAMILY = "vent_policy_hysteresis"
SOURCE_SCOPE = (
    "internal provisional policy; crop/stage profile supplies targets; policy "
    "is not sensor, physical approval or authenticated user declaration"
)
AUTHORITY = "read-only simulation policy, not lifecycle caller authorization or physical actuation"
ENTRY_POINT = "services.vent_controller.evaluate_vent_decision"
SUITE = "test_f02_b3_2_s3_r23_d04"
GROUP = "d04_vent_controller_hysteresis"

EXPECTED = {
    "feature": FEATURE,
    "category": CATEGORY,
    "contract_family": FAMILY,
    "representation": "finite nonnegative number excluding bool",
    "quantity": None,
    "unit": "°C",
    "applicability": "conditional internal service policy override",
    "validation": "finite nonnegative band no greater than profile-derived open/close gap",
    "missing_behavior": "missing override uses default; invalid band blocks effective policy",
}

NODE_NAMES = (
    "test_d04_independent_actual_hysteresis_contract_oracle",
    "test_d04_audit_gate_requires_exact_nodes_and_non_skipped_cases",
    "test_d04_contract_oracle_rejects_mapping_metadata_and_domain_mutations",
    "test_d04_invalid_hysteresis_overrides_block_actual_decisions_without_actuation",
    "test_d04_default_and_profile_gap_bound_control_hysteresis_policy",
    "test_d04_open_position_holds_inside_actual_profile_hysteresis_band",
    "test_d04_release_boundary_is_inclusive_and_band_specific",
    "test_d04_actual_forecast_remains_diagnostic_across_hysteresis_intersections",
    "test_d04_actual_humidity_demand_is_not_cleared_by_temperature_band",
    "test_d04_all_typed_evidence_classes_rejected_at_policy_band_before_evaluation",
    "test_d04_nested_typed_carriers_are_rejected_at_actual_policy_input",
)


def check_d04_oracle(matrix: dict) -> bool:
    """Independent exact-path and finite-slice reverse mapping oracle."""
    from preprocessing.feature_compatibility import _consumer_feature

    rows = [row for row in matrix["s3_contract_coverage"] if row["consumer"] == CONSUMER]
    aliases = [item for item in matrix["path_aliases"] if item["consumer"] == CONSUMER]
    row_hits = [row for row in rows if re.fullmatch(row["path_pattern"], PATH)]
    alias_hits = [item for item in aliases if re.fullmatch(item["pattern"], PATH)]
    assert len(row_hits) == len(alias_hits) == 1
    row, alias = row_hits[0], alias_hits[0]
    assert row["path_pattern"] == PATTERN
    assert alias["pattern"] == PATTERN
    for key, expected in EXPECTED.items():
        assert row.get(key) == expected, (key, row.get(key), expected)
    assert row["entry_point"] == ENTRY_POINT
    assert row["source_method_profile_time_quality_scope"] == SOURCE_SCOPE
    assert row["authority_restriction"] == AUTHORITY
    assert row["disposition"] == "PARTIAL_PENDING_INDEPENDENT_REVIEW"
    assert alias["feature"] == FEATURE
    assert _consumer_feature(CONSUMER, PATH) == FEATURE

    # Reverse checks are intentionally confined to this exact concrete path.
    assert [(item["path_pattern"], item["feature"]) for item in rows
            if item["feature"] == FEATURE] == [(PATTERN, FEATURE)]
    assert [(item["pattern"], item["feature"]) for item in aliases
            if item["feature"] == FEATURE] == [(PATTERN, FEATURE)]

    contract = matrix["contracts"][FEATURE]
    assert contract["category"] == CATEGORY
    assert contract["quantity"] is None and contract["unit"] is None
    assert contract["input_type"] == "finite scalar or typed evidence for assessment only"
    assert contract["shape"] == "scalar unless specified by consuming path"
    assert contract["method"] == "not established"
    assert contract["source"] == "declared or simulated; not verified physical evidence"
    assert contract["missing_incompatible"] == "consumer-specific missing/insufficient or rejected; no imputation"
    assert contract["execution_restriction"] == (
        "typed B3.1 evidence unavailable for execution; physical authority false"
    )
    assert contract["compatibility_role"] == "non_measurement"

    references = set(row["test"].split("; "))
    assert "tests/test_f02_b3_2_s3_r6.py::test_vent_policy_family_oracle" in references
    assert "tests/test_m3_e_vent_controller.py::test_inconsistent_policy_cannot_authorize" in references
    for node in NODE_NAMES:
        assert f"tests/test_f02_b3_2_s3_r23_d04.py::{node}" in references
    return True


def test_d04_independent_actual_hysteresis_contract_oracle():
    from preprocessing.feature_compatibility import _feature_matrix

    assert check_d04_oracle(_feature_matrix())


@pytest.mark.parametrize(
    "mutation",
    (
        "row_removed", "row_duplicated", "row_pattern", "feature", "category",
        "family", "representation", "quantity", "unit", "applicability",
        "validation", "missing_behavior", "entry_point", "source_scope",
        "authority", "disposition", "contract_category", "contract_input_type",
        "contract_role", "alias_removed", "alias_pattern", "alias_feature",
        "alias_competing",
    ),
)
def test_d04_contract_oracle_rejects_mapping_metadata_and_domain_mutations(mutation):
    from preprocessing.feature_compatibility import _feature_matrix

    matrix = copy.deepcopy(_feature_matrix())
    row = next(item for item in matrix["s3_contract_coverage"]
               if item["consumer"] == CONSUMER and item["path_pattern"] == PATTERN)
    alias = next(item for item in matrix["path_aliases"]
                 if item["consumer"] == CONSUMER and item["pattern"] == PATTERN)
    if mutation == "row_removed":
        matrix["s3_contract_coverage"].remove(row)
    elif mutation == "row_duplicated":
        matrix["s3_contract_coverage"].append(copy.deepcopy(row))
    elif mutation == "row_pattern":
        row["path_pattern"] = r"^policy\.not_hysteresis_band$"
    elif mutation == "feature":
        row["feature"] = "s3.vent_policy_min_open_dwell_s"
    elif mutation == "contract_category":
        matrix["contracts"][FEATURE]["category"] = "mutated"
    elif mutation == "contract_input_type":
        matrix["contracts"][FEATURE]["input_type"] = "arbitrary authority"
    elif mutation == "contract_role":
        matrix["contracts"][FEATURE]["compatibility_role"] = "measurement"
    elif mutation == "source_scope":
        row["source_method_profile_time_quality_scope"] = "mutated source and scope"
    elif mutation == "authority":
        row["authority_restriction"] = "physical actuation allowed"
    elif mutation == "entry_point":
        row["entry_point"] = "services.other.evaluate"
    elif mutation in ("category", "family", "representation", "quantity", "unit",
                     "applicability", "validation", "missing_behavior", "disposition"):
        key = "contract_family" if mutation == "family" else mutation
        row[key] = "mutated D04 metadata"
    elif mutation == "alias_removed":
        matrix["path_aliases"].remove(alias)
    elif mutation == "alias_pattern":
        alias["pattern"] = r"^policy\.not_hysteresis_band$"
    elif mutation == "alias_feature":
        alias["feature"] = "s3.vent_policy_min_open_dwell_s"
    elif mutation == "alias_competing":
        matrix["path_aliases"].append({**alias, "feature": "s3.vent_policy_min_open_dwell_s"})

    with pytest.raises(AssertionError):
        check_d04_oracle(matrix)


def test_d04_audit_gate_requires_exact_nodes_and_non_skipped_cases(tmp_path):
    import runpy

    root = Path(__file__).resolve().parents[1]
    audit = runpy.run_path(str(root / "docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py"))
    suite, nodes = audit["R11_CONSUMER_GROUPS"][GROUP]
    assert suite == SUITE
    assert nodes == NODE_NAMES
    # Updated with the sorted testcase-name manifest after collection.
    assert audit["PROOF_MANIFEST"][suite] == (
        55, "9c4b81dd906944ff14f923492af6b1511a88ebfd1c1b063d091cc461c12cf572"
    )
    assert "tests/test_f02_b3_2_s3_r23_d04.py" in audit["EXTRA_PROOF_TESTS"]
    assert GROUP in audit["R11_REQUIRED_PROOF_GROUPS"]
    spec = {GROUP: (suite, nodes)}
    result = tmp_path / "d04-audit-gate.xml"

    def write(omit=None, skipped=None):
        cases = []
        for node in nodes:
            if node == omit:
                continue
            state = "<skipped/>" if node == skipped else ""
            cases.append(f'<testcase classname="tests.{suite}" name="{node}">{state}</testcase>')
        result.write_text(
            "<testsuites><testsuite>" + "".join(cases) + "</testsuite></testsuites>",
            encoding="utf-8",
        )

    write()
    assert audit["r10_consumer_group_issues"](result, spec, required=(GROUP,)) == []
    write(omit=nodes[-1])
    assert any(f"missing {nodes[-1]}" in issue
               for issue in audit["r10_consumer_group_issues"](result, spec, required=(GROUP,)))
    write(skipped=nodes[-1])
    assert any(f"{nodes[-1]} skipped" in issue
               for issue in audit["r10_consumer_group_issues"](result, spec, required=(GROUP,)))


NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)
FARM = "al_zahra"
PLOT = "A-7"


def _read(value, unit):
    from rules.common import Reading

    return Reading(value=value, unit=unit, timestamp=NOW, quality="ok", source="synthetic_fixture")


def _projection(state, active_reasons=(), *, age_s=900):
    result = {
        "reported_state": state,
        "reported_quality": "ok",
        "last_transition_at": NOW - timedelta(seconds=age_s),
        "active_command": None,
        "initialization_confirmed": False,
    }
    if active_reasons:
        result["active_ventilation_reasons"] = list(active_reasons)
    return result


def _weather():
    return {
        "hazard_state": "clear",
        "quality": "ok",
        "timestamp": NOW.isoformat(),
        "provenance": "synthetic_fixture",
        "scope": {"farm": FARM, "plot": PLOT},
        "wind_speed_m_s": 2.0,
        "rain_mm": 0.0,
    }


def _evaluate(*, air_temp=26.0, air_rh=70.0, outside_temp=None, outside_rh=None,
              policy=None, forecast=None, state="closed", active_reasons=()):
    from services.vent_controller import evaluate_vent_decision

    return evaluate_vent_decision(
        crop="tomato",
        stage="vegetative",
        local_dt=NOW,
        air_t=_read(air_temp, "°C"),
        air_rh=_read(air_rh, "%RH"),
        outside_t=None if outside_temp is None else _read(outside_temp, "°C"),
        outside_rh=None if outside_rh is None else _read(outside_rh, "%RH"),
        forecast=forecast,
        reported_state=_projection(state, active_reasons),
        policy=policy,
        farm=FARM,
        plot=PLOT,
        reference_now=NOW,
        weather_safety=_weather(),
    )


@pytest.mark.parametrize(
    "value",
    (None, True, False, -0.01, float("nan"), float("inf"), float("-inf"), "2.0", 6.0,
     10**400, Decimal("2.0")),
)
def test_d04_invalid_hysteresis_overrides_block_actual_decisions_without_actuation(value):
    decision = _evaluate(policy={"hysteresis_band_c": value})

    assert decision["status"] == "blocked"
    assert "effective_policy" in decision["missing"]
    assert decision["control_enabled"] is False
    assert decision["simulation"] is True
    assert decision["safe_to_move"] is False
    assert decision["proposed_movement"] is None


def test_d04_default_and_profile_gap_bound_control_hysteresis_policy():
    from services.vent_controller import build_effective_policy

    default = _evaluate()
    assert default["policy"]["hysteresis_band_c"] == 2.0
    assert default["rule3_targets"]["t"] == [24, 29]
    assert default["policy"]["open_temperature_c"] == 29.0
    assert default["policy"]["close_temperature_c"] == 24.0
    assert default["control_enabled"] is False

    # Actual server Rule 3 profile gap is 5 °C. Zero and the inclusive gap
    # remain valid; the caller cannot change the profile-derived thresholds.
    zero = _evaluate(policy={"hysteresis_band_c": 0.0, "open_temperature_c": -500})
    maximum = _evaluate(policy={"hysteresis_band_c": 5.0, "close_temperature_c": 500})
    assert zero["policy"]["hysteresis_band_c"] == 0.0
    assert maximum["policy"]["hysteresis_band_c"] == 5.0
    for decision in (zero, maximum):
        assert decision["policy"]["open_temperature_c"] == 29.0
        assert decision["policy"]["close_temperature_c"] == 24.0
        assert decision["simulation"] is True and decision["control_enabled"] is False

    # On a narrower profile-derived interval, the default band is clamped to
    # the actual open/close gap rather than treated as an independent target.
    narrow = build_effective_policy({"t": [24.0, 25.5], "rh": [60.0, 80.0]})
    assert narrow["hysteresis_band_c"] == 1.5
    assert narrow["hysteresis_band_c"] <= (
        narrow["open_temperature_c"] - narrow["close_temperature_c"]
    )


@pytest.mark.parametrize(
    "band,temperature,expected_boundary",
    (
        (2.0, 27.5, "open-band-hold"),
        (1.5, 27.75, "open-band-hold"),
        (4.0, 25.1, "open-band-hold"),
    ),
)
def test_d04_open_position_holds_inside_actual_profile_hysteresis_band(
    band, temperature, expected_boundary
):
    decision = _evaluate(
        air_temp=temperature,
        air_rh=65.0,
        outside_temp=22.0,
        outside_rh=50.0,
        policy={"hysteresis_band_c": band},
        state="open",
        active_reasons=("temperature_cooling",),
    )
    assert decision["status"] == "hold"
    assert decision["hysteresis"]["band_c"] == band
    assert decision["hysteresis"]["in_band"] is True
    assert decision["hysteresis"]["boundary"] == expected_boundary
    assert decision["proposed_movement"] is None
    assert decision["control_enabled"] is False


@pytest.mark.parametrize(
    "band,temperature",
    ((2.0, 27.0), (4.0, 25.0), (0.0, 29.0)),
)
def test_d04_release_boundary_is_inclusive_and_band_specific(band, temperature):
    decision = _evaluate(
        air_temp=temperature,
        air_rh=50.0,
        outside_temp=22.0,
        outside_rh=50.0,
        policy={"hysteresis_band_c": band},
        state="open",
        active_reasons=("temperature_cooling",),
    )
    assert decision["status"] == "recommend_close"
    assert decision["desired_state"] == "closed"
    assert decision["proposed_movement"]["to"] == "closed"
    assert decision["hysteresis"]["boundary"] == "release-boundary-crossed"
    assert decision["hysteresis"]["band_c"] == band
    assert decision["control_enabled"] is False
    assert decision["simulation"] is True


def test_d04_actual_forecast_remains_diagnostic_across_hysteresis_intersections():
    base = _evaluate(
        air_temp=27.5,
        air_rh=65.0,
        outside_temp=22.0,
        policy={"hysteresis_band_c": 2.0},
        state="open",
        active_reasons=("temperature_cooling",),
    )
    cold = _evaluate(
        air_temp=27.5,
        air_rh=65.0,
        outside_temp=22.0,
        policy={"hysteresis_band_c": 2.0},
        forecast={"temp_10m": 12.0, "rh_10m": 40.0},
        state="open",
        active_reasons=("temperature_cooling",),
    )
    hot = _evaluate(
        air_temp=27.5,
        air_rh=65.0,
        outside_temp=22.0,
        policy={"hysteresis_band_c": 2.0},
        forecast={"temp_10m": 60.0, "rh_10m": 100.0},
        state="open",
        active_reasons=("temperature_cooling",),
    )
    for decision in (base, cold, hot):
        assert decision["status"] == "hold"
        assert decision["hysteresis"]["boundary"] == "open-band-hold"
        assert decision["hysteresis"]["band_c"] == 2.0
        assert decision["forecast"]["early_warning_only"] is True
        assert decision["forecast"]["never_overrides_measured_conditions"] is True
        assert decision["control_enabled"] is False
    assert base["forecast"]["available"] is False
    assert cold["forecast"]["available"] is True
    assert hot["forecast"]["available"] is True


def test_d04_actual_humidity_demand_is_not_cleared_by_temperature_band():
    decision = _evaluate(
        air_temp=25.0,
        air_rh=85.0,
        outside_temp=22.0,
        outside_rh=40.0,
        policy={"hysteresis_band_c": 1.0},
        state="open",
        active_reasons=("temperature_cooling", "humidity_dehumidification"),
    )
    assert decision["temperature_demand"] is False
    assert decision["humidity_demand"] is True
    assert "humidity_dehumidification" in decision["active_ventilation_reasons"]
    assert decision["status"] == "hold"
    assert decision["desired_state"] is None
    assert decision["proposed_movement"] is None
    assert decision["control_enabled"] is False


def _typed_evidence_values():
    from iot.f02_measurement_context import SimulationEvidence
    from iot.f02_registry import _scope_key
    from iot.sensor_math_reference import (
        DailyIntegral,
        ProfileIdentity,
        Quantity,
        SourceEvidence,
        source_result,
    )

    profile = ProfileIdentity("d04-test-profile", "1", "a" * 64)
    temperature = SourceEvidence(
        "simulation", "node", "channel", _scope_key(FARM, PLOT.lower()), "BME280",
        "air_temperature", "driver_compensated", 23.0, "°C", "decoded", "ok", NOW, profile,
    )
    result = source_result(temperature)
    quantity = Quantity(
        "air_temperature", 23.0, "°C", "decoded", "synthetic_fixture", observed_at=NOW,
    )
    dli_source = SourceEvidence(
        "simulation", "node", "channel", _scope_key(FARM, PLOT.lower()), "fixture",
        "dli", "synthetic_fixture", 4.0, "mol/m²", "decoded", "ok", NOW, profile,
    )
    dli_result = source_result(dli_source)
    daily = DailyIntegral(
        dli_result, NOW, NOW + timedelta(days=1), 300.0, 86400.0,
        300.0 / 86400.0, 1, False, False,
    )
    simulation = SimulationEvidence(
        "simulation", (), result, profile, "b" * 64, "unverified_claim", True, True, True, True,
    )
    return {
        "SourceEvidence": temperature,
        "Quantity": quantity,
        "MeasurementResult": result,
        "SimulationEvidence": simulation,
        "DailyIntegral": daily,
    }


@pytest.mark.parametrize(
    "carrier",
    ("SourceEvidence", "Quantity", "MeasurementResult", "SimulationEvidence", "DailyIntegral"),
)
def test_d04_all_typed_evidence_classes_rejected_at_policy_band_before_evaluation(
    carrier, monkeypatch
):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services import vent_controller

    evidence = _typed_evidence_values()[carrier]
    monkeypatch.setattr(
        vent_controller,
        "_load_profile_data",
        lambda *_args, **_kwargs: pytest.fail("typed evidence guard must run before profile access"),
    )
    with pytest.raises(EvidenceNotEligible) as exc:
        _evaluate(policy={"hysteresis_band_c": evidence})
    assert exc.value.path == PATH
    assert exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature == FEATURE
    assert exc.value.decision.outcome == "unavailable"
    assert not exc.value.decision.actuator_authorized


@pytest.mark.parametrize("carrier", ("dict", "list", "tuple", "Reading", "Result"))
def test_d04_nested_typed_carriers_are_rejected_at_actual_policy_input(carrier):
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from rules.common import Reading, Result
    from services.vent_controller import evaluate_vent_decision

    evidence = _typed_evidence_values()["MeasurementResult"]
    values = {
        "dict": {"probe": evidence},
        "list": [evidence],
        "tuple": (evidence,),
        "Reading": Reading(evidence, "°C"),
        "Result": Result("fixture", "ok", details={"probe": evidence}),
    }
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_vent_decision(
            crop="tomato",
            stage="vegetative",
            local_dt=NOW,
            air_t=None,
            air_rh=None,
            policy={"hysteresis_band_c": values[carrier]},
        )
    assert exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature == "ventilation.unmapped_input"
    assert exc.value.decision.outcome == "unavailable"
    assert not exc.value.decision.actuator_authorized
    expected = {
        "dict": f"{PATH}.probe",
        "list": f"{PATH}[0]",
        "tuple": f"{PATH}[0]",
        "Reading": f"{PATH}.value",
        "Result": f"{PATH}.details.probe",
    }
    assert exc.value.path == expected[carrier]
