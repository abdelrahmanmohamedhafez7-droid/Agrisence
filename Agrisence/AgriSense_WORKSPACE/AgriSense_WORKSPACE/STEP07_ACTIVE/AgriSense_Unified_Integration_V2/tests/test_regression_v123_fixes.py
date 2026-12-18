from pathlib import Path
from datetime import datetime, timezone
import pytest
from rules.rule1_soil_analysis import analyze_soil
from rules.rule2_crop_suitability import evaluate_crops
from services.preplanting_service import evaluate_preplanting

BASE = Path(__file__).resolve().parents[1]


def _profile():
    import json
    return json.loads((BASE / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))


def _soil(ec=2000, ph=6.0, medium="mineral_soil"):
    measurements = {"ph": ph}
    if ec is not None:
        measurements["ec"] = ec
    return analyze_soil({"measurements": measurements, "growing_medium": medium,
                         "soil_type": "sandy", "environment": "greenhouse"})


def test_ec_us_cm_is_converted_to_profile_ms_cm_before_comparison():
    result = evaluate_crops(_profile(), environment="greenhouse", soil_result=_soil(2000),
                            target_crop="tomato", measurement_methods={"ph": "saturated_paste", "ec": "saturated_paste"})
    ec = result["ranked_crops"][0]["criteria"]["ec"]
    assert ec["status"] == "suitable_per_available"
    assert ec["value"] == pytest.approx(2.0)
    assert ec["unit"] == "mS/cm"


def test_ec_exact_upper_boundary_is_inclusive_after_conversion():
    result = evaluate_crops(_profile(), environment="greenhouse", soil_result=_soil(2500),
                            target_crop="tomato", measurement_methods={"ph": "saturated_paste", "ec": "saturated_paste"})
    ec = result["ranked_crops"][0]["criteria"]["ec"]
    assert ec["status"] == "suitable_per_available"
    assert ec["value"] == pytest.approx(2.5)


def test_ec_above_upper_boundary_is_flagged_after_conversion():
    result = evaluate_crops(_profile(), environment="greenhouse", soil_result=_soil(2501),
                            target_crop="tomato", measurement_methods={"ph": "saturated_paste", "ec": "saturated_paste"})
    ec = result["ranked_crops"][0]["criteria"]["ec"]
    assert ec["status"] == "needs_adjustment"
    assert ec["direction"] == "above"
    assert ec["value"] == pytest.approx(2.501)


def test_invalid_measurement_is_distinguished_from_missing_measurement():
    soil = analyze_soil({"measurements": {"ph": 10.0}, "growing_medium": "mineral_soil"})
    result = evaluate_crops(_profile(), environment="greenhouse", soil_result=soil,
                            target_crop="tomato", measurement_methods={"ph": "saturated_paste"})
    assert result["ranked_crops"][0]["criteria"]["ph"]["reason"] == "measurement_invalid"


def test_partial_assessment_has_no_complete_score():
    result = evaluate_crops(_profile(), environment="greenhouse", soil_result=_soil(ec=None),
                            target_crop="tomato", measurement_methods={"ph": "saturated_paste"})
    crop = result["ranked_crops"][0]
    assert crop["status"] == "partial_assessment"
    assert crop["score"] is None
    assert crop["partial_score"] == 100
    assert crop["coverage_pct"] == 50
    assert result["status"] == "partial_assessment"


def test_unknown_growing_medium_is_rejected_before_assessment():
    with pytest.raises(ValueError, match="Unknown or unsupported growing_medium"):
        evaluate_preplanting({"environment": "greenhouse", "growing_medium": "unknown",
                              "soil_type": "sandy", "soil": {"measurements": {"ph": 6.0}}})


def test_soilless_coco_does_not_inherit_mineral_soil_ec_threshold():
    soil = _soil(2000, medium="coco")
    result = evaluate_crops(_profile(), environment="greenhouse", soil_result=soil,
                            target_crop="tomato", measurement_methods={"ph": "substrate_pour_through", "ec": "saturated_paste"})
    ec = result["ranked_crops"][0]["criteria"]["ec"]
    assert ec["status"] == "insufficient_data"
    assert ec["reason"] == "growing_medium_not_applicable"


def test_rule1_reports_partial_completeness_when_fields_are_missing():
    result = analyze_soil({"measurements": {"ph": 6.0}})
    assert result["status"] == "partial_assessment"
    assert result["completeness"] == "partial"
    assert "ec" in result["missing"]


def test_preplanting_weather_is_scored_for_open_field_with_crop_specific_criteria():
    result = evaluate_preplanting({"environment": "open_field", "growing_medium": "mineral_soil",
                                  "weather": {"air_temperature_c": 38, "rainfall": 0, "timestamp": datetime.now(timezone.utc).isoformat()},
                                  "soil": {"measurements": {"ph": 6.0}}})
    weather = result["context"]["weather_assessment"]
    assert weather["status"] == "scored"
    assert weather["received"] is True
    assert weather["scored"] is True
    assert result["weather_scored"] is True
    assert result["results"]["rule3"]["evaluated"] is False
    assert result["results"]["rule4"]["evaluated"] is False

