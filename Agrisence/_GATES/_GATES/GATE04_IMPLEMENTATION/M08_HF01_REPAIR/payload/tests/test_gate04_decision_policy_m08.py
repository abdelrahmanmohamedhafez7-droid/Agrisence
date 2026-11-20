"""M08 read-only cross-rule policy and runtime opt-in acceptance tests."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest

from api.app import app
from api.scoped_v2 import scoped_store
from config.settings import REQUIRED_READINGS, SELECTED_FEATURES
from services.decision_fusion import build_decision_summary
from services.decision_policy_m08 import reconcile_workflow_v1, reconcile_scoped_m07
import services.scoped_climate as climate

CLIENT = TestClient(app)


def _soil():
    return {'timestamp': datetime.now(timezone.utc).isoformat(),
            'measurements': {'ph': 6.2, 'ec': 1200, 'soil_moisture': 45,
                             'soil_temperature': 23.5},
            'npk_mode': 'device_reported_unverified'}


def _scope(**changes):
    val = dict(farm_id='m08farm', plot_id='m08plot', crop_id='cucumber',
               device_id='m08device', session_id='m08session')
    val.update(changes)
    return val


def _fill(scope=None):
    scope = scope or _scope()
    start = datetime.now(timezone.utc) - timedelta(minutes=25)
    for i in range(REQUIRED_READINGS):
        features = {key: 1.0 for key in SELECTED_FEATURES}
        features.update(Tair=24., Rhair=70., CO2air=480.,
                        Tout=19., Rhout=68., Iglob=100.)
        r = CLIENT.post('/api/v2/readings/scoped', json={
            'scope': scope, 'event_id': 'm08event' + str(i), 'sequence': i,
            'timestamp': (start + timedelta(minutes=i * 5)).isoformat(),
            'source': 'simulation', 'features': features,
        })
        assert r.status_code == 200, r.text


def _irrigation(scope=None):
    when = datetime.now(timezone.utc).isoformat()
    return {'scope': scope or _scope(), 'source': 'simulation',
            'medium': 'peat_perlite', 'method': 'capacitive_calibrated',
            'moisture': {'value': 24., 'timestamp': when},
            'tank': {'value': 80., 'timestamp': when},
            'dose': {}, 'state': {}}


def _post(scope=None, irrigation=None):
    payload = {'scope': scope or _scope(), 'environment': 'greenhouse',
               'growth_stage': 'vegetative',
               'local_datetime': datetime.now(timezone.utc).isoformat()}
    if irrigation is not None:
        payload['irrigation'] = irrigation
    return CLIENT.post('/api/v2/readings/scoped/decision-policy-preview', json=payload)


@pytest.fixture(autouse=True)
def _baseline(monkeypatch):
    scoped_store.clear_for_tests()
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', '1')
    monkeypatch.delenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', raising=False)
    monkeypatch.setattr(climate, '_predict', lambda crop, readings: {
        'Predicted_Tair': float(readings[-1]['Tair']),
        'Predicted_Rhair': float(readings[-1]['Rhair']),
    })
    yield
    scoped_store.clear_for_tests()


def test_default_off_not_exposed_in_v1_or_scoped():
    data = CLIENT.post('/api/v1/workflow/evaluate', json={
        'environment': 'open_field', 'scenario': 'monitor_existing_crop', 'crop': 'tomato',
    })
    assert data.status_code == 200
    assert 'decision_bundle_m08_preview' not in data.json()
    assert _post().status_code == 503


def test_scoped_m08_requires_original_v2_toggle(monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    monkeypatch.delenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', raising=False)
    assert _post().status_code == 503


@pytest.mark.parametrize('environment', ['open_field', 'greenhouse'])
@pytest.mark.parametrize('scenario,crop', [
    ('recommend_crop', None), ('plant_selected_crop', 'tomato'),
    ('monitor_existing_crop', 'cucumber'),
])
def test_v1_six_journeys_add_only_preview(monkeypatch, environment, scenario, crop):
    request = {'environment': environment, 'scenario': scenario, 'crop': crop}
    if scenario != 'monitor_existing_crop':
        request['soil'] = _soil()
    original = CLIENT.post('/api/v1/workflow/evaluate', json=request)
    assert original.status_code == 200, original.text
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    enhanced = CLIENT.post('/api/v1/workflow/evaluate', json=request)
    assert enhanced.status_code == 200, enhanced.text
    with_extra = enhanced.json()
    bundle = with_extra.pop('decision_bundle_m08_preview')
    # Rule1 recomputes the soil sample's age_seconds on every HTTP request.
    # Confirm the dynamic age remains a valid measured value, then compare all
    # OTHER original fields strictly. M08 must be additive, not rewrite V1.
    original_without_preview = original.json()
    old_meta = original_without_preview['pre_planting']['results']['rule1']['metadata'] if scenario != 'monitor_existing_crop' else None
    new_meta = with_extra['pre_planting']['results']['rule1']['metadata'] if scenario != 'monitor_existing_crop' else None
    if old_meta is not None:
        before_age, after_age = old_meta['age_seconds'], new_meta['age_seconds']
        assert isinstance(before_age, (int, float)) and not isinstance(before_age, bool)
        assert isinstance(after_age, (int, float)) and not isinstance(after_age, bool)
        assert 0 <= before_age <= after_age < before_age + 120
        new_meta['age_seconds'] = before_age
    assert with_extra == original_without_preview
    assert bundle['summary_status'] in {'completed_with_limits', 'blocked', 'completed'}
    assert len(bundle['component_trace']) == 8
    assert bundle['conflict_detection_status'] == 'structural_safety_only_agronomic_conflicts_not_validated'
    assert bundle['safety']['physical_command_authorized'] is False
    assert bundle['safety']['planting_authorized'] is False
    assert bundle['safety']['decision_persisted'] is False
    if scenario != 'monitor_existing_crop':
        assert with_extra['planting_clearance']['authorized'] is False
        assert bundle['component_trace'][5]['status'] == 'skipped'
    if environment == 'open_field' and scenario == 'monitor_existing_crop':
        assert bundle['component_trace'][4]['status'] == 'skipped'


def test_v1_monitor_without_image_has_read_only_bundle(monkeypatch):
    import json
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    req = dict(environment='greenhouse', scenario='monitor_existing_crop', crop='tomato')
    resp = CLIENT.post('/api/v1/workflow/monitor',
                       data={'request_json': json.dumps(req)})
    assert resp.status_code == 200, resp.text
    bundle = resp.json()['decision_bundle_m08_preview']
    assert bundle['component_trace'][-1]['status'] == 'skipped'
    assert bundle['safety']['automatic_actuation'] is False


def test_scoped_m08_no_readings_returns_409(monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    response = _post()
    assert response.status_code == 409
    assert response.json()['detail']['code'] == 'insufficient_scoped_readings'


def test_scoped_m08_rule3_rule4_hard_guard_is_blocked(monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    _fill()
    r = _post(irrigation=_irrigation())
    assert r.status_code == 200, r.text
    d = r.json()
    b = d['decision_bundle_m08_preview']
    assert d['status'] == b['summary_status'] == 'blocked'
    assert d['source_coordination']['rule3']['status'] == 'insufficient_data'
    assert 'light' in b['missing']
    assert 'verified_moisture_threshold' in b['missing']
    assert 'rule4_hard_guard' in {x['code'] for x in b['issues']}
    assert b['conflicts'] == []
    assert b['agronomic_conflicts_evaluated'] is False
    assert b['safety']['physical_command_authorized'] is False
    assert b['safety']['simulation_command_authorized'] is False
    assert d['physical_command_sent'] is False
    assert d['simulation_command_sent'] is False
    assert d['decision_persisted'] is False


def test_scoped_m08_without_rule4_does_not_invent_irrigation(monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    _fill()
    r = _post()
    assert r.status_code == 200, r.text
    d = r.json()['decision_bundle_m08_preview']
    assert d['summary_status'] == 'completed_with_limits'
    assert next(x for x in d['component_trace'] if x['component'] == 'rule4')['status'] == 'skipped'
    assert 'rule4_hard_guard' not in {x['code'] for x in d['issues']}


@pytest.mark.parametrize('field', ['farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id'])
def test_scoped_m08_rejects_cross_scope_irrigation(monkeypatch, field):
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    _fill()
    irr = _irrigation(_scope(**{field: 'different'}))
    r = _post(irrigation=irr)
    assert r.status_code == 422
    assert r.json()['detail']['code'] == 'irrigation_scope_mismatch'


def test_scoped_m08_rejects_real_irrigation_source(monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    _fill()
    irr = _irrigation(); irr['source'] = 'hardware'
    assert _post(irrigation=irr).status_code == 422


def test_reconcile_fails_closed_for_wrong_climate_scope(monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_M08_DECISION_PREVIEW', '1')
    _fill()
    r = CLIENT.post('/api/v2/readings/scoped/coordination-preview', json={
        'scope': _scope(), 'environment': 'greenhouse', 'growth_stage': 'vegetative',
        'local_datetime': datetime.now(timezone.utc).isoformat(),
    })
    assert r.status_code == 200
    raw = r.json()
    modified = deepcopy(raw)
    modified['climate']['scope']['plot_id'] = 'wrong'
    with pytest.raises(ValueError, match='scope mismatch'):
        reconcile_scoped_m07(modified)
    modified = deepcopy(raw)
    modified['climate']['last_sequence'] += 1
    with pytest.raises(ValueError, match='sequence mismatch'):
        reconcile_scoped_m07(modified)
    modified = deepcopy(raw)
    modified['physical_command_sent'] = True
    with pytest.raises(ValueError, match='forbidden action'):
        reconcile_scoped_m07(modified)


def test_v1_flags_unsafe_claims_as_conflicts():
    raw = {'environment': 'open_field', 'scenario': 'monitor_existing_crop',
           'weather_context': {'status': 'location_required'},
           'soil_monitoring': {'status': 'awaiting_7in1_soil_sensor_data'},
           'disease_monitoring': {'status': 'awaiting_leaf_image'},
           'safety': {'pump_command_sent': True}}
    bundle = reconcile_workflow_v1(raw, build_decision_summary(raw))
    assert bundle['summary_status'] == 'blocked'
    assert 'unexpected_physical_execution' in {x['code'] for x in bundle['conflicts']}
    assert bundle['safety']['physical_command_authorized'] is False


def test_rule5_environment_advisory_never_runs_controller():
    raw = {'environment': 'greenhouse', 'scenario': 'monitor_existing_crop',
           'weather_context': {'status': 'location_required'},
           'soil_monitoring': {'status': 'awaiting_7in1_soil_sensor_data'},
           'environment_monitoring': {'status': 'climate_cycle_not_requested'},
           'disease_monitoring': {'status': 'classified',
                                  'prediction': {'status': 'classified'},
                                  'rule_5': {'status': 'insufficient_data'}},
           'disease_environment_advisory': {'status': 'advisory_review_only'},
           'safety': {'pump_command_sent': False}}
    bundle = reconcile_workflow_v1(raw, build_decision_summary(raw))
    assert 'independent_environment_review' in {x['code'] for x in bundle['required_reviews']}
    assert bundle['safety']['automatic_actuation'] is False
    assert bundle['conflicts'] == []


def test_v1_no_unverified_planting_clearance():
    raw = {'environment': 'open_field', 'scenario': 'plant_selected_crop',
           'weather_context': {'status': 'location_required'},
           'pre_planting': {'results': {'rule1': {'status': 'insufficient_data'},
                                      'rule2': {'status': 'insufficient_data'}}},
           'planting_clearance': {'authorized': True},
           'safety': {'pump_command_sent': False}}
    bundle = reconcile_workflow_v1(raw, build_decision_summary(raw))
    assert bundle['summary_status'] == 'blocked'
    assert 'unvalidated_planting_authorization' in {x['code'] for x in bundle['conflicts']}
    assert bundle['safety']['planting_authorized'] is False
