
from datetime import datetime, timedelta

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
        ("Negative moisture", -5, now, "capacitive_calibrated"),
        ("Moisture above 100", 105, now, "capacitive_calibrated"),
        ("Stale moisture", 30, now - timedelta(minutes=20), "capacitive_calibrated"),
        ("Invalid quality", 30, now, "capacitive_calibrated"),
        ("Wrong unit", 30, now, "capacitive_calibrated"),
        ("Wrong method", 30, now, "wrong_sensor_method"),
        ("Missing timestamp", 30, None, "capacitive_calibrated"),
    ]

    try:
        rule4._threshold_profile = lambda *args: (
            "TEST_ONLY",
            threshold,
        )

        for name, value, timestamp, method in tests:

            quality = "fault" if name == "Invalid quality" else "ok"
            unit = "°C" if name == "Wrong unit" else "%VWC"

            moisture = Reading(
                value,
                unit,
                timestamp=timestamp,
                method=method,
                quality=quality,
            )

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

            assert result.details["decision"] == "blocked_sensor", name
            assert result.details["pump_on"] is False, name
            assert result.details["irrigating_next"] is False, name

            print("\n", name)
            print("Decision:", result.details.get("decision"))
            print("Status:", result.status)
            print("Pump on:", result.details.get("pump_on", False))
            print("Reasons:", result.reasons)

    finally:
        rule4._threshold_profile = original


if __name__ == "__main__":
    main()
