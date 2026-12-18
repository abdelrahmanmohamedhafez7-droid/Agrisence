"""P1-1 regression: provisional legacy weather vs verified Rule 2 scoring.

Contract (never weaken):
  * A raw legacy numeric weather payload (no timestamp/status) IS evaluated by
    the direct Rule 2 engine, but it is NEVER represented as a verified current
    suitability measurement: per-crop and top-level ``weather_scored`` stay
    False, ``weather_provisional`` is True, and the criterion carries its
    provisional label.
  * A fresh, timestamp-verified, unit-verified reading IS scored: top-level and
    per-crop ``weather_scored`` are True and ``weather_provisional`` is False.
  * A stale/unverified/invalid/failed reading is NEVER scored and is NEVER
    presented as a verified current measurement: not provisional, not scored.
  * The public workflow contract (``recommendation_contract``) and the
    pre-planting ``context.weather_assessment`` carry the same distinction.
"""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path

from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from rules.rule2_comprehensive import evaluate_crops

BASE = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)
DEFAULT_SOIL = {
    "readings": {"ph": {"value": 6.0, "unit": "pH", "method": "soil_water_1:2", "quality": "ok"}},
    "soil_context": {"growing_medium": "mineral_soil"},
}

FRESH_TS = (NOW - timedelta(seconds=5)).isoformat()
STALE_TS = (NOW - timedelta(hours=48)).isoformat()
FUTURE_TS = (NOW + timedelta(hours=3)).isoformat()


def _profiles():
    return json.loads((BASE / "config" / "profiles_dynamic_draft.json").read_text(encoding="utf-8"))


def _fresh_weather():
    return {
        "status": "fresh",
        "air_temperature_c": 25.0,
        "unit_verified": True,
        "unit_source": "explicit_key_celsius",
        "source": "request_payload",
        "provider": "request_payload",
        "fetched_at": FRESH_TS,
        "provenance": {"source": "request_payload", "provider": "request_payload", "fetched_at": FRESH_TS},
    }


def _evaluate(weather, environment="open_field"):
    return evaluate_crops(
        _profiles(), environment=environment, soil_result=DEFAULT_SOIL,
        target_crop="tomato", weather=weather,
    )


# ---------------------------------------------------------------------------
# Direct engine
# ---------------------------------------------------------------------------

def test_direct_raw_legacy_reading_is_provisional_never_verified():
    result = _evaluate({"air_temperature_c": 23.0})
    assert result["weather_scored"] is False
    assert result["weather_provisional"] is True
    for crop in result["ranked_crops"]:
        assert crop["weather_scored"] is False
        assert crop["weather_provisional"] is True
        criterion = crop["criteria"].get("weather_temperature")
        assert criterion is not None
        # It IS evaluated (advisory), but it is honestly labeled provisional.
        assert criterion.get("provisional") is True
        assert criterion.get("advisory") is True
        # No verified current suitability claim is hidden in the limitation.
        assert any("provisional" in lim.lower() for lim in crop.get("limitations", []))


def test_direct_ambiguous_key_without_timestamp_is_not_provisional_not_scored():
    result = _evaluate({"temperature": 23.0})
    assert result["weather_scored"] is False
    assert result["weather_provisional"] is False
    for crop in result["ranked_crops"]:
        assert crop["weather_scored"] is False
        assert crop["weather_provisional"] is False
        criterion = crop["criteria"].get("weather_temperature")
        assert criterion["status"] == "insufficient_data"


def test_direct_fresh_verified_reading_is_scored_not_provisional():
    result = _evaluate(_fresh_weather())
    assert result["weather_scored"] is True
    assert result["weather_provisional"] is False
    for crop in result["ranked_crops"]:
        assert crop["weather_scored"] is True
        assert crop["weather_provisional"] is False
        criterion = crop["criteria"].get("weather_temperature")
        assert criterion is not None
        assert criterion.get("provisional") is not True
        # Verified evidence is never labeled provisional.
        assert "provisional" not in criterion


def test_direct_stale_timestamp_reading_is_never_scored_or_provisional():
    result = _evaluate({"status": "stale", "air_temperature_c": 38.0,
                        "timestamp": STALE_TS})
    assert result["weather_scored"] is False
    assert result["weather_provisional"] is False
    for crop in result["ranked_crops"]:
        assert crop["weather_scored"] is False
        assert crop["weather_provisional"] is False
        criterion = crop["criteria"].get("weather_temperature")
        assert criterion["status"] == "insufficient_data"
        assert criterion.get("reason") == "weather_timestamp_stale"


