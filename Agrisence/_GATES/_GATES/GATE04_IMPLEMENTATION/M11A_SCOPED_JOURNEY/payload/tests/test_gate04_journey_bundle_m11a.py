"""M11A six-journey, scope and read-only decision-bundle regressions."""
from __future__ import annotations
import os
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path

import pytest
from services.decision_fusion import build_decision_summary
from services.scoped_journey_bundle_m11a import compose_journey_bundle


def _scope(crop='tomato',**override):
    return dict(farm_id='farmA',plot_id='plotA',crop_id=crop,device_id='devA',session_id='sessA')|override


def _source(env='open_field',scenario='plant_selected_crop',crop='tomato',weather='completed'):
    if scenario=='recommend_crop':crop=None
    r={'environment':env,'scenario':scenario,'crop':crop,
       'scenario_id':f'{env}:{scenario}:{crop or "discovery"}',
       'workflow_version':'unified_v1',
       'weather_context':{'status':weather,'source':'test_provider' if weather=='completed' else 'none'},
       'safety':{'actuator_execution_performed':False,'pump_command_sent':False,
                 'automatic_treatment':False,'hardware_connected':False},
       'executed_components':[],'skipped_components':[]}
    if scenario in ('plant_selected_crop','recommend_crop'):
        r['pre_planting']={'results':{'rule1':{'status':'completed'},
                    'rule2':{'status':'suitable_per_available','ranked_crops':[]}}}
        r['planting_clearance']={'authorized':False}
    else:
        r['soil_monitoring']={'status':'awaiting_7in1_soil_sensor_data'}
        r['environment_monitoring']={'status':
            'weather_context_only_not_scored' if env=='open_field' else 'climate_cycle_not_requested'}
        r['disease_monitoring']={'status':'awaiting_leaf_image'}
    r['decision_summary']=build_decision_summary(r)
    return r

@pytest.mark.parametrize('env',('open_field','greenhouse'))
@pytest.mark.parametrize('scenario',('plant_selected_crop','recommend_crop','monitor_existing_crop'))
def test_six_journey_bundle_contains_real_branch_outputs(env,scenario):
    crop='discovery' if scenario=='recommend_crop' else 'tomato'
    data=compose_journey_bundle(_source(env,scenario),_scope(crop))
    assert data['interface']=='gate04_m11a_scoped_six_journey_bundle_v1'
    assert data['environment']==env and data['scenario']==scenario
    assert data['weather_status']=='completed'
    assert len(data['v1_policy']['component_trace'])==8
    assert data['status']=='completed_with_limits'
    assert not any(data['safety'].values())
    if scenario=='monitor_existing_crop':
        assert data['rules']['rule2'] is None
        assert data['disease_image_endpoint']=='/api/v1/workflow/monitor'
        assert data['rules']['rule5'] is None
    else:
        assert data['rules']['rule1']['status']=='completed'
        assert data['rules']['rule2']['status']=='suitable_per_available'
        assert 'verified_crop_weather_thresholds' in data['missing']

@pytest.mark.parametrize('status',('location_required','provider_unavailable','stale','partial','provided_unverified'))
def test_weather_not_misrepresented(status):
    data=compose_journey_bundle(_source(weather=status),_scope())
    assert data['weather_status']==status
    assert data['weather_evaluated_for_planting'] is False
    assert 'verified_external_weather' in data['missing']
    assert data['safety']['planting_authorized'] is False

@pytest.mark.parametrize('field',('farm_id','plot_id','crop_id','device_id','session_id'))
def test_invalid_or_wrong_scope_refused(field):
    if field=='crop_id':
        with pytest.raises(ValueError,match='m11a_scope_crop_mismatch'):
            compose_journey_bundle(_source(),_scope(crop='cucumber'))
    else:
        with pytest.raises(ValueError,match='m11a_scope_invalid'):
            compose_journey_bundle(_source(),_scope(**{field:''}))

@pytest.mark.parametrize('field',('actuator_execution_performed','pump_command_sent','automatic_treatment','hardware_connected'))
def test_any_physical_flag_fails_closed(field):
    r=_source();r['safety'][field]=True
    with pytest.raises(ValueError,match='m11a_unsafe_workflow_source'):
        compose_journey_bundle(r,_scope())

@pytest.mark.parametrize('change',('missing_trace','wrong_scenario','planting_clearance','image_unverified','climate_wasnt_requested'))
def test_evidence_mismatch_fails_closed(change):
    r=_source();s=_scope()
    if change=='missing_trace':del r['decision_summary']
    if change=='wrong_scenario':r['scenario_id']='wrong'
    if change=='planting_clearance':r['planting_clearance']['authorized']=True
    if change=='image_unverified':
        r=_source(scenario='monitor_existing_crop');r['disease_monitoring']['status']='classified'
    if change=='climate_wasnt_requested':
        with pytest.raises(ValueError,match='m11a_scoped_branch_wrong_journey'):
            compose_journey_bundle(r,s,scoped_m07={})
        return
    with pytest.raises(ValueError):compose_journey_bundle(r,s)


