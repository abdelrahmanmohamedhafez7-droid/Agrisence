"""Gate04 M06 safety, scope and Rule3 advisory contract tests."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest

from api.app import app, buffer
from api.scoped_v2 import scoped_store
import services.scoped_climate as climate
import services.scoped_rule3 as review
from config.settings import REQUIRED_READINGS, SELECTED_FEATURES
from rules.common import Result, INSUFFICIENT

CLIENT = TestClient(app)


def _scope(**kwargs):
    s = dict(farm_id='farm6', plot_id='plot6', crop_id='cucumber',
             device_id='sim6', session_id='run6')
    s.update(kwargs)
    return s


def _fill(scope, *, temperature=27.0, humidity=60.0):
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for i in range(REQUIRED_READINGS):
        features = {key: 1.0 for key in SELECTED_FEATURES}
        features.update(Tair=temperature, Rhair=humidity, CO2air=510.0,
                        Tout=18.0, Rhout=75.0, Iglob=100.0)
        r = CLIENT.post('/api/v2/readings/scoped', json={
            'scope': scope, 'event_id': f'event{i}', 'sequence': i,
            'timestamp': (start + timedelta(minutes=5*i)).isoformat(),
            'source':'simulation', 'features': features,
        })
        assert r.status_code == 200, r.text


def _query(scope, **kwargs):
    request = {'scope': scope, 'environment':'greenhouse',
               'growth_stage':'vegetative',
               'local_datetime': datetime.now(timezone.utc).isoformat()}
    request.update(kwargs)
    return CLIENT.post('/api/v2/readings/scoped/environment-review',json=request)


@pytest.fixture(autouse=True)
def _set_local(monkeypatch):
    scoped_store.clear_for_tests()
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setattr(climate, '_predict', lambda crop, rows: {
        'Predicted_Tair': float(rows[-1]['Tair']),
        'Predicted_Rhair': float(rows[-1]['Rhair']),
    })
    yield
    scoped_store.clear_for_tests()


def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', raising=False)
    assert _query(_scope()).status_code == 503


def test_environment_review_requires_same_six_readings():
    result = _query(_scope())
    assert result.status_code == 409
    assert result.json()['detail']['code']=='insufficient_scoped_readings'


def test_review_only_and_no_legacy_buffer():
    baseline=len(buffer)
    s=_scope()
    _fill(s)
    result=_query(s)
    assert result.status_code==200, result.text
    body=result.json()
    assert body['scope']==s and body['readings_used']==6
    assert body['climate']['prediction']['Predicted_Tair']==27.0
    assert body['rule3_evaluated'] is True and body['rule4_evaluated'] is False
    assert body['physical_command_sent'] is False
    assert body['simulation_command_sent'] is False
    assert body['persistent_storage'] is False
    assert body['legacy_v1_cycle_used'] is False
    assert body['decision_summary']['physical_command_authorized'] is False
    assert body['decision_summary']['conflict_detection_status']=='not_implemented'
    assert 'commands' not in body['rule3']['details']
    assert 'automatic_control_enabled' not in body['rule3']['details']
    assert body['rule3']['mode']=='read_only_advisory'
    assert body['rule3']['status'] == INSUFFICIENT  # provisional crop thresholds and DLI
    assert 'light' in body['rule3']['missing']
    assert len(buffer)==baseline


@pytest.mark.parametrize('override', [
    {'farm_id':'other'}, {'plot_id':'other'}, {'crop_id':'tomato'},
    {'device_id':'other'}, {'session_id':'other'},
])
def test_all_five_scope_dimensions_isolated(override):
    _fill(_scope())
    result=_query(_scope(**override))
    assert result.status_code == 409


def test_two_scopes_do_not_interchange_prediction_or_rule3_readings():
    a=_scope(plot_id='a')
    b=_scope(plot_id='b')
    _fill(a,temperature=19.0)
    _fill(b,temperature=36.0)
    res_a=_query(a)
    res_b=_query(b)
    assert res_a.status_code==res_b.status_code==200
    assert res_a.json()['climate']['prediction']['Predicted_Tair']==19.0
    assert res_b.json()['climate']['prediction']['Predicted_Tair']==36.0
    assert res_a.json()['scope_snapshot_sequence']==5
    assert res_b.json()['scope_snapshot_sequence']==5


def test_forbidden_open_field_or_control_fields():
    assert _query(_scope(),environment='open_field').status_code==422
    assert _query(_scope(),execute_actuator=True).status_code==422
    assert _query(_scope(),irrigation={'pump_on': True}).status_code==422


def test_requires_time_zone_aware_local_clock():
    assert _query(_scope(),local_datetime='2026-11-18T09:00:00').status_code==422


def test_reject_unrelated_daypart_clock():
    result=_query(_scope(),local_datetime=(datetime.now(timezone.utc)-timedelta(hours=3)).isoformat())
    assert result.status_code==422
    assert result.json()['detail']['code']=='local_datetime_out_of_window'


def test_predicted_temperature_must_be_finite(monkeypatch):
    _fill(_scope())
    monkeypatch.setattr(climate, '_predict', lambda *a: {
        'Predicted_Tair':float('nan'), 'Predicted_Rhair': 80.0,
    })
    result=_query(_scope())
    assert result.status_code==422
    assert result.json()['detail']['code']=='invalid_climate_prediction'


def test_executable_command_from_future_rule_version_is_blocked(monkeypatch):
    _fill(_scope())
    monkeypatch.setattr(review, 'assess_greenhouse', lambda **kwargs: Result(
        rule='3_greenhouse', status=INSUFFICIENT,
        details={'commands':[{'action':'on','executable':True}]},
    ))
    response=_query(_scope())
    assert response.status_code==503
    assert response.json()['detail']['code']=='unsafe_rule3_output'


def test_unknown_stage_returns_non_authoritative_insufficient_data():
    _fill(_scope())
    response=_query(_scope(),growth_stage='not_in_profile')
    assert response.status_code==200
    assert response.json()['rule3']['status']==INSUFFICIENT
    assert 'crop_stage_air_requirements' in response.json()['rule3']['missing']


def test_rule3_profile_resolves_when_cwd_is_not_project(monkeypatch, tmp_path):
    _fill(_scope())
    monkeypatch.chdir(tmp_path)
    result=_query(_scope())
    assert result.status_code == 200, result.text
    assert result.json()['rule3']['status']==INSUFFICIENT
