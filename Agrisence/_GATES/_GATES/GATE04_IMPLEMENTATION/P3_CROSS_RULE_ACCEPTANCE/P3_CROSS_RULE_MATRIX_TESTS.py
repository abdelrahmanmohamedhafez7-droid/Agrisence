"""P3: read-only decision-branch acceptance over six journeys.

This is a *software contract* test. No physical irrigation, field approval,
new crop activation, or diagnostic accuracy is inferred from a PASS.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import os
import pytest

from services.decision_fusion import build_decision_summary
from services.preplanting_service import evaluate_preplanting
from services.scoped_journey_bundle_m11a import compose_journey_bundle


def _scope(crop: str):
    return {'farm_id':'farmP3', 'plot_id':'plotP3','crop_id':crop,
            'device_id':'deviceP3', 'session_id':'sessionP3'}


def _source(env, scenario, crop='tomato', weather='completed', image=False):
    if scenario == 'recommend_crop': crop=None
    w={'environment':env, 'scenario':scenario, 'crop':crop,
       'scenario_id':f'{env}:{scenario}:{crop or "discovery"}',
       'workflow_version':'unified_v1',
       'weather_context':{'status':weather,'source':'open_meteo' if weather=='completed' else 'none',
                          'weather':{'air_temperature_c':24} if weather=='completed' else None,
                          'weather_scored':False},
       'safety':{'actuator_execution_performed':False,'pump_command_sent':False,
                 'automatic_treatment':False,'hardware_connected':False},
       'executed_components':[], 'skipped_components':[]}
    if scenario in ('recommend_crop','plant_selected_crop'):
        soil={'timestamp':datetime.now(timezone.utc).isoformat(),
              'measurements':{'ph':6.4,'ec':900,'soil_moisture':44},
              'npk_mode':'device_reported_unverified'}
        payload={'environment':env,'soil':soil,'growing_medium':'mineral_soil',
                 'target_crop':crop}
        if env=='greenhouse':
            payload['greenhouse_observations']={'stage':'vegetative', 'period':'day',
                'air_temperature':27,'air_humidity':70}
        w['pre_planting']=evaluate_preplanting(payload)
        w['planting_clearance']={'authorized':False}
        w['executed_components']=['rule1_team_soil_analysis','rule2_team_crop_suitability']
        w['skipped_components']=['rule3_control','rule4_irrigation','disease_model','rule5_disease']
    else:
        w['soil_monitoring']={'status':'awaiting_7in1_soil_sensor_data'}
        w['environment_monitoring']={'status':'climate_cycle_not_requested'}
        if image:
            w['disease_monitoring']={
              'prediction':{'crop_type':crop,'status':'classified','confidence':.55},
              'rule_5':{'status':'insufficient_data','details':{
                  'result_type':'inconclusive','automatic_treatment':False,
                  'diagnosis_confirmed':False,'management_plan':None}}}
            w['executed_components']=['disease_model','rule5_disease']
            w['skipped_components']=['rule1_missing_soil_data','rule3','rule4']
        else:
            w['disease_monitoring']={'status':'awaiting_leaf_image'}
            w['skipped_components']=['rule1_missing_soil_data', 'rule3', 'rule4',
                                      'disease_model_no_image','rule5_no_prediction']
    w['decision_summary']=build_decision_summary(w)
    return w


@pytest.mark.parametrize('env', ('open_field','greenhouse'))
@pytest.mark.parametrize('scenario', ('plant_selected_crop','recommend_crop','monitor_existing_crop'))
def test_six_journey_branch_separation(env,scenario,monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','1')
    c='discovery' if scenario=='recommend_crop' else 'tomato'
    w=_source(env,scenario)
    d=compose_journey_bundle(w,_scope(c))
    assert d['scope']==_scope(c)
    assert d['environment']==env and d['scenario']==scenario
    assert d['weather_status']=='completed'
    assert d['status'] in ('completed_with_limits','blocked')
    assert all(x is False for x in d['safety'].values())
    assert d['weather_evaluated_for_planting'] is False
    if scenario=='recommend_crop':
        panel=d['sensor_research_screening']
        assert panel['research_candidate_count']==(8 if env=='open_field' else 3)
        assert panel['actual_crop_recommendations']==[]
        assert all(not r['can_recommend'] for r in panel['research_candidates_by_overlap_for_review_only'])
        assert d['rules']['rule3'] is None and d['rules']['rule4'] is None and d['rules']['rule5'] is None
    else:
        assert 'sensor_research_screening' not in d
        if scenario=='plant_selected_crop':
            assert d['rules']['rule1'] is not None and d['rules']['rule2'] is not None
            assert d['rules']['rule3'] is None and d['rules']['rule4'] is None
            assert d['rules']['rule5'] is None
            assert w['pre_planting']['results']['rule3']['evaluated'] is False
            assert w['pre_planting']['results']['rule4']['evaluated'] is False
        else:
            assert d['rules']['rule2'] is None and d['rules']['rule5'] is None
            assert 'leaf_image_not_supplied' in d['missing']


@pytest.mark.parametrize('env', ('open_field','greenhouse'))
@pytest.mark.parametrize('crop', ('cucumber','tomato'))
def test_disease_evidence_never_controls_irrigation(env,crop,monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','1')
    w=_source(env,'monitor_existing_crop',crop,image=True)
    d=compose_journey_bundle(w,_scope(crop),disease_image_supplied=True)
    assert d['rules']['rule5']['status']=='insufficient_data'
    assert d['rules']['rule3'] is None and d['rules']['rule4'] is None
    assert d['safety']['disease_treatment_authorized'] is False
    assert d['safety']['irrigation_authorized'] is False
    assert d['disease_model_inference_reused'] is True
    assert 'sensor_research_screening' not in d


@pytest.mark.parametrize('env', ('open_field','greenhouse'))
def test_no_weather_means_no_candidate_overlap_ranking(env,monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','1')
    d=compose_journey_bundle(_source(env,'recommend_crop',weather='provider_unavailable'),_scope('discovery'))
    panel=d['sensor_research_screening']
    assert 'verified_external_weather' in d['missing']
    assert panel['actual_crop_recommendations']==[]
    assert panel['status']=='insufficient_sensor_or_weather_data'
    assert all(r['matched_generic_bands'] is None for r in panel['research_candidates_by_overlap_for_review_only'])


def test_scoped_climate_missing_is_not_a_fake_rule_result():
    w=_source('greenhouse','monitor_existing_crop')
    d=compose_journey_bundle(w,_scope('tomato'),climate_requested=True,
                             climate_missing='insufficient_scoped_readings')
    assert d['scoped_climate_status']=='insufficient_data'
    assert d['rules']['rule3'] is None and d['rules']['rule4'] is None
    assert d['scoped_climate_policy'] is None
    assert all(x is False for x in d['safety'].values())


@pytest.mark.parametrize('flag', ('pump_command_sent','actuator_execution_performed','automatic_treatment','hardware_connected'))
def test_unsafe_source_rejected(flag):
    w=_source('open_field','plant_selected_crop')
    w['safety'][flag]=True
    with pytest.raises(ValueError,match='m11a_unsafe_workflow_source'):
        compose_journey_bundle(w,_scope('tomato'))


def test_selected_crop_cannot_be_a_discovery_scope():
    w=_source('greenhouse','plant_selected_crop')
    with pytest.raises(ValueError,match='m11a_scope_crop_mismatch'):
        compose_journey_bundle(w,_scope('discovery'))


# This check runs only in the real Windows environment, where Step06 metadata
# and the original installed runtime exist. External weather is mocked here;
# P1B separately verified the live provider.
@pytest.mark.skipif(not (os.environ.get('AGRISENSE_PROJECT_ROOT') and
                    (Path(os.environ['AGRISENSE_PROJECT_ROOT'])/'artifacts'/'metadata.json').exists()),
                    reason='Full Windows artifact registry required')
@pytest.mark.parametrize('env',('open_field','greenhouse'))
@pytest.mark.parametrize('scenario',('plant_selected_crop','recommend_crop','monitor_existing_crop'))
def test_six_real_scoped_http_bundles_with_p2b(monkeypatch,env,scenario):
    from fastapi.testclient import TestClient
    from api.app import app
    from services.weather_context import weather_service
    calls=[]
    def local_weather(lat,lon,provided):
        calls.append((lat,lon,provided))
        return {'status':'completed','source':'open_meteo',
                'weather':{'air_temperature_c':24},'weather_scored':False}
    monkeypatch.setattr(weather_service,'resolve',local_weather)
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','1')
    crop='discovery' if scenario=='recommend_crop' else 'tomato'
    workflow={'environment':env,'scenario':scenario,
              'crop':None if crop=='discovery' else crop,
              'latitude':30.0444,'longitude':31.2357}
    if scenario!='monitor_existing_crop':
        workflow['soil']={'timestamp':datetime.now(timezone.utc).isoformat(),
                          'measurements':{'ph':6.4,'ec':900},'npk_mode':'device_reported_unverified'}
        workflow['growing_medium']='mineral_soil'
    if env=='greenhouse' and scenario!='monitor_existing_crop':
        workflow['greenhouse_observations']={'stage':'vegetative','period':'day',
                                            'air_temperature':27,'air_humidity':70}
    request={'scope':_scope(crop),'workflow':workflow}
    response=TestClient(app).post('/api/v2/workflow/scoped/decision-bundle',json=request)
    assert response.status_code==200,response.text
    d=response.json()
    assert d['scope']==_scope(crop) and d['weather_status']=='completed'
    assert calls==[(30.0444,31.2357,None)]
    assert all(value is False for value in d['safety'].values())
    if scenario=='recommend_crop':
        assert d['sensor_research_screening']['research_candidate_count']==(8 if env=='open_field' else 3)
        assert d['rules']['rule2'] is not None
        assert d['rules']['rule3'] is None and d['rules']['rule4'] is None
    else:
        assert 'sensor_research_screening' not in d
        if scenario=='monitor_existing_crop':
            assert d['rules']['rule2'] is None and d['rules']['rule5'] is None
            assert 'leaf_image_not_supplied' in d['missing']
        else:
            assert d['rules']['rule2'] is not None
