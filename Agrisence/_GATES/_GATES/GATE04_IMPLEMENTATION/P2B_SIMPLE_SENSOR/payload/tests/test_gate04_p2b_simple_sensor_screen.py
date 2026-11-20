"""P2B opt-in two-indicator research screen; never authorized crop ranking."""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest
from services.crop_sensor_screen_p2b import sensor_screening_from_workflow
from services.preplanting_service import evaluate_preplanting


def _flow(environment='open_field', ph=6.4, temp=23.0, greenhouse_temp=28.0,
          weather_status='completed', weather_source='open_meteo', soil_age_minutes=0):
    measurements={'ec':900.0}
    if ph is not None: measurements['ph']=ph
    soil={'timestamp': (datetime.now(timezone.utc)-timedelta(minutes=soil_age_minutes)).isoformat(),
          'measurements': measurements, 'npk_mode':'device_reported_unverified'}
    args={'environment':environment,'soil':soil,'growing_medium':'mineral_soil'}
    if environment=='greenhouse':
        args['greenhouse_observations']={'stage':'vegetative','period':'day','air_humidity':70}
        if greenhouse_temp is not None:
            args['greenhouse_observations']['air_temperature']=greenhouse_temp
    pre=evaluate_preplanting(args)
    weather={'status':weather_status,'source':weather_source,
             'weather':{'air_temperature_c':temp} if temp is not None else None,
             'weather_scored':False}
    return {'scenario':'recommend_crop','environment':environment,
            'pre_planting':pre,'weather_context':weather}

@pytest.mark.parametrize('env,count', [('open_field',8),('greenhouse',3)])
def test_research_screen_uses_existing_sources_only(env,count):
    r=sensor_screening_from_workflow(_flow(env))
    assert r['research_candidate_count']==count
    assert r['status']=='research_screening_available'
    assert len(r['existing_rule2'])==2
    assert {x['crop_id'] for x in r['existing_rule2']}=={'cucumber','tomato'}
    assert r['actual_crop_recommendations']==[]
    assert not any(r['safety'].values())
    assert all(x['can_recommend'] is False and x['rule2_activated'] is False
               and x['planting_rank'] is None and x['scientifically_validated_score'] is None
               for x in r['research_candidates_by_overlap_for_review_only'])

@pytest.mark.parametrize('env',[ 'open_field','greenhouse'])
def test_order_is_by_generic_overlap_then_crop_id(env):
    x=sensor_screening_from_workflow(_flow(env))['research_candidates_by_overlap_for_review_only']
    assert x==sorted(x,key=lambda r:(r['matched_generic_bands'] is None,-(r['matched_generic_bands'] or 0),r['crop_id']))
    assert all(r['indicators_compared']==2 for r in x)
    assert all(r['generic_overlap_indicators']['soil_ph']['observed']==6.4 for r in x)

@pytest.mark.parametrize('env',[ 'open_field','greenhouse'])
def test_absent_soil_ph_forces_no_complete_screen(env):
    r=sensor_screening_from_workflow(_flow(env,ph=None))
    assert r['status']=='insufficient_sensor_or_weather_data'
    assert all(row['matched_generic_bands'] is None for row in r['research_candidates_by_overlap_for_review_only'])

@pytest.mark.parametrize('status,src',[('stale','open_meteo'),('provider_unavailable','open_meteo'),
                                    ('partial','open_meteo'),('provided_unverified','request_payload_unverified')])
def test_external_weather_not_verified_blocks_screen(status,src):
    for env in ('open_field','greenhouse'):
        x=sensor_screening_from_workflow(_flow(env,weather_status=status,weather_source=src))
        assert x['status']=='insufficient_sensor_or_weather_data'
        assert all(row['matched_generic_bands'] is None for row in x['research_candidates_by_overlap_for_review_only'])


def test_missing_external_temperature_blocks_open_field():
    r=sensor_screening_from_workflow(_flow('open_field',temp=None))
    assert r['status']=='insufficient_sensor_or_weather_data'


def test_greenhouse_uses_inside_not_external_temperature():
    x=sensor_screening_from_workflow(_flow('greenhouse',temp=-25,greenhouse_temp=28))
    assert x['status']=='research_screening_available'
    assert x['inputs_used']['temperature_source']=='greenhouse_observations_unverified'
    assert next(r for r in x['research_candidates_by_overlap_for_review_only'] if r['crop_id']=='pepper')['matched_generic_bands']==2


