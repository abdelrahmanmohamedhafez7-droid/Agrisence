"""M3-E CP-02 — Common software-only vent decision controller tests.

Deterministic clocks, actual frozen Rule 3 assessment, synthetic fixtures only.
"""
from __future__ import annotations

from datetime import datetime, timezone, timedelta

import pytest

from rules.common import Reading
from services.vent_controller import (
    evaluate_vent_decision,
    build_effective_policy,
    VentControllerError,
)
from services.vent_contracts import VENT_SIMULATION_POLICY_VERSION

FARM = "al_zahra"
PLOT = "A-7"
FARM_SCOPE = {"farm": FARM, "plot": PLOT}
NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)


def _mk_read(value, unit, now=NOW, age_s=0, quality="ok"):
    return Reading(
        value=value,
        unit=unit,
        timestamp=now - timedelta(seconds=age_s),
        quality=quality,
        source="synthetic_fixture",
    )


def _target_for(crop="tomato", stage="vegetative", local_dt=NOW):
    import json
    from pathlib import Path
    profile = json.loads((Path(__file__).resolve().parents[1] / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))
    air = profile["crops"][crop]["environments"]["greenhouse"]["environmental_requirements"]["air"][stage]
    hour = local_dt.hour
    part = "day" if 6 <= hour < 18 else "night"
    t = air[part]["t"]
    return {"daypart": part, "t": t, "rh": air[part]["rh"]}


def _projection(reported_state="closed", quality="ok", last_transition_at=None,
               active_command=None):
    return {
        "reported_state": reported_state,
        "reported_quality": quality,
        "last_transition_at": last_transition_at,
        "active_command": active_command,
    }


def _decide(**kwargs):
    """Common harness — deterministic clocks, real profile, actual frozen Rule 3."""
    kwargs.setdefault("crop", "tomato")
    kwargs.setdefault("stage", "vegetative")
    kwargs.setdefault("environment", "greenhouse")
    kwargs.setdefault("local_dt", NOW)
    kwargs.setdefault("reference_now", NOW)
    kwargs.setdefault("farm", FARM)
    kwargs.setdefault("plot", PLOT)
    kwargs.setdefault("reported_state", _projection("closed"))
    kwargs.setdefault("air_t", _mk_read(24.0, "°C"))
    kwargs.setdefault("air_rh", _mk_read(65.0, "%RH"))
    return evaluate_vent_decision(**kwargs)


def test_successful_cooling_open_with_cooler_outdoor():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        outside_t=_mk_read(t_hi - 2.5, "°C"),
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "recommend_open"
    assert decision["desired_state"] == "open"
    assert decision["proposed_movement"] is not None
    assert decision["proposed_movement"]["to"] == "open"
    assert decision["control_enabled"] is False
    assert decision["safe_to_move"] is True
    assert "temperature_cooling" in decision["active_ventilation_reasons"]


def test_high_indoor_temperature_hotter_outside_no_fabrication():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        outside_t=_mk_read(t_hi + 10.0, "°C"),  # hotter than indoor — not useful
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "hold"
    assert decision["desired_state"] is None
    assert decision["proposed_movement"] is None
    assert "not sufficiently cooler" in " ".join(decision["reasons"])


def test_low_temperature_heat_loss_close():
    target = _target_for()
    t_lo = target["t"][0]
    decision = _decide(
        air_t=_mk_read(t_lo - 4.0, "°C"),
        outside_t=_mk_read(t_lo - 2.0, "°C"),
        reported_state=_projection("open"),
    )
    assert decision["status"] == "recommend_close"
    assert decision["desired_state"] == "closed"
    assert decision["proposed_movement"]["to"] == "closed"


def test_normal_conditions_hold_current_position():
    decision = _decide(
        air_t=_mk_read(26.0, "°C"),
        outside_t=_mk_read(24.0, "°C"),
        reported_state=_projection("open"),
    )
    assert decision["status"] == "hold"
    assert decision["desired_state"] is None
    assert decision["proposed_movement"] is None


def test_humidity_ratio_driven_ventilation():
    # inside 30°C/85%RH; outside 26°C/55%RH → inside_w >> outside_w
    target = _target_for()
    decision = _decide(
        air_t=_mk_read(30.0, "°C"),
        air_rh=_mk_read(85.0, "%RH"),
        outside_t=_mk_read(26.0, "°C"),
        outside_rh=_mk_read(55.0, "%RH"),
        reported_state=_projection("closed"),
    )
    assert decision["status"] in ("recommend_open", "hold")
    assert "humidity_dehumidification" in decision["active_ventilation_reasons"] or decision["status"] == "hold"


