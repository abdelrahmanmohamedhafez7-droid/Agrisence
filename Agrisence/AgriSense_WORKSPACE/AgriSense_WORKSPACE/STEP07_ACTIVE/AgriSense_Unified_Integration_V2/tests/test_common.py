
from datetime import datetime, timezone

from rules.common import (
    Reading,
    create_result,
    validate_reading,
    validate_result,
    convert_unit,
    is_reading_fresh,
    STATUS_OK,
    STATUS_BLOCKED,
)


def run_tests():

    # Test 1: Reading structure
    reading = Reading(
        value=25.5,
        unit="C",
        timestamp="2026-11-13T12:00:00+02:00",
        quality="good",
        source="SHT31",
    )
    assert reading.to_dict()["value"] == 25.5
    print("TEST 1 PASSED: Reading structure")

    # Test 2: Reading validation
    assert validate_reading(
        reading.to_dict(),
        expected_unit="C",
    )
    print("TEST 2 PASSED: Reading validation")

    # Test 3: Unit conversion
    assert abs(convert_unit(0, "C", "F") - 32) < 1e-9
    assert abs(convert_unit(10, "m/s", "km/h") - 36) < 1e-9
    print("TEST 3 PASSED: Unit conversion")

    # Test 4: Freshness validation
    now = datetime(2026, 11, 13, 12, 5, tzinfo=timezone.utc)
    timestamp = "2026-11-13T12:00:00+00:00"

    assert is_reading_fresh(
        timestamp,
        max_age_seconds=600,
        now=now,
    )
    print("TEST 4 PASSED: Freshness validation")

    # Test 5: Result creation
    result = create_result(
        rule="Rule 3",
        status=STATUS_OK,
        reasons=["Temperature is within the configured range."],
        details={"temperature": 25.5},
    )

    assert validate_result(result)
    assert result.status == STATUS_OK
    print("TEST 5 PASSED: Result creation and validation")

    # Test 6: Blocked result
    blocked = create_result(
        rule="Rule 4",
        status=STATUS_BLOCKED,
        reasons=["Irrigation threshold is not verified."],
        missing=["verified_soil_moisture_threshold"],
    )

    assert validate_result(blocked)
    assert blocked.status == STATUS_BLOCKED
    print("TEST 6 PASSED: Blocked result")

    print("\nALL COMMON TESTS PASSED")


if __name__ == "__main__":
    run_tests()
