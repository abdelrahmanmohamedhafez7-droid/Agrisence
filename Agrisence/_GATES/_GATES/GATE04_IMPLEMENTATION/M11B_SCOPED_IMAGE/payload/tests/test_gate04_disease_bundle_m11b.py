"""M11B: monitored disease/Rule5 in a scoped advisory bundle; no fake inference."""
from __future__ import annotations
import io,json
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import pytest
from services.decision_fusion import build_decision_summary
from services.scoped_journey_bundle_m11a import compose_journey_bundle

RUNTIME=(Path(__file__).resolve().parents[1]/'config'/'model_config.json').exists()

def scope(crop='cucumber',**extra):
    return dict(farm_id='farmM11B',plot_id='plotM11B',crop_id=crop,
                device_id='sensorM11B',session_id='sessionM11B')|extra

def source(crop='cucumber',env='open_field',confident=True):
    rule5={'status':'suitable_per_available' if confident else 'insufficient_data',
        'details':{'result_type':'disease' if confident else 'inconclusive',
                   'automatic_treatment':False,'diagnosis_confirmed':False,
                   'management_plan':{'pesticide_use_authorized':False,
                                      'management_and_treatment_options':['review']} if confident else None}}
    r={'environment':env,'scenario':'monitor_existing_crop','crop':crop,
       'scenario_id':f'{env}:monitor_existing_crop:{crop}','workflow_version':'unified_v1',
       'weather_context':{'status':'completed','source':'mock_external'},
       'soil_monitoring':{'status':'awaiting_7in1_soil_sensor_data'},
       'environment_monitoring':{'status':'climate_cycle_not_requested'},
       'safety':{'actuator_execution_performed':False,'pump_command_sent':False,
                'automatic_treatment':False,'hardware_connected':False},
       'executed_components':['disease_model','rule5_disease'],
       'skipped_components':['rule1_missing_soil_data','rule3','rule4'],
       'disease_monitoring':{'prediction':{'crop_type':crop,'status':'classified',
                       'confidence':.95 if confident else .51}, 'rule_5':rule5}}
    r['decision_summary']=build_decision_summary(r)
    return r

@pytest.mark.parametrize('crop',('cucumber','tomato'))
@pytest.mark.parametrize('env',('open_field','greenhouse'))
@pytest.mark.parametrize('confident',(True,False))
def test_preserves_actual_disease_rule5_and_scope(crop,env,confident):
    r=source(crop,env,confident)
    d=compose_journey_bundle(r,scope(crop),disease_image_supplied=True)
    assert d['interface']=='gate04_m11b_scoped_image_journey_bundle_v1'
    assert d['schema_version']=='m11b.1'
    assert d['disease_model_inference_reused'] is True
    assert d['rules']['rule5']==r['disease_monitoring']['rule_5']
    assert d['disease_monitoring']==r['disease_monitoring']
    assert d['scope']==scope(crop)
    assert 'leaf_image_not_supplied' not in d['missing']
    assert not any(d['safety'].values())
    if not confident:
        assert d['rules']['rule5']['status']=='insufficient_data'
        assert d['rules']['rule5']['details']['management_plan'] is None

@pytest.mark.parametrize('wrong',('crop','prediction','rule5','executed','skipped','unsafe','guidance','hardware','scenario'))
def test_rejects_fabricated_mismatched_or_unsafe_evidence(wrong):
    r=source()
    s=scope()
    if wrong=='crop':s['crop_id']='tomato'
    if wrong=='prediction':r['disease_monitoring']['prediction']['crop_type']='tomato'
    if wrong=='rule5':r['disease_monitoring']['rule_5']=None
    if wrong=='executed':r['executed_components'].remove('rule5_disease')
    if wrong=='skipped':r['skipped_components'].append('disease_model_no_image')
    if wrong=='unsafe':r['disease_monitoring']['rule_5']['details']['automatic_treatment']=True
    if wrong=='guidance':r['disease_monitoring']['rule_5']['details']['management_plan']['pesticide_use_authorized']=True
    if wrong=='hardware':r['safety']['pump_command_sent']=True
    if wrong=='scenario':r['scenario']='plant_selected_crop';r['scenario_id']='open_field:plant_selected_crop:cucumber'
    r['decision_summary']=build_decision_summary(r)
    with pytest.raises(ValueError):compose_journey_bundle(r,s,disease_image_supplied=True)

def test_environment_advisory_never_commands_device():
    r=source()
    r['disease_environment_advisory']={'status':'advisory_review_only',
        'actuator_request_generated':False,
        'requires_independent_sensor_and_agronomic_review':True}
    r['decision_summary']=build_decision_summary(r)
    d=compose_journey_bundle(r,scope(),disease_image_supplied=True)
    assert any(i.get('code')=='independent_environment_review_required' for i in d['issues'])
    assert d['disease_environment_advisory']['actuator_request_generated'] is False
    assert not any(d['safety'].values())
    r['disease_environment_advisory']['actuator_request_generated']=True
    with pytest.raises(ValueError,match='m11b_unsafe_environment_advisory'):
        compose_journey_bundle(r,scope(),disease_image_supplied=True)

