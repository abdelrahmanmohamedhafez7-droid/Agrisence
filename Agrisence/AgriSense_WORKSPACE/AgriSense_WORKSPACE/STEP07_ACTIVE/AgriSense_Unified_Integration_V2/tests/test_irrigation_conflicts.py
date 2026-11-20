
from datetime import datetime

from rules.common import Reading
import rules.rule4_dynamic as rule4


def main():
    now = datetime.now().astimezone()

    # Temporary test-only threshold.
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

    original = rule4._threshold_profile

    dose = {
        "dose_ml": 100,
        "wait_s": 60,
        "max_cycle_ml": 1000,
        "max_daily_ml": 5000,
        "max_run_s": 120,
        "flow_ml_per_min": 100,
    }

    water_level = Reading(80, "%", timestamp=now)

    tests = [
        {
            "name": "Stop threshold reached during active irrigation",
            "moisture": 56,
            "irrigating": True,
            "tank": 80,
            "expected": "stop_target_reached",
        },
        {
            "name": "Target threshold reached during active irrigation",
            "moisture": 45,
            "irrigating": True,
            "tank": 80,
            "expected": "target_reached",
        },
        {
            "name": "Tank at minimum level",
            "moisture": 30,
            "irrigating": False,
            "tank": 5,
            "expected": "blocked_tank",
        },
        {
            "name": "Moisture above start with no active cycle",
            "moisture": 40,
            "irrigating": False,
            "tank": 80,
            "expected": "no_action",
        },
    ]

    try:
        rule4._threshold_profile = lambda *args: (
            "TEST_ONLY",
            threshold,
        )

        for test in tests:
            moisture = Reading(
                test["moisture"],
                "%VWC",
                timestamp=now,
                method="capacitive_calibrated",
            )

            tank = Reading(
                test["tank"],
                "%",
                timestamp=now,
            )

            state = {
                "daily_used_ml": 100,
                "cycle_used_ml": 100,
                "irrigating": test["irrigating"],
            }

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
                tank_unit="%",
            )

            actual = result.details.get("decision")
            passed = actual == test["expected"]
            assert passed, f"{test['name']}: expected {test['expected']}, got {actual}"
            assert result.details["pump_on"] is False, test["name"]
            if test["expected"] in ("blocked_tank", "stop_target_reached"):
                assert result.details["irrigating_next"] is False, test["name"]

            print("\n", test["name"])
            print("Expected:", test["expected"])
            print("Actual:", actual)
            print("Pump on:", result.details.get("pump_on", False))
            print("Result:", "PASS" if passed else "FAIL")

    finally:
        rule4._threshold_profile = original


if __name__ == "__main__":
    main()
