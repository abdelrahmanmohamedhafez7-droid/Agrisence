"""M05 tests: scope never leaks, inference opt-in, freshness, no actuation."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest

from api.app import app
from api.scoped_v2 import scoped_store
import services.scoped_climate as climate
from config.settings import SELECTED_FEATURES, REQUIRED_READINGS, MAX_INPUT_AGE_SECONDS

CLIENT = TestClient(app)


def scope(**kwargs):
    value = {
        'farm_id': 'farm1', 'plot_id': 'plot1', 'crop_id': 'cucumber',
        'device_id': 'sim1', 'session_id': 'session1',
    }
    value.update(kwargs)
    return value


def frame(s, i, *, first_time=None, air_temp=26.0):
    first_time = first_time or datetime.now(timezone.utc) - timedelta(minutes=25)
    data = {name: 1.0 for name in SELECTED_FEATURES}
    data['Tair'] = air_temp
    data['Rhair'] = 60.0
    return {
        'scope': s, 'event_id': f'frame-{i}', 'sequence': i,
        'timestamp': (first_time + timedelta(minutes=5*i)).isoformat(),
        'source': 'simulation', 'features': data,
    }


def fill(s, *, air_temp=26.0, first_time=None):
    first_time = first_time or datetime.now(timezone.utc) - timedelta(minutes=25)
    for i in range(REQUIRED_READINGS):
        response = CLIENT.post('/api/v2/readings/scoped', json=frame(
            s, i, first_time=first_time, air_temp=air_temp
        ))
        assert response.status_code == 200, response.text


def query(s, environment='greenhouse'):
    return CLIENT.post('/api/v2/readings/scoped/inference', json={
        'scope': s, 'environment': environment,
    })


@pytest.fixture(autouse=True)
def clean_and_opt_in(monkeypatch):
    scoped_store.clear_for_tests()
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', '1')
    yield
    scoped_store.clear_for_tests()


def test_disabled_by_default(monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', raising=False)
    response = query(scope())
    assert response.status_code == 503


def test_no_readings_fails_closed_and_does_not_call_model(monkeypatch):
    def no_prediction(*a):
        pytest.fail('model must not be invoked without six readings')
    monkeypatch.setattr(climate, '_predict', no_prediction)
    response = query(scope())
    assert response.status_code == 409
    assert response.json()['detail']['code'] == 'insufficient_scoped_readings'


def test_five_readings_not_ready(monkeypatch):
    s = scope()
    for i in range(REQUIRED_READINGS-1):
        assert CLIENT.post('/api/v2/readings/scoped', json=frame(s, i)).status_code == 200
    monkeypatch.setattr(climate, '_predict', lambda *args: pytest.fail('incomplete inference'))
    assert query(s).status_code == 409


def test_two_scopes_infer_from_distinct_windows(monkeypatch):
    a = scope(plot_id='a')
    b = scope(plot_id='b')
    fill(a, air_temp=18.0)
    fill(b, air_temp=32.0)
    called = []
    def mock_predict(crop, values):
        called.append((crop, len(values), values[-1]['Tair']))
        return {'Predicted_Tair': values[-1]['Tair'], 'Predicted_Rhair': values[-1]['Rhair']}
    monkeypatch.setattr(climate, '_predict', mock_predict)
    outa = query(a)
    outb = query(b)
    assert outa.status_code == outb.status_code == 200
    assert called == [('cucumber', 6, 18.0), ('cucumber', 6, 32.0)]
    assert outa.json()['scope']['plot_id'] == 'a'
    assert outb.json()['scope']['plot_id'] == 'b'
    assert outa.json()['prediction']['Predicted_Tair'] == 18.0
    assert outb.json()['prediction']['Predicted_Tair'] == 32.0
    assert outb.json()['last_sequence'] == 5
    for out in [outa.json(), outb.json()]:
        assert out['rule3_evaluated'] is False
        assert out['rule4_evaluated'] is False
        assert out['physical_command_sent'] is False
        assert out['simulation_command_sent'] is False
        assert out['persistent_storage'] is False
        assert out['legacy_v1_cycle_used'] is False


@pytest.mark.parametrize('variant', [
    {'farm_id':'farm2'}, {'plot_id':'plot2'}, {'crop_id':'tomato'},
    {'device_id':'device2'}, {'session_id':'session2'},
])
def test_all_five_scope_dimensions_are_required(monkeypatch, variant):
    seed = scope()
    fill(seed)
    monkeypatch.setattr(climate, '_predict', lambda *args: pytest.fail('scope leak'))
    result = query(scope(**variant))
    assert result.status_code == 409
    assert result.json()['detail']['code'] == 'insufficient_scoped_readings'


def test_reject_open_field_and_unknown_extra_fields():
    assert query(scope(), environment='open_field').status_code == 422
    assert CLIENT.post('/api/v2/readings/scoped/inference', json={
        'scope': scope(), 'environment':'greenhouse', 'execute_actuator': True,
    }).status_code == 422


def test_stale_full_window_is_rejected(monkeypatch):
    when = datetime.now(timezone.utc) - timedelta(minutes=25, seconds=MAX_INPUT_AGE_SECONDS+120)
    s=scope()
    fill(s, first_time=when)
    monkeypatch.setattr(climate, '_predict', lambda *args: pytest.fail('stale inference'))
    result=query(s)
    assert result.status_code == 409
    assert result.json()['detail']['code'] == 'stale_scoped_readings'


def test_model_error_is_reported_without_hardware(monkeypatch):
    s=scope()
    fill(s)
    def failing_model(*args):
        raise RuntimeError('internal filesystem path secret')
    monkeypatch.setattr(climate, '_predict', failing_model)
    result=query(s)
    assert result.status_code == 503
    assert result.json()['detail']['code'] == 'model_unavailable'
    assert 'secret' not in str(result.json())
    assert CLIENT.post('/api/v2/readings/scoped/status',json=s).json()['readings_collected'] == 6


def test_unsupported_crop_fails_closed(monkeypatch):
    s=scope(crop_id='lettuce')
    fill(s)
    def unsupported(*args):
        raise climate.ScopedClimateError(422, 'unsupported_crop_model', 'No model')
    monkeypatch.setattr(climate, '_predict', unsupported)
    result=query(s)
    assert result.status_code == 422
    assert result.json()['detail']['code'] == 'unsupported_crop_model'


def test_snapshot_is_an_independent_copy(monkeypatch):
    from services.scoped_readings import ScopeKey
    s=scope()
    fill(s)
    sk=ScopeKey(**s)
    history, last_seq=scoped_store.snapshot_for_inference(sk)
    assert last_seq==5 and len(history)==6
    history[0]['Tair']=999
    current, _=scoped_store.snapshot_for_inference(sk)
    assert current[0]['Tair']==26.0


def test_ready_prediction_does_not_touch_legacy_buffer(monkeypatch):
    import api.app as legacy
    prior=len(legacy.buffer)
    s=scope()
    fill(s)
    monkeypatch.setattr(climate, '_predict', lambda c, h: {'Predicted_Tair': h[-1]['Tair']})
    assert query(s).status_code==200
    assert len(legacy.buffer)==prior
    assert CLIENT.post('/api/v2/readings/scoped/status',json=s).json()['readings_collected']==6


def test_registry_enabled_crop_only(monkeypatch):
    import json
    from config.settings import BASE_DIR
    monkeypatch.setattr(climate, '_router', None)
    monkeypatch.setattr(climate, '_router_fingerprint', None)
    class DummyRouter:
        def __init__(self, path):
            self.path=path
        def list_crops(self):
            return [{'id':'tomato','enabled':True}, {'id':'cucumber','enabled':False}]
        def predict(self,crop,readings):
            raise AssertionError('disabled crop must not predict')
    import models.crop_model_router as registry
    monkeypatch.setattr(registry, 'CropModelRouter', DummyRouter)
    with pytest.raises(climate.ScopedClimateError, match='No enabled climate model'):
        climate._predict('cucumber', [])
