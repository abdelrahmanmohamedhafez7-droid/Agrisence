"""P0-B regression: Open-Meteo HTTP provider must request current + hourly forecast
with documented parameters and parse them honestly. Never mocked-as-real claims."""
import io
import json
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from services.weather_provider import HttpWeatherProvider, WeatherProviderError


def _payload(**overrides):
    # Forecast entry times are constructed clock-relative (local Cairo time) so
    # they fall inside the 24h horizon window under the P0-2 horizon filter.
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    local_now = datetime.now(ZoneInfo("Africa/Cairo"))
    def future_local(hours):
        return (local_now + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")
    payload = {
        "latitude": 30.0,
        "longitude": 31.2,
        "timezone": "Africa/Cairo",
        "current": {
            "time": future_local(0),
            "temperature_2m": 27.5,
            "relative_humidity_2m": 69.0,
            "precipitation": 0.0,
            "wind_speed_10m": 12.5,
        },
        "current_units": {
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "precipitation": "mm",
            "wind_speed_10m": "km/h",
        },
        "hourly": {
            "time": [future_local(1), future_local(2), future_local(3)],
            "temperature_2m": [27.5, 28.0, 27.9],
            "relative_humidity_2m": [69.0, 68.0, 67.5],
            "precipitation": [0.0, 0.0, 0.3],
            "wind_speed_10m": [12.5, 15.0, 14.5],
        },
        "hourly_units": {
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "precipitation": "mm",
            "wind_speed_10m": "km/h",
        },
        "utc_offset_seconds": 7200,
        "timezone_abbreviation": "EEST",
    }
    payload.update(overrides)
    return payload


def _mock_response(payload):
    body = json.dumps(payload).encode("utf-8")
    class _Resp:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return body
    return _Resp()


def _fetch(payload):
    provider = HttpWeatherProvider(base_url="https://api.open-meteo.com/v1/forecast")
    captured = {}

    def fake_urlopen(url, timeout=None):
        captured["url"] = url
        return _mock_response(payload)

    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        reading = provider.fetch("cairo", now=datetime.now(timezone.utc))
    return reading, captured.get("url")


def test_request_uses_documented_wind_speed_parameter():
    _, url = _fetch(_payload())
    assert "wind_speed_10m" in url
    assert "windspeed_10m" not in url


def test_request_asks_for_current_and_hourly_forecast_window():
    _, url = _fetch(_payload())
    assert "current=temperature_2m" in url
    assert "hourly=temperature_2m" in url
    assert "forecast_hours=24" in url
    assert "relative_humidity_2m" in url
    assert "precipitation" in url


def test_parses_current_temperature_humidity_precipitation_wind():
    reading, _ = _fetch(_payload())
    assert reading["air_temperature_c"] == 27.5
    assert reading["relative_humidity_pct"] == 69.0
    assert reading["precipitation_mm"] == 0.0
    assert reading["wind_speed_kmh"] == 12.5
    assert reading["unit_verified"] is True
    assert reading["units_detail"]["wind_speed_10m"] == "km/h"


def test_parses_hourly_forecast_with_utc_timestamps_and_units():
    reading, _ = _fetch(_payload())
    assert reading["forecast_horizon_hours"] == 24
    assert isinstance(reading["hourly_forecast"], list)
    assert len(reading["hourly_forecast"]) == 3
    first = reading["hourly_forecast"][0]
    assert first["temperature_2m"] == 27.5
    assert first["relative_humidity_pct"] == 69.0
    assert first["wind_speed_kmh"] == 12.5
    assert "precipitation_mm" in first
    # Timestamps are normalized to UTC, timezone-aware.
    assert first["time"].endswith("+00:00") or first["time"].endswith("Z")
    assert first["time"] != "2026-11-20T12:00"
    assert reading["hourly_units"]["temperature_2m"] == "°C"


def test_missing_hourly_window_reports_nothing_fabricated():
    payload = _payload()
    payload.pop("hourly")
    payload.pop("hourly_units")
    reading, _ = _fetch(payload)
    assert reading.get("hourly_forecast") is None
    assert reading.get("hourly_units") is None


def test_hourly_window_is_capped_at_24_entries():
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    payload = _payload()
    local_now = datetime.now(ZoneInfo("Africa/Cairo"))
    payload["hourly"] = {
        "time": [(local_now + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(28)],
        "temperature_2m": [25.0 + (h % 5) for h in range(28)],
        "relative_humidity_2m": [60.0] * 28,
        "precipitation": [0.0] * 28,
        "wind_speed_10m": [10.0] * 28,
    }
    payload["hourly_units"] = {
        "temperature_2m": "°C", "relative_humidity_2m": "%",
        "precipitation": "mm", "wind_speed_10m": "km/h",
    }
    reading, _ = _fetch(payload)
    assert len(reading["hourly_forecast"]) <= 24


def test_unparseable_timezone_fails_honestly():
    payload = _payload(timezone="Not/A_Timezone")
    with pytest.raises(WeatherProviderError, match="not resolvable"):
        _fetch(payload)


def test_missing_current_conditions_fails_honestly():
    payload = _payload()
    payload.pop("current")
    with pytest.raises(WeatherProviderError, match="current"):
        _fetch(payload)


def test_no_default_city_without_location():
    provider = HttpWeatherProvider()
    with pytest.raises(WeatherProviderError, match="weather location is required"):
        provider.fetch(None, now=datetime.now(timezone.utc))


def test_request_without_hourly_does_not_fabricate_forecast():
    # Fixture-like degraded payload: only current conditions, no hourly arrays.
    payload = _payload()
    payload.pop("hourly")
    payload.pop("hourly_units")
    payload["hourly"] = None
    reading, _ = _fetch(payload)
    assert reading.get("hourly_forecast") is None


# --- P0-B: stale/unverified weather must never reach the outdoor risk screen
# or advisory ordering (unified workflow path). ---


def test_stale_weather_is_not_screened_and_does_not_reach_advisory_ordering():
    import json
    from datetime import datetime, timezone, timedelta
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    from api.app import app

    c = TestClient(app)
    stale_ts = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    req = {'environment': 'open_field', 'scenario': 'plant_selected_crop', 'crop': 'tomato',
           'soil': {'timestamp': datetime.now(timezone.utc).isoformat(),
                     'measurements': {'ph': 6.2, 'ec': 1200, 'soil_moisture': 40, 'soil_temperature': 22}},
           'weather': {'air_temperature_c': 38, 'timestamp': stale_ts}}
    r = c.post('/api/v1/workflow/evaluate', json=req)
    assert r.status_code == 200, r.text
    result = r.json()
    screen = result['outdoor_weather_risk_screen']
    assert screen['status'] == 'insufficient_data'
    assert screen.get('crop_screening') is None or 'crop_screening' not in screen
    assert screen['weather_provider_status'] == 'stale'
    # No heat-stress risk flag is computed from a stale reading.
    assert 'crop_screening' not in screen
    # The advisory ordering shows no weather-informed ordering.
    assert result['combined_advisory_ranking']['status'] == 'not_ranked_weather_insufficient'


def test_unverified_timestamp_weather_is_not_screened():
    from datetime import datetime, timezone
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    from api.app import app

    c = TestClient(app)
    req = {'environment': 'open_field', 'scenario': 'recommend_crop',
           'soil': {'timestamp': datetime.now(timezone.utc).isoformat(),
                     'measurements': {'ph': 6.2, 'ec': 1200}},
           'weather': {'air_temperature_c': 38}}  # no timestamp: unverified
    r = c.post('/api/v1/workflow/evaluate', json=req)
    assert r.status_code == 200, r.text
    result = r.json()
    screen = result['outdoor_weather_risk_screen']
    assert screen['status'] == 'insufficient_data'
    assert screen['weather_provider_status'] == 'unverified'


def test_fresh_verified_weather_reaches_screen_and_advisory_ordering():
    from datetime import datetime, timezone
        # GC-G06-S02 CP00: /api/v1/workflow/evaluate now requires a verified session,
    # a held workflow:evaluate permission and an authorized farm/plot scope. These
    # callers were anonymous only because the route was unclassified; the session is
    # the boundary, not a test convenience.
    from tests.g01_test_support import authenticated_client as TestClient
    from api.app import app

    c = TestClient(app)
    req = {'environment': 'open_field', 'scenario': 'plant_selected_crop', 'crop': 'tomato',
           'soil': {'timestamp': datetime.now(timezone.utc).isoformat(),
                     'measurements': {'ph': 6.2, 'ec': 1200, 'soil_moisture': 40, 'soil_temperature': 22}},
           'weather': {'air_temperature_c': 38, 'timestamp': datetime.now(timezone.utc).isoformat()}}
    r = c.post('/api/v1/workflow/evaluate', json=req)
    assert r.status_code == 200, r.text
    result = r.json()
    screen = result['outdoor_weather_risk_screen']
    assert screen['status'] == 'qualitative_literature_screening_only'
    assert screen['weather_provider_status'] == 'fresh'
    # Advisory ordering IS produced from a fresh, verified reading (still advisory).
    assert result['combined_advisory_ranking']['status'] != 'not_ranked_weather_insufficient'