def test_missing_scoped_climate_is_truthful():
    r=_source('greenhouse','monitor_existing_crop')
    d=compose_journey_bundle(r,_scope(),climate_requested=True,
                             climate_missing='insufficient_scoped_readings')
    assert d['scoped_climate_policy'] is None
    assert d['scoped_climate_status']=='insufficient_data'
    assert 'scoped_climate_insufficient_scoped_readings' in d['missing']
    assert d['scoped_snapshot_sequence'] is None


def test_no_fake_scoped_readings_or_conflicting_climate_claim():
    r=_source('greenhouse','monitor_existing_crop')
    with pytest.raises(ValueError,match='m11a_climate_status_required'):
        compose_journey_bundle(r,_scope(),climate_requested=True)
    with pytest.raises(ValueError,match='m11a_conflicting_climate_evidence'):
        compose_journey_bundle(r,_scope(),scoped_m07={},climate_requested=True,
                               climate_missing='insufficient_scoped_readings')

# Full API contract tests run on user's Windows deployment containing the
# protected real Step06 config/model registry. The isolated local source review
# snapshot deliberately lacks those runtime artifacts.
@pytest.mark.skipif(not (Path(__file__).resolve().parents[1]/'config'/'model_config.json').exists(),
                    reason='Full model configuration exists only in protected Windows project')
@pytest.mark.parametrize('env',('open_field','greenhouse'))
@pytest.mark.parametrize('scenario',('recommend_crop','plant_selected_crop','monitor_existing_crop'))
def test_http_six_journeys_fetch_weather_once_and_preserve_scope(monkeypatch,env,scenario):
    from fastapi.testclient import TestClient
    from api.app import app
    from services.weather_context import weather_service
    called=[]
    def fake_weather(lat,lon,provided):
        called.append((lat,lon,provided))
        return {'status':'completed','source':'open_meteo','weather':{'air_temperature_c':25.0},
                'hourly_forecast':[], 'weather_scored':False}
    monkeypatch.setattr(weather_service,'resolve',fake_weather)
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','1')
    crop='discovery' if scenario=='recommend_crop' else 'tomato'
    req={'scope':_scope(crop),'workflow':{
        'environment':env,'scenario':scenario,
        'crop':None if scenario=='recommend_crop' else 'tomato',
        'latitude':30.0,'longitude':31.0,
        'soil':{'timestamp':datetime.now(timezone.utc).isoformat(),
                'measurements':{'ph':6.2,'ec':1200,'soil_moisture':45,'soil_temperature':23.5},
                'npk_mode':'device_reported_unverified'},
        'soil_type':'sandy','growing_medium':'mineral_soil'}}
    resp=TestClient(app).post('/api/v2/workflow/scoped/decision-bundle',json=req)
    assert resp.status_code==200,resp.text
    d=resp.json()
    assert d['scope']==_scope(crop) and d['weather_status']=='completed'
    assert d['safety']['planting_authorized'] is False
    assert d['scoped_snapshot_sequence'] is None
    assert len(called)==1 and called[0]==(30.0,31.0,None)
    if scenario!='monitor_existing_crop':assert d['rules']['rule2'] is not None
    else:assert d['rules']['rule2'] is None

@pytest.mark.skipif(not (Path(__file__).resolve().parents[1]/'config'/'model_config.json').exists(),
                    reason='Full model configuration exists only in protected Windows project')
def test_http_guard_rejects_disabled_route_and_unscoped_climate(monkeypatch):
    from fastapi.testclient import TestClient
    from api.app import app
    monkeypatch.delenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE',raising=False)
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    req={'scope':_scope(),'workflow':{'environment':'greenhouse','scenario':'monitor_existing_crop',
                                     'crop':'tomato','run_climate_cycle':False}}
    c=TestClient(app)
    assert c.post('/api/v2/workflow/scoped/decision-bundle',json=req).status_code==503
    monkeypatch.setenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','1')
    req['workflow']['run_climate_cycle']=True
    r=c.post('/api/v2/workflow/scoped/decision-bundle',json=req)
    assert r.status_code==422 and 'm11a_disallows_legacy_global_buffer_climate' in r.text

@pytest.mark.skipif(not (Path(__file__).resolve().parents[1]/'config'/'model_config.json').exists(),
                    reason='Full model configuration exists only in protected Windows project')
def test_http_partial_scoped_climate_without_history(monkeypatch):
    from fastapi.testclient import TestClient
    from api.app import app
    from services.weather_context import weather_service
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','1')
    monkeypatch.setattr(weather_service,'resolve',lambda *a:{'status':'location_required','weather':None})
    req={'scope':_scope(session_id='emptyM11A'),
         'workflow':{'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato'},
         'include_scoped_climate':True,'local_datetime':datetime.now(timezone.utc).isoformat()}
    r=TestClient(app).post('/api/v2/workflow/scoped/decision-bundle',json=req)
    assert r.status_code==200,r.text
    assert r.json()['scoped_climate_status']=='insufficient_data'
    assert r.json()['rules']['rule3'] is None
    assert r.json()['weather_status']=='location_required'
