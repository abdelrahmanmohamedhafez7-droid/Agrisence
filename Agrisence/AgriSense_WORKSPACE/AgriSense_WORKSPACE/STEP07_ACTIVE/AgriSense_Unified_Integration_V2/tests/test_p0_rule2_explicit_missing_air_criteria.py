"""P0-A regression: greenhouse air criteria are explicitly represented when
observations are absent. They must never be silently omitted from scoring."""
import json
from pathlib import Path

import pytest

from rules.rule2_comprehensive import evaluate_crops

BASE = Path(__file__).resolve().parents[1]


def _profiles():
    return json.loads((BASE / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))


def _soil():
    return {"readings": {"ph": {"value": 6.0, "unit": "pH", "method": "soil_water_1:2", "quality": "ok"}},
            "soil_context": {"growing_medium": "mineral_soil"}}


def test_missing_observations_never_produce_a_complete_score():
    result = evaluate_crops(_profiles(), environment="greenhouse", soil_result=_soil(),
                            target_crop="tomato")
    crop = result["ranked_crops"][0]
    # Every air/CO2/DLI criterion is explicitly present as missing, never omitted.
    for key in ("air_temperature", "air_humidity", "co2_ppm", "dli_mol"):
        assert key in crop["criteria"], f"expected explicit {key} criterion"
        assert crop["criteria"][key]["status"] == "insufficient_data"
        assert crop["criteria"][key]["reason"] == "environmental_observations_missing"
    # No complete score, no clean pass.
    assert crop["score"] is None
    assert crop["status"] == "partial_assessment"
    # Coverage honestly reflects the 4 missing air criteria plus the other missing soil criteria.
    assert crop["coverage_pct"] < 100.0
    assert crop["coverage"]["missing"] == ["ec", "soil_moisture", "soil_temperature",
                                           "air_temperature", "air_humidity", "co2_ppm", "dli_mol"]
    missing_keys = set(crop["coverage"]["missing"])
    for key in ("air_temperature", "air_humidity", "co2_ppm", "dli_mol"):
        assert key in missing_keys


def test_complete_observations_restore_full_coverage_and_complete_score():
    obs = {"stage": "vegetative", "period": "day", "air_temperature": 28,
           "air_humidity": 65, "co2_ppm": 800, "dli_mol": 18}
    result = evaluate_crops(_profiles(), environment="greenhouse", soil_result=_soil(),
                            target_crop="tomato",
                            environmental_observations=obs,
                            stage="vegetative", period="day")
    crop = result["ranked_crops"][0]
    # ph + 4 air criteria evaluated → 5 of 8 applicable; soil moisture/temp/ec still missing.
    assert crop["criteria"]["air_temperature"]["status"] == "suitable_per_available"
    assert crop["criteria"]["air_humidity"]["status"] == "suitable_per_available"
    assert crop["criteria"]["co2_ppm"]["status"] == "suitable_per_available"
    assert crop["criteria"]["dli_mol"]["status"] == "suitable_per_available"
    assert crop["coverage"]["evaluated"] == 5


def test_valid_observations_change_the_assessment_not_just_the_score():
    without = evaluate_crops(_profiles(), environment="greenhouse", soil_result=_soil(),
                             target_crop="tomato")
    obs = {"stage": "vegetative", "period": "day", "air_temperature": 28,
           "air_humidity": 65, "co2_ppm": 800, "dli_mol": 18}
    with_obs = evaluate_crops(_profiles(), environment="greenhouse", soil_result=_soil(),
                              target_crop="tomato", environmental_observations=obs,
                              stage="vegetative", period="day")
    crop_without = without["ranked_crops"][0]
    crop_with = with_obs["ranked_crops"][0]
    # Counterfactual: identical soil, only the environmental observations differ.
    assert crop_with["coverage_pct"] > crop_without["coverage_pct"]
    assert crop_with["coverage"]["evaluated"] > crop_without["coverage"]["evaluated"]
    assert crop_without["coverage"]["missing"] != crop_with["coverage"]["missing"]
    assert "air_temperature" in crop_without["coverage"]["missing"]
    assert "air_temperature" not in crop_with["coverage"]["missing"]


def test_absent_observations_never_report_air_criteria_as_suitable():
    result = evaluate_crops(_profiles(), environment="greenhouse", soil_result=_soil(),
                            target_crop="tomato")
    crop = result["ranked_crops"][0]
    for key in ("air_temperature", "air_humidity", "co2_ppm", "dli_mol"):
        assert crop["criteria"][key]["status"] != "suitable_per_available"


def test_open_field_is_not_affected_by_missing_observations():
    result = evaluate_crops(_profiles(), environment="open_field", soil_result=_soil(),
                            target_crop="tomato")
    crop = result["ranked_crops"][0]
    # Open-field has no air criteria; nothing from the greenhouse path leaks in.
    assert "air_temperature" not in crop["criteria"]
    assert "co2_ppm" not in crop["criteria"]
    assert "dli_mol" not in crop["criteria"]