def test_direct_unverified_status_reading_is_not_scored_or_provisional():
    result = _evaluate({"status": "unverified", "air_temperature_c": 25.0,
                        "unit_verified": True, "unit_source": "explicit_key_celsius",
                        "fetched_at": None})
    assert result["weather_scored"] is False
    assert result["weather_provisional"] is False
    for crop in result["ranked_crops"]:
        assert crop["weather_scored"] is False
        assert crop["weather_provisional"] is False


def test_direct_missing_weather_is_not_scored_or_provisional():
    result = _evaluate(None)
    assert result["weather_scored"] is False
    assert result["weather_provisional"] is False


# ---------------------------------------------------------------------------
# Public API contracts
# ---------------------------------------------------------------------------

def _client():
    import api.app as api_module
    return TestClient(api_module.app)


def _workflow_payload(weather, scenario="plant_selected_crop"):
    return {
        "environment": "open_field",
        "scenario": scenario,
        "crop": "tomato",
        "soil": {"timestamp": NOW.isoformat(),
                 "measurements": {"ph": 6.2, "ec": 1200}},
        "weather": weather,
    }


def test_api_workflow_raw_legacy_weather_is_provisional_not_verified():
    data = _client().post("/api/v1/workflow/evaluate",
                          json=_workflow_payload({"air_temperature_c": 23.0})).json()
    # Top-level contract
    assert data["weather_scored"] is False
    assert data["weather_provisional"] is True
    assert data["pre_planting"]["weather_provisional"] is True
    assert data["pre_planting"]["weather_scored"] is False
    # Pre-planting context assessment
    assessment = data["pre_planting"]["context"]["weather_assessment"]
    assert assessment["status"] == "provisional_unverified"
    assert assessment["provisional"] is True
    assert assessment["scored"] is False
    assert assessment["fresh"] is False
    assert assessment["usable_for_scoring"] is False
    # Recommendation contract
    contract = data["recommendation_contract"]
    assert contract["weather_provisional"] is True
    assert contract["weather_scored"] is False
    assert contract["weather_suitability_scored"] is False
    assert contract["no_final_crop_recommendation"] is True
    assert contract["field_semantics"]["weather_provisional"]
    # Weather usable-for-scoring is NOT truthful for a provisional legacy reading.
    assert data["pre_planting"]["weather_usable_for_scoring"] is False


def test_api_workflow_fresh_verified_weather_is_scored_not_provisional():
    data = _client().post("/api/v1/workflow/evaluate",
                          json=_workflow_payload(
                              {"air_temperature_c": 25.0, "timestamp": FRESH_TS})).json()
    assert data["weather_scored"] is True
    assert data["weather_provisional"] is False
    assert data["pre_planting"]["weather_scored"] is True
    assessment = data["pre_planting"]["context"]["weather_assessment"]
    assert assessment["status"] == "scored"
    assert assessment["provisional"] is False
    assert assessment["scored"] is True
    assert assessment["fresh"] is True
    assert assessment["usable_for_scoring"] is True
    contract = data["recommendation_contract"]
    assert contract["weather_scored"] is True
    assert contract["weather_provisional"] is False
    assert data["pre_planting"]["weather_usable_for_scoring"] is True


def test_api_workflow_stale_timestamped_weather_is_never_scored_or_provisional():
    data = _client().post("/api/v1/workflow/evaluate",
                          json=_workflow_payload(
                              {"air_temperature_c": 38.0, "timestamp": STALE_TS})).json()
    assert data["weather_scored"] is False
    assert data["weather_provisional"] is False
    assert data["pre_planting"]["weather_scored"] is False
    assessment = data["pre_planting"]["context"]["weather_assessment"]
    assert assessment["status"] == "not_scored"
    assert assessment["provisional"] is False
    assert assessment["fresh"] is False
    contract = data["recommendation_contract"]
    assert contract["weather_scored"] is False
    assert contract["weather_provisional"] is False


