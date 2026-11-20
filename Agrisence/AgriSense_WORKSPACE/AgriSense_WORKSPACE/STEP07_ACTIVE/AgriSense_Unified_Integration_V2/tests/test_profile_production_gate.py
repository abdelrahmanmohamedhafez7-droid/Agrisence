from datetime import datetime, timezone
from pathlib import Path

from config.settings import BASE_DIR
from rules.common import Reading
from rules.profile_validator import validate_profile_file
from rules.rule3_dynamic import assess_greenhouse
from rules.rule4_dynamic import greenhouse_irrigation_decision

PROFILE = BASE_DIR / "config" / "profiles_dynamic_draft.json"


def test_unverified_crop_profiles_are_valid_but_never_production_ready():
    report = validate_profile_file(PROFILE)
    assert report["valid"] is True
    assert report["production_ready"] is False
    assert report["errors"] == []
    warning_codes = {item["code"] for item in report["warnings"]}
    assert "unverified_crop" in warning_codes
    assert "reference_unverified" in warning_codes
    assert "threshold_unverified" in warning_codes


def test_rule3_marks_current_crop_profile_as_advisory_not_verified():
    now = datetime.now(timezone.utc)
    result = assess_greenhouse(
        crop="tomato", stage="vegetative", local_dt=now,
        air_t=Reading(25, "°C", timestamp=now),
        air_rh=Reading(65, "%RH", timestamp=now),
        now=now, profile_file=str(PROFILE),
    )
    assert result.details.get("profile_status") == "unverified"
    assert any("advisory" in reason.lower() for reason in result.reasons)


def test_rule4_blocks_irrigation_for_unverified_medium_threshold():
    now = datetime.now(timezone.utc)
    result = greenhouse_irrigation_decision(
        crop="tomato", stage="vegetative", medium="peat_perlite",
        moisture=Reading(30, "%VWC", timestamp=now, method="capacitive_calibrated"),
        water_level=Reading(80, "%", timestamp=now),
        dose={}, state={}, method="capacitive_calibrated",
        now=now, tank_unit="%", profile_file=str(PROFILE),
    )
    assert result.details.get("decision") == "blocked_unverified_threshold"
    assert result.details.get("pump_on") is False
