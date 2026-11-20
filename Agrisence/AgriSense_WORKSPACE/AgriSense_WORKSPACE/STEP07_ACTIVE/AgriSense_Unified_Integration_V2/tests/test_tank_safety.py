
from datetime import datetime

from rules.common import Reading
import rules.rule4_dynamic as rule4


def main():
    now = datetime.now().astimezone()

    # Temporary test profile - not a production calibration.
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
    }

    state = {}
    moisture = Reading(
        30,
        "%VWC",
        timestamp=now,
        method="capacitive_calibrated",
    )

    tests = [
        ("Tank 80%", Reading(80, "%", timestamp=now), "%"),
        ("Tank 3%", Reading(3, "%", timestamp=now), "%"),
        ("Missing tank", None, "%"),
        ("Unknown tank unit", Reading(80, "%", timestamp=now), None),
    ]

    try:
        rule4._threshold_profile = lambda *args: (
            "TEST_ONLY",
            threshold,
        )

        for name, tank, unit in tests:
            result = rule4.greenhouse_irrigation_decision(
                crop="tomato",
                stage="vegetative",
                medium="peat_perlite",
                moisture=moisture,
                water_level=tank,
                dose=dose,
                state=state,
                method="capacitive_calibrated",
                now=now,
                tank_unit=unit,
            )

            expected = "irrigate_recommended" if name == "Tank 80%" else "blocked_tank"
            assert result.details["decision"] == expected, name
            assert result.details["pump_on"] is False, name
            if expected == "blocked_tank":
                assert result.details["irrigating_next"] is False, name

            print(
                name,
                "=>",
                result.details.get("decision"),
                "| pump_on:",
                result.details.get("pump_on", False),
                "| status:",
                result.status,
            )

    finally:
        rule4._threshold_profile = original_threshold_profile


if __name__ == "__main__":
    main()