def test_api_workflow_unverified_payload_never_reaches_weather_screen():
    fresh = _client().post("/api/v1/workflow/evaluate",
                           json=_workflow_payload({"air_temperature_c": 25.0, "timestamp": FRESH_TS})).json()
    legacy = _client().post("/api/v1/workflow/evaluate",
                            json=_workflow_payload({"air_temperature_c": 23.0})).json()
    # A fresh, verified reading reaches the qualitative screen.
    assert fresh["outdoor_weather_risk_screen"]["received"] is True
    assert fresh["outdoor_weather_risk_screen"]["status"] == "qualitative_literature_screening_only"
    # A provisional legacy reading must NOT be screened as current evidence.
    legacy_screen = legacy["outdoor_weather_risk_screen"]
    assert legacy_screen["received"] is False
    assert legacy_screen["status"] == "insufficient_data"
    # The unverified reading is not scored as current suitability either.
    assert legacy["weather_scored"] is False
    assert legacy["weather_provisional"] is True


# ---------------------------------------------------------------------------
# P1-1 / M1 final: provisional weather never changes the primary score path
# ---------------------------------------------------------------------------

COUNTERFACTUAL_SOIL = {
    "readings": {
        "ph": {"value": 6.2, "unit": "pH", "method": "soil_water_1:2", "quality": "ok"},
        "ec": {"value": 2.0, "unit": "mS/cm", "method": "saturated_paste", "quality": "ok"},
        "soil_moisture": {"value": 40.0, "unit": "%VWC", "method": "capacitance_calibrated", "quality": "ok"},
        "soil_temperature": {"value": 22.0, "unit": "°C", "method": "thermistor", "quality": "ok"},
    },
    "soil_context": {"growing_medium": "mineral_soil"},
}


def _counterfactual_result(raw_temp, crop="tomato"):
    weather = {"air_temperature_c": raw_temp}  # raw, timestamp-less legacy payload
    return evaluate_crops(
        _profiles(), environment="open_field", soil_result=COUNTERFACTUAL_SOIL,
        target_crop=crop, weather=weather,
    )


def test_provisional_weather_is_excluded_from_authoritative_scoring():
    result = _counterfactual_result(23.0)
    crop = result["ranked_crops"][0]
    weather_criterion = crop["criteria"].get("weather_temperature")
    # Still present as an explanation, honestly labeled provisional.
    assert weather_criterion is not None
    assert weather_criterion.get("provisional") is True
    # But it is NOT part of the evaluated subset.
    evaluated_keys = [k for k, v in crop["criteria"].items()
                      if v.get("status") in ("suitable_per_available", "needs_adjustment")]
    # Direct check on the coverage contract: weather is treated as missing.
    assert "weather_temperature" in crop["coverage"]["missing"]
    assert crop["coverage"]["evaluated"] == crop["coverage"]["applicable"] - 1
    assert crop["coverage_pct"] == round(100.0 * crop["coverage"]["evaluated"] / crop["coverage"]["applicable"], 1)
    # A complete score can never be claimed while provisional weather is missing.
    assert crop["score"] is None
    # Fresh/unverified means: not presented as a verified current measurement.
    assert crop["weather_scored"] is False
    assert crop["weather_provisional"] is True
    assert result["weather_scored"] is False
    assert result["weather_provisional"] is True


def test_provisional_weather_values_cannot_move_final_index_or_ranking():
    baseline = _counterfactual_result(20.0)
    for raw_temp in (23.0, 28.0, 34.0, 40.0, 60.0):
        current = _counterfactual_result(raw_temp)
        baseline_crop = baseline["ranked_crops"][0]
        current_crop = current["ranked_crops"][0]
        # primary score path is invariant
        assert current_crop["final_index"] == baseline_crop["final_index"]
        assert current_crop["partial_score"] == baseline_crop["partial_score"]
        assert current_crop["coverage_pct"] == baseline_crop["coverage_pct"]
        assert current_crop["score"] == baseline_crop["score"]
        assert current_crop["status"] == baseline_crop["status"]
        # rank ordering preserved
        assert [c["crop_id"] for c in current["ranked_crops"]] == [c["crop_id"] for c in baseline["ranked_crops"]]
        assert [c["final_index"] for c in current["ranked_crops"]] == [c["final_index"] for c in baseline["ranked_crops"]]
        # recommendation eligibility is invariant
        assert [(a["crop_id"], a["rank"], a["score"]) for a in current["actual_crop_recommendations"]] == \
               [(a["crop_id"], a["rank"], a["score"]) for a in baseline["actual_crop_recommendations"]]
        assert current["status"] == baseline["status"]


