"""Finite R18 Package-B proof nodes for direct Rule4 simulation semantics.

These tests add only the gaps left by the retained R1-R18 evidence: non-
MeasurementResult state carriers; selection when a conflicting unselected
profile precedes the selected profile; previous-dose interactions across
freshness, response, feedback, cycle, source and threshold gates; and explicit
caller-state-only numeric bounds for the direct simulation API.
"""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
from datetime import timedelta

import pytest

from preprocessing.feature_compatibility import EvidenceNotEligible
from test_f02_b3_2_s2_r1 import all_wrappers
from test_f02_b3_2_s3_r11_simulation import NOW, decide
from test_f02_b3_2_s3_r13_simulation import DOSE, moisture, prior
from test_f02_b3_2_s3_r7 import simulation_entry
from rules.common import Reading, Result


# R17 already proves every state field and all supported carriers for
# MeasurementResult. R13 proves the same recursive carriers across all five
# evidence classes under the direct dose path. The missing cross-root cells
# are the other four classes under the direct state path.
STATE_CARRIER_CLASSES_NOT_ALREADY_COVERED = (
    "SourceEvidence", "Quantity", "SimulationEvidence", "DailyIntegral",
)
STATE_CARRIERS = ("dict", "list", "tuple", "reading", "result_details")


@pytest.mark.parametrize("kind", STATE_CARRIER_CLASSES_NOT_ALREADY_COVERED)
@pytest.mark.parametrize("carrier", STATE_CARRIERS)
def test_b01_state_recursive_carrier_preserves_exact_path_and_evidence(kind, carrier):
    evidence = all_wrappers()[kind]
    wrapped = {
        "dict": {"nested": evidence},
        "list": [evidence],
        "tuple": (evidence,),
        "reading": Reading(evidence, "unit"),
        "result_details": Result("fixture", "ok", details={"nested": evidence}),
    }[carrier]
    suffix = {
        "dict": ".nested",
        "list": "[0]",
        "tuple": "[0]",
        "reading": ".value",
        "result_details": ".details.nested",
    }[carrier]

    with pytest.raises(EvidenceNotEligible) as exc:
        decide(state={"daily_used_ml": wrapped})

    assert exc.value.path == "state.daily_used_ml" + suffix
    assert exc.value.decision.evidence is evidence
    assert not exc.value.decision.actuator_authorized


def _selected_and_unselected_profiles():
    """Keep the unselected, numerically conflicting candidate first by design."""
    unselected = simulation_entry()
    unselected.update(
        media="peat_perlite",
        method="tensiometer",
        start=10,
        target=20,
        stop=30,
        key="unselected-declared-id",
        source="unselected synthetic source",
    )
    selected = simulation_entry()
    selected.update(
        media="peat_perlite",
        method="capacitive_calibrated",
        start=35,
        target=45,
        stop=50,
        key="selected-declared-id",
        source="selected synthetic source",
    )
    return {"unselected-first": unselected, "selected-map-key": selected}


def test_b02_unique_matching_profile_beats_first_unselected_conflict_and_keeps_provenance():
    out = decide(simulation_profiles=_selected_and_unselected_profiles())

    assert out.details["decision"] == "irrigate_recommended"
    assert out.details["threshold_profile_id"] == "selected-map-key"
    assert out.details["thresholds_pct_vwc"] == {"start": 35, "target": 45, "stop": 50}
    # Keep actual mapping-key selection distinct from the profile's own
    # diagnostic key metadata and source string.
    assert out.details["simulation_threshold_profile_id"] == "selected-declared-id"
    assert out.details["simulation_source"] == "selected synthetic source"
    assert out.details["pump_on"] is False
    assert out.details["automatic_actuation"] is False
    assert out.details["approval_status"] == "provisional_unverified_not_for_production"


def test_b02_selected_profile_rejects_competing_wrong_static_binding(monkeypatch):
    import preprocessing.feature_compatibility as compatibility

    matrix = deepcopy(compatibility._feature_matrix())
    matrix["path_aliases"].append({
        "consumer": "rule4_simulation",
        "pattern": r"^simulation_profiles\.selected\.start$",
        "feature": "rule4.water_level",
    })
    monkeypatch.setattr(compatibility, "_feature_matrix", lambda: matrix)
    profile = simulation_entry()
    profile["start"] = all_wrappers()["MeasurementResult"]

    with pytest.raises(ValueError, match="ambiguous compatibility mapping for rule4_simulation"):
        decide(simulation_profiles={"selected": profile})


def _network_source(*, age_s=0):
    return {
        "type": "network",
        "network": {
            "availability": "available",
            "timestamp": (NOW - timedelta(seconds=age_s)).isoformat(),
            "quality": "ok",
            "source": "synthetic-network-meter",
        },
    }


