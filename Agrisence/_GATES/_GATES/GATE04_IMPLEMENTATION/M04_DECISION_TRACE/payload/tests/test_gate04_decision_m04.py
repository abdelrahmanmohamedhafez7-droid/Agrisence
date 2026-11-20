"""Gate04 M04: additive read-only decision trace and fail-closed limitations."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from api.app import app
from services.decision_fusion import build_decision_summary, with_decision_summary

client = TestClient(app)


def _soil():
    return {"timestamp": datetime.now(timezone.utc).isoformat(),
            "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": 45,
                             "soil_temperature": 23.5},
            "npk_mode": "device_reported_unverified"}


@pytest.mark.parametrize("environment", ["open_field", "greenhouse"])
@pytest.mark.parametrize("scenario,crop", [
    ("recommend_crop", None), ("plant_selected_crop", "tomato"),
    ("monitor_existing_crop", "cucumber"),
])
def test_six_journeys_add_trace_without_changing_rules(environment, scenario, crop):
    req = {"environment": environment, "scenario": scenario, "crop": crop,
           "soil": _soil()}
    resp = client.post('/api/v1/workflow/evaluate', json=req)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    summary = data['decision_summary']
    assert summary['scenario_id'] == data['scenario_id']
    assert summary['engine'] == 'gate04_m04_read_only_fusion'
    assert summary['weather_aware_ranking_implemented'] is False
    assert summary['decision_persisted'] is False
    assert summary['automatic_actuation'] is False
    assert data['safety']['pump_command_sent'] is False
    trace = {r['component']: r for r in summary['component_trace']}
    assert set(trace) == {"external_weather", "rule1", "rule2", "climate_model",
                          "rule3", "rule4", "disease_model", "rule5"}
    assert trace['external_weather']['status'] == 'insufficient_data'
    assert {e['code'] for e in summary['issues']} >= {'weather_unavailable_or_unusable'}
    if scenario == 'monitor_existing_crop':
        assert trace['rule2']['status'] == 'skipped'
        assert trace['disease_model']['status'] == 'skipped'
        assert data['status'] == 'monitoring_partial_without_image'
    else:
        assert trace['rule2']['status'] in ('completed_with_limits', 'insufficient_data')
        assert trace['rule4']['status'] == 'skipped'
        assert data['planting_clearance']['authorized'] is False
    assert summary['conflicts'] == []
    assert summary['conflict_detection_status'] == 'not_implemented_in_m04'


def test_multipart_monitor_without_image_also_has_decision_summary():
    import json
    payload = {"environment": "open_field", "scenario": "monitor_existing_crop", "crop": "tomato"}
    res = client.post('/api/v1/workflow/monitor',data={'request_json':json.dumps(payload)})
    assert res.status_code == 200, res.text
    assert res.json()['decision_summary']['component_trace'][-1]['component'] == 'rule5'
    assert res.json()['decision_summary']['component_trace'][-1]['status'] == 'skipped'


def test_completed_weather_is_not_misrepresented_as_crop_score(monkeypatch):
    from api import unified_workflow
    monkeypatch.setattr(unified_workflow.weather_service, 'resolve', lambda *args: {
        'status': 'completed', 'weather': {'air_temperature_c': 25, 'relative_humidity_pct': 60},
        'source': 'fake_provider'})
    res = client.post('/api/v1/workflow/evaluate', json={
        'environment': 'open_field', 'scenario': 'recommend_crop', 'soil': _soil(),
        'latitude': 30.1, 'longitude': 31.1})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body['decision_summary']['component_trace'][0]['status'] == 'completed'
    assert {x['code'] for x in body['decision_summary']['issues']} >= {'weather_not_in_crop_score'}
    assert body['weather_scored'] is False


def test_missing_gh_history_not_falsely_marked_completed():
    from api import app as api_module
    api_module.buffer.clear()
    data = client.post('/api/v1/workflow/evaluate', json={
        'environment': 'greenhouse', 'scenario': 'monitor_existing_crop',
        'crop': 'cucumber', 'run_climate_cycle': True}).json()
    trace = {x['component']: x['status'] for x in data['decision_summary']['component_trace']}
    assert trace['climate_model'] == 'insufficient_data'
    assert trace['rule3'] == 'insufficient_data'
    assert trace['rule4'] == 'insufficient_data'
    assert any(x['code'] == 'climate_history_missing' for x in data['decision_summary']['issues'])
    assert data['safety']['pump_command_sent'] is False


def test_rule4_blocked_survives_summary_without_creating_pump_command():
    result = {
        'environment': 'greenhouse', 'scenario':'monitor_existing_crop',
        'scenario_id':'greenhouse:monitor_existing_crop:cucumber',
        'weather_context':{'status':'location_required'},
        'soil_monitoring':{'status':'partial_assessment'},
        'environment_monitoring': {
            'status': 'completed', 'prediction': {'Predicted_Tair':25},
            'decisions': {'results': {'rule3': {'status': 'insufficient_data'},
                                      'rule4': {'status': 'blocked_unverified_threshold'}}}},
        'executed_components':['team_climate_model','rule3_team_greenhouse','rule4_team_irrigation'],
        'disease_monitoring': {'status':'awaiting_leaf_image'},
        'safety':{'pump_command_sent':False, 'actuator_execution_performed':False}
    }
    summary = build_decision_summary(result)
    trace = {x['component']:x['status'] for x in summary['component_trace']}
    assert trace['rule4'] == 'blocked'
    assert summary['summary_status'] == 'blocked'
    assert summary['safety']['physical_command_authorized_by_engine'] is False
    assert any(x['code'] == 'irrigation_not_authorized' for x in summary['issues'])
    assert any(x['code'] == 'legacy_climate_buffer' for x in summary['issues'])


def test_disease_review_is_advisory_not_actuation():
    result = {
        'environment':'open_field','scenario':'monitor_existing_crop',
        'weather_context':{'status':'provided_unverified'},
        'soil_monitoring':{'status':'partial_assessment'},
        'disease_monitoring': {'status':'classified', 'prediction':{'status':'classified'},
                               'rule_5':{'status':'suitable_per_available'}},
        'disease_environment_advisory':{'status':'advisory_review_only'},
        'safety':{'pump_command_sent':False}
    }
    out = with_decision_summary(result)
    assert out['decision_summary']['safety']['physical_command_authorized_by_engine'] is False
    assert any(x['code']=='disease_environment_review_requested' for x in out['decision_summary']['issues'])
    assert out['decision_summary']['conflicts'] == []


def test_physical_execution_reported_is_flagged_not_hidden():
    out = build_decision_summary({
        'environment':'open_field', 'scenario':'monitor_existing_crop',
        'weather_context':{'status':'location_required'},
        'soil_monitoring':{'status':'awaiting_7in1_soil_sensor_data'},
        'disease_monitoring':{'status':'awaiting_leaf_image'},
        'safety':{'pump_command_sent':True}
    })
    assert out['summary_status']=='blocked'
    assert out['safety']['recommendation_only'] is False
    assert out['safety']['physical_execution_reported'] is True
    assert out['safety']['physical_command_authorized_by_engine'] is False


@pytest.mark.parametrize('scenario', ['unknown', '', None])
def test_invalid_scenario_rejected(scenario):
    with pytest.raises(ValueError):
        build_decision_summary({'environment':'open_field','scenario':scenario})
