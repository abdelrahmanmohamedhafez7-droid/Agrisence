"""UX-R1.1-A: the simulated Rule 4 explanation must agree with its own decision.

The decision, its numbers and its guards are not under test here: they are asserted only so
that a wording change cannot move them. Whether a cycle is already running always comes from
the persisted state, never from the moisture value.
"""
from datetime import datetime, timedelta, timezone

import pytest

from rules.common import Reading
from services.rule4_simulation import load_simulation_thresholds, simulation_irrigation_decision

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
DOSE = {"dose_ml": 150.0, "max_daily_ml": 5000.0, "max_cycle_ml": 1000.0, "max_run_s": 300.0,
        "flow_ml_per_min": 105.0, "wait_s": 300.0, "min_response_pct": 0.5}
AFTER_A_DOSE = {"cycle_active": True, "last_dose_time": NOW - timedelta(hours=1),
                "last_dose_ml": 150.0, "prev_moisture_vwc_pct": 20.0}


def ask(vwc, dose=None, moisture=True, tank=80.0, **state):
    current = {"daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False,
               "daily_date": NOW.date().isoformat(), **state}
    return simulation_irrigation_decision(
        "tomato", "vegetative", "mineral_soil",
        Reading(vwc, "%VWC", NOW - timedelta(seconds=1), "capacitive_calibrated") if moisture else None,
        None, {**DOSE, **(dose or {})}, current, method="capacitive_calibrated", now=NOW,
        simulation_profiles=load_simulation_thresholds(), environment="greenhouse",
        water_source={"type": "tank", "tank": {"level_pct": {
            "value": tank, "unit": "%", "timestamp": NOW.isoformat(), "quality": "ok"}}})


def said(result):
    return " ".join(r for r in result.reasons if not r.startswith("Software-only simulation"))


def test_the_profile_under_test_is_30_40_50():
    assert ask(36).details["thresholds_pct_vwc"] == {"start": 30, "target": 40, "stop": 50}


@pytest.mark.parametrize("vwc", [0, 12.4, 29.9])
def test_below_start_says_below_start(vwc):
    result = ask(vwc)
    assert result.details["decision"] == "irrigate_recommended"
    assert f"Moisture {float(vwc)}% VWC is below start threshold 30.0%" in said(result)
    assert "already" not in said(result)


@pytest.mark.parametrize("vwc", [30, 30.0001, 36, 39.9])
def test_idle_from_start_up_to_target_does_not_start(vwc):
    result = ask(vwc)
    assert result.details["decision"] == "no_action"
    assert "at or above the start threshold 30.0%" in said(result)
    assert "is above the start threshold" not in said(result)      # untrue at exactly 30
    assert "below" not in said(result).split(";")[0]


@pytest.mark.parametrize("state", [{"irrigating": True, "cycle_active": True}, AFTER_A_DOSE])
@pytest.mark.parametrize("vwc", [30, 36, 39.9])
def test_an_open_cycle_may_continue_to_the_target(state, vwc):
    result = ask(vwc, **state)
    assert result.details["decision"] == "irrigate_recommended"
    assert result.details["dose_ml"] == 150.0
    assert "is below start threshold" not in said(result)
    assert "already open" in said(result) and "below the target 40.0%" in said(result)
    assert "150.0 ml" in said(result) and "safety checks" in said(result)


def test_an_open_cycle_below_start_keeps_the_plain_reason():
    result = ask(24, **AFTER_A_DOSE)
    assert result.details["decision"] == "irrigate_recommended"
    assert "24.0% VWC is below start threshold 30.0%" in said(result)


@pytest.mark.parametrize("vwc", [40, 45, 49.9])
def test_target_stops_an_open_cycle(vwc):
    for state in ({"irrigating": True, "cycle_active": True}, AFTER_A_DOSE):
        result = ask(vwc, **state)
        assert result.details["decision"] == "target_reached"
        assert "stop the irrigation cycle" in said(result)


@pytest.mark.parametrize("vwc", [40, 45, 49.9])
def test_target_without_a_cycle_does_not_tell_the_reader_to_stop_one(vwc):
    result = ask(vwc)
    assert result.details["decision"] == "target_reached"
    assert "stop the irrigation cycle" not in said(result)
    assert "at or above the target 40.0%" in said(result) and "no irrigation is needed" in said(result)


@pytest.mark.parametrize("vwc", [50, 77, 100])
@pytest.mark.parametrize("state", [{}, {"irrigating": True, "cycle_active": True}])
def test_ceiling(vwc, state):
    result = ask(vwc, **state)
    assert result.details["decision"] == "stop_target_reached"
    assert f"{float(vwc)}% VWC, at/above stop threshold 50.0%" in said(result)


@pytest.mark.parametrize("vwc,decision,phrase", [
    (29.96, "irrigate_recommended", "29.96% VWC is below start threshold 30.0%"),
    (39.96, "no_action", "39.96% VWC, at or above the start threshold 30.0%"),
    (49.96, "target_reached", "49.96% VWC, at or above the target 40.0%")])
def test_rounding_never_contradicts_the_comparison(vwc, decision, phrase):
    result = ask(vwc)
    assert result.details["decision"] == decision
    assert phrase in said(result)


def test_guards_still_speak_first():
    waiting = ask(36, cycle_active=True, last_dose_time=NOW - timedelta(seconds=100),
                  last_dose_ml=150.0, prev_moisture_vwc_pct=20.0)
    assert waiting.details["decision"] == "waiting" and waiting.details["wait_remaining_s"] == 200.0
    spent = ask(20, cycle_active=True, cycle_used_ml=1000.0)
    assert spent.details["decision"] == "limit_reached" and "limit has been reached" in said(spent)
    reduced = ask(20, dose={"max_run_s": 20.0})
    assert reduced.details["dose_ml"] == 35.0 and "35.0 ml" in said(reduced)
    missing = ask(20, moisture=False)
    assert missing.details["decision"] == "blocked_sensor" and "missing" in said(missing)
    no_rise = ask(20.3, **AFTER_A_DOSE)
    assert no_rise.details["decision"] == "flow_fault"
    dry_tank = ask(20, tank=2.0)
    assert dry_tank.details["decision"] == "blocked_tank"


def test_no_result_commands_a_pump():
    for vwc in (0, 30, 36, 40, 50):
        for state in ({}, {"irrigating": True, "cycle_active": True}, AFTER_A_DOSE):
            result = ask(vwc, **state)
            assert result.details.get("pump_on") is False
            assert result.details["approval_status"]