def test_old_m11a_bundle_shape_remains_image_free():
    r=source();r['disease_monitoring']={'status':'awaiting_leaf_image'}
    r['executed_components']=[];r['skipped_components']=['disease_model_no_image','rule5_no_prediction']
    r['decision_summary']=build_decision_summary(r)
    d=compose_journey_bundle(r,scope())
    assert d['schema_version']=='m11a.1'
    assert 'leaf_image_not_supplied' in d['missing']
    assert 'disease_monitoring' not in d
    assert 'disease_model_inference_reused' not in d
    with pytest.raises(ValueError):compose_journey_bundle(source(),scope())

def test_source_must_be_monitoring():
    r=source();r['scenario']='recommend_crop';r['crop']=None;r['scenario_id']='open_field:recommend_crop:discovery'
    r['decision_summary']=build_decision_summary(r)
    with pytest.raises(ValueError):compose_journey_bundle(r,scope('discovery'),disease_image_supplied=True)

@pytest.mark.skipif(not RUNTIME,reason='Actual model registry/config only in user Windows runtime')
@pytest.mark.parametrize('crop,disease,confidence',[
    ('cucumber','Powdery_Mildew',.95),('tomato','Tomato___Early_blight',.95),
    ('tomato','Tomato___Early_blight',.51)])
@pytest.mark.parametrize('env',('open_field','greenhouse'))
def test_http_multipart_delegates_existing_image_pipeline_once(monkeypatch,crop,disease,confidence,env):
    import agrisense.api as disease_api
    from agrisense.adapters import normalize_rule_class
    from services.weather_context import weather_service
    from api.app import app
    from fastapi.testclient import TestClient
    from PIL import Image
    calls=[];weather=[]
    def fake_predict(crop_arg,image,model_version=None):
        calls.append(crop_arg)
        assert crop_arg==crop
        return {'crop_type':crop_arg,'predicted_class':disease,'raw_predicted_class':disease,
                'rule_label':normalize_rule_class(crop_arg,disease),
                'confidence':confidence,'status':'classified','model_version':'M11B-test-only',
                'model_registry_key':'v1'}
    def fake_weather(lat,lon,provided):
        weather.append((lat,lon))
        return {'status':'completed','source':'mock','weather':{'air_temperature_c':25},'hourly_forecast':[]}
    monkeypatch.setattr(disease_api,'predict',fake_predict)
    monkeypatch.setattr(weather_service,'resolve',fake_weather)
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE','1')
    image=Image.new('RGB',(320,256),(55,130,46));buf=io.BytesIO();image.save(buf,format='PNG')
    payload={'scope':scope(crop),'workflow':{'environment':env,'scenario':'monitor_existing_crop',
        'crop':crop,'latitude':30.0,'longitude':31.0}}
    res=TestClient(app).post('/api/v2/workflow/scoped/decision-bundle-with-image',
        data={'request_json':json.dumps(payload)},files={'file':('leaf.png',buf.getvalue(),'image/png')})
    assert res.status_code==200,res.text
    out=res.json()
    assert out['scope']==scope(crop) and out['rules']['rule5']
    assert out['disease_monitoring']['prediction']['crop_type']==crop
    assert len(calls)==1 and calls==[crop] and weather==[(30.0,31.0)]
    assert out['safety']['irrigation_authorized'] is False
    if confidence<.6:assert out['rules']['rule5']['details']['result_type']=='inconclusive'

@pytest.mark.skipif(not RUNTIME,reason='Actual model registry/config only in user Windows runtime')
def test_http_guards_malformed_image_and_wrong_journey(monkeypatch):
    from api.app import app
    from fastapi.testclient import TestClient
    client=TestClient(app)
    req={'scope':scope(),'workflow':{'environment':'open_field',
                   'scenario':'monitor_existing_crop','crop':'cucumber'}}
    data={'request_json':json.dumps(req)}
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2','1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M11A_JOURNEY_BUNDLE','1')
    monkeypatch.delenv('AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE',raising=False)
    assert client.post('/api/v2/workflow/scoped/decision-bundle-with-image',data=data,
        files={'file':('x.png',b'invalid','image/png')}).status_code==503
    monkeypatch.setenv('AGRISENSE_ENABLE_M11B_DISEASE_BUNDLE','1')
    assert client.post('/api/v2/workflow/scoped/decision-bundle-with-image',data=data,
        files={'file':('x.png',b'invalid','image/png')}).status_code==422
    req['workflow']['scenario']='plant_selected_crop';req['workflow']['soil']={}
    assert client.post('/api/v2/workflow/scoped/decision-bundle-with-image',
        data={'request_json':json.dumps(req)},files={'file':('x.png',b'invalid','image/png')}).status_code==422
    req['workflow']['scenario']='monitor_existing_crop';req['scope']['crop_id']='tomato'
    assert client.post('/api/v2/workflow/scoped/decision-bundle-with-image',
        data={'request_json':json.dumps(req)},files={'file':('x.png',b'invalid','image/png')}).status_code==422
