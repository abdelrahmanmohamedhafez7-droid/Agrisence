"""P1A: six-journey external-weather contract, safe partial results. Pure/read-only."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from services.weather_context import WeatherContextService
from services.workflow_graph import load_graph, validate_graph, WorkflowGraphError


def weather_payload(*, omit_current=(), hourly=True, stale=False, wrong_current_unit=None):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    if stale:
        now -= timedelta(hours=5)
    variables = ('temperature_2m', 'relative_humidity_2m', 'precipitation', 'wind_speed_10m')
    vals = {'temperature_2m': 26.5, 'relative_humidity_2m': 54.0,
            'precipitation': 0.0, 'wind_speed_10m': 14.0}
    units = {'temperature_2m': '°C', 'relative_humidity_2m': '%',
             'precipitation': 'mm', 'wind_speed_10m': 'km/h'}
    current = {'time': now.isoformat(), **{k: v for k, v in vals.items() if k not in omit_current}}
    if wrong_current_unit:
        units[wrong_current_unit] = 'garbled'
    out = {'current': current, 'current_units': units}
    if hourly:
        hours = [now + timedelta(hours=i) for i in range(25)]
        out['hourly'] = {'time': [h.isoformat() for h in hours],
                         **{k: [v] * 25 for k, v in vals.items()}}
        out['hourly_units'] = {
            'temperature_2m': '°C', 'relative_humidity_2m': '%',
            'precipitation': 'mm', 'wind_speed_10m': 'km/h'}
    return out


@pytest.mark.parametrize('environment', ('open_field', 'greenhouse'))
@pytest.mark.parametrize('scenario', ('plant_selected_crop', 'recommend_crop', 'monitor_existing_crop'))
def test_all_six_plans_contain_external_weather_node(environment, scenario):
    graph = load_graph()
    seq = graph['plans'][f'{environment}:{scenario}']['sequence']
    assert seq.count('weather_context') == 1
    assert seq.index('rule1') < seq.index('weather_context')
    if scenario != 'monitor_existing_crop':
        assert seq.index('weather_context') < seq.index('rule2')
    assert validate_graph(graph)['plans_validated'] == 6


@pytest.mark.parametrize('environment', ('open_field', 'greenhouse'))
@pytest.mark.parametrize('scenario', ('plant_selected_crop', 'recommend_crop', 'monitor_existing_crop'))
def test_all_six_plans_reject_missing_external_weather(environment, scenario):
    graph = copy.deepcopy(load_graph())
    graph['plans'][f'{environment}:{scenario}']['sequence'].remove('weather_context')
    with pytest.raises(WorkflowGraphError, match='Every workflow must declare external weather'):
        validate_graph(graph)


def test_full_provider_contract_includes_rain_wind_and_hourly_forecast():
    service = WeatherContextService(fetch=lambda _: weather_payload())
    result = service.resolve(30.0, 31.0)
    assert result['status'] == 'completed'
    assert result['missing_current_fields'] == []
    assert result['forecast_available'] is True
    assert len(result['hourly_forecast']) == 24
    assert result['weather']['wind_speed_kmh'] == 14.0
    assert result['weather']['precipitation_mm'] == 0.0
    assert result['weather_scored'] is False
    assert service.resolve(30.0, 31.0)['cache_hit'] is True


@pytest.mark.parametrize('missing', ('precipitation', 'wind_speed_10m'))
def test_missing_current_rain_or_wind_cannot_claim_complete(missing):
    service = WeatherContextService(fetch=lambda _: weather_payload(omit_current=(missing,)))
    result = service.resolve(30.0, 31.0)
    assert result['status'] == 'partial'
    assert result['missing_current_fields']
    assert result['forecast_available'] is True
    assert result['weather_scored'] is False


def test_no_forecast_remains_partial_and_no_fake_forecast():
    r = WeatherContextService(fetch=lambda _: weather_payload(hourly=False)).resolve(30.0, 31.0)
    assert r['status'] == 'partial'
    assert r['forecast_available'] is False
    assert r['hourly_forecast'] == []


@pytest.mark.parametrize('field', ('temperature_2m', 'relative_humidity_2m', 'precipitation', 'wind_speed_10m'))
def test_wrong_current_units_fail_closed(field):
    r = WeatherContextService(fetch=lambda _: weather_payload(wrong_current_unit=field)).resolve(30.0, 31.0)
    assert r['status'] == 'provider_unavailable'
    assert r['weather'] is None
    assert r['weather_scored'] is False


def test_stale_current_and_offline_never_fabricate_weather():
    stale = WeatherContextService(fetch=lambda _: weather_payload(stale=True)).resolve(30.0, 31.0)
    assert stale['status'] == 'stale' and stale['weather'] is None
    offline = WeatherContextService(fetch=lambda _: (_ for _ in ()).throw(TimeoutError('offline')))
    assert offline.resolve(30.0, 31.0)['status'] == 'provider_unavailable'
    assert offline.resolve(None, None)['status'] == 'location_required'


def test_caller_supplied_weather_never_counts_as_verified_provider_fetch():
    service = WeatherContextService(fetch=lambda _: (_ for _ in ()).throw(AssertionError('external call unexpected')))
    result = service.resolve(30.0,31.0,{'air_temperature_c':26.0})
    assert result['status'] == 'provided_unverified'
    assert result['weather_scored'] is False
