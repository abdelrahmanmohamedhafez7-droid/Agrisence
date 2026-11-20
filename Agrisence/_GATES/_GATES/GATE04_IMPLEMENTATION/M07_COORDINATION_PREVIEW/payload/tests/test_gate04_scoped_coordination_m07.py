"""M07: read-only, same-scope, simulation-only Rule3/Rule4 coordination preview."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest

from api.app import app, buffer
from api.scoped_v2 import scoped_store
import services.scoped_climate as climate
import services.scoped_coordination as coord
from config.settings import REQUIRED_READINGS, SELECTED_FEATURES
from rules.common import Result, INSUFFICIENT

CLIENT = TestClient(app)


def _scope(**changes):
    raw = dict(farm_id='m07farm', plot_id='m07plot', crop_id='cucumber',
               device_id='dev', session_id='session')
    raw.update(changes)
    return raw


def _fill(scope=None):
    scope = scope or _scope()
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for i in range(REQUIRED_READINGS):
        features = {key: 1.0 for key in SELECTED_FEATURES}
        features.update(Tair=24.0, Rhair=70.0, CO2air=480.0,
                        Tout=19.0, Rhout=68.0, Iglob=100.0)
        r = CLIENT.post('/api/v2/readings/scoped', json={
            'scope': scope, 'event_id': f'event{i}', 'sequence': i,
            'timestamp': (start+timedelta(minutes=5*i)).isoformat(),
            'source': 'simulation', 'features': features,
        })
        assert r.status_code == 200, r.text


def _irrigation(scope=None, *, when=None):
    now = when or datetime.now(timezone.utc)
    return {
        'scope': scope or _scope(), 'source': 'simulation',
        'medium': 'peat_perlite', 'method': 'capacitive_calibrated',
        'moisture': {'value': 24.0, 'timestamp': now.isoformat()},
        'tank': {'value': 80.0, 'timestamp': now.isoformat()},
        'dose': {}, 'state': {},
    }


def _post(scope=None, *, irrigation=None, **overrides):
    payload = {
        'scope': scope or _scope(), 'environment': 'greenhouse',
        'growth_stage': 'vegetative',
        'local_datetime': datetime.now(timezone.utc).isoformat(),
    }
    if irrigation is not None:
        payload['irrigation'] = irrigation
    payload.update(overrides)
    return CLIENT.post('/api/v2/readings/scoped/coordination-preview', json=payload)


@pytest.fixture(autouse=True)
def _set_local(monkeypatch):
    scoped_store.clear_for_tests()
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', '1')
    monkeypatch.setattr(climate, '_predict', lambda crop, readings: {
        'Predicted_Tair': float(readings[-1]['Tair']),
        'Predicted_Rhair': float(readings[-1]['Rhair']),
    })
    yield
    scoped_store.clear_for_tests()


def test_default_off(monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', raising=False)
    assert _post().status_code == 503


def test_requires_scoped_climate_window():
    r = _post(irrigation=_irrigation())
    assert r.status_code == 409
    assert r.json()['detail']['code'] == 'insufficient_scoped_readings'


def test_read_only_rule3_only_when_no_irrigation():
    _fill()
    base_len = len(buffer)
    r = _post()
    assert r.status_code == 200, r.text
    result = r.json()
    assert result['rule3_evaluated'] is True
    assert result['rule4_evaluated'] is False
    assert result['rule4'] is None
    assert result['decision_summary']['component_trace'][2] == {'component': 'rule4', 'status': 'not_requested'}
    assert result['decision_summary']['conflict_detection_status'] == 'not_implemented'
    assert result['physical_command_sent'] is False
    assert result['simulation_command_sent'] is False
    assert result['irrigation_state_persisted'] is False
    assert len(buffer) == base_len


def test_rule4_simulation_preview_is_blocked_by_unverified_threshold():
    _fill()
    r = _post(irrigation=_irrigation())
    assert r.status_code == 200, r.text
    data = r.json()
    assert data['rule4_evaluated'] is True
    assert data['rule4']['status'] == INSUFFICIENT
    assert 'verified_moisture_threshold' in data['rule4']['missing']
    assert data['rule4']['details']['decision'] == 'blocked_unverified_threshold'
    assert data['rule3']['status'] == INSUFFICIENT
    assert 'light' in data['decision_summary']['missing']
    assert 'verified_moisture_threshold' in data['decision_summary']['missing']
    assert data['decision_summary']['physical_command_authorized'] is False
    assert data['decision_summary']['simulation_command_authorized'] is False
    assert data['physical_command_sent'] is False
    assert data['simulation_command_sent'] is False
    assert 'pump_on' not in data['rule4']['details']
    assert 'irrigating_next' not in data['rule4']['details']
    assert data['decision_summary']['conflict_detection_status'] == 'not_implemented'


@pytest.mark.parametrize('change', [
    {'farm_id': 'other'}, {'plot_id': 'other'}, {'crop_id': 'tomato'},
    {'device_id': 'other'}, {'session_id': 'other'},
])
def test_reject_cross_scope_irrigation_observations(change):
    _fill()
    r = _post(irrigation=_irrigation(_scope(**change)))
    assert r.status_code == 422
    assert r.json()['detail']['code'] == 'irrigation_scope_mismatch'


def test_reject_stale_external_irrigation_observation():
    _fill()
    r = _post(irrigation=_irrigation(when=datetime.now(timezone.utc)-timedelta(minutes=16)))
    assert r.status_code == 409
    assert r.json()['detail']['code'] == 'irrigation_observation_out_of_window'


def test_reject_future_observation():
    _fill()
    r = _post(irrigation=_irrigation(when=datetime.now(timezone.utc)+timedelta(minutes=2)))
    assert r.status_code == 409


def test_refuse_real_source():
    _fill()
    irrigation = _irrigation(); irrigation['source'] = 'hardware'
    assert _post(irrigation=irrigation).status_code == 422


def test_refuse_forbidden_actuation_flags():
    _fill()
    assert _post(irrigation=_irrigation(), pump_on=True).status_code == 422
    irrigation = _irrigation(); irrigation['execute_actuator'] = True
    assert _post(irrigation=irrigation).status_code == 422


def test_refuse_unsupported_environment():
    assert _post(environment='open_field').status_code == 422


def test_refuse_naive_observation_clock():
    _fill()
    irrigation = _irrigation(); irrigation['moisture']['timestamp'] = '2026-11-18T01:00:00'
    assert _post(irrigation=irrigation).status_code == 422


def test_fail_closed_for_accidentally_executable_rule4(monkeypatch):
    _fill()
    monkeypatch.setattr(coord, 'greenhouse_irrigation_decision', lambda **kwargs: Result(
        rule='4_irrigation_greenhouse', status=INSUFFICIENT,
        details={'pump_on': True, 'decision': 'should_never_appear'},
    ))
    r = _post(irrigation=_irrigation())
    assert r.status_code == 503
    assert r.json()['detail']['code'] == 'unsafe_rule4_output'


def test_fail_closed_for_executable_command(monkeypatch):
    _fill()
    monkeypatch.setattr(coord, 'greenhouse_irrigation_decision', lambda **kwargs: Result(
        rule='4_irrigation_greenhouse', status=INSUFFICIENT,
        details={'commands': [{'action':'pump','executable':True}]},
    ))
    r = _post(irrigation=_irrigation())
    assert r.status_code == 503


def test_two_scopes_independent_decision_traces():
    a = _scope(plot_id='a'); b = _scope(plot_id='b')
    _fill(a); _fill(b)
    ra = _post(a, irrigation=_irrigation(a))
    rb = _post(b)
    assert ra.status_code == rb.status_code == 200
    assert ra.json()['rule4_evaluated'] is True
    assert rb.json()['rule4_evaluated'] is False
    assert ra.json()['scope']['plot_id']=='a'
    assert rb.json()['scope']['plot_id']=='b'


def test_reject_extra_instruction_nested_in_dose_or_state():
    _fill()
    irrigation = _irrigation()
    irrigation['dose']['pump_on'] = True
    assert _post(irrigation=irrigation).status_code == 422
    irrigation = _irrigation()
    irrigation['state']['execute'] = True
    assert _post(irrigation=irrigation).status_code == 422
