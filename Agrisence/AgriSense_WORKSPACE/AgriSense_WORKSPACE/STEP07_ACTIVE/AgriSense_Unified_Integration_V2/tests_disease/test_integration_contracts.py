import io
import json
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from agrisense.api import app
from agrisense.images import read_upload, InvalidImage, image_guidance
from agrisense.registry import select_model, ensure_artifact
from agrisense.adapters import normalize_rule_class, predict, PredictionContractError
from agrisense.rules_bridge import evaluate_rule, evaluate_disease_prediction, guidance_coverage, RuleInputError

client=TestClient(app)

def img_bytes(size=(1400,900),format='JPEG'):
    img=Image.new('RGB',size,(70,135,70))
    out=io.BytesIO()
    img.save(out,format=format)
    return out.getvalue()

def example_prediction(crop, name, conf=.91):
    return {'crop_type':crop,'predicted_class':name,
            'rule_label':normalize_rule_class(crop,name),
            'confidence':conf,'status':'classified',
            'model_version':'test'}

def test_registry_weights_verified():
    for crop in ('cucumber','tomato'):
        _,info=select_model(crop)
        assert len(info['classes'])==(6 if crop=='cucumber' else 10)
        assert ensure_artifact(info['weights'],info['weights_sha256']).is_file()
        if crop=='cucumber':
            assert ensure_artifact(info['detector'],info['detector_sha256']).is_file()

def test_class_mapping():
    assert normalize_rule_class('tomato','Tomato___Early_blight')=='early_blight'
    assert normalize_rule_class('cucumber','Gummy_Stem_Blight')=='gummy_stem_blight'
    assert normalize_rule_class('tomato','Tomato___Spider_mites Two-spotted_spider_mite')=='spider_mites_two_spotted_spider_mite'

def test_guidance_coverage_exact():
    report=guidance_coverage()
    assert sum(x['guidance_present'] for x in report['cucumber'])==6
    assert sum(x['guidance_present'] for x in report['tomato'])==10
    assert not any(x['specialist_reviewed'] for x in report['tomato']+report['cucumber'])

def test_disease_known_class_unreviewed():
    res=evaluate_disease_prediction(example_prediction('tomato','Tomato___Early_blight'))
    assert res['details']['guidance_status']=='provisional_unreviewed'
    assert res['details']['automatic_treatment'] is False
    assert res['details']['label']=='early_blight'

def test_new_disease_mapping_is_provisional_no_auto_treatment():
    res=evaluate_disease_prediction(example_prediction('cucumber','Anthracnose'))
    assert res['details']['guidance_status']=='provisional_unreviewed'
    assert res['details']['guidance_reviewed'] is False
    assert res['details']['automatic_treatment'] is False
    assert res['details']['source_urls']

def test_low_confidence_inconclusive():
    res=evaluate_disease_prediction(example_prediction('tomato','Tomato___Early_blight',0.1))
    assert res['details']['guidance_status']=='inconclusive'
    assert not res['details'].get('actions')

def test_invalid_status_no_diagnosis():
    res=evaluate_disease_prediction({'crop_type':'cucumber','predicted_class':None,
    'rule_label':None,'confidence':0,'status':'inconclusive','model_version':'v1'})
    assert res['details']['guidance_status']=='no_classification'

@pytest.mark.parametrize('crop', ['cucumber','tomato'])
def test_api_guidance(crop):
    result=client.get(f'/api/v1/image-guidance/{crop}')
    assert result.status_code==200
    assert result.json()['model_preprocessing']['classifier_tensor_px']==[224,224]


def test_api_health_is_not_models_loaded_claim():
    result=client.get('/health')
    assert result.status_code==200
    assert 'does not guarantee' in result.json()['note']


def test_image_processing_aspect_not_forced_on_upload():
    im,meta=read_upload(img_bytes())
    assert im.size==(1400,900)
    assert meta['valid']
    assert image_guidance('cucumber')['camera']['do_not_resize_to_model_tensor_on_phone']

def test_reject_corrupt_image():
    with pytest.raises(InvalidImage):read_upload(b'not-an-image')

def test_reject_large_files():
    with pytest.raises(InvalidImage):read_upload(b'x'*(15*1024*1024+1))

def test_bad_crop_does_not_call_model():
    r=client.post('/api/v1/disease/predict',data={'crop_type':'potato'},
                  files={'file':('test.jpg',img_bytes(),'image/jpeg')})
    assert r.status_code==422

def test_disease_endpoint_routes_to_cucumber_and_tomato(monkeypatch):
    import agrisense.api as api
    seen=[]
    def fake_predict(crop,img,version=None):
        seen.append((crop,img.size,version))
        label={'cucumber':'Downy_Mildew','tomato':'Tomato___Early_blight'}[crop]
        return example_prediction(crop,label)
    monkeypatch.setattr(api,'predict',fake_predict)
    for crop in ('cucumber','tomato'):
        res=client.post('/api/v1/disease/predict',data={'crop_type':crop,'stage':'vegetative','setting':'greenhouse'},
                        files={'file':('leaf.jpg',img_bytes(),'image/jpeg')})
        assert res.status_code==200,res.text
        payload=res.json()
        assert payload['prediction']['crop_type']==crop
        assert payload['rule_5']['details']['guidance_status']=='provisional_unreviewed'
        assert payload['rule_5']['details']['automatic_treatment'] is False
    assert [x[0] for x in seen]==['cucumber','tomato']

