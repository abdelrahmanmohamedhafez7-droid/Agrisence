"""CP04B-1: real Rule 3/controller evidence, no physical actuation."""
from datetime import timedelta

import pytest

from services.vent_hazard_matrix import evaluate_vent_hazards
from test_m3_e_vent_controller import FARM, PLOT, NOW, _mk_read, _weather, _history


def _case(*, temp=26, rh=70, outside_temp=24, outside_rh=40,
          state="closed", weather=None, **overrides):
    kwargs = {
        "crop": "tomato", "stage": "vegetative", "local_dt": NOW,
        "reference_now": NOW, "farm": FARM, "plot": PLOT, "window": "a",
        "air_t": _mk_read(temp, "°C"), "air_rh": _mk_read(rh, "%RH"),
        "outside_t": _mk_read(outside_temp, "°C"),
        "outside_rh": _mk_read(outside_rh, "%RH"),
        "reported_state": _history(state),
        "weather_safety": _weather() if weather is None else weather,
    }
    kwargs.update(overrides)
    return evaluate_vent_hazards(**kwargs)


@pytest.mark.parametrize("kwargs, status, preferred, movement, hazards", [
    ({"temp": 30}, "movement_proposed", "open", "open", {"excessive_heat"}),
    ({"temp": 21, "state": "open"}, "movement_proposed", "closed", "closed", {"excessive_cold"}),
    ({"rh": 85}, "movement_proposed", "open", "open", {"high_humidity"}),
    ({"temp": 30, "rh": 85}, "movement_proposed", "open", "open", {"excessive_heat", "high_humidity"}),
    ({"temp": 21, "rh": 85, "state": "open"}, "blocked", None, None, {"excessive_cold", "high_humidity"}),
    ({"temp": 21, "rh": 85, "state": "closed"}, "blocked", None, None, {"excessive_cold", "high_humidity"}),
    ({"temp": 30, "outside_temp": 40}, "blocked", None, None, {"excessive_heat"}),
    ({"rh": 85, "outside_temp": 34, "outside_rh": 95}, "blocked", None, None, {"high_humidity"}),
    ({"temp": 30, "rh": 85, "outside_temp": 28.5, "outside_rh": 100}, "blocked", None, None, {"excessive_heat", "high_humidity"}),
    ({"temp": 21, "state": "closed"}, "already_satisfied", "closed", None, {"excessive_cold"}),
    ({"temp": 30, "state": "open"}, "already_satisfied", "open", None, {"excessive_heat"}),
    ({}, "no_protective_movement", None, None, set()),
])
def test_hazard_matrix_scenarios(kwargs, status, preferred, movement, hazards):
    result = _case(**kwargs)
    assert result["status"] == status
    assert result["preferred_protective_position"] == preferred
    assert (result["authorized_movement"] or {}).get("to") == movement
    assert {r["hazard"] for r in result["protective_requirements"]} == hazards
    assert result["confirmed_reported_position"] == kwargs.get("state", "closed")
    assert result["control_enabled"] is False
    assert result["hardware_actuated"] is False
    assert result["simulation_only"] is True
    assert result["controller_assessment"]["rule3_assessment"] == "frozen_registry_rule3"
    if hazards == {"excessive_cold", "high_humidity"}:
        assert result["conflicting_requirements"] is True
        # Existing controller may recommend closing, but the matrix refuses
        # to settle an unsupported conflict in either position.
        if kwargs["state"] == "open":
            assert result["controller_proposed_movement"]["to"] == "closed"
            assert result["controller_assessment"]["desired_state"] is None


@pytest.mark.parametrize("temp,state", [(30, "closed"), (21, "open")])
@pytest.mark.parametrize("weather,expected", [
    (_weather(hazard_state="adverse"), "adverse"),
    (_weather(hazard_state="unknown"), "unknown"),
    (_weather(timestamp=(NOW - timedelta(hours=2)).isoformat()), "unknown"),
    (_weather(hazard_state="adverse", timestamp=(NOW - timedelta(hours=2)).isoformat()), "unknown"),
    (_weather(quality="invalid"), "unknown"),
    (_weather(scope={"farm": "foreign", "plot": PLOT}), "unknown"),
    ({}, "unknown"),
])
def test_weather_never_assumes_a_safe_direction(temp, state, weather, expected):
    result = _case(temp=temp, state=state, weather=weather)
    assert result["weather_state"] == expected
    assert result["status"] == "blocked"
    assert result["authorized_movement"] is None
    assert result["preferred_protective_position"] == ("open" if temp == 30 else "closed")
    assert result["confirmed_reported_position"] == state


@pytest.mark.parametrize("changes", [
    {"air_t": None},
    {"air_rh": None},
    {"air_t": _mk_read(30, "°C", age_s=601)},
    {"air_rh": _mk_read(70, "%RH", quality="invalid")},
    {"air_t": _mk_read(float("nan"), "°C")},
    {"air_t": _mk_read(10**400, "°C")},
    {"air_rh": _mk_read(70, "%RH", now=NOW + timedelta(seconds=1))},
    {"outside_t": None},
    {"outside_rh": None},
    {"outside_t": _mk_read(24, "°C", age_s=1801)},
    {"outside_rh": _mk_read(40, "%RH", quality="invalid")},
    {"outside_t": _mk_read(24, "%RH")},
    {"weather_safety": None},
])
@pytest.mark.parametrize("temp,state", [(30, "closed"), (21, "open")])
def test_missing_invalid_or_stale_safety_evidence_blocks(changes, temp, state):
    result = _case(temp=temp, state=state, **changes)
    assert result["status"] == "blocked"
    assert result["authorized_movement"] is None
    assert result["reasons"]


def test_untrusted_position_stays_historical_not_confirmed():
    projection = _history("closed")
    projection.update(position_trusted=False, awaiting_reconciliation=True,
                      last_confirmed_reported_state="closed")
    result = _case(temp=30, reported_state=projection)
    assert result["status"] == "blocked"
    assert result["authorized_movement"] is None
    assert result["confirmed_reported_position"] is None
    assert result["historical_reported_position"] == "closed"


def test_early_controller_refusal_never_authorizes():
    result = _case(temp=30, crop="unsupported-crop")
    assert result["status"] == "blocked"
    assert result["authorized_movement"] is None
    assert result["preferred_protective_position"] is None
    assert result["controller_assessment"]["safety_blocked"] is None


def test_dwell_block_does_not_erase_preference_or_confirm_movement():
    result = _case(temp=30, reported_state=_history("closed", age_s=1))
    assert result["status"] == "blocked"
    assert result["preferred_protective_position"] == "open"
    assert result["authorized_movement"] is None
    assert result["confirmed_reported_position"] == "closed"


def test_missing_outdoor_readings_narrows_existing_controller_close():
    result = _case(temp=21, state="open", outside_t=None, outside_rh=None)
    assert result["controller_proposed_movement"]["to"] == "closed"
    assert result["controller_assessment"]["status"] == "blocked"
    assert result["status"] == "blocked"
    assert result["authorized_movement"] is None
    assert result["confirmed_reported_position"] == "open"


def test_rule3_exact_upper_temperature_target_is_not_excessive_heat():
    result = _case(temp=29)
    assert result["controller_assessment"]["rule3_factors"]["temp"] == "ok"
    assert result["protective_requirements"] == []
    assert result["authorized_movement"] is None
