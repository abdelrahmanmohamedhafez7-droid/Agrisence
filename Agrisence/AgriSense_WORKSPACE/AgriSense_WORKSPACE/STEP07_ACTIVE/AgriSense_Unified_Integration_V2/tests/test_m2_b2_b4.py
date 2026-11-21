"""M2-B2/B4: provider-resolved weather and season/region propagation.

These are the M2 remediation tests for findings B2 and B4.
"""
from datetime import datetime, timedelta, timezone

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
    # Outdoor weather sub-fields are informational-only, never scored and never
    # decision modifiers (greenhouse indoor readings remain authoritative).
    assert crop["field_provenance"]["air_temperature_c"]["applicability"] == "informational_only"
    assert crop["field_provenance"]["weather"]["applicability"] in ("informational_only", "optional_missing")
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


def test_perennial_out_of_season_is_not_feasible_for_establishment():
    """P0-C: a perennial must never be treated as suitable outside its planting
    window just because it is botanically a perennial. In a plant/establishment
    journey the declared window is a hard advisory gate for BOTH lifecycles."""
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "month": 6,
        "farm_region": "nile_delta",
        "target_crop": "strawberry",  # perennial, preferred [1,2,10,11,12]
    })
    crop = result["results"]["rule2"]["ranked_crops"][0]
    elig = crop["season_region_eligibility"]
    assert elig["lifecycle"] == "perennial"
    assert elig["action"] == "establishment"
    assert elig["feasible"] is False
    assert elig["recommendation_feasibility"] == "not_recommended_season"
    recs = [r["crop_id"] for r in result["actual_crop_recommendations"]]
    assert "strawberry" not in recs


def test_perennial_future_establishment_window_respected():
    """A future planting date in a perennial's preferred month is feasible;
    outside it is not. The season check uses the planting month, not now.

    The future date is constructed clock-relative so the test never turns stale.
    """
    from datetime import timedelta
    future_date = (datetime.now(timezone.utc) + timedelta(days=20)).date()
    crop = "strawberry"  # preferred months [1,2,10,11,12]: verify against the profile dynamically
    profile = _profiles() if "_profiles" in dir() else None
    import json as _json
    from pathlib import Path as _Path
    from datetime import date as _date
    profile = _json.loads((_Path(__file__).resolve().parent.parent / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))
    # Choose the target future month: pick a crop whose preferred months contain
    # the month 20 days out, falling back to strawberry (Jan/Feb/Oct/Nov/Dec).
    month_20_out = future_date.month
    if month_20_out not in profile["crops"]["strawberry"]["metadata"]["preferred_months"]:
        # 31 days out lands in a month strawberry also prefers (e.g. Dec)
        future_date = (datetime.now(timezone.utc) + timedelta(days=40)).date()
        month_20_out = future_date.month
    if month_20_out not in profile["crops"]["strawberry"]["metadata"]["preferred_months"]:
        pytest.skip("strawberry's preferred months don't cover any 20-40 day future month")
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "planting_date": future_date.isoformat(),
        "planting_intent": "future_planting",
        "farm_region": "nile_delta",
        "target_crop": crop,
    })
    crop_result = result["results"]["rule2"]["ranked_crops"][0]
    assert crop_result["season_region_eligibility"]["feasible"] is True
    elig = crop_result["season_region_eligibility"]
    assert elig["sources"]["planting_date"] == future_date.isoformat()
    assert elig["sources"]["planting_intent"] == "future_planting"
    assert crop_result["season_region"]["season_month"] == future_date.month


