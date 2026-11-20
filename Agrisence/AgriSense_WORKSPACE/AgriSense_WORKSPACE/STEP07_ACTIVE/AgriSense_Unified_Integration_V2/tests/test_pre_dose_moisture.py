
from datetime import datetime, timedelta

from rules.common import Reading
import rules.rule4_dynamic as rule4


def main():
    now = datetime.now().astimezone()

    # Test-only threshold; not a production calibration.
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

    original_threshold_profile = rule4._threshold_profile

    # The previous irrigation dose happened 2 minutes ago.
    last_dose_time = now - timedelta(minutes=2)

    # This moisture reading happened 3 minutes ago:
    # therefore, it is BEFORE the irrigation dose.
    moisture_time = now - timedelta(minutes=3)

    moisture = Reading(
        30,
        "%VWC",
        timestamp=moisture_time,
        method="capacitive_calibrated",
    )

    water_level = Reading(
        80,
        "%",
        timestamp=now,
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

    state = {
        "daily_used_ml": 100,
        "cycle_used_ml": 100,
        "irrigating": True,
        "last_dose_time": last_dose_time,
        "last_dose_ml": 100,
        "prev_moisture_vwc_pct": 28,
    }

    try:
        rule4._threshold_profile = lambda *args: (
            "TEST_ONLY",
            threshold,
        )

        result = rule4.greenhouse_irrigation_decision(
            crop="tomato",
            stage="vegetative",
            medium="peat_perlite",
            moisture=moisture,
            water_level=water_level,
            dose=dose,
            state=state,
            method="capacitive_calibrated",
            now=now,
            tank_unit="%",
            actual_flow_ml=100,
            flow_tolerance_pct=15,
            require_flow_feedback=True,
        )

        assert result.details["decision"] == "blocked_sensor"
        assert result.details["pump_on"] is False
        assert result.details["irrigating_next"] is False

        print("Moisture timestamp:", moisture_time.isoformat())
        print("Last dose timestamp:", last_dose_time.isoformat())
        print("Reading happened before dose:", moisture_time < last_dose_time)
        print("Decision:", result.details.get("decision"))
        print("Flow feedback:", result.details.get("flow_feedback"))
        print("Pump on:", result.details.get("pump_on", False))
        print("Status:", result.status)
        print("Reasons:", result.reasons)

    finally:
        rule4._threshold_profile = original_threshold_profile


if __name__ == "__main__":
    main()
