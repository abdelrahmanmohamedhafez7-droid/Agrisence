
from datetime import datetime

from rules.common import Reading
import rules.rule4_dynamic as rule4


def main():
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

    original = rule4._threshold_profile

    moisture = Reading(
        30,
        "%VWC",
        timestamp=now,
        method="capacitive_calibrated",
    )

    water_level = Reading(80, "%", timestamp=now)

    tests = [
        ("Runtime below maximum", 100, 100, 120),
        ("Runtime above maximum", 500, 100, 120),
        ("Very short maximum runtime", 500, 100, 30),
    ]

    try:
        rule4._threshold_profile = lambda *args: (
            "TEST_ONLY",
            threshold,
        )

        for name, requested_dose, flow_rate, max_runtime in tests:

            dose = {
                "dose_ml": requested_dose,
                "wait_s": 60,
                "max_cycle_ml": 1000,
                "max_daily_ml": 5000,
                "max_run_s": max_runtime,
                "flow_ml_per_min": flow_rate,
            }

            result = rule4.greenhouse_irrigation_decision(
                crop="tomato",
                stage="vegetative",
                medium="peat_perlite",
                moisture=moisture,
                water_level=water_level,
                dose=dose,
                state={
                    "daily_used_ml": 0,
                    "cycle_used_ml": 0,
                    "irrigating": False,
                },
                method="capacitive_calibrated",
                now=now,
                tank_unit="%",
            )

            expected_dose = min(float(requested_dose), flow_rate * max_runtime / 60.0)
            assert result.details["decision"] == "irrigate_recommended", name
            assert result.details["pump_on"] is False, name
            assert result.details["dose_ml"] == expected_dose, name
            assert result.details["estimated_run_s"] == expected_dose / flow_rate * 60, name
            assert result.details["estimated_run_s"] <= max_runtime, name

            print("\n", name)
            print("Requested dose:", requested_dose)
            print("Flow rate:", flow_rate, "ml/min")
            print("Maximum runtime:", max_runtime, "seconds")
            print("Decision:", result.details.get("decision"))
            print("Recommended dose:", result.details.get("dose_ml"))
            print("Estimated runtime:", result.details.get("estimated_run_s"))
            print("Pump on:", result.details.get("pump_on", False))

    finally:
        rule4._threshold_profile = original


if __name__ == "__main__":
    main()