def test_disease_endpoint_new_class_provisional(monkeypatch):
    import agrisense.api as api
    monkeypatch.setattr(api,'predict',lambda c,img,v=None:example_prediction('cucumber','Anthracnose'))
    response=client.post('/api/v1/disease/predict',data={'crop_type':'cucumber'},
                         files={'file':('leaf.jpg',img_bytes(),'image/jpeg')})
    assert response.status_code==200
    assert response.json()['rule_5']['details']['guidance_status']=='provisional_unreviewed'

def test_rule1_and_rule2_sample():
    rd={'ph':{'value':6.2,'unit':'pH','method':'soil_water_1:2','source':'simulation','timestamp':'2026-11-11T12:00:00Z'},
        'ec':{'value':1.5,'unit':'mS/cm','method':'saturated_paste','source':'simulation','timestamp':'2026-11-11T12:00:00Z'}}
    payload={'crop_type':'cucumber','setting':'greenhouse','stage':'vegetative',
             'now':'2026-11-11T12:01:00Z', 'readings':rd,'context':{'medium':'mineral_soil'}}
    for i in (1,2):
        result=evaluate_rule(i,payload)
        assert result['rule'].startswith(str(i))
        assert 'simulation' in result['data_sources']
        assert result['details'].get('caveat') or result['status']

def test_rule3_no_climate_model():
    p={'crop_type':'tomato','setting':'greenhouse','stage':'vegetative',
       'now':'2026-11-11T12:01:00Z',
       'readings':{'air_t':{'value':26,'unit':'°C','timestamp':'2026-11-11T12:00:00Z','source':'simulation'},
                   'air_rh':{'value':75,'unit':'%RH','timestamp':'2026-11-11T12:00:00Z','source':'simulation'}}}
    r=evaluate_rule(3,p)
    assert r['rule']=='3_greenhouse'
    assert r['details']['device_commands_are_proposals_only']
    assert r['details']['climate_model_status']=='deferred_not_connected'

def test_rule4_no_pump_actuation_on_missing_params():
    p={'crop_type':'tomato','setting':'greenhouse','stage':'vegetative',
       'readings':{'soil_moisture':{'value':35,'unit':'%VWC','source':'simulation'}},
       'context':{'tank':'available'}}
    r=evaluate_rule(4,p)
    assert r['details']['pump_on'] is False
    assert r['details']['device_commands_are_proposals_only'] is True

def test_rule4_open_field_advisory_only():
    p={'crop_type':'tomato','setting':'open_field','stage':'vegetative'}
    r=evaluate_rule(4,p)
    assert r['details']['automatic_irrigation'] is False

def test_time_zone_must_be_present():
    with pytest.raises(RuleInputError):
        evaluate_rule(1,{'crop_type':'tomato','now':'2026-11-11T12:00:00'})

def test_api_simulation_batch():
    payload=[{'rule_number':4,'payload':{'crop_type':'tomato','setting':'open_field','stage':'vegetative'}},
             {'rule_number':5,'payload':{'crop_type':'cucumber','setting':'greenhouse',
                                       'prediction':{'predicted_class':'Downy_Mildew','confidence':0.7}}}]
    res=client.post('/api/v1/simulation/evaluate',json=payload)
    assert res.status_code==200,res.text
    assert len(res.json()['results'])==2
    assert res.json()['device_actions_executed'] is False

def test_api_rules_1_to_5_routes():
    for rule in range(1,6):
        p={'crop_type':'tomato','setting':'greenhouse','stage':'vegetative'}
        result=client.post(f'/api/v1/rules/{rule}/evaluate',json=p)
        assert result.status_code==200,(rule,result.text)
        assert result.json()['rule'].startswith(str(rule))

def test_missing_ultralytics_never_silent_classifier_fallback():
    import importlib.util
    if importlib.util.find_spec('ultralytics') is not None:
        pytest.skip('Ultralytics installed; test the full cucumber model separately')
    from agrisense.adapters import ModelUnavailable
    with pytest.raises(ModelUnavailable,match='ultralytics'):
        predict('cucumber',Image.new('RGB',(1000,700),'green'))


def test_cucumber_original_preprocessing_shape_and_gray_pad():
    from pathlib import Path
    import importlib.util
    from agrisense.registry import ROOT
    path=ROOT/'models/cucumber/v1/portable_preprocessing.py'
    spec=importlib.util.spec_from_file_location('temp_original_preprocess_test',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    t=module.build_transform()(Image.new('RGB',(1000,500),'red'))
    assert tuple(t.shape)==(3,224,224)
    # Top-left pixel must be the normalized gray padding, not stretched red.
    assert abs(float(t[0,0,0])-((128/255-.485)/.229))<.005
    assert float(t[0,112,112]) > float(t[0,0,0])


def test_api_bad_file_returns_422():
    r=client.post('/api/v1/disease/predict',data={'crop_type':'tomato'},
        files={'file':('garbage.jpg',b'not an image','image/jpeg')})
    assert r.status_code==422


def test_reject_unknown_model_version():
    r=client.post('/api/v1/disease/predict',data={'crop_type':'tomato','model_version':'v99'},
       files={'file':('image.jpg',img_bytes(),'image/jpeg')})
    assert r.status_code==422