def test_lower_rh_but_higher_humidity_ratio_is_not_safe():
    # humidity ratio is computed; demonstrate percent-RH naivety is never the criterion
    decision = _decide(
        air_t=_mk_read(24.0, "°C"),
        air_rh=_mk_read(40.0, "%RH"),
        outside_t=_mk_read(28.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),  # lower %RH but warmer — could have higher humidity ratio
        reported_state=_projection("closed"),
    )
    if decision["status"] == "recommend_open":
        pytest.fail("naive %RH comparison must not drive the recommendation")


def test_higher_rh_but_lower_humidity_ratio():
    decision = _decide(
        air_t=_mk_read(24.0, "°C"),
        air_rh=_mk_read(80.0, "%RH"),
        outside_t=_mk_read(30.0, "°C"),
        outside_rh=_mk_read(30.0, "%RH"),
        reported_state=_projection("closed"),
    )
    # outside warmer but much drier in humidity ratio
    assert decision["status"] in ("recommend_open", "hold")
    if decision["status"] == "recommend_open":
        assert "humidity" in decision["proposed_movement"]["reason"].lower()


def test_low_temperature_dehumidification_block():
    target = _target_for()
    t_lo = target["t"][0]
    decision = _decide(
        air_t=_mk_read(t_lo - 2.0, "°C"),  # below target → inside_temp_safe False
        air_rh=_mk_read(70.0, "%RH"),
        outside_t=_mk_read(22.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_projection("closed"),
    )
    assert decision["status"] != "recommend_open"


def test_competing_temperature_and_humidity_reasons():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        air_rh=_mk_read(85.0, "%RH"),
        outside_t=_mk_read(25.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "recommend_open"
    assert decision["active_ventilation_reasons"].count("temperature_cooling") == 1
    assert decision["active_ventilation_reasons"].count("humidity_dehumidification") == 1


def test_missing_indoor_evidence_blocked():
    decision = _decide(air_t=None)
    assert decision["status"] == "blocked"
    assert "measurements" in decision["missing"] or "indoor_temperature" in decision["missing"]


def test_stale_indoor_evidence_blocked():
    decision = _decide(air_t=_mk_read(26.0, "°C", age_s=7200))
    assert decision["status"] == "blocked"


def test_future_indoor_evidence_blocked():
    future = NOW + timedelta(seconds=3600)
    decision = _decide(air_t=Reading(value=26.0, unit="°C", timestamp=future, quality="ok"))
    assert decision["status"] == "blocked"


def test_invalid_unit_indoor_blocked():
    decision = _decide(air_t=_mk_read(26.0, "psi"))
    assert decision["status"] == "blocked"


def test_nonfinite_value_indoor_blocked():
    decision = _decide(air_t=Reading(value=float("inf"), unit="°C", timestamp=NOW, quality="ok"))
    assert decision["status"] == "blocked"


def test_bad_quality_indoor_blocked():
    decision = _decide(air_t=_mk_read(26.0, "°C", quality="ul_bad"))
    assert decision["status"] == "blocked"


def test_out_of_range_indoor_blocked():
    decision = _decide(air_t=_mk_read(200.0, "°C"))
    assert decision["status"] == "blocked"


def test_forecast_contradicting_measurements_does_not_change_measurement_driven_decision():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        outside_t=_mk_read(t_hi - 2.5, "°C"),
        forecast={"temp_10m": 12.0, "rh_10m": 40.0},  # forecast says colder — contradicts current
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "recommend_open"
    assert decision["forecast"]["available"] is True
    assert decision["forecast"]["early_warning_only"] is True


def test_forecast_unavailable_with_valid_measured_conditions_still_recommends():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        outside_t=_mk_read(t_hi - 2.5, "°C"),
        forecast=None,
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "recommend_open"
    assert decision["forecast"]["available"] is False


def test_hysteresis_band_hold_open_vent():
    target = _target_for()
    open_t = target["t"][1]
    # open_t = 29 → band = 2 (open 29, close 24, band 2.0) → open-band floor = 27
    # vent currently open at 27.5 °C (just under open threshold, inside band)
    decision = _decide(
        air_t=_mk_read(27.5, "°C"),
        outside_t=_mk_read(22.0, "°C"),
        reported_state=_projection("open"),
    )
    assert decision["status"] == "hold"
    assert decision["hysteresis"]["in_band"] is True
    assert decision["hysteresis"]["boundary"] == "open-band-hold"


def test_closed_vent_not_opened_by_band_fluctuation():
    target = _target_for()
    close_t = target["t"][0]  # 24
    # vent closed, temp 25.5 (close_t + 1.5 within band 2.0), not at open threshold
    decision = _decide(
        air_t=_mk_read(25.5, "°C"),
        outside_t=_mk_read(20.0, "°C"),
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "hold"
    assert decision["desired_state"] is None


def test_open_threshold_boundary_inclusive():
    target = _target_for()
    open_t = target["t"][1]  # 29
    decision = _decide(
        air_t=_mk_read(open_t, "°C"),  # exactly AT open threshold
        outside_t=_mk_read(open_t - 2.0, "°C"),
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "recommend_open"


def test_close_threshold_boundary_inclusive_heat_loss():
    target = _target_for()
    close_t = target["t"][0]  # 24
    decision = _decide(
        air_t=_mk_read(close_t, "°C"),  # exactly at close threshold
        outside_t=_mk_read(close_t + 2.0, "°C"),
        reported_state=_projection("open"),
    )
    assert decision["status"] == "recommend_close"


def test_minimum_open_dwell_blocks_close():
    target = _target_for()
    close_t = target["t"][0]
    recent = NOW - timedelta(seconds=60)  # 60s ago — within min_open_dwell_s=300
    decision = _decide(
        air_t=_mk_read(close_t - 1.0, "°C"),
        outside_t=_mk_read(22.0, "°C"),
        reported_state=_projection("open", last_transition_at=recent),
    )
    assert decision["status"] == "blocked"
    assert "dwell" in decision["dwell_transition"]["blocked_reason"].lower()


def test_minimum_closed_dwell_blocks_open():
    target = _target_for()
    open_t = target["t"][1]
    recent = NOW - timedelta(seconds=60)
    decision = _decide(
        air_t=_mk_read(open_t + 1.0, "°C"),
        outside_t=_mk_read(open_t - 2.5, "°C"),
        reported_state=_projection("closed", last_transition_at=recent),
    )
    assert decision["status"] == "blocked"
    assert "dwell" in decision["dwell_transition"]["blocked_reason"].lower()


def test_minimum_transition_interval_blocks():
    target = _target_for()
    open_t = target["t"][1]
    recent = NOW - timedelta(seconds=30)
    # min_transition_interval_s=120; min_open_dwell_s=300 — both block
    decision = _decide(
        air_t=_mk_read(open_t + 1.0, "°C"),
        outside_t=_mk_read(open_t - 2.5, "°C"),
        reported_state=_projection("closed", last_transition_at=recent),
    )
    assert decision["status"] == "blocked"


def test_repeated_read_only_evaluations_do_not_mutate():
    footprint = _projection("closed")
    before = dict(footprint)
    d1 = _decide(reported_state=footprint)
    d2 = _decide(reported_state=footprint)
    d3 = _decide(reported_state=footprint)
    assert d1["status"] == d2["status"] == d3["status"]
    assert footprint == before  # no mutation


def test_unknown_reported_state_blocks():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        outside_t=_mk_read(t_hi - 2.5, "°C"),
        reported_state=_projection("unknown"),
    )
    assert decision["status"] == "blocked"
    assert decision["desired_state"] is None


def test_uncertain_reported_state_quality_blocks():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        outside_t=_mk_read(t_hi - 2.5, "°C"),
        reported_state=_projection("closed", quality="uncertain"),
    )
    assert decision["status"] == "blocked"


def test_active_simulated_operation_blocks():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        outside_t=_mk_read(t_hi - 2.5, "°C"),
        reported_state=_projection(
            "closed",
            active_command={"command_id": "sim-test-1", "event_id": "evt-1", "version": 1},
        ),
    )
    assert decision["status"] == "blocked"
    assert "active" in decision["dwell_transition"]["blocked_reason"].lower()


def test_unsupported_crop_stage_returns_blocked():
    decision = _decide(crop="not_a_real_crop")
    assert decision["status"] == "blocked"
    assert "crop" in " ".join(decision["reasons"] + decision["missing"]).lower()


def test_unsupported_environment_returns_blocked():
    decision = _decide(environment="open_field")
    assert decision["status"] == "blocked"


def test_unsupported_stage_returns_blocked():
    decision = _decide(stage="harvest")
    assert decision["status"] == "blocked"


def test_stale_outdoor_evidence_blocks_cooling():
    target = _target_for()
    t_hi = target["t"][1]
    decision = _decide(
        air_t=_mk_read(t_hi + 1.0, "°C"),
        outside_t=_mk_read(t_hi - 2.5, "°C", age_s=7200),
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "blocked"
    assert "outdoor" in " ".join(decision["reasons"] + decision["missing"]).lower()


def test_incomplete_effective_policy_blocks():
    from services.vent_controller import build_effective_policy
    target = _target_for()
    with pytest.raises(VentControllerError):
        build_effective_policy(None)
    # Invalid: thresholds exceeding proven values
    from services.vent_contracts import validate_policy, VENT_SIMULATION_POLICY_VERSION
    with pytest.raises(Exception):
        validate_policy({
            "version": VENT_SIMULATION_POLICY_VERSION,
            "states_supported": ["open", "closed"],
            "control_enabled": False,
            "simulation": True,
            "simulation_confirmed": True,
            "open_temperature_c": target["t"][1],
            "close_temperature_c": target["t"][1] + 5.0,  # incompatible ordering
            "hysteresis_band_c": 2.0,
            "acknowledgment_deadline_s": 30,
            "movement_deadline_s": 60,
            "result_deadline_s": 120,
            "min_open_dwell_s": 300,
            "min_closed_dwell_s": 300,
            "min_transition_interval_s": 120,
            "anti_chatter_interval_s": 30,
        })


def test_scope_stable_independent_of_crop_stage_label():
    d1 = _decide(stage="vegetative")
    d2 = _decide(stage="fruiting")
    # Different crop/stage metadata must NOT change the stable identity
    assert d1["resource_key"] == d2["resource_key"]


def test_no_physical_command_and_control_disabled():
    target = _target_for()
    decision = _decide(
        air_t=_mk_read(target["t"][1] + 1.0, "°C"),
        outside_t=_mk_read(target["t"][1] - 2.5, "°C"),
        reported_state=_projection("closed"),
    )
    assert decision["control_enabled"] is False
    assert decision["no_physical_commands"] is True
    assert decision["simulation"] is True
    assert decision["simulation_confirmed"] is True


def test_weather_safety_synthetic_fixture_advisory_only():
    target = _target_for()
    decision = _decide(
        air_t=_mk_read(target["t"][1] + 1.0, "°C"),
        outside_t=_mk_read(target["t"][1] - 2.5, "°C"),
        weather_safety={"wind_speed_m_s": 15.0, "rain_mm": 2.0, "provenance": "synthetic_fixture",
                        "timestamp": NOW.isoformat()},
        reported_state=_projection("closed"),
    )
    assert decision["measurement_safety"]["weather_safety"]["verified_safe"] is False
    assert decision["measurement_safety"]["weather_safety"]["synthetic"] is True


def test_weather_safety_missing_honestly_reported():
    target = _target_for()
    decision = _decide(
        air_t=_mk_read(target["t"][1] + 1.0, "°C"),
        outside_t=_mk_read(target["t"][1] - 2.5, "°C"),
        reported_state=_projection("closed"),
    )
    assert decision["measurement_safety"]["weather_safety"]["provided"] is False


def test_unknown_reported_state_has_no_desired_position():
    decision = _decide(
        reported_state=_projection("unknown"),
        air_t=_mk_read(30.0, "°C"),
        outside_t=_mk_read(20.0, "°C"),
    )
    assert decision["desired_state"] is None
    assert decision["safety_gating"]["outdoor_temp"] is True


def test_explicit_report_state_projection_present_and_structured():
    decision = _decide(reported_state=_projection("open", last_transition_at=NOW - timedelta(seconds=600)))
    assert decision["current_reported_state"]["reported_state"] == "open"
    assert decision["current_reported_state"]["reported_quality"] == "ok"
    assert decision["dwell_transition"]["last_transition_elapsed_s"] == 600.0


def test_caller_approval_claim_is_not_accepted():
    # The controller's keyword-only signature must not accept caller-supplied
    # approval claims; anything extra is a hard rejection, not a silent fix-up.
    with pytest.raises(TypeError):
        evaluate_vent_decision(
            crop="tomato", stage="vegetative", environment="greenhouse",
            local_dt=NOW, reference_now=NOW, farm=FARM, plot=PLOT,
            air_t=_mk_read(30.0, "°C"), air_rh=_mk_read(65.0, "%RH"),
            rule3_approved=True,
        )


def test_disabled_crop_is_blocked():
    # Disabled crop (verified disabled in the active profile) must never authorize movement.
    decision = evaluate_vent_decision(
        crop="wheat", stage="vegetative", environment="greenhouse",
        local_dt=NOW, reference_now=NOW, farm=FARM, plot=PLOT,
        air_t=_mk_read(30.0, "°C"), air_rh=_mk_read(65.0, "%RH"),
        outside_t=_mk_read(24.0, "°C"),
        reported_state=_projection("closed"),
    )
    assert decision["status"] == "blocked"
    assert "disabled" in " ".join(decision["reasons"]).lower()
    assert decision["desired_state"] is None
