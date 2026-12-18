"""Phase 3 acceptance: all shipped scenario fixtures and real Rule 1/2 routing."""
import copy
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from api.app import app
from services.workflow_graph import load_graph, validate_graph, WorkflowGraphError

CASES=json.loads((Path(__file__).resolve().parents[1]/'examples/unified_10_workflow_requests.json').read_text())
client=TestClient(app)

@pytest.mark.parametrize('case', CASES, ids=[x['id'] for x in CASES])
def test_shipped_case_routing_and_safety(case,monkeypatch):
    import api.unified_workflow as flow
    import api.app as core
    calls=[]
    real=flow.evaluate_preplanting
    def observe(x):
        calls.append(x)
        return real(x)
    monkeypatch.setattr(flow,'evaluate_preplanting',observe)
    monkeypatch.setattr(core,'run_cycle',lambda *_:pytest.fail('Unrequested climate cycle'))
    payload=copy.deepcopy(case['request'])
    # Shipped examples carry illustrative (untimestamped) weather. A fresh
    # timestamp must be supplied at request time for the reading to be scored;
    # injecting the fresh timestamp keeps the shipped examples static while
    # making the request honest.
    if isinstance(payload.get('weather'), dict):
        payload['weather']['timestamp'] = datetime.now(timezone.utc).isoformat()
    resp=client.post('/api/v1/workflow/evaluate',json=payload)
    assert resp.status_code==200,resp.text
    d=resp.json()
    assert d['scenario_id']==case['id']
    assert d['declared_execution_plan']==load_graph()['plans'][f"{payload['environment']}:{payload['scenario']}"]['sequence']
    assert d['safety']=={'actuator_execution_performed':False,'pump_command_sent':False,'automatic_treatment':False,'hardware_connected':False}
    if payload['scenario']=='monitor_existing_crop':
        assert not calls
        assert 'rule2_team_crop_suitability' not in d['executed_components']
        assert d['disease_monitoring']['status']=='awaiting_leaf_image'
        assert 'disease_model_no_image' in d['skipped_components']
        if payload['environment']=='open_field':
            assert 'rule3_greenhouse' in d['skipped_components']
            # Shipped fixtures do not supply an independent irrigation block, so
            # the independent Rule 4 branch reports not_requested (never a silent
            # climate-model gate). The independent block must exist and be honest.
            assert 'rule4_irrigation_not_requested' in d['skipped_components']
            assert 'rule4_team_irrigation' not in d['executed_components']
            rule4_block = d['rule4_independent']
            assert rule4_block['evaluated'] is False
            assert rule4_block['pump_command_sent'] is False
            assert rule4_block['independent_of_climate_model'] is True
            assert 'No independent irrigation block' in rule4_block['reason']
        else:
            assert d['environment_monitoring']['status']=='climate_cycle_not_requested'
            assert d['supplementary_observations']['status']=='received_not_used_for_monitoring_decisions'
    else:
        assert len(calls)==1 and calls[0]['target_crop']==payload['crop']
        assert d['pre_planting']['results']['rule3']['evaluated'] is False
        assert d['pre_planting']['results']['rule4']['evaluated'] is False
        assert d['planting_clearance']['authorized'] is False
        # Weather is scored in the post-rebuild Rule 2 for open-field; unverified
        # weather still cannot authorize planting. Greenhouse external weather is advisory-only.
        if payload['environment']=='open_field' and payload.get('weather') is not None:
            assert d['weather_scored'] is True
        else:
            assert d['weather_scored'] is False
        if payload['environment']=='open_field':
            assert d['combined_advisory_ranking']['no_final_crop_recommendation'] is True

@pytest.mark.parametrize('crop',['tomato','cucumber'])
def test_greenhouse_observations_are_evaluated_in_team_rule2(crop):
    req=copy.deepcopy(next(x for x in CASES if x['id']==f'greenhouse:plant_selected_crop:{crop}')['request'])
    req['measurement_methods']={'ph':'soil_water_1:2','ec':'saturated_paste'}
    req['greenhouse_observations'].update({'air_temperature':28,'air_humidity':72,'co2_ppm':750,'dli_mol':18})
    res=client.post('/api/v1/workflow/evaluate',json=req)
    assert res.status_code==200,res.text
    d=res.json()
    crop_result=d['pre_planting']['results']['rule2']['ranked_crops'][0]
    assert crop_result['crop_id']==crop
    for field in ('air_temperature','air_humidity','co2_ppm','dli_mol','ph','ec'):
        assert crop_result['criteria'][field]['status'] in ('suitable_per_available','needs_adjustment')
    assert d['planting_clearance']['authorized'] is False

