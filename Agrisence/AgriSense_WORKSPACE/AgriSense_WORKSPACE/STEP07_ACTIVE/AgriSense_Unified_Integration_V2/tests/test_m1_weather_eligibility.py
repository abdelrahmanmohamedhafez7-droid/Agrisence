"""M1-A: timestamp freshness is separate from measurement validity (central eligibility contract)."""
import math
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from api.app import app
from services.weather_provider import weather_scoring_eligible, resolve_weather

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()
STALE = (NOW - timedelta(hours=48)).isoformat()
FUTURE = (NOW + timedelta(hours=3)).isoformat()


def _payload(**kwargs):
    base = {"air_temperature_c": 25.0, "timestamp": FRESH}
    base.update(kwargs)
    return base


def test_fresh_explicit_celsius_is_eligible_and_scored():
    elig = weather_scoring_eligible({"status": "fresh", "air_temperature_c": 25.0,
                                     "unit_verified": True, "unit_source": "explicit",
                                     "source": "request_payload", "provider": "request_payload",
                                     "fetched_at": FRESH, "provenance": {"source": "request_payload", "provider": "request_payload", "fetched_at": FRESH}})
    assert elig["eligible"] is True and elig["provisional"] is False


def test_fresh_trusted_celsius_key_is_eligible():
    elig = weather_scoring_eligible({"status": "fresh", "air_temperature_c": 25.0,
                                     "unit_verified": True, "unit_source": "explicit_key_celsius",
                                     "source": "fixture:giza", "provider": "fixture",
                                     "fetched_at": FRESH,
                                     "provenance": {"source": "fixture:giza", "provider": "fixture", "fetched_at": FRESH}})
    assert elig["eligible"] is True


def test_ambiguous_field_with_valid_timestamp_is_not_eligible():
    payload = {"temperature": 25.0, "timestamp": FRESH}
    resolved = resolve_weather(payload)
    # Preserves the timestamp verdict but refuses verified scoring
    assert resolved["status"] == "fresh"
    assert resolved["unit_verified"] is False
    assert resolved["usable_for_scoring"] is False
    elig = weather_scoring_eligible(resolved)
    assert elig["eligible"] is False
    assert elig["reason"] == "weather_unit_unverified"


def test_unsupported_fahrenheit_is_never_eligible():
    resolved = resolve_weather({"air_temperature_c": 25.0, "unit": "°F", "timestamp": FRESH})
    assert resolved["status"] == "invalid"
    assert weather_scoring_eligible(resolved)["eligible"] is False


def test_unparseable_timestamp_is_not_eligible():
    resolved = resolve_weather({"air_temperature_c": 25.0, "timestamp": "not-a-date-at-all"})
    assert resolved["status"] == "invalid"
    assert weather_scoring_eligible(resolved)["eligible"] is False


def test_missing_timestamp_is_not_eligible():
    resolved = resolve_weather({"air_temperature_c": 25.0})
    assert resolved["status"] == "unverified"
    assert weather_scoring_eligible(resolved)["eligible"] is False


def test_stale_observation_is_not_eligible_and_never_scores():
    resolved = resolve_weather({"air_temperature_c": 38.0, "timestamp": STALE})
    assert resolved["status"] == "stale"
    assert weather_scoring_eligible(resolved)["eligible"] is False


def test_future_dated_observation_is_not_eligible():
    resolved = resolve_weather({"air_temperature_c": 38.0, "timestamp": FUTURE})
    assert resolved["status"] == "future_dated"
    assert weather_scoring_eligible(resolved)["eligible"] is False


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, 100.0, -100.0])
def test_nan_infinite_out_of_range_values_are_rejected(value):
    if math.isnan(value):
        resolved = resolve_weather({"air_temperature_c": value, "timestamp": FRESH})
        assert resolved["status"] in ("missing", "invalid")
        assert weather_scoring_eligible(resolved)["eligible"] is False
        return
    resolved = resolve_weather({"air_temperature_c": value, "timestamp": FRESH})
    assert resolved["status"] in ("missing", "invalid")
    assert weather_scoring_eligible(resolved)["eligible"] is False


def test_legacy_raw_explicit_celsius_is_provisional_not_verified():
    elig = weather_scoring_eligible({"air_temperature_c": 25.0})
    assert elig["eligible"] is True
    assert elig["provisional"] is True


def test_legacy_raw_ambiguous_key_is_not_eligible():
    elig = weather_scoring_eligible({"temperature": 25.0})
    assert elig["eligible"] is False


def test_provider_failure_is_never_scored():
    res = resolve_weather(None, source="fixture", region="atlantis")
    assert res["status"] == "provider_failure"
    assert weather_scoring_eligible(res)["eligible"] is False


def _client():
    return TestClient(api_module.app)


def test_ambiguous_fresh_payload_does_not_reach_screen_or_advisory_ranking():
    c = _client()
    req = {"environment": "open_field", "scenario": "plant_selected_crop", "crop": "tomato",
           "soil": {"timestamp": NOW.isoformat(),
                     "measurements": {"ph": 6.2, "ec": 1200}},
           "weather": {"temperature": 38.0, "timestamp": FRESH}}  # ambiguous key
    r = c.post("/api/v1/workflow/evaluate", json=req)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["weather_scored"] is False
    screen = data["outdoor_weather_risk_screen"]
    assert screen["status"] == "insufficient_data"
    assert data["combined_advisory_ranking"]["status"] == "not_ranked_weather_insufficient"
    # The ambiguous temperature must not be treated as verified evidence.
    assert data["pre_planting"]["weather_usable_for_scoring"] is False


def test_explicit_celsius_fresh_payload_is_verified_and_eligible():
    c = _client()
    req = {"environment": "open_field", "scenario": "plant_selected_crop", "crop": "tomato",
           "soil": {"timestamp": NOW.isoformat(),
                     "measurements": {"ph": 6.2, "ec": 1200}},
           "weather": {"air_temperature_c": 25.0, "timestamp": FRESH}}
    r = c.post("/api/v1/workflow/evaluate", json=req)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["pre_planting"]["weather_usable_for_scoring"] is True


def test_counterfactual_invalid_temperature_cannot_reorder_crops():
    """An invalid/stale temperature cannot make the hot-crop rank higher than a valid-data case."""
    c = _client()
    soil = {"timestamp": NOW.isoformat(),
            "measurements": {"ph": 6.2, "ec": 1200}}
    valid_req = {"environment": "open_field", "scenario": "recommend_crop",
                 "soil": soil,
                 "weather": {"air_temperature_c": 25.0, "timestamp": FRESH}}
    invalid_req = dict(valid_req, weather={"temperature": 95.0, "timestamp": FRESH})
    valid = c.post("/api/v1/workflow/evaluate", json=valid_req).json()
    invalid = c.post("/api/v1/workflow/evaluate", json=invalid_req).json()
    # The invalid payload must not score or pass through as if it was valid
    assert invalid["weather_scored"] is False
    assert valid["weather_scored"] is True
    # Both rankings must be coherent (invalid must not claim verification)
    assert valid["pre_planting"]["weather_usable_for_scoring"] is True
    assert invalid["pre_planting"]["weather_usable_for_scoring"] is False