@pytest.mark.parametrize("medium", ["mineral_soil", "peat", "peat_perlite", "perlite", "coco", "rockwool"])
def test_greenhouse_medium_values_are_recognized(medium):
    payload = {"environment": "greenhouse", "growing_medium": medium,
               "soil": {"measurements": {"ph": 6.0}},
               "measurement_methods": {"ph": "substrate_pour_through"}}
    result = evaluate_preplanting(payload)
    assert result["context"]["growing_medium"] == medium


def test_open_field_rejects_greenhouse_only_medium():
    with pytest.raises(ValueError, match="Unknown or unsupported growing_medium"):
        evaluate_preplanting({"environment": "open_field", "growing_medium": "coco",
                              "soil": {"measurements": {"ph": 6.0}}})


@pytest.mark.parametrize("ph,expected", [(3.0, True), (9.0, True), (2.99, False), (9.01, False)])
def test_rule1_ph_sensor_boundaries(ph, expected):
    result = analyze_soil({"measurements": {"ph": ph}})
    assert ("ph" in result["readings"]) is expected
    assert ("ph" in result["invalid"]) is (not expected)


def test_rule2_reports_required_unit_when_measurement_unit_is_absent():
    profile = {"crops": {"crop": {"metadata": {"display_name": "Crop"},
        "supported_environments": ["greenhouse"], "environments": {"greenhouse": {
            "allowed_media": ["mineral_soil"], "measurements": {
                "ec": {"max": 2.5, "unit": "mS/cm", "methods": ["saturated_paste"],
                       "media": ["mineral_soil"], "interpretation": "maximum_threshold"}}}}}}}
    soil = {"readings": {"ec": {"value": 2000, "quality": "ok"}},
            "soil_context": {"growing_medium": "mineral_soil"}}
    result = evaluate_crops(profile, environment="greenhouse", soil_result=soil,
                            measurement_methods={"ec": "saturated_paste"})
    assert result["ranked_crops"][0]["criteria"]["ec"]["reason"] == "measurement_unit_missing"


def test_preplanting_rule3_and_rule4_are_never_reported_as_executed():
    result = evaluate_preplanting({"environment": "greenhouse", "growing_medium": "mineral_soil",
        "soil": {"measurements": {"ph": 6.0, "soil_moisture": 40}},
        "greenhouse_observations": {"stage": "vegetative", "period": "day", "air_temperature": 25}})
    assert result["results"]["rule3"]["evaluated"] is False
    assert result["results"]["rule3"]["observations_received"] is True
    assert result["results"]["rule4"]["evaluated"] is False
    assert result["results"]["rule4"]["moisture_context_received"] is True


def test_soil_texture_is_explicitly_context_only_not_scored():
    result = evaluate_preplanting({"environment": "greenhouse", "soil_type": "sandy",
        "growing_medium": "mineral_soil", "soil": {"measurements": {"ph": 6.0}}})
    assert result["context"]["soil_type"] == "sandy"
    assert "soil_type" not in result["results"]["rule2"]["ranked_crops"][0]["criteria"]


def test_api_preplanting_ec_unit_conversion_and_partial_score_contract():
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    from api.app import app
    response = TestClient(app).post("/api/v1/pre-planting/evaluate", json={
        "environment": "greenhouse", "target_crop": "tomato",
        "growing_medium": "mineral_soil", "soil_type": "sandy",
        "soil": {"measurements": {"ph": 6.0, "ec": 2000}},
        "measurement_methods": {"ph": "saturated_paste", "ec": "saturated_paste"}
    })
    assert response.status_code == 200, response.text
    crop = response.json()["results"]["rule2"]["ranked_crops"][0]
    assert crop["criteria"]["ec"]["value"] == pytest.approx(2.0)
    assert crop["criteria"]["ec"]["unit"] == "mS/cm"
    # Partial assessment: ph+ec evaluated; soil moisture/temperature and the
    # greenhouse air/CO2/DLI criteria supplied no observations. Honest coverage:
    # 2 evaluated of 8 applicable.
    assert crop["score"] is None
    assert crop["partial_score"] == 100
    assert crop["coverage_pct"] == 25.0
    assert crop["status"] == "partial_assessment"


def test_api_preplanting_rejects_unknown_medium_with_422():
    from fastapi.testclient import TestClient
    from api.app import app
    response = TestClient(app).post("/api/v1/pre-planting/evaluate", json={
        "environment": "greenhouse", "growing_medium": "unknown",
        "soil": {"measurements": {"ph": 6.0}}
    })
    assert response.status_code == 422
    assert "Unknown or unsupported growing_medium" in response.json()["detail"]