def test_fresh_verified_weather_scores_normally_over_provisional():
    # Fresh, unit-verified, provenance-identified weather scores normally.
    fresh_weather = {
        "status": "fresh", "air_temperature_c": 25.0,
        "unit_verified": True, "unit_source": "explicit_key_celsius",
        "source": "request_payload", "provider": "request_payload",
        "fetched_at": FRESH_TS,
        "provenance": {"source": "request_payload", "provider": "request_payload", "fetched_at": FRESH_TS},
    }
    fresh = evaluate_crops(_profiles(), environment="open_field", soil_result=COUNTERFACTUAL_SOIL,
                           target_crop="tomato", weather=fresh_weather)
    fresh_crop = fresh["ranked_crops"][0]
    assert fresh_crop["weather_scored"] is True
    assert fresh_crop["weather_provisional"] is False
    assert "weather_temperature" not in fresh_crop["coverage"]["missing"]
    assert fresh_crop["coverage_pct"] > _counterfactual_result(23.0)["ranked_crops"][0]["coverage_pct"]
    assert fresh["weather_scored"] is True
    # Verified weather is included in the evaluated subset.
    assert fresh_crop["coverage"]["evaluated"] == fresh_crop["coverage"]["applicable"]


def _api_open_field_result(raw_temp, scenario="recommend_crop"):
    client = _client()
    NOW = datetime.now(timezone.utc)
    payload = {
        "environment": "open_field",
        "scenario": scenario,
        "soil": {"timestamp": (NOW - timedelta(seconds=5)).isoformat(),
                 "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 40.0, "soil_temperature": 22.0}},
        "weather": {"air_temperature_c": raw_temp},
    }
    res = client.post("/api/v1/workflow/evaluate", json=payload)
    assert res.status_code == 200, res.text
    return res.json()


def _api_invariant_fields(data):
    return {
        "status": data["status"],
        "weather_scored": data["weather_scored"],
        "weather_provisional": data["weather_provisional"],
        "weather_suitability_scored": data["weather_suitability_scored"],
        "no_final_crop_recommendation": data["no_final_crop_recommendation"],
        "recommendation_contract": {
            k: data["recommendation_contract"].get(k) for k in (
                "weather_provisional", "weather_scored",
                "weather_suitability_scored", "no_final_crop_recommendation")},
        "pre_planting": {
            k: data["pre_planting"].get(k) for k in (
                "weather_scored", "weather_provisional",
                "weather_usable_for_scoring")},
        "actual_crop_recommendations": [
            {"crop_id": a.get("crop_id"), "rank": a.get("rank"),
             "score": a.get("score"), "final_index": a.get("final_index"),
             "coverage_pct": a.get("coverage_pct"), "status": a.get("status")}
            for a in (data.get("actual_crop_recommendations") or [])],
        "combined_advisory_ranking": data.get("combined_advisory_ranking"),
    }


def test_api_workflow_provisional_weather_values_cannot_change_primary_ranking():
    baseline = _api_open_field_result(20.0)
    for raw_temp in (23.0, 28.0, 34.0, 60.0):
        current = _api_open_field_result(raw_temp)
        assert _api_invariant_fields(current) == _api_invariant_fields(baseline), (
            f"provisional weather {raw_temp} changed the primary ranking/contract")


def test_api_workflow_provisional_weather_never_looks_scored_or_complete():
    data = _api_open_field_result(28.0)
    # Provisional weather is never reported as a verified current measurement,
    # never scoped as scored, and never produces a complete recommendation.
    assert data["weather_scored"] is False
    assert data["weather_provisional"] is True
    assert data["weather_suitability_scored"] is False
    assert data["recommendation_contract"]["weather_suitability_scored"] is False
    assert data["recommendation_contract"]["no_final_crop_recommendation"] is True
    assert data["pre_planting"]["weather_usable_for_scoring"] is False
    assert data["pre_planting"]["weather_scored"] is False
    assert data["no_final_crop_recommendation"] is True
    for recommendation in data["actual_crop_recommendations"]:
        assert recommendation["score"] is None
        assert recommendation["status"] == "partial_assessment"