def test_missing_greenhouse_temperature_prevents_ranking():
    x=sensor_screening_from_workflow(_flow('greenhouse',greenhouse_temp=None))
    assert x['status']=='insufficient_sensor_or_weather_data'
    assert x['inputs_used']['greenhouse_air_temperature'] is False


def test_stale_soil_does_not_grade():
    x=sensor_screening_from_workflow(_flow(soil_age_minutes=90))
    assert x['inputs_used']['rule1_soil_ph'] is False
    assert x['status']=='insufficient_sensor_or_weather_data'


def test_requires_discovery_and_legacy_rule2_consistency():
    w=_flow();w['scenario']='plant_selected_crop'
    with pytest.raises(ValueError,match='sensor_screening_requires_crop_discovery'):
        sensor_screening_from_workflow(w)
    w=_flow();w['pre_planting']['results']['rule2']['ranked_crops'].pop()
    with pytest.raises(ValueError,match='legacy_rule2_cohort_changed'):
        sensor_screening_from_workflow(w)


def test_sources_unavailable_fails_closed(monkeypatch):
    import services.crop_sensor_screen_p2b as m
    monkeypatch.setattr(m,'get_requirements',lambda:(_ for _ in ()).throw(m.EvidenceUnavailable('tampered')))
    with pytest.raises(ValueError,match='research_sources_unavailable'):
        sensor_screening_from_workflow(_flow())


def test_rejects_weather_scored_authority():
    w=_flow();w['weather_context']['weather_scored']=True
    with pytest.raises(ValueError,match='weather_scoring_authority_changed'):
        sensor_screening_from_workflow(w)


def test_scope_bundle_default_off_and_optin(monkeypatch):
    from services.scoped_journey_bundle_m11a import compose_journey_bundle
    from services.decision_fusion import build_decision_summary
    w=_flow()
    w.update(scenario_id='open_field:recommend_crop:discovery',crop=None,workflow_version='unified_v1',
             safety={'actuator_execution_performed':False,'pump_command_sent':False,
                     'automatic_treatment':False,'hardware_connected':False},
             executed_components=[],skipped_components=[],planting_clearance={'authorized':False})
    w['decision_summary']=build_decision_summary(w)
    scope={'farm_id':'f1','plot_id':'p1','crop_id':'discovery','device_id':'d1','session_id':'s1'}
    monkeypatch.delenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN',raising=False)
    before=compose_journey_bundle(w,scope)
    assert 'sensor_research_screening' not in before
    monkeypatch.setenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','1')
    after=compose_journey_bundle(w,scope)
    assert after['sensor_research_screening']['research_candidate_count']==8
    assert after['safety']==before['safety']
    assert after['rules']==before['rules']
    assert after['weather_status']==before['weather_status']
    assert after['safety']['planting_authorized'] is False


@pytest.mark.skipif(not (Path(__file__).resolve().parents[1]/'artifacts'/'metadata.json').exists(),
                    reason='Full model metadata only on accepted Windows installation')
@pytest.mark.parametrize('environment,expected',[('open_field',8),('greenhouse',3)])
def test_http_optin_and_one_weather_call(monkeypatch,environment,expected):
    from fastapi.testclient import TestClient
    from api.app import app
    from services.weather_context import weather_service
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN','1')
    count=[]
    def fake_weather(lat,lon,provided):
        count.append((lat,lon,provided))
        return {'status':'completed','source':'open_meteo',
                'weather':{'air_temperature_c':23},'weather_scored':False}
    monkeypatch.setattr(weather_service,'resolve',fake_weather)
    payload={'scope':{'farm_id':'farmP2B','plot_id':'plotP2B','crop_id':'discovery',
                      'device_id':'deviceP2B','session_id':'sessionP2B'},
             'workflow':{'environment':environment,'scenario':'recommend_crop','crop':None,
                         'latitude':30.04,'longitude':31.23,'growing_medium':'mineral_soil',
                         'soil':{'timestamp':datetime.now(timezone.utc).isoformat(),
                                 'measurements':{'ph':6.4,'ec':900},'npk_mode':'device_reported_unverified'},
                         'greenhouse_observations':({'stage':'vegetative','period':'day',
                                                    'air_temperature':28,'air_humidity':70} if environment=='greenhouse' else None)}}
    res=TestClient(app).post('/api/v2/workflow/scoped/decision-bundle',json=payload)
    assert res.status_code==200,res.text
    data=res.json()
    assert data['sensor_research_screening']['research_candidate_count']==expected
    assert data['sensor_research_screening']['safety']['new_crop_activated'] is False
    assert data['safety']['planting_authorized'] is False
    assert count==[(30.04,31.23,None)]
