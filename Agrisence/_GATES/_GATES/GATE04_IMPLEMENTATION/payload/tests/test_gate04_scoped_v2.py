"""Gate04/M01-M02: scoped collection is isolated, development-only, and non-actuating."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest

from api.app import app
from api.scoped_v2 import scoped_store
from config.settings import SELECTED_FEATURES


@pytest.fixture(autouse=True)
def _enable_only_this_test(monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', '1')
    scoped_store.clear_for_tests()
    yield
    scoped_store.clear_for_tests()


def scope(**overrides):
    data = {'farm_id':'farm1','plot_id':'plot1','crop_id':'cucumber','device_id':'sim1','session_id':'run1'}
    data.update(overrides)
    return data


def reading(scope_id, index, *, start=None, seq=None, event=None):
    start = start or datetime.now(timezone.utc) - timedelta(minutes=25)
    return {
        'scope': scope_id,
        'event_id': event or f'event-{index}',
        'sequence': index if seq is None else seq,
        'timestamp': (start + timedelta(minutes=5 * index)).isoformat(),
        'source': 'simulation',
        'features': {name: 1.0 for name in SELECTED_FEATURES},
    }


def test_v2_disabled_by_default(monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', raising=False)
    r = TestClient(app).post('/api/v2/readings/scoped', json=reading(scope(), 0))
    assert r.status_code == 503


def test_two_plots_have_independent_six_reading_windows():
    client = TestClient(app)
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    a, b = scope(plot_id='plot1'), scope(plot_id='plot2')
    for index in range(6):
        aa = client.post('/api/v2/readings/scoped', json=reading(a, index, start=start))
        bb = client.post('/api/v2/readings/scoped', json=reading(b, index, start=start))
        assert aa.status_code == bb.status_code == 200
        assert aa.json()['scope']['plot_id'] == 'plot1'
        assert bb.json()['scope']['plot_id'] == 'plot2'
    assert aa.json()['status'] == 'ready'
    assert bb.json()['status'] == 'ready'
    assert aa.json()['readings_collected'] == bb.json()['readings_collected'] == 6
    assert aa.json()['physical_command_sent'] is False
    assert aa.json()['model_inference_performed'] is False


def test_crop_device_session_isolation_and_no_legacy_buffer_mutation():
    import api.app as old_api
    client = TestClient(app)
    before = len(old_api.buffer)
    variants = [scope(), scope(crop_id='tomato'), scope(device_id='sim2'), scope(session_id='run2')]
    for idx, s in enumerate(variants):
        payload = reading(s, 0, event=f'e-{idx}')
        assert client.post('/api/v2/readings/scoped', json=payload).status_code == 200
    for s in variants:
        status = client.post('/api/v2/readings/scoped/status', json=s)
        assert status.status_code == 200
        assert status.json()['readings_collected'] == 1
    assert len(old_api.buffer) == before


def test_bad_features_rejected_without_creating_scope():
    client = TestClient(app)
    payload = reading(scope(), 0)
    payload['features'].pop(SELECTED_FEATURES[0])
    r = client.post('/api/v2/readings/scoped', json=payload)
    assert r.status_code == 422
    assert client.post('/api/v2/readings/scoped/status', json=scope()).json()['readings_collected'] == 0


def test_event_replay_and_nonmonotonic_sequence_rejected():
    client = TestClient(app)
    assert client.post('/api/v2/readings/scoped', json=reading(scope(), 0)).status_code == 200
    replay = client.post('/api/v2/readings/scoped', json=reading(scope(), 0))
    assert replay.status_code == 409
    duplicate_sequence = client.post('/api/v2/readings/scoped', json=reading(scope(), 1, seq=0))
    assert duplicate_sequence.status_code == 409
    assert client.post('/api/v2/readings/scoped/status', json=scope()).json()['readings_collected'] == 1


def test_cadence_restart_is_truthful_and_not_an_error():
    client = TestClient(app)
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    assert client.post('/api/v2/readings/scoped', json=reading(scope(), 0, start=start)).status_code == 200
    res = client.post('/api/v2/readings/scoped', json=reading(scope(), 2, start=start))
    assert res.status_code == 200
    assert res.json()['status'] == 'buffer_restarted'
    assert res.json()['readings_collected'] == 1
    assert res.json()['accepted_sequence'] == 2


def test_strict_scope_future_and_source_fail_closed():
    client = TestClient(app)
    bad = reading(scope(farm_id='bad space'), 0)
    assert client.post('/api/v2/readings/scoped', json=bad).status_code == 422
    bad = reading(scope(), 0)
    bad['source'] = 'esp32'
    assert client.post('/api/v2/readings/scoped', json=bad).status_code == 422
    bad = reading(scope(), 0)
    bad['timestamp'] = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    assert client.post('/api/v2/readings/scoped', json=bad).status_code == 422


def test_scope_cardinality_bound():
    from services.scoped_readings import ScopedReadingStore, ScopeKey, ScopedIngestRejected
    store = ScopedReadingStore(max_scopes=1)
    start = datetime.now(timezone.utc)
    features = {name: 1.0 for name in SELECTED_FEATURES}
    a = ScopeKey(**scope())
    b = ScopeKey(**scope(plot_id='other'))
    store.ingest(scope=a, event_id='a', sequence=1, timestamp=start, features=features)
    with pytest.raises(ScopedIngestRejected, match='max_scopes'):
        store.ingest(scope=b, event_id='b', sequence=1, timestamp=start, features=features)
    assert store.status(b)['readings_collected'] == 0