@pytest.mark.parametrize('crop',['tomato','cucumber'])
def test_outdoor_weather_heat_screen_does_not_authorize_planting(crop):
    req=copy.deepcopy(next(x for x in CASES if x['id']==f'open_field:plant_selected_crop:{crop}')['request'])
    req['weather']={'air_temperature_c':40,'timestamp':datetime.now(timezone.utc).isoformat()}
    req['measurement_methods']={'ph':'soil_water_1:2','ec':'saturated_paste'}
    res=client.post('/api/v1/workflow/evaluate',json=req)
    assert res.status_code==200,res.text
    d=res.json()
    assert d['pre_planting']['results']['rule2']['ranked_crops'][0]['criteria']['ph']['status']=='suitable_per_available'
    assert 'potential_heat_stress' in d['outdoor_weather_risk_screen']['crop_screening'][crop]['risks']
    # Weather temperature is now scored as a crop criterion (advisory); it still does not authorize planting.
    assert d['weather_scored'] is True
    assert d['pre_planting']['results']['rule2']['ranked_crops'][0]['criteria']['weather_temperature']['status']=='needs_adjustment'  # 40C fast above optimal band
    assert d['planting_clearance']['authorized'] is False

def test_absent_weather_and_soil_are_reported_not_invented():
    req=copy.deepcopy(CASES[0]['request']);req.pop('weather')
    r=client.post('/api/v1/workflow/evaluate',json=req)
    assert r.status_code==200
    d=r.json()
    assert d['outdoor_weather_risk_screen']['status']=='insufficient_data'
    assert d['combined_advisory_ranking']['status']=='not_ranked_weather_insufficient'
    req={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato'}
    r=client.post('/api/v1/workflow/evaluate',json=req)
    assert r.status_code==200
    d=r.json()
    assert d['data_sources']['soil']=='missing'
    assert d['soil_monitoring']['status']=='awaiting_7in1_soil_sensor_data'
    assert 'rule1_team_soil_analysis' not in d['executed_components']
    assert d['disease_monitoring']['status']=='awaiting_leaf_image'

def test_greenhouse_monitoring_does_not_silently_score_one_off_observations():
    req={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'cucumber','greenhouse_observations':{'stage':'vegetative','air_temperature':27}}
    res=client.post('/api/v1/workflow/evaluate',json=req)
    assert res.status_code==200,res.text
    d=res.json()
    assert d['supplementary_observations']['status']=='received_not_used_for_monitoring_decisions'
    assert 'air_temperature' in d['supplementary_observations']['fields_received']
    assert 'team_climate_model' not in d['executed_components']

@pytest.mark.parametrize('crop',['tomato','cucumber'])
def test_greenhouse_climate_cycle_calls_selected_crop_and_optional_rule4(crop,monkeypatch):
    import api.app as core
    class Ready:
        def is_ready(self):return True
        def __len__(self):return 6
    calls=[]
    def fake(ctx):calls.append(ctx.model_dump());return {'status':'completed','selected_crop':ctx.crop}
    monkeypatch.setattr(core,'buffer',Ready())
    monkeypatch.setattr(core,'run_cycle',fake)
    req={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':crop,'run_climate_cycle':True}
    r=client.post('/api/v1/workflow/evaluate',json=req)
    assert r.status_code==200,r.text
    d=r.json()
    assert calls[-1]['crop']==crop
    assert d['executed_components']==['team_climate_model','rule3_team_greenhouse']
    assert 'rule4_irrigation_not_requested' in d['skipped_components']
    req['climate_context']={'irrigation':{'dose_ml':100}}
    r=client.post('/api/v1/workflow/evaluate',json=req)
    assert r.status_code==200,r.text
    assert 'rule4_team_irrigation' in r.json()['executed_components']
    assert calls[-1]['irrigation']=={'dose_ml':100}

@pytest.mark.parametrize('environment',['open_field','greenhouse'])
def test_monitor_without_image_never_runs_disease_model(environment):
    request={'environment':environment,'scenario':'monitor_existing_crop','crop':'tomato'}
    r=client.post('/api/v1/workflow/monitor',data={'request_json':json.dumps(request)})
    assert r.status_code==200,r.text
    d=r.json()
    assert d['disease_monitoring']['status']=='awaiting_leaf_image'
    assert 'rule5_disease' not in d['executed_components']
    assert d['safety']['automatic_treatment'] is False

@pytest.mark.parametrize('case_payload',[
    {'environment':'open_field','scenario':'plant_selected_crop','crop':'tomato','greenhouse_observations':{'air_temperature':25}},
    {'environment':'greenhouse','scenario':'plant_selected_crop','crop':'tomato','run_climate_cycle':True},
    {'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','run_climate_cycle':True},
])
def test_forbidden_cross_branch_inputs_return_422(case_payload):
    case_payload=copy.deepcopy(case_payload)
    if case_payload['scenario']!='monitor_existing_crop':case_payload['soil']=CASES[0]['request']['soil']
    r=client.post('/api/v1/workflow/evaluate',json=case_payload)
    assert r.status_code==422,r.text

@pytest.mark.parametrize('mutation',[
    ('open_field:plant_selected_crop','greenhouse_observations','insert'),
    ('open_field:monitor_existing_crop','weather_context','remove'),
    ('greenhouse:recommend_crop','greenhouse_observations','remove'),
    ('greenhouse:monitor_existing_crop','rule3','before_climate_model'),
    ('greenhouse:monitor_existing_crop','rule5','before_disease_model'),
])
def test_workflow_graph_rejects_cross_environment_or_dependency_break(mutation):
    key,node,action=mutation
    graph=copy.deepcopy(load_graph())
    seq=graph['plans'][key]['sequence']
    if action=='insert':seq.insert(0,node)
    elif action=='remove':seq.remove(node)
    elif action=='before_climate_model':seq.remove(node);seq.insert(seq.index('climate_model'),node)
    elif action=='before_disease_model':seq.remove(node);seq.insert(seq.index('disease_model'),node)
    with pytest.raises(WorkflowGraphError):validate_graph(graph)


def test_workflow_graph_allows_rule4_independent_of_rule3_and_absent():
    # Rule 4 is an independent branch: it may precede rule3, follow it, or be
    # omitted entirely when its own inputs are not supplied.
    key='greenhouse:monitor_existing_crop'
    for action in ('before_rule3','absent','after_rule3'):
        graph=copy.deepcopy(load_graph())
        seq=graph['plans'][key]['sequence']
        seq.remove('rule4')
        if action=='before_rule3':
            seq.insert(seq.index('rule3'),'rule4')
        elif action=='after_rule3':
            seq.insert(seq.index('rule3')+1,'rule4')
        # action=='absent': leave it out
        validate_graph(graph)

@pytest.mark.parametrize('crop',['tomato','cucumber'])
def test_climate_context_cannot_change_crop(crop,monkeypatch):
    import api.app as core
    class Ready:
        def is_ready(self):return True
        def __len__(self):return 6
    monkeypatch.setattr(core,'buffer',Ready())
    req={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':crop,'run_climate_cycle':True,
         'climate_context':{'crop':'cucumber' if crop=='tomato' else 'tomato'}}
    r=client.post('/api/v1/workflow/evaluate',json=req)
    assert r.status_code==422,r.text


def test_monitoring_requires_six_climate_samples_even_with_one_off_observation(monkeypatch):
    import api.app as core
    class Partial:
        def is_ready(self):return False
        def __len__(self):return 2
    monkeypatch.setattr(core,'buffer',Partial())
    req={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'tomato',
         'run_climate_cycle':True,'greenhouse_observations':{'air_temperature':29}}
    r=client.post('/api/v1/workflow/evaluate',json=req)
    assert r.status_code==200,r.text
    d=r.json()
    assert d['environment_monitoring']['status']=='awaiting_six_cadenced_readings'
    assert d['environment_monitoring']['received']==2
    assert d['environment_monitoring']['prediction_performed'] is False
    assert d['supplementary_observations']['status']=='received_not_used_for_monitoring_decisions'
