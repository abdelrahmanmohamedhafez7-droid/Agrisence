
from datetime import datetime, timedelta

from rules.common import Reading
import rules.rule4_dynamic as rule4


def main():
    now = datetime.now().astimezone()

    # Temporary test-only threshold. Not a production calibration.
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

    dose = {
        "dose_ml": 100,
        "wait_s": 60,
        "max_cycle_ml": 1000,
        "max_daily_ml": 5000,
        "max_run_s": 120,
        "flow_ml_per_min": 100,
        "min_response_pct": 0.5,
    }

    moisture = Reading(
        30,
        "%VWC",
        timestamp=now,
        method="capacitive_calibrated",
    )

    tests = [
        ("Exact flow", 100),
        ("Low flow", 80),
        ("High flow", 120),
        ("Missing flow", None),
    ]

    try:
        rule4._threshold_profile = lambda *args: (
            "TEST_ONLY",
            threshold,
        )

        for name, actual_flow in tests:
            state = {
                "daily_used_ml": 100,
                "cycle_used_ml": 100,
                "irrigating": True,
                "last_dose_time": now - timedelta(seconds=120),
                "last_dose_ml": 100,
                "prev_moisture_vwc_pct": 28,
            }

            result = rule4.greenhouse_irrigation_decision(
                crop="tomato",
                stage="vegetative",
                medium="peat_perlite",
                moisture=moisture,
                water_level=Reading(
                    80,
                    "%",
                    timestamp=now,
                ),
                dose=dose,
                state=state,
                method="capacitive_calibrated",
                now=now,
                tank_unit="%",
                actual_flow_ml=actual_flow,
                flow_tolerance_pct=15,
                require_flow_feedback=True,
            )

            expected = "irrigate_recommended" if name == "Exact flow" else "flow_fault"
            assert result.details["decision"] == expected, name
            assert result.details["pump_on"] is False, name
            if expected == "flow_fault":
                assert result.details["irrigating_next"] is False, name

            print(
                name,
                "=>",
                result.details.get("decision"),
                "| flow:",
                result.details.get("flow_feedback"),
                "| pump_on:",
                result.details.get("pump_on", False),
                "| status:",
                result.status,
            )

    finally:
        rule4._threshold_profile = original_threshold_profile


if __name__ == "__main__":
    main()
