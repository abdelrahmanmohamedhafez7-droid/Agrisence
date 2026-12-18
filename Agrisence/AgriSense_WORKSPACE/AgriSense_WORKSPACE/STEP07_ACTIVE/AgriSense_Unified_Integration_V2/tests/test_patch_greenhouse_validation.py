"""Regression coverage for BUG-07 and BUG-08; production profile remains unverified."""
from copy import deepcopy

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from rules.rule2_crop_suitability import assess_crop
from services.preplanting_service import evaluate_preplanting
from api.app import app


@pytest.fixture
def simple_crop():
    return {
        "metadata": {"enabled": True, "display_name": "Synthetic Tomato"},
        "supported_environments": ["greenhouse"],
        "environments": {"greenhouse": {
            "allowed_media": ["peat_perlite"],
            "measurements": {"ph": {"min": 5.5, "max": 6.5}, "ec": {"min": 1, "max": 2.5}},
            "environmental_requirements": {
                "air": {"vegetative": {"day": {"t": [20, 28], "rh": [50, 70]}}},
                "co2_ppm": {"min": 400, "max": 1200},
                "dli_mol": {"min": 12, "max": 20},
            }
        }}
    }


def _assess(crop, observations):
    return assess_crop(
        "test", crop, environment="greenhouse",
        soil_result={
            "soil_context": {"growing_medium": "peat_perlite"},
            "readings": {
                "ph": {"value": 6.0, "quality": "ok"},
                "ec": {"value": 1.5, "quality": "ok"},
            },
        },
        environmental_observations=observations,
    )


@pytest.mark.parametrize("metric,value", [
    ("air_temperature", -300), ("air_temperature", 80),
    ("air_humidity", -1), ("air_humidity", 150),
    ("co2_ppm", -50), ("co2_ppm", 10001),
    ("dli_mol", -5),
])
def test_bad_physical_observation_is_not_scored(simple_crop, metric, value):
    obs = {"stage": "vegetative", "period": "day", "air_temperature": 25,
           "air_humidity": 60, "co2_ppm": 800, "dli_mol": 16}
    obs[metric] = value
    result = _assess(simple_crop, obs)
    assert result["criteria"][metric]["status"] == "insufficient_data"
    assert result["criteria"][metric]["reason"] == "measurement_out_of_physical_bounds"
    assert result["coverage_pct"] == 83.3
    assert result["score"] is None
    assert result["partial_score"] == 100.0
    assert result["status"] == "partial_assessment"


def test_all_impossible_values_are_excluded_from_coverage(simple_crop):
    result = _assess(simple_crop, {
        "stage": "vegetative", "period": "day", "air_temperature": -300,
        "air_humidity": 150, "co2_ppm": -50, "dli_mol": -5,
    })
    assert result["coverage_pct"] == 33.3
    assert result["partial_score"] == 100.0
    assert result["score"] is None
    assert all(result["criteria"][key]["status"] == "insufficient_data" for key in (
        "air_temperature", "air_humidity", "co2_ppm", "dli_mol"
    ))


@pytest.mark.parametrize("metric,value,reason", [
    ("air_humidity", {"value": 55, "quality": "fault"}, "measurement_quality_invalid"),
    ("co2_ppm", {"value": 800, "unit": "°C"}, "measurement_unit_mismatch"),
    ("dli_mol", {"value": True}, "measurement_not_finite_numeric"),
    ("air_temperature", {"value": float("nan")}, "measurement_not_finite_numeric"),
])
def test_non_api_callers_also_reject_bad_readings(simple_crop, metric, value, reason):
    obs = {"stage": "vegetative", "period": "day", metric: value}
    result = _assess(simple_crop, obs)
    assert result["criteria"][metric]["reason"] == reason
    assert result["criteria"][metric]["status"] == "insufficient_data"


@pytest.mark.parametrize("stage,period,reason", [
    ("unknown_stage", "day", "unknown_stage"),
    ("vegetative", "unknown_period", "unknown_period"),
])
def test_unknown_stage_or_period_not_scored_at_all(simple_crop, stage, period, reason):
    result = _assess(simple_crop, {
        "stage": stage, "period": period,
        "air_temperature": 25, "air_humidity": 65, "co2_ppm": 800, "dli_mol": 18,
    })
    for key in ("air_temperature", "air_humidity", "co2_ppm", "dli_mol"):
        assert result["criteria"][key] == {"status": "insufficient_data", "reason": reason}
    assert result["coverage_pct"] == 33.3
    assert result["score"] is None


def test_valid_known_observations_still_get_a_score(simple_crop):
    result = _assess(simple_crop, {"stage": "vegetative", "period": "day",
                                   "air_temperature": 25, "air_humidity": 65,
                                   "co2_ppm": 800, "dli_mol": 18})
    assert result["coverage_pct"] == 100.0
    assert result["score"] == 100.0


@pytest.mark.parametrize("field,value", [
    ("air_temperature", -300), ("air_humidity", 150),
    ("co2_ppm", -50), ("dli_mol", -5),
])
def test_preplanting_api_rejects_impossible_values_with_422(field, value):
    response = TestClient(app).post("/api/v1/pre-planting/evaluate", json={
        "environment": "greenhouse", "target_crop": "tomato", "growing_medium": "mineral_soil",
        "soil": {"measurements": {"ph": 6.0}},
        "greenhouse_observations": {"stage": "vegetative", "period": "day", field: value},
    })
    assert response.status_code == 422, response.text
    assert "greenhouse_observations" in response.text


@pytest.mark.parametrize("field,value", [
    ("stage", "unknown_stage"), ("period", "unknown_period"),
])
def test_preplanting_api_rejects_unknown_selectors(field, value):
    obs = {"stage": "vegetative", "period": "day", "air_temperature": 25}
    obs[field] = value
    response = TestClient(app).post("/api/v1/pre-planting/evaluate", json={
        "environment": "greenhouse", "target_crop": "tomato", "growing_medium": "mineral_soil",
        "soil": {"measurements": {"ph": 6.0}}, "greenhouse_observations": obs,
    })
    assert response.status_code == 422, response.text
    assert "Unknown greenhouse" in response.text


def test_preplanting_service_rejects_unknown_selector_without_api():
    with pytest.raises(ValueError, match="Unknown greenhouse stage"):
        evaluate_preplanting({
            "environment": "greenhouse", "target_crop": "tomato", "growing_medium": "mineral_soil",
            "soil": {"measurements": {"ph": 6.0}},
            "greenhouse_observations": {"stage": "unrecognized", "period": "day"},
        })


def test_missing_selector_still_supports_partial_assessment(simple_crop):
    result = _assess(simple_crop, {"co2_ppm": 800})
    assert result["criteria"]["air_temperature"]["reason"] == "stage_period_requirement_missing"
    assert result["criteria"]["co2_ppm"]["status"] == "suitable_per_available"
    assert result["score"] is None
