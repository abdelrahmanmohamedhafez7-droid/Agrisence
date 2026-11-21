"""M2-B2/B4: provider-resolved weather and season/region propagation.

These are the M2 remediation tests for findings B2 and B4.
"""
from datetime import datetime, timezone

from services.preplanting_service import evaluate_preplanting

SOIL_PAYLOAD = {
    "measurements": {"ph": 6.2, "ec": 1800, "soil_moisture": 38, "soil_temperature": 22},
    "timestamp": "2026-11-20T10:00:00+00:00",
}


def _fresh_weather_payload(temp_c=26.0):
    return {"air_temperature_c": temp_c, "timestamp": datetime.now(timezone.utc).isoformat()}


# --- B2: provider-resolved weather reaches Rule 2 in both environments ---


def test_open_field_provider_weather_is_scored_not_dropped():
    """A request with a fixture-resolved weather payload (no explicit weather
    object) must still score open-field weather — not deliver score=None."""
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "month": 6,
        "farm_region": "nile_delta",
    })
    assert result.get("weather_provider_status") == "fresh"
    assert result.get("weather_scored") is True
    rule2 = result["results"]["rule2"]
    assert rule2.get("weather_scored") is True
    for crop in rule2["ranked_crops"]:
        wcrit = crop["criteria"].get("weather_temperature")
        assert wcrit is not None
        assert wcrit.get("status") in ("suitable_per_available", "needs_adjustment")
        assert isinstance(wcrit.get("criterion_score"), (int, float))


def test_greenhouse_provider_weather_is_advisory_never_scored():
    """Greenhouse outdoor weather must reach Rule 2 as advisory context only:
    never scored, never used as an indoor substitute."""
    result = evaluate_preplanting({
        "environment": "greenhouse",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "greenhouse_observations": {
            "air_temperature": 27, "air_humidity": 70, "co2_ppm": 800,
            "dli_mol": 18, "stage": "vegetative", "period": "day",
        },
        "target_crop": "tomato",
    })
    assert result.get("weather_scored") is False
    rule2 = result["results"]["rule2"]
    assert rule2.get("weather_scored") is False
    crop = rule2["ranked_crops"][0]
    # Outdoor weather sub-fields are advisory, never scored.
    assert crop["field_provenance"]["air_temperature_c"]["applicability"] == "contextual_modifier"
    assert crop["field_provenance"]["weather"]["applicability"] in ("contextual_modifier", "optional_missing")
    # Greenhouse internal criteria still scored.
    assert any(v.get("status") == "suitable_per_available" for v in crop["criteria"].values())


def test_greenhouse_weather_sub_fields_classified_individually():
    result = evaluate_preplanting({
        "environment": "greenhouse",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "greenhouse_observations": {"air_temperature": 27, "air_humidity": 70, "co2_ppm": 800,
                                    "dli_mol": 18, "stage": "vegetative", "period": "day"},
        "target_crop": "tomato",
    })
    crop = result["results"]["rule2"]["ranked_crops"][0]
    prov = crop["field_provenance"]
    # Every weather sub-field in the greenhouse environment gets a classification.
    for field in ("air_temperature_c", "relative_humidity_pct", "precipitation_mm",
                  "wind_speed_kmh", "hourly_forecast", "forecast_exposure"):
        assert field in prov, field


# --- B4: season/region feasibility integration ---


def test_out_of_season_annual_crop_excluded_from_recommendations():
    """Annual crop outside declared preferred months must not be recommended,
    and must be labeled not_recommended_season."""
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "month": 6,  # garlic preferred [10,11,12]
        "farm_region": "nile_delta",  # supported
        "target_crop": "garlic",
    })
    rule2 = result["results"]["rule2"]
    crop = rule2["ranked_crops"][0]
    assert crop["season_region_eligibility"]["season_status"] == "out_of_preferred_season"
    assert crop["season_region_eligibility"]["recommendation_feasibility"] == "not_recommended_season"
    assert crop["season_region_eligibility"]["feasible"] is False
    recs = [r["crop_id"] for r in result["actual_crop_recommendations"]]
    assert "garlic" not in recs


def test_unsupported_region_excluded_from_recommendations():
    """Crop in a region it does not declare as supported must not be recommended."""
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "month": 11,  # in garlic season
        "farm_region": "sinai",  # NOT supported by garlic [nile_delta, fayoum, upper_egypt]
        "target_crop": "garlic",
    })
    rule2 = result["results"]["rule2"]
    crop = rule2["ranked_crops"][0]
    assert crop["season_region_eligibility"]["region_status"] == "region_unsupported"
    assert crop["season_region_eligibility"]["recommendation_feasibility"] == "not_recommended_region"
    assert crop["season_region_eligibility"]["feasible"] is False
    recs = [r["crop_id"] for r in result["actual_crop_recommendations"]]
    assert "garlic" not in recs


def test_perennial_out_of_season_remains_feasible_with_advisory():
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "month": 6,
        "farm_region": "nile_delta",
        "target_crop": "strawberry",  # perennial
    })
    crop = result["results"]["rule2"]["ranked_crops"][0]
    # Perennial out-of-season is feasible, with honest advisory, not excluded.
    assert crop["season_region_eligibility"]["feasible"] is True
    assert crop["season_region_eligibility"]["recommendation_feasibility"] == "feasible"


def test_season_region_provenance_is_exposed():
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "month": 6,
        "farm_region": "sinai",
        "target_crop": "garlic",
    })
    crop = result["results"]["rule2"]["ranked_crops"][0]
    elig = crop["season_region_eligibility"]
    assert elig["sources"]["month_source"] == "caller_declared_unverified"
    assert elig["sources"]["farm_region_source"] == "caller_declared_unverified"
    assert elig["sources"]["farm_region_trusted"] is False