def _previous_dose_call(case):
    state = prior(cycle_active=True)
    selected_profiles = _selected_and_unselected_profiles()
    source = _network_source()
    reading = moisture(40)
    options = {
        "state": state,
        "moisture": reading,
        "simulation_profiles": selected_profiles,
        "water_source": source,
        "require_flow_feedback": False,
    }
    expected = "irrigate_recommended"
    missing = None

    if case == "required-feedback-missing":
        options.update(require_flow_feedback=True, actual_flow_ml=None)
        expected, missing = "flow_fault", "flow_feedback"
    elif case == "active-required-feedback-valid":
        options.update(require_flow_feedback=True, actual_flow_ml=150)
    elif case == "active-optional-feedback-omitted":
        options.update(require_flow_feedback=False, actual_flow_ml=None)
    elif case == "inactive-cycle":
        options["state"] = prior(cycle_active=False)
        expected = "no_action"
    elif case == "stale-post-dose-reading":
        options["state"] = prior(seconds=602, cycle_active=True)
        options["moisture"] = Reading(
            40, "%VWC", timestamp=NOW - timedelta(seconds=601),
            method="capacitive_calibrated",
        )
        expected, missing = "blocked_sensor", "moisture"
    elif case == "reading-not-after-previous-dose":
        options["state"] = prior(seconds=100, cycle_active=True)
        options["moisture"] = Reading(
            40, "%VWC", timestamp=NOW - timedelta(seconds=100),
            method="capacitive_calibrated",
        )
        expected, missing = "blocked_sensor", "post_dose_moisture"
    elif case == "insufficient-post-dose-response":
        options.update(
            state=prior(cycle_active=True, prev_moisture_vwc_pct=39.5),
            require_flow_feedback=True,
            actual_flow_ml=150,
        )
        expected, missing = "flow_fault", "moisture_response"
    elif case == "wrong-moisture-unit":
        options["moisture"] = Reading(
            40, "kPa", timestamp=NOW, method="capacitive_calibrated",
        )
        expected, missing = "blocked_sensor", "moisture"
    elif case == "selected-profile-wrong-unit":
        options["simulation_profiles"]["selected-map-key"]["unit"] = "kPa"
        expected, missing = "insufficient_data", "threshold_unit"
    elif case == "stale-selected-water-source":
        options["water_source"] = _network_source(age_s=601)
        expected, missing = "blocked_tank", "water_source"
    else:  # pragma: no cover - test helper contract
        raise AssertionError(case)
    return options, expected, missing


@pytest.mark.parametrize(
    "case",
    [
        "active-required-feedback-valid",
        "active-optional-feedback-omitted",
        "required-feedback-missing",
        "inactive-cycle",
        "stale-post-dose-reading",
        "reading-not-after-previous-dose",
        "insufficient-post-dose-response",
        "wrong-moisture-unit",
        "selected-profile-wrong-unit",
        "stale-selected-water-source",
    ],
)
def test_b03_previous_dose_branch_intersections_fail_closed_with_valid_control(case):
    options, expected, missing = _previous_dose_call(case)
    out = decide(**options)

    assert out.details["decision"] == expected
    assert out.details["pump_on"] is False
    assert out.details["automatic_actuation"] is False
    assert out.details["requires_external_safety_interlocks"] is True
    assert out.details["approval_status"] == "provisional_unverified_not_for_production"
    if missing is not None:
        assert missing in out.missing
    if case in ("active-required-feedback-valid", "active-optional-feedback-omitted"):
        assert out.details["threshold_profile_id"] == "selected-map-key"
        assert out.details["simulation_source"] == "selected synthetic source"
        assert out.details["water_source_status"] == "available"
        assert out.data_sources == ["moisture", "water_source:network"]
    if case == "active-required-feedback-valid":
        assert out.details["flow_feedback"] == "ok"
    if case == "inactive-cycle":
        assert out.details["irrigating_next"] is False
    if case == "stale-selected-water-source":
        assert out.details["water_source_status"] == "stale"


def test_b04_direct_numeric_advisory_uses_only_caller_state_and_preserves_bounds(monkeypatch):
    """Direct simulation state is caller input, not the persisted workflow ledger."""
    from services.persistence import GreenhouseStore

    def forbidden_connect(*_args, **_kwargs):
        raise AssertionError("direct Rule4 simulation must not read a persisted workflow ledger")

    monkeypatch.setattr(GreenhouseStore, "_connect", forbidden_connect)
    cases = (
        ("requested", 0, 0, 150),
        ("daily", 480, 0, 20),
        ("cycle", 0, 280, 20),
    )
    for _label, daily_used, cycle_used, expected_amount in cases:
        dose = dict(DOSE)
        state = {"daily_used_ml": daily_used, "cycle_used_ml": cycle_used, "irrigating": False}
        original_dose = dict(dose)
        original_state = dict(state)

        out = decide(dose=dose, state=state)

        assert out.details["decision"] == "irrigate_recommended"
        assert out.details["dose_ml"] == expected_amount
        assert out.details["pump_on"] is False
        assert out.details["automatic_actuation"] is False
        assert state == original_state and dose == original_dose
        permitted = min(
            Fraction(dose["dose_ml"]),
            Fraction(dose["max_daily_ml"]) - Fraction(daily_used),
            Fraction(dose["max_cycle_ml"]) - Fraction(cycle_used),
        )
        assert Fraction(out.details["dose_ml"]) <= permitted
        assert Fraction(out.details["estimated_run_s"]) <= Fraction(dose["max_run_s"])
        assert (
            Fraction(out.details["estimated_run_s"]) * Fraction(dose["flow_ml_per_min"])
            <= Fraction(out.details["dose_ml"]) * 60
        )
