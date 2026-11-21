"""P1-1: evidence actually flows — fixture path injection, unit validation,
wind-unit conversion, effective-location reporting in weather_location/provenance.

Uses isolated temporary fixture files and mocked network only. Never live.
"""
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

import services.weather_provider as wp
from services.weather_provider import (
    FixtureWeatherProvider, HttpWeatherProvider, WeatherProviderError,
    normalize_injected_weather, resolve_weather,
)


def test_fixture_provider_uses_configured_fixtures_path(monkeypatch, tmp_path):
    """AGRISENCE_WEATHER_FIXTURES or config.fixtures_path is used, not the default."""
    fixture = {
        "regions": {
            "giza": {"air_temperature_c": 27.42,
                     "fetched_at": (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat(),
                     "source": "fixture:injected"},
        }
    }
    path = tmp_path / "fixtures.json"
    path.write_text(json.dumps(fixture))
    monkeypatch.setenv("AGRISENCE_WEATHER_PROVIDER", "fixture")
    monkeypatch.setenv("AGRISENCE_WEATHER_FIXTURES", str(path))
    monkeypatch.setenv("AGRISENCE_WEATHER_REGION", "giza")
    res = resolve_weather(None, source="fixture", region="giza", farm="F1", plot="P1")
    assert res["status"] == "fresh"
    assert res["air_temperature_c"] == 27.42
    assert res["provenance"]["source"] == "fixture:giza"


def test_http_provider_rejects_unsupported_declared_temperature_unit():
    provider = HttpWeatherProvider()
    payload = {
        "timezone": "Africa/Cairo",
        "current": {
            "time": "2026-11-20T12:00",
            "temperature_2m": 27.5,
            "wind_speed_10m": 5.0,
        },
        "current_units": {
            "temperature_2m": "°F",
            "relative_humidity_2m": "%",
            "precipitation": "mm",
            "wind_speed_10m": "km/h",
        },
    }
    with pytest.raises(WeatherProviderError, match="unsupported temperature unit"):
        provider._parse_open_meteo(payload, datetime.now(timezone.utc))


def _payload(wind_unit, **extra):
    payload = {
        "timezone": "Africa/Cairo",
        "current": {
            "time": "2026-11-20T12:00",
            "temperature_2m": 27.5,
            "wind_speed_10m": 10.0,
        },
        "current_units": {
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "precipitation": "mm",
            "wind_speed_10m": wind_unit,
        },
        **extra,
    }
    return payload


def _mock_response(payload):
    body = json.dumps(payload).encode("utf-8")
    class _Resp:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self): return body
    return _Resp()


def _fetch(payload):
    provider = HttpWeatherProvider()
    with patch("urllib.request.urlopen", side_effect=lambda *a, **k: _mock_response(payload)):
        return provider.fetch("cairo", now=datetime.now(timezone.utc))


def test_wind_units_m_per_s_are_converted_to_kmh():
    reading = _fetch(_payload("m/s"))
    assert reading["wind_speed_kmh"] == pytest.approx(36.0, abs=0.1)
    assert reading["wind_speed_note"] == "converted from m/s (x3.6)"


def test_wind_units_kmh_pass_through():
    reading = _fetch(_payload("km/h"))
    assert reading["wind_speed_kmh"] == 10.0


def test_wind_units_unknown_omitted_not_relabeled():
    reading = _fetch(_payload("knots"))
    assert "wind_speed_kmh" not in reading
    assert reading["units_detail"]["wind_speed_10m"] == "knots"


def test_wind_unit_missing_omitted_not_relabeled():
    payload = _payload(None)
    payload["current_units"].pop("wind_speed_10m")
    reading = _fetch(payload)
    assert "wind_speed_kmh" not in reading


def test_hourly_wind_m_per_s_is_converted():
    # Forecast entries must be valid (timezone-aware, within the 24h horizon)
    # to be usable; construct the timestamp relative to the test clock.
    payload = _payload("m/s")
    future_local = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    payload["hourly"] = {
        "time": [future_local],
        "temperature_2m": [27.5],
        "wind_speed_10m": [5.0],
    }
    payload["hourly_units"] = {"temperature_2m": "°C", "wind_speed_10m": "m/s"}
    reading = _fetch(payload)
    assert reading["hourly_forecast"][0]["wind_speed_kmh"] == pytest.approx(18.0, abs=0.1)


def test_hourly_temperature_unsupported_unit_omits_forecast():
    payload = _payload("km/h")
    payload["hourly"] = {
        "time": [(datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")],
        "temperature_2m": [27.5],
        "wind_speed_10m": [10.0],
    }
    payload["hourly_units"] = {"temperature_2m": "°F", "wind_speed_10m": "km/h"}
    reading = _fetch(payload)
    assert reading.get("hourly_forecast") is None


def test_effective_location_reported_with_provenance(tmp_path):
    """The effective location (trusted farm config) is reported, not just request coords."""
    loc_file = tmp_path / "farm_locations.json"
    loc_file.write_text(json.dumps({"farms": {"al_zahra": {
        "latitude": 29.9, "longitude": 31.1, "region": "giza", "pinned": True}}}))
    monkeypatch_loc = lambda: None
    import services.weather_provider as weather_provider
    old = weather_provider.load_farm_locations
    weather_provider.load_farm_locations = lambda *a, **k: json.loads(loc_file.read_text())["farms"]
    try:
        locations = json.loads(loc_file.read_text())["farms"]
        res = weather_provider.resolve_weather(
            None, source="fixture", region="giza", farm="al_zahra", plot="A-7",
            latitude=25.0, longitude=25.0,  # conflict with trusted
        )
    finally:
        weather_provider.load_farm_locations = old
    # Conflict is reported honestly; the effective location is the trusted one.
    assert res["status"] == "location_conflict"
    loc = res["effective_location"]
    assert loc["latitude"] == 29.9
    assert loc["longitude"] == 31.1
    assert loc["region"] == "giza"
    assert loc["source"] == "trusted_farm_config"


def test_effective_location_reported_for_fixture_fresh(tmp_path):
    monkeypatch_env = dict(
        AGRISENCE_WEATHER_PROVIDER="fixture",
        AGRISENCE_WEATHER_FIXTURES=str(tmp_path / "f.json"),
        AGRISENCE_WEATHER_REGION="giza",
    )
    fixture = {"regions": {"giza": {"air_temperature_c": 22.0,
                                    "fetched_at": (datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat()}}}
    (tmp_path / "f.json").write_text(json.dumps(fixture))
    import services.weather_provider as weather_provider
    locations = {"al_zahra": {"region": "giza"}}
    old = weather_provider.load_farm_locations
    weather_provider.load_farm_locations = lambda *a, **k: locations
    try:
        monkeypatch = None
        import os
        old_env = {k: os.environ.get(k) for k in monkeypatch_env}
        os.environ.update(monkeypatch_env)
        try:
            res = weather_provider.resolve_weather(None, source="fixture", region="giza", farm="al_zahra", plot="A-7")
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    finally:
        weather_provider.load_farm_locations = old
    assert res["status"] == "fresh"
    eff = res["effective_location"]
    assert eff["region"] == "giza"
    assert eff["source"] == "trusted_farm_config"
    assert res["provenance"]["effective_location"]["region"] == "giza"