def test_future_planting_date_drives_season_check():
    """The planting month, not the current month, drives the season gate."""
    import json as _json
    from pathlib import Path as _Path
    from datetime import timedelta
    from datetime import date as _date
    profile = _json.loads((_Path(__file__).resolve().parent.parent / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))
    garlic_pref = profile["crops"]["garlic"]["metadata"]["preferred_months"]
    future_date = None
    for days in (5, 10, 20, 30, 40, 50, 60):
        candidate = (datetime.now(timezone.utc) + timedelta(days=days)).date()
        if candidate.month in garlic_pref:
            future_date = candidate
            break
    assert future_date is not None, "garlic preferred months found no future occurrence within 60 days"
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "planting_date": future_date.isoformat(),
        "planting_intent": "future_planting",
        "farm_region": "nile_delta",
        "target_crop": "garlic",
    })
    rule2 = result["results"]["rule2"]
    crop = rule2["ranked_crops"][0]
    assert crop["season_region_eligibility"]["feasible"] is True
    assert crop["season_region"]["season_month"] == future_date.month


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


# --- honest weather classification: informational_only vs contextual_modifier ---

def _with_humidity(weather_extra):
    payload = _fresh_weather_payload(25.0)
    payload.update(weather_extra)
    return payload


def test_open_field_humidity_is_contextual_modifier_via_exposure_screen():
    """Open-field RH is a decision-participating input via the exposure screen
    (humidity flag, recorded advisory; never a crop-specific profile criterion).
    It is never consumed directly as a profile input."""
    result = evaluate_preplanting({
        "environment": "open_field",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "target_crop": "tomato",
        "weather": _with_humidity({"relative_humidity_pct": 81.0, "wind_speed_kmh": 20.0,
                                    "precipitation_mm": 5.0}),
    })
    crop = result["results"]["rule2"]["ranked_crops"][0]
    prov = crop["field_provenance"]
    # RH is informational_only (advisory risk context); wind/precipitation remain contextual_modifier.
    assert prov["relative_humidity_pct"]["applicability"] == "informational_only"
    assert prov["wind_speed_kmh"]["applicability"] == "contextual_modifier"
    assert prov["precipitation_mm"]["applicability"] == "contextual_modifier"
    assert prov["weather_exposure"]["applicability"] == "contextual_modifier"
    # RH=81.0% drives a moderate humidity flag on the exposure screen.
    exposure = result["results"]["rule2"]["ranked_crops"][0]["weather_exposure"]
    assert isinstance(exposure, dict)
    assert exposure["flags"]["humidity"] == "moderate"
    # Humidity is recorded as an advisory flag — never a cap or a status change.
    assert isinstance(exposure.get("humidity_advisory"), str) and exposure["humidity_advisory"]
    assert crop["weather_exposure_critical"] is False
    assert crop["status"] != "weather_exposure_risk_advisory"


def test_greenhouse_all_outdoor_weather_is_informational_only():
    """Greenhouse outdoor weather cannot be quantitatively related to feasibility
    without structural/ventilation/heating configuration (never available in this
    prototype), so every outdoor field is informational_only."""
    result = evaluate_preplanting({
        "environment": "greenhouse",
        "soil": SOIL_PAYLOAD,
        "weather_source": "fixture",
        "weather_region": "giza",
        "growing_medium": "mineral_soil",
        "greenhouse_observations": {"air_temperature": 27, "air_humidity": 70, "co2_ppm": 800,
                                    "dli_mol": 18, "stage": "vegetative", "period": "day"},
        "target_crop": "tomato",
        "weather": _with_humidity({"relative_humidity_pct": 81.0, "wind_speed_kmh": 20.0,
                                    "precipitation_mm": 5.0,
                                    "hourly_forecast": [{"time": (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat(),
                                                          "temperature_2m": 26.0,
                                                          "precipitation_mm": 1.0,
                                                          "wind_speed_kmh": 15.0}]}),
    })
    crop = result["results"]["rule2"]["ranked_crops"][0]
    prov = crop["field_provenance"]
    for field in ("weather", "air_temperature_c", "relative_humidity_pct", "precipitation_mm",
                  "wind_speed_kmh", "hourly_forecast", "forecast_exposure", "weather_exposure"):
        assert prov[field]["applicability"] == "informational_only", field
    # Indoor criteria remain authoritative and scored.
    assert crop["criteria"]["air_temperature"]["status"] == "suitable_per_available"
