"""Gate04 M03 deterministic weather integration; never calls external network."""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from api.app import app
from services.weather_context import WeatherContextService

CLIENT = TestClient(app)


def provider_payload():
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    vars = ("temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m")
    units = {"temperature_2m": "°C", "relative_humidity_2m": "%", "precipitation": "mm", "wind_speed_10m": "km/h"}
    current = {"time": now.isoformat(), "temperature_2m": 27.0, "relative_humidity_2m": 62.0, "precipitation": 0.1, "wind_speed_10m": 8.0}
    hourly = {"time": [(now + timedelta(hours=i)).isoformat() for i in range(25)]}
    for key in vars:
        hourly[key] = [current[key] for _ in range(25)]
    return {"current": current, "current_units": units, "hourly": hourly, "hourly_units": units}


def soil():
    return {"timestamp": datetime.now(timezone.utc).isoformat(),
            "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 45, "soil_temperature": 23.5},
            "npk_mode": "device_reported_unverified"}


def request_for(environment, scenario, crop):
    return {"environment": environment, "scenario": scenario, "crop": crop,
            "soil": soil(), "latitude": 30.25, "longitude": 31.1}


def test_fetch_builds_valid_request_and_normalizes_forecast():
    called = []
    def fake_fetch(url):
        called.append(url)
        return provider_payload()
    service = WeatherContextService(fetch=fake_fetch)
    result = service.resolve(30.25, 31.1)
    assert result["status"] == "completed"
    assert result["weather"]["air_temperature_c"] == 27.0
    assert result["weather"]["relative_humidity_pct"] == 62.0
    assert len(result["hourly_forecast"]) == 24
    assert all("timestamp_utc" in h for h in result["hourly_forecast"])
    query = parse_qs(urlparse(called[0]).query)
    assert query["timezone"] == ["UTC"]
    assert query["forecast_hours"] == ["24"]
    assert set(query["current"][0].split(',')) == {"temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m"}
    assert service.resolve(30.25, 31.1)["cache_hit"] is True
    assert len(called) == 1
    assert service.resolve(30.25, 31.10001)["status"] == "completed"
    assert len(called) == 2


def test_missing_location_and_provider_error_do_not_fabricate_values():
    service = WeatherContextService(fetch=lambda url: (_ for _ in ()).throw(TimeoutError("network outage")))
    assert service.resolve(None, None)["status"] == "location_required"
    result = service.resolve(30.0, 31.0)
    assert result["status"] == "provider_unavailable"
    assert result["weather"] is None
    assert result["hourly_forecast"] == []


def test_stale_weather_and_wrong_units_rejected():
    stale = provider_payload()
    stale["current"]["time"] = (datetime.now(timezone.utc)-timedelta(hours=5)).isoformat()
    assert WeatherContextService(fetch=lambda _: stale).resolve(30.1, 31.2)["status"] == "stale"
    bad = provider_payload()
    bad["current_units"]["temperature_2m"] = "°F"
    result = WeatherContextService(fetch=lambda _: bad).resolve(30.1, 31.2)
    assert result["status"] == "provider_unavailable"
    assert result["weather"] is None


def test_user_supplied_weather_does_not_trigger_http():
    service = WeatherContextService(fetch=lambda _: (_ for _ in ()).throw(AssertionError("no network expected")))
    assert service.resolve(None, None, {"air_temperature": 25})["status"] == "provided_unverified"


@pytest.mark.parametrize('environment', ['open_field','greenhouse'])
@pytest.mark.parametrize('scenario,crop', [
    ('recommend_crop',None), ('plant_selected_crop','tomato'),
    ('monitor_existing_crop','cucumber'),
])
def test_weather_is_present_in_each_six_workflows(monkeypatch, environment, scenario, crop):
    from api import unified_workflow
    called = []
    def stub(lat, lon, supplied):
        called.append((lat,lon,supplied))
        return {"status":"completed", "source":"test_open_meteo", "weather": {
            "air_temperature_c": 27.0, "air_temperature": 27.0,
            "relative_humidity_pct": 62.0, "air_humidity": 62.0,
        }, "hourly_forecast": [], "weather_scored": False}
    monkeypatch.setattr(unified_workflow.weather_service, 'resolve', stub)
    r = CLIENT.post('/api/v1/workflow/evaluate',json=request_for(environment,scenario,crop))
    assert r.status_code == 200, r.text
    data = r.json()
    assert called == [(30.25,31.1,None)]
    assert data['weather_context']['status']=='completed'
    assert data['data_sources']['weather']=='completed'
    assert data['safety']['pump_command_sent'] is False
    if scenario in ('recommend_crop','plant_selected_crop'):
        assert data['pre_planting']['context']['weather']['air_temperature_c'] == 27.0
    elif environment == 'open_field':
        assert data['environment_monitoring']['weather_received'] is True


@pytest.mark.parametrize('environment', ['open_field','greenhouse'])
@pytest.mark.parametrize('scenario,crop', [
    ('recommend_crop',None), ('plant_selected_crop','tomato'),
    ('monitor_existing_crop','cucumber'),
])
def test_no_location_explicitly_marked_missing_without_fetch(monkeypatch, environment, scenario, crop):
    from api import unified_workflow
    monkeypatch.setattr(unified_workflow.weather_service, 'fetch', lambda url: (_ for _ in ()).throw(AssertionError('unexpected http')))
    request = request_for(environment,scenario,crop)
    request.pop('latitude');request.pop('longitude')
    r = CLIENT.post('/api/v1/workflow/evaluate',json=request)
    assert r.status_code==200,r.text
    assert r.json()['weather_context']['status']=='location_required'
    assert r.json()['weather_context']['weather'] is None


@pytest.mark.parametrize('lat,lon', [(30.0,None), (None,31.0), (91,31), (30,181), ("NaN",31)])
def test_invalid_coordinates_rejected_without_actuation(lat,lon):
    request=request_for('greenhouse','monitor_existing_crop','cucumber')
    request['latitude']=lat;request['longitude']=lon
    assert CLIENT.post('/api/v1/workflow/evaluate',json=request).status_code==422


def test_provider_outage_keeps_recommendation_partial_and_safe(monkeypatch):
    from api import unified_workflow
    monkeypatch.setattr(unified_workflow.weather_service, 'fetch', lambda url: (_ for _ in ()).throw(TimeoutError('outage')))
    res=CLIENT.post('/api/v1/workflow/evaluate',json=request_for('open_field','recommend_crop',None))
    assert res.status_code==200, res.text
    body=res.json()
    assert body['weather_context']['status']=='provider_unavailable'
    assert body['outdoor_weather_risk_screen']['status']=='insufficient_data'
    assert body['safety']['pump_command_sent'] is False
    assert body['planting_clearance']['authorized'] is False
