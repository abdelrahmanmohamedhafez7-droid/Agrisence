from datetime import datetime, timezone, timedelta
from pathlib import Path
import pytest

from rules.rule1_soil_analysis import analyze_soil
from rules.rule2_crop_suitability import evaluate_crops
from services.preplanting_service import evaluate_preplanting

BASE = Path(__file__).resolve().parents[1]


def test_rule1_normalizes_zts_registers_and_preserves_raw():
    now = datetime.now(timezone.utc)
    result = analyze_soil({
        "timestamp": now.isoformat(),
        "raw_registers": {"0x0000": 421, "0x0001": 235, "0x0002": 1200,
                          "0x0003": 65, "0x0004": 20, "0x0005": 10, "0x0006": 80},
        "soil_type": "sandy", "growing_medium": "mineral_soil",
    }, now=now)
    assert result["readings"]["soil_moisture"]["value"] == 42.1
    assert result["readings"]["soil_temperature"]["value"] == 23.5
    assert result["readings"]["ph"]["value"] == 6.5
    assert result["npk_interpretation"]["independent_measurement"] is False
    assert result["raw_registers"]["0x0002"] == 1200


def test_rule1_signed_temperature_and_invalid_ranges():
    now = datetime.now(timezone.utc)
    result = analyze_soil({"timestamp": now.isoformat(), "raw_registers": {"0x0001": 65500, "0x0003": 120}}, now=now)
    assert result["readings"]["soil_temperature"]["value"] == -3.6
    assert "ph" in result["invalid"]


def test_rule1_rejects_naive_and_future_timestamps():
    with pytest.raises(ValueError, match="timezone"):
        analyze_soil({"timestamp": "2026-11-15T10:00:00", "measurements": {}})
    future = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    with pytest.raises(ValueError, match="future"):
        analyze_soil({"timestamp": future, "measurements": {}})


def test_rule2_does_not_invent_missing_or_method_incompatible_criteria():
    soil = {"readings": {"ph": {"value": 6.2}}, "soil_context": {"growing_medium": "mineral_soil"}}
    profiles = {"crops": {"crop_a": {"metadata": {"display_name": "A"},
        "supported_environments": ["open_field"], "environments": {"open_field": {"measurements": {
            "ph": {"min": 6, "max": 7, "methods": ["lab_1_2"]},
            "ec": {"max": 2, "methods": ["saturated_paste"], "media": ["mineral_soil"]}}}}}}}
    result = evaluate_crops(profiles, environment="open_field", soil_result=soil)
    criteria = result["ranked_crops"][0]["criteria"]
    assert criteria["ph"]["status"] == "insufficient_data"
    assert criteria["ec"]["status"] == "insufficient_data"
    assert result["ranked_crops"][0]["score"] is None


def test_preplanting_is_available_for_both_environments_without_ml_or_actuation():
    for environment in ("open_field", "greenhouse"):
        result = evaluate_preplanting({"environment": environment, "soil_type": "sandy",
            "growing_medium": "mineral_soil", "soil": {"measurements": {"ph": 6.2},
            "npk_mode": "device_reported_unverified"}})
        assert result["workflow"] == "pre_planting"
        assert result["results"]["rule1"]["soil_context"]["soil_type"] == "sandy"
        assert result["results"]["rule3"]["evaluated"] is False
        assert result["results"]["rule4"]["evaluated"] is False
        assert result["safety"]["ml_inference_performed"] is False
        assert result["safety"]["pump_command_sent"] is False


def test_preplanting_target_crop_unknown_rejected():
    with pytest.raises(ValueError, match="Unknown target crop"):
        evaluate_preplanting({"environment": "open_field", "target_crop": "not-a-crop",
            "soil": {"measurements": {"ph": 6.2}}})


def test_greenhouse_observations_are_scored_only_with_explicit_stage_and_period():
    soil = {"readings": {}, "soil_context": {"growing_medium": "mineral_soil"}}
    profiles = {"crops": {"crop_a": {"metadata": {"display_name": "A"},
        "supported_environments": ["greenhouse"], "environments": {"greenhouse": {
            "measurements": {}, "environmental_requirements": {
                "air": {"vegetative": {"day": {"t": [20, 30], "rh": [50, 80]}}},
                "co2_ppm": {"min": 350, "max": 1500}, "dli_mol": {"min": 10, "max": 25}}}}}}}
    obs = {"stage": "vegetative", "period": "day", "air_temperature": 25,
           "air_humidity": 65, "co2_ppm": 800, "dli_mol": 18}
    result = evaluate_crops(profiles, environment="greenhouse", soil_result=soil,
                            environmental_observations=obs)
    criteria = result["ranked_crops"][0]["criteria"]
    assert criteria["air_temperature"]["status"] == "suitable_per_available"
    assert criteria["co2_ppm"]["status"] == "suitable_per_available"


def test_rule1_stale_values_are_not_eligible_for_rule2():
    old = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    result = analyze_soil({"timestamp": old, "max_age_seconds": 60,
                           "measurements": {"ph": 6.4}})
    assert result["readings"]["ph"]["quality"] == "stale"
    assert "timestamp" in result["invalid"]
