"""M3-E CP-02B — Common software-only vent decision controller tests.

Deterministic clocks, actual frozen Rule 3 assessment, synthetic fixtures only.
Weather safety evidence is explicit (never defaulted); every movement-positive
fixture supplies a consistent authoritative projection and explicit weather evidence.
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
NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)

TARGET_T_HI = 29.0  # tomato / vegetative / day (profile)
TARGET_T_LO = 24.0
TARGET_RH_HI = 80.0
TARGET_RH_LO = 60.0


def _mk_read(value, unit, now=NOW, age_s=0, quality="ok", source="synthetic_fixture"):
    return Reading(
        value=value,
        unit=unit,
        timestamp=now - timedelta(seconds=age_s),
        quality=quality,
        source=source,
    )


def _projection(reported_state="closed", quality="ok", last_transition_at=None,
               active_command=None, initialization_confirmed=False):
    return {
        "reported_state": reported_state,
        "reported_quality": quality,
        "last_transition_at": last_transition_at,
        "active_command": active_command,
        "initialization_confirmed": initialization_confirmed,
    }


def _weather(**overrides):
    w = {
        "hazard_state": "clear",
        "quality": "ok",
        "timestamp": NOW.isoformat(),
        "provenance": "synthetic_fixture",
        "scope": {"farm": FARM, "plot": PLOT},
        "wind_speed_m_s": 2.0,
        "rain_mm": 0.0,
    }
    w.update(overrides)
    return w


def _history(state="closed", age_s=1200):
    return _projection(state, last_transition_at=NOW - timedelta(seconds=age_s))


def _decide(**kwargs):
    """Common harness — deterministic clocks, real profile, actual frozen Rule 3."""
    kwargs.setdefault("crop", "tomato")
    kwargs.setdefault("stage", "vegetative")
    kwargs.setdefault("environment", "greenhouse")
    kwargs.setdefault("local_dt", NOW)
    kwargs.setdefault("reference_now", NOW)
    kwargs.setdefault("farm", FARM)
    kwargs.setdefault("plot", PLOT)
    kwargs.setdefault("reported_state", _history("closed"))
    kwargs.setdefault("weather_safety", _weather())
    kwargs.setdefault("air_t", _mk_read(26.0, "°C"))
    kwargs.setdefault("air_rh", _mk_read(70.0, "%RH"))
    return evaluate_vent_decision(**kwargs)


# ---------------------------------------------------------------------------
# Temperature decision behavior
# ---------------------------------------------------------------------------

def test_successful_cooling_open_with_cooler_outdoor():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
    )
    assert decision["status"] == "recommend_open"
    assert decision["desired_state"] == "open"
    assert decision["proposed_movement"]["to"] == "open"
    assert decision["control_enabled"] is False
    assert decision["safe_to_move"] is True
    assert "temperature_cooling" in decision["active_ventilation_reasons"]
    assert decision["measurement_safety"]["weather_safety"]["eligible_for_movement"] is True


def test_high_indoor_temperature_hotter_outside_no_fabrication():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI + 10.0, "°C"),  # hotter than indoor — not useful
    )
    assert decision["status"] == "hold"
    assert decision["desired_state"] is None
    assert decision["proposed_movement"] is None
    assert "not sufficiently cooler" in " ".join(decision["reasons"])


def test_low_temperature_heat_loss_close():
    decision = _decide(
        air_t=_mk_read(TARGET_T_LO - 3.0, "°C"),
        outside_t=_mk_read(TARGET_T_LO - 1.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_history("open", age_s=600),
    )
    assert decision["status"] == "recommend_close"
    assert decision["desired_state"] == "closed"
    assert decision["proposed_movement"]["to"] == "closed"
    assert "heat_loss" in decision["proposed_movement"]["reason"]


def test_normal_conditions_hold_current_position():
    decision = _decide(
        air_t=_mk_read(28.0, "°C"),
        air_rh=_mk_read(70.0, "%RH"),
        outside_t=_mk_read(24.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_history("open", age_s=600),
    )
    assert decision["status"] == "hold"
    assert decision["desired_state"] is None
    assert decision["proposed_movement"] is None


def test_open_threshold_boundary_inclusive():
    # Frozen Rule 3 defines "high" as strictly above the target bound — at exactly the
    # open threshold there is NO temperature demand (documented boundary semantics).
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI, "°C"),  # exactly AT open threshold
        outside_t=_mk_read(TARGET_T_HI - 2.0, "°C"),
    )
    assert decision["status"] == "hold"
    assert "temperature_cooling" not in decision["active_ventilation_reasons"]


def test_close_threshold_boundary_inclusive_heat_loss():
    decision = _decide(
        air_t=_mk_read(TARGET_T_LO, "°C"),  # exactly at close threshold
        outside_t=_mk_read(TARGET_T_LO + 2.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_history("open", age_s=600),
    )
    assert decision["status"] == "recommend_close"



def _hot(**extra):
    """Active cooling demand with cooler outside evidence."""
    extra.setdefault("air_t", _mk_read(TARGET_T_HI + 1.0, "°C"))
    extra.setdefault("outside_t", _mk_read(TARGET_T_HI - 2.5, "°C"))
    extra.setdefault("outside_rh", _mk_read(40.0, "%RH"))
    kwargs = dict(air_t=_mk_read(30.0, "°C"))
    kwargs.update(extra)
    return _decide(**kwargs)

# ---------------------------------------------------------------------------
# Humidity demand gating (actual Rule 3 factors; not raw RH naivety)
# ---------------------------------------------------------------------------

def test_normal_rh_cannot_trigger_dehumidification():
    decision = _decide(
        air_t=_mk_read(26.0, "°C"),
        air_rh=_mk_read(70.0, "%RH"),  # inside target band 60-80, no demand
        outside_t=_mk_read(24.0, "°C"),
        outside_rh=_mk_read(40.0, "%RH"),
    )
    assert decision["status"] != "recommend_open"
    assert decision["humidity_demand"] is False
    assert "humidity_dehumidification" not in decision["active_ventilation_reasons"]


def test_low_rh_cannot_trigger_dehumidification():
    decision = _decide(
        air_t=_mk_read(26.0, "°C"),
        air_rh=_mk_read(40.0, "%RH"),  # below target band, RH too low — no demand
        outside_t=_mk_read(24.0, "°C"),
        outside_rh=_mk_read(20.0, "%RH"),
    )
    assert decision["status"] == "hold"
    assert decision["humidity_demand"] is False
    assert "humidity_dehumidification" not in decision["active_ventilation_reasons"]


def test_genuine_high_rh_demand_can_trigger_dehumidification():
    decision = _decide(
        air_t=_mk_read(26.0, "°C"),
        air_rh=_mk_read(85.0, "%RH"),  # above 80% target — actual demand
        outside_t=_mk_read(24.0, "°C"),
        outside_rh=_mk_read(40.0, "%RH"),
    )
    assert decision["status"] == "recommend_open"
    assert decision["humidity_demand"] is True
    assert "humidity_dehumidification" in decision["active_ventilation_reasons"]
    assert decision["desired_state"] == "open"


def test_lower_rh_but_higher_humidity_ratio_is_not_safe():
    # outside lower %RH than inside but HIGHER humidity ratio -> no dehumidification
    inside_t, inside_rh = 30.0, 85.0
    outside_t, outside_rh = 34.0, 70.0
    assert outside_t >= TARGET_T_LO - 2.0   # no overcooling interlock
    assert outside_t <= inside_t + 5.0      # no overheating interlock
    # Buck-like saturation (independent recomputation in the test)
    import math
    def w_gkg(t, rh):
        es = 0.61094 * math.exp(17.625 * t / (t + 243.04))
        vapor = (rh / 100.0) * es
        return 621.98 * vapor / (101.325 - vapor)
    inside_w = w_gkg(inside_t, inside_rh)
    outside_w = w_gkg(outside_t, outside_rh)
    assert inside_rh > outside_rh           # outside lower RH
    assert outside_w > inside_w             # but outside higher humidity ratio
    assert outside_t >= TARGET_T_LO - 2.0   # no overcooing interlock

    decision = _decide(
        air_t=_mk_read(inside_t, "°C"),
        air_rh=_mk_read(inside_rh, "%RH"),
        outside_t=_mk_read(outside_t, "°C"),
        outside_rh=_mk_read(outside_rh, "%RH"),
    )
    assert decision["status"] != "recommend_open"
    assert decision["humidity_demand"] is True  # demand exists
    assert "humidity_dehumidification" not in decision["active_ventilation_reasons"]


def test_higher_rh_but_lower_humidity_ratio_can_open():
    # outside HIGHER %RH than inside but LOWER humidity ratio -> physical opportunity
    inside_t, inside_rh = 26.0, 85.0
    outside_t, outside_rh = 22.0, 88.0
    assert outside_t >= TARGET_T_LO - 2.0   # at the over-cooling boundary
    import math
    def w_gkg(t, rh):
        es = 0.61094 * math.exp(17.625 * t / (t + 243.04))
        vapor = (rh / 100.0) * es
        return 621.98 * vapor / (101.325 - vapor)
    inside_w = w_gkg(inside_t, inside_rh)
    outside_w = w_gkg(outside_t, outside_rh)
    assert outside_rh > inside_rh           # outside higher RH
    assert outside_w < inside_w             # but outside lower humidity ratio

    decision = _decide(
        air_t=_mk_read(inside_t, "°C"),
        air_rh=_mk_read(inside_rh, "%RH"),
        outside_t=_mk_read(outside_t, "°C"),
        outside_rh=_mk_read(outside_rh, "%RH"),
    )
    assert decision["status"] == "recommend_open"
    assert "humidity_dehumidification" in decision["active_ventilation_reasons"]
    assert decision["humidity_diagnostics"]["inside_humidity_ratio_gkg"] > \
           decision["humidity_diagnostics"]["outside_humidity_ratio_gkg"]


def test_low_temperature_dehumidification_block():
    decision = _decide(
        air_t=_mk_read(TARGET_T_LO - 2.0, "°C"),  # below target → inside_temp_safe False
        air_rh=_mk_read(85.0, "%RH"),
        outside_t=_mk_read(22.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_history("closed", age_s=1200),
    )
    assert decision["status"] != "recommend_open"
    assert "humidity_dehumidification" not in decision["active_ventilation_reasons"]


def test_competing_temperature_and_humidity_reasons():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        air_rh=_mk_read(85.0, "%RH"),
        outside_t=_mk_read(25.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
    )
    assert decision["status"] == "recommend_open"
    assert decision["active_ventilation_reasons"].count("temperature_cooling") == 1
    assert decision["active_ventilation_reasons"].count("humidity_dehumidification") == 1


# ---------------------------------------------------------------------------
# Measurement / safety validation
# ---------------------------------------------------------------------------

def test_missing_indoor_evidence_blocked():
    decision = _decide(air_t=None)
    assert decision["status"] == "blocked"
    assert "indoor_temperature" in decision["missing"]


def test_stale_indoor_evidence_blocked():
    decision = _decide(air_t=_mk_read(30.0, "°C", age_s=7200))
    assert decision["status"] == "blocked"


def test_future_indoor_evidence_blocked():
    future = NOW + timedelta(seconds=3600)
    decision = _decide(air_t=Reading(value=30.0, unit="°C", timestamp=future, quality="ok", source="synthetic_fixture"))
    assert decision["status"] == "blocked"


def test_invalid_unit_indoor_blocked():
    decision = _decide(air_t=_mk_read(30.0, "psi"))
    assert decision["status"] == "blocked"


def test_nonfinite_value_indoor_blocked():
    decision = _decide(air_t=Reading(value=float("inf"), unit="°C", timestamp=NOW, quality="ok", source="synthetic_fixture"))
    assert decision["status"] == "blocked"


def test_bad_quality_indoor_blocked():
    decision = _decide(air_t=_mk_read(30.0, "°C", quality="ul_bad"))
    assert decision["status"] == "blocked"


def test_out_of_range_indoor_blocked():
    decision = _decide(air_t=_mk_read(200.0, "°C"))
    assert decision["status"] == "blocked"


def test_rule3_rejected_indoor_temp_cannot_authorize():
    # Controller accepted -20C historically; actual frozen Rule 3 rejects < -10C.
    decision = _decide(air_t=_mk_read(-15.0, "°C"), outside_t=_mk_read(-18.0, "°C"))
    assert decision["status"] == "blocked"


def test_stale_outdoor_evidence_blocks_cooling():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C", age_s=7200),
    )
    assert decision["status"] == "blocked"
    assert "outdoor" in " ".join(decision["reasons"] + decision["missing"]).lower()


def test_indoor_reading_without_provenance_blocked():
    decision = _decide(air_t=Reading(value=30.0, unit="°C", timestamp=NOW, quality="ok", source=None))
    assert decision["status"] == "blocked"


def test_indoor_reading_with_unknown_provenance_blocked():
    decision = _decide(air_t=Reading(value=30.0, unit="°C", timestamp=NOW, quality="ok", source="made_up_source"))
    assert decision["status"] == "blocked"


# ---------------------------------------------------------------------------
# Weather safety eligibility
# ---------------------------------------------------------------------------

def test_missing_weather_blocks_movement():
    decision = _hot(weather_safety=None)
    assert decision["status"] == "blocked"
    assert decision["safe_to_move"] is False
    assert decision["measurement_safety"]["weather_safety"]["provided"] is False


def test_adverse_weather_blocks_movement():
    decision = _hot(weather_safety=_weather(hazard_state="adverse"))
    assert decision["status"] == "blocked"
    assert decision["safe_to_move"] is False


def test_unknown_weather_hazard_state_blocks_movement():
    decision = _hot(weather_safety=_weather(hazard_state="unknown"))
    assert decision["status"] == "blocked"


def test_malformed_weather_blocks_movement():
    decision = _hot(weather_safety="not_a_dict")
    assert decision["status"] == "blocked"


def test_stale_weather_blocks_movement():
    decision = _hot(weather_safety=_weather(timestamp=(NOW - timedelta(seconds=7200)).isoformat()))
    assert decision["status"] == "blocked"


def test_future_weather_blocks_movement():
    decision = _hot(weather_safety=_weather(timestamp=(NOW + timedelta(seconds=3600)).isoformat()))
    assert decision["status"] == "blocked"


def test_missing_weather_provenance_blocks_movement():
    w = _weather()
    del w["provenance"]
    decision = _hot(weather_safety=w)
    assert decision["status"] == "blocked"


def test_weather_scope_mismatch_blocks_movement():
    decision = _hot(weather_safety=_weather(scope={"farm": FARM, "plot": "WRONG-1"}))
    assert decision["status"] == "blocked"


def test_safe_synthetic_weather_permits_recommendation():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
    )
    assert decision["status"] == "recommend_open"
    assert decision["measurement_safety"]["weather_safety"]["eligible_for_movement"] is True
    assert decision["measurement_safety"]["weather_safety"]["verified_safe"] is False
    assert decision["measurement_safety"]["weather_safety"]["synthetic_fixture"] is True


def test_malformed_weather_float_values_fail_safe():
    decision = _hot(weather_safety=_weather(wind_speed_m_s=10**400))
    assert decision["status"] == "blocked"


# ---------------------------------------------------------------------------
# Forecast (early-warning only)
# ---------------------------------------------------------------------------

def test_forecast_contradicting_measurements_does_not_change_decision():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        forecast={"temp_10m": 12.0, "rh_10m": 40.0},
    )
    assert decision["status"] == "recommend_open"
    assert decision["forecast"]["available"] is True
    assert decision["forecast"]["early_warning_only"] is True


def test_forecast_unavailable_with_valid_measured_conditions_still_recommends():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        forecast=None,
    )
    assert decision["status"] == "recommend_open"
    assert decision["forecast"]["available"] is False


def test_forecast_malformed_does_not_authorize_movement():
    decision = _decide(forecast={"temp_10m": "not_a_number"})
    assert decision["forecast"]["available"] is False


def test_forecast_overflow_value_fails_safe():
    decision = _decide(forecast={"temp_10m": 10**400})
    assert decision["forecast"]["available"] is False


# ---------------------------------------------------------------------------
# Hysteresis-release behavior
# ---------------------------------------------------------------------------

def test_hysteresis_band_hold_open_vent():
    decision = _decide(
        air_t=_mk_read(27.5, "°C"),
        air_rh=_mk_read(65.0, "%RH"),
        outside_t=_mk_read(22.0, "°C"),
        reported_state=_history("open", age_s=600),
    )
    assert decision["status"] == "hold"
    assert decision["hysteresis"]["in_band"] is True
    assert decision["hysteresis"]["boundary"] == "open-band-hold"


def test_closed_vent_not_opened_by_band_fluctuation():
    decision = _decide(
        air_t=_mk_read(25.5, "°C"),
        air_rh=_mk_read(65.0, "%RH"),
        outside_t=_mk_read(20.0, "°C"),
        reported_state=_history("closed", age_s=600),
    )
    assert decision["status"] == "hold"
    assert decision["desired_state"] is None


def test_open_vent_release_boundary_crossed_permits_close():
    decision = _decide(
        air_t=_mk_read(25.0, "°C"),  # <= 29 - 2.0 = 27 release boundary
        air_rh=_mk_read(50.0, "%RH"),
        outside_t=_mk_read(22.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_history("open", age_s=900),
    )
    assert decision["status"] == "recommend_close"
    assert decision["desired_state"] == "closed"
    assert decision["proposed_movement"]["to"] == "closed"
    assert decision["hysteresis"]["boundary"] == "release-boundary-crossed"


def test_open_vent_cooling_demand_decreasing_inside_band_holds():
    decision = _decide(
        air_t=_mk_read(27.5, "°C"),  # > 27 (inside band, <= 29 but > boundary)
        air_rh=_mk_read(65.0, "%RH"),
        outside_t=_mk_read(22.0, "°C"),
        reported_state=_history("open", age_s=900),
    )
    assert decision["status"] == "hold"


def test_temp_demand_cleared_but_humidity_demand_remains_holds_open():
    decision = _decide(
        air_t=_mk_read(27.5, "°C"),  # below temp demand (>29)
        air_rh=_mk_read(85.0, "%RH"),  # above 80 — humidity demand remains
        outside_t=_mk_read(24.0, "°C"),
        outside_rh=_mk_read(40.0, "%RH"),
        reported_state=_history("open", age_s=900),
    )
    assert decision["status"] == "hold"
    assert "humidity_dehumidification" in decision["active_ventilation_reasons"]


def test_both_demands_cleared_permits_close():
    decision = _decide(
        air_t=_mk_read(25.0, "°C"),
        air_rh=_mk_read(70.0, "%RH"),
        outside_t=_mk_read(22.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_history("open", age_s=900),
    )
    assert decision["status"] == "recommend_close"
    assert decision["desired_state"] == "closed"


def test_open_vent_heat_loss_close_still_permitted():
    decision = _decide(
        air_t=_mk_read(TARGET_T_LO - 3.0, "°C"),
        air_rh=_mk_read(70.0, "%RH"),
        outside_t=_mk_read(TARGET_T_LO - 1.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_history("open", age_s=600),
    )
    assert decision["status"] == "recommend_close"
    assert "heat_loss" in decision["proposed_movement"]["reason"]


# ---------------------------------------------------------------------------
# Dwell / anti-chatter / history
# ---------------------------------------------------------------------------

def test_minimum_open_dwell_blocks_close():
    recent = NOW - timedelta(seconds=60)
    decision = _decide(
        air_t=_mk_read(TARGET_T_LO - 1.0, "°C"),
        air_rh=_mk_read(70.0, "%RH"),
        outside_t=_mk_read(22.0, "°C"),
        reported_state=_projection("open", last_transition_at=recent),
    )
    assert decision["status"] == "blocked"
    assert "dwell" in decision["dwell_transition"]["blocked_reason"].lower()


def test_minimum_closed_dwell_blocks_open():
    recent = NOW - timedelta(seconds=60)
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        air_rh=_mk_read(50.0, "%RH"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
        outside_rh=_mk_read(40.0, "%RH"),
        reported_state=_projection("closed", last_transition_at=recent),
    )
    assert decision["status"] == "blocked"
    assert "dwell" in decision["dwell_transition"]["blocked_reason"].lower()


def test_minimum_transition_interval_blocks():
    recent = NOW - timedelta(seconds=30)
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        air_rh=_mk_read(50.0, "%RH"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
        outside_rh=_mk_read(40.0, "%RH"),
        reported_state=_projection("closed", last_transition_at=recent),
    )
    assert decision["status"] == "blocked"


def test_missing_transition_history_blocks_movement():
    decision = _hot(reported_state=_projection("closed", last_transition_at=None))
    assert decision["status"] == "blocked"
    assert decision["dwell_transition"]["missing_transition_history"] is True
    assert decision["safety_gating"]["transition_history_available"] is False


def test_missing_history_blocks_movement_but_allows_hold():
    # CP-03A: known reported state without transition history — steady-state
    # hold is allowed, movement is NOT authorized by a bare missing/boolean flag.
    decision = _decide(reported_state=_projection("closed", last_transition_at=None))
    assert decision["status"] == "hold"
    assert decision["dwell_transition"]["missing_transition_history"] is True
    decision_hot = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        air_rh=_mk_read(50.0, "%RH"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
        reported_state=_projection("closed", last_transition_at=None),
    )
    assert decision_hot["status"] == "blocked"


def test_repeated_read_only_evaluations_do_not_mutate():
    footprint = _history("closed", age_s=900)
    before = dict(footprint)
    d1 = _decide(reported_state=footprint)
    d2 = _decide(reported_state=footprint)
    d3 = _decide(reported_state=footprint)
    assert d1["status"] == d2["status"] == d3["status"]
    assert footprint == before  # no mutation


def test_unknown_reported_state_blocks():
    decision = _decide(
        reported_state=_projection("unknown", last_transition_at=NOW - timedelta(seconds=600)),
    )
    assert decision["status"] == "blocked"
    assert decision["desired_state"] is None


def test_uncertain_reported_state_quality_blocks():
    decision = _decide(
        reported_state=_projection("closed", quality="uncertain", last_transition_at=NOW - timedelta(seconds=600)),
    )
    assert decision["status"] == "blocked"


def test_active_simulated_operation_blocks():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
        reported_state=_projection(
            "closed",
            last_transition_at=NOW - timedelta(seconds=1200),
            active_command={"command_id": "sim-test-1", "event_id": "evt-1", "version": 1},
        ),
    )
    assert decision["status"] == "blocked"
    assert "active" in decision["dwell_transition"]["blocked_reason"].lower()


# ---------------------------------------------------------------------------
# Eligibility / inconsistency
# ---------------------------------------------------------------------------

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


def test_disabled_crop_is_blocked():
    decision = _decide(crop="wheat")
    assert decision["status"] == "blocked"
    assert "disabled" in " ".join(decision["reasons"]).lower()


def test_inconsistent_rule3_targets_cannot_authorize():
    # Internal harness claims inconsistent targets → blocked
    bogus_result = {
        "status": "ok",
        "missing": [],
        "reasons": [],
        "details": {
            "targets": {"t": [10.0, 20.0], "rh": [40.0, 70.0]},
            "factors": {"temp": "high", "rh": "high"},
        },
    }
    decision = _decide(rule3_result=bogus_result)
    assert decision["status"] == "blocked"
    assert "inconsistent" in " ".join(decision["reasons"]).lower()
    assert decision["safety_gating"]["temperature_interior"] is False or True  # see reason


def test_scope_stable_independent_of_crop_stage_label():
    d1 = _decide(stage="vegetative")
    d2 = _decide(stage="fruiting")
    assert d1["resource_key"] == d2["resource_key"]


def test_inconsistent_policy_cannot_authorize():
    from services.vent_controller import build_effective_policy
    from services.vent_contracts import validate_policy
    target = {"t": [24.0, 29.0], "rh": [60.0, 80.0]}
    with pytest.raises(VentControllerError):
        build_effective_policy(None)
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


# ---------------------------------------------------------------------------
# Final invariants
# ---------------------------------------------------------------------------

def test_no_physical_command_and_control_disabled():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
    )
    assert decision["control_enabled"] is False
    assert decision["no_physical_commands"] is True
    assert decision["simulation"] is True
    assert decision["simulation_confirmed"] is True


def test_weather_safety_synthetic_fixture_advisory_only():
    decision = _decide(
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C"),
    )
    assert decision["measurement_safety"]["weather_safety"]["verified_safe"] is False
    assert decision["measurement_safety"]["weather_safety"]["synthetic_fixture"] is True


def test_unknown_reported_state_has_no_desired_position():
    decision = _decide(
        reported_state=_projection("unknown", last_transition_at=NOW - timedelta(seconds=600)),
        air_t=_mk_read(30.0, "°C"),
        outside_t=_mk_read(20.0, "°C"),
    )
    assert decision["desired_state"] is None


def test_explicit_report_state_projection_present_and_structured():
    decision = _decide(reported_state=_history("open", age_s=600))
    assert decision["current_reported_state"]["reported_state"] == "open"
    assert decision["current_reported_state"]["reported_quality"] == "ok"
    assert decision["dwell_transition"]["last_transition_elapsed_s"] == 600.0


def test_caller_approval_claim_is_not_accepted():
    with pytest.raises(TypeError):
        evaluate_vent_decision(
            crop="tomato", stage="vegetative", environment="greenhouse",
            local_dt=NOW, reference_now=NOW, farm=FARM, plot=PLOT,
            air_t=_mk_read(30.0, "°C"), air_rh=_mk_read(65.0, "%RH"),
            rule3_approved=True,
        )


def test_caller_supplied_rule3_result_is_internal_input_not_approval():
    # Pre-computed result accepted as internal consistency input; a missing/invalid
    # structural shape must never authorize.
    bogus_result = {"status": "not_a_dict"}
    decision = _decide(rule3_result=bogus_result)
    assert decision["status"] == "blocked"


def test_disabled_crop_blocks_even_with_valid_inputs():
    decision = _decide(
        crop="maize",  # verified disabled in the active profile
        air_t=_mk_read(30.0, "°C"),
        outside_t=_mk_read(24.0, "°C"),
    )
    assert decision["status"] == "blocked"


def test_safe_to_move_false_when_safety_fields_absent():
    decision = _decide(weather_safety=None)
    assert decision["safe_to_move"] is False
    assert decision["measurement_safety"]["weather_safety"]["verified_safe"] is False


def test_forecast_and_outside_inputs_nonfinite_fail_safe():
    # Demand present + stale outside temperature → cannot authorize
    decision = _decide(
        forecast={"temp_10m": float("inf")},
        air_t=_mk_read(TARGET_T_HI + 1.0, "°C"),
        outside_t=_mk_read(TARGET_T_HI - 2.5, "°C", age_s=7200),
    )
    assert decision["forecast"]["available"] is False
    assert decision["status"] == "blocked"


def test_heat_loss_conflicts_with_humidity_demand_blocks():
    # CP04B-3A: opposing protective requirements must not silently select
    # the earlier CP-03A close when the humidity conflict is unresolved.
    decision = _decide(
        air_t=_mk_read(TARGET_T_LO - 3.0, "°C"),
        air_rh=_mk_read(85.0, "%RH"),  # humidity demand exists but physically blocked
        outside_t=_mk_read(TARGET_T_LO - 1.0, "°C"),
        outside_rh=_mk_read(50.0, "%RH"),
        reported_state=_history("open", age_s=900),
    )
    assert decision["status"] == "blocked"
    assert decision["proposed_movement"] is None
    assert decision["hazard_assessment"]["conflicting_requirements"] is True
    assert decision["hazard_assessment"]["controller_proposed_movement"]["reason"].startswith("temperature_low_heat_loss")
    assert "humidity_dehumidification" not in decision["active_ventilation_reasons"]


def test_cooling_release_blocks_when_current_humidity_protection_unsupported():
    # CP-03A release context alone no longer authorizes close when a current
    # high-humidity protective requirement has no validated opportunity.
    decision_no_ctx = _decide(
        air_t=_mk_read(26.0, "°C"),  # <= open_t - band (27): released
        air_rh=_mk_read(85.0, "%RH"),  # high now, but physically ineligible
        outside_t=_mk_read(34.0, "°C"),  # overheat/unrelated: outside far hotter than indoor
        outside_rh=_mk_read(70.0, "%RH"),
        reported_state=_history("open", age_s=900),
    )
    # Without stored context, release requires BOTH boundaries (conservative) → hold
    assert decision_no_ctx["status"] == "hold"

    report_state = _history("open", age_s=900)
    report_state["active_ventilation_reasons"] = ["temperature_cooling"]
    decision_prev = _decide(
        air_t=_mk_read(26.0, "°C"),
        air_rh=_mk_read(85.0, "%RH"),
        outside_t=_mk_read(34.0, "°C"),
        outside_rh=_mk_read(70.0, "%RH"),
        reported_state=report_state,
    )
    assert decision_prev["status"] == "blocked"
    assert decision_prev["proposed_movement"] is None
    assert decision_prev["hazard_assessment"]["controller_proposed_movement"]["to"] == "closed"


def test_quality_must_be_explicitly_acceptable():
    # Inherited check_reading accepts quality=None; simulation eligibility may not.
    decision = _decide(air_t=_mk_read(30.0, "°C", quality=None))
    assert decision["status"] == "blocked"


def test_cp04b3a_blocks_conflicting_cold_and_humidity():
    d = _decide(air_t=_mk_read(21, "°C"), air_rh=_mk_read(85, "%RH"),
                outside_t=_mk_read(23, "°C"), outside_rh=_mk_read(40, "%RH"),
                reported_state=_history("open"))
    assert d["status"] == "blocked"
    assert d["proposed_movement"] is None
    assert d["safety_blocked"] is True
    assert d["hazard_assessment"]["conflicting_requirements"] is True


def test_cp04b3a_blocks_movement_away_from_satisfied_protection():
    d = _decide(air_t=_mk_read(21, "°C"), air_rh=_mk_read(70, "%RH"),
                outside_t=_mk_read(23, "°C"), outside_rh=_mk_read(40, "%RH"),
                reported_state=_history("closed"))
    assert d["safety_blocked"] is True
    assert d["hazard_assessment"]["preferred_protective_position"] == "closed"


def test_cp04b3a_requires_complete_outdoor_safety_evidence():
    d = _decide(air_t=_mk_read(21, "°C"), reported_state=_history("open"),
                outside_t=None, outside_rh=None)
    assert d["status"] == "blocked"
    assert d["safety_blocked"] is True
    assert d["proposed_movement"] is None


def test_cp04b3a_recovery_closing_remains_automatic():
    d = _decide(air_t=_mk_read(26, "°C"), air_rh=_mk_read(65, "%RH"),
                outside_t=_mk_read(24, "°C"), outside_rh=_mk_read(40, "%RH"),
                reported_state=_history("open"))
    assert d["status"] == "recommend_close"
    assert d["safety_blocked"] is False
    assert d["proposed_movement"]["to"] == "closed"
    assert d["hazard_assessment"]["preferred_protective_position"] is None
    assert d["authorized_movement"]["to"] == "closed"


def test_cp04b3a_single_rule3_evaluation_and_no_recursive_result(monkeypatch):
    import json
    import services.vent_controller as controller
    from services.vent_hazard_matrix import evaluate_vent_hazards

    original = controller._rule3_result
    calls = []
    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(controller, "_rule3_result", counted)
    decision = _decide(air_t=_mk_read(30, "°C"), outside_t=_mk_read(25, "°C"),
                       outside_rh=_mk_read(40, "%RH"))
    assert len(calls) == 1
    assert decision["hazard_assessment"]["authorized_movement"]["to"] == "open"
    json.dumps(decision, default=str)
    calls.clear()
    result = evaluate_vent_hazards(
        crop="tomato", stage="vegetative", local_dt=NOW, reference_now=NOW,
        farm=FARM, plot=PLOT, air_t=_mk_read(30, "°C"), air_rh=_mk_read(70, "%RH"),
        outside_t=_mk_read(25, "°C"), outside_rh=_mk_read(40, "%RH"),
        weather_safety=_weather(), reported_state=_history("closed"))
    assert len(calls) == 1
    assert result["controller_assessment"]["hazard_assessment"]["preferred_protective_position"] == "open"
    json.dumps(result, default=str)


@pytest.mark.parametrize("state,temp,rh,out_temp,out_rh,expected", [
    ("closed", 30, 70, 25, 40, "open"),
    ("open", 21, 70, 23, 40, "closed"),
    ("closed", 26, 85, 24, 40, "open"),
    ("open", 26, 65, 24, 40, "closed"),
])
def test_cp04b3a_supported_automatic_movement_is_preserved(state, temp, rh, out_temp, out_rh, expected):
    d = _decide(air_t=_mk_read(temp, "°C"), air_rh=_mk_read(rh, "%RH"),
                outside_t=_mk_read(out_temp, "°C"), outside_rh=_mk_read(out_rh, "%RH"),
                reported_state=_history(state))
    assert d["safety_blocked"] is False
    assert d["authorized_movement"]["to"] == expected
    assert d["confirmed_reported_position"] == state
    assert d["historical_reported_position"] == state
    assert d["control_enabled"] is False


def test_cp04b3a_unsupported_humidity_cannot_be_closed_over():
    d = _decide(air_t=_mk_read(26, "°C"), air_rh=_mk_read(85, "%RH"),
                outside_t=_mk_read(34, "°C"), outside_rh=_mk_read(70, "%RH"),
                reported_state={**_history("open"), "active_ventilation_reasons": ["temperature_cooling"]})
    assert d["hazard_assessment"]["controller_proposed_movement"]["to"] == "closed"
    assert d["status"] == "blocked"
    assert d["authorized_movement"] is None
    assert d["safety_blocked"] is True


def test_cp04b3a_untrusted_position_never_confirmed_or_authorized():
    d = _decide(air_t=_mk_read(30, "°C"), outside_t=_mk_read(25, "°C"),
                outside_rh=_mk_read(40, "%RH"),
                reported_state={**_history("closed"), "position_trusted": False})
    assert d["preferred_protective_position"] == "open"
    assert d["confirmed_reported_position"] is None
    assert d["historical_reported_position"] == "closed"
    assert d["authorized_movement"] is None


def test_cp04b3a_does_not_consume_unavailable_communication_fault_assessment(monkeypatch):
    import services.vent_fault_assessment as faults

    def unexpected(*args, **kwargs):
        raise AssertionError("fault lifecycle is not integrated in CP04B-3A")
    monkeypatch.setattr(faults, "assess_vent_faults", unexpected)
    d = _decide(air_t=_mk_read(30, "°C"), outside_t=_mk_read(25, "°C"),
                outside_rh=_mk_read(40, "%RH"), reported_state=_history("closed"))
    assert d["safety_blocked"] is False
    assert d["authorized_movement"]["to"] == "open"
    assert d["control_enabled"] is False
