"""Automated regression tests for greenhouse irrigation volume limits."""
from datetime import datetime

import pytest

from rules.common import Reading
import rules.rule4_dynamic as rule4


@pytest.fixture
def irrigation_case(monkeypatch):
    now = datetime.now().astimezone()
    threshold = {
        "media": "peat_perlite",
        "method": "capacitive_calibrated",
        "unit": "%VWC",
        "start": 35,
        "target": 45,
        "stop": 55,
        "status": "verified",
        "verified": True,
    }
    monkeypatch.setattr(
        rule4, "_threshold_profile", lambda *args: ("TEST_ONLY", threshold)
    )
    dose = {
        "dose_ml": 100,
        "wait_s": 60,
        "max_cycle_ml": 1000,
        "max_daily_ml": 5000,
        "max_run_s": 120,
        "flow_ml_per_min": 100,
        "min_response_pct": 0.5,
    }
    moisture = Reading(30, "%VWC", timestamp=now, method="capacitive_calibrated")
    water_level = Reading(80, "%", timestamp=now)
    return now, dose, moisture, water_level


@pytest.mark.parametrize(
    "daily_used,cycle_used,expected_decision,expected_dose",
    [
        (5000, 100, "limit_reached", None),
        (100, 1000, "limit_reached", None),
        (4990, 100, "irrigate_recommended", 10.0),
        (100, 950, "irrigate_recommended", 50.0),
        (100, 100, "irrigate_recommended", 100.0),
    ],
    ids=["daily-limit", "cycle-limit", "near-daily-limit", "near-cycle-limit", "normal-limits"],
)
def test_daily_and_cycle_volume_limits(
    irrigation_case, daily_used, cycle_used, expected_decision, expected_dose
):
    now, dose, moisture, water_level = irrigation_case
    result = rule4.greenhouse_irrigation_decision(
        crop="tomato",
        stage="vegetative",
        medium="peat_perlite",
        moisture=moisture,
        water_level=water_level,
        dose=dose,
        state={
            "daily_used_ml": daily_used,
            "cycle_used_ml": cycle_used,
            "irrigating": False,
        },
        method="capacitive_calibrated",
        now=now,
        tank_unit="%",
    )

    assert result.details.get("decision") == expected_decision
    assert result.details.get("pump_on", False) is False
    if expected_dose is None:
        assert "dose_ml" not in result.details
    else:
        assert result.details.get("dose_ml") == pytest.approx(expected_dose)
