"""V1.3 technical gates: immutable registration, version-bound Rule5 and advisory rules."""
import copy
import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from agrisense import registry
from agrisense import adapters
from agrisense.model_lifecycle import register, _validate_entry, ReleaseError, activate, preflight
from agrisense.rules_bridge import evaluate_disease_prediction
from agrisense.api import app


def test_existing_release_status_and_backward_compatibility():
    result=TestClient(app).get('/api/v1/models')
    assert result.status_code==200
    body=result.json()
    assert body['active']=={'cucumber':'v1','tomato':'v1'}
    assert body['models']['tomato']['v1']['release_status']=='validation_blocked_development_only'
    assert body['models']['cucumber']['v1']['adapter_type']=='cucumber_hybrid_v1'


def test_rule5_uses_actual_model_registry_key_not_active(monkeypatch):
    d=registry.read_registry()
    new=copy.deepcopy(d)
    new['models']['tomato']['v2']={**new['models']['tomato']['v1'],
                                   'version':'tomato-v2-future',
                                   'classes':['Tomato___New_unmapped_leaf_class']}
    monkeypatch.setattr(registry,'read_registry',lambda:new)
    res=evaluate_disease_prediction({'crop_type':'tomato','predicted_class':'Tomato___New_unmapped_leaf_class',
        'rule_label':'new_unmapped_leaf_class','confidence':0.99,
        'status':'classified','model_version':'tomato-v2-future','model_registry_key':'v2'})
    assert res['details']['guidance_status']=='not_mapped'
    assert 'Class is not in the model class list' not in ' '.join(res['reasons'])
    assert res['details']['automatic_treatment'] is False
    assert res['details']['model_registry_key']=='v2'


def test_unknown_model_key_in_rule5_is_422_not_500():
    r=TestClient(app).post('/api/v1/rules/5/evaluate',json={
        'crop_type':'tomato','prediction':{'predicted_class':'Tomato___Early_blight',
          'status':'classified','confidence':0.91,'model_registry_key':'v999'}})
    assert r.status_code==422


def test_rules_one_to_four_work_without_inference_or_hardware(monkeypatch):
    def fail(*a,**kw):
        raise AssertionError('No image inference allowed in independent rule checks')
    monkeypatch.setattr(adapters,'predict',fail)
    client=TestClient(app)
    from json import loads
    from agrisense.registry import ROOT
    examples=[]
    for n,path in enumerate(['rule1_soil.json','rule2_nutrition.json','rule3_greenhouse.json','rule4_irrigation.json'],start=1):
        payload=loads((ROOT/'examples'/path).read_text(encoding='utf-8'))
        r=client.post(f'/api/v1/rules/{n}/evaluate',json=payload)
        assert r.status_code==200,(n,r.text)
        assert r.json()['rule'].startswith(str(n))
        examples.append({'rule_number':n,'payload':payload})
    r=client.post('/api/v1/simulation/evaluate',json=examples)
    assert r.status_code==200,r.text
    assert r.json()['device_actions_executed'] is False
    assert len(r.json()['results'])==4


def test_register_immutable_and_artifact_hashes(tmp_path,monkeypatch):
    path=tmp_path/'models/tomato/v2'
    path.mkdir(parents=True)
    (path/'weights.pt').write_bytes(b'test weights - never real inference')
    (path/'adapter.py').write_text('def create_adapter(entry):\n    return None\n',encoding='utf-8')
    base=registry.read_registry()
    (tmp_path/'model_registry.json').write_text(json.dumps(base),encoding='utf-8')
    monkeypatch.setattr(registry,'ROOT',tmp_path)
    monkeypatch.setattr(registry,'REGISTRY_PATH',tmp_path/'model_registry.json')
    spec={
      'architecture':'test plugin, no model','version':'tomato-v2-future-test',
      'adapter_type':'python_plugin_v1', 'classes':['Tomato___New_pattern'],
      'confidence_unit':'probability','preprocessing':{'classifier_input':[224,224]},
      'weights':'models/tomato/v2/weights.pt','implementation':'models/tomato/v2/adapter.py'}
    spec_path=tmp_path/'spec.json';spec_path.write_text(json.dumps(spec),encoding='utf-8')
    registered=register('tomato','v2',spec_path)
    assert registered['release_status']=='development_only_unvalidated'
    assert registered['weights_sha256']==hashlib.sha256((path/'weights.pt').read_bytes()).hexdigest()
    assert registered['implementation_sha256']==hashlib.sha256((path/'adapter.py').read_bytes()).hexdigest()
    new=registry.read_registry()
    assert new['active']['tomato']=='v1'  # register never activates
    assert new['models']['tomato']['v2']['classes']==spec['classes']
    with pytest.raises(ReleaseError,match='already registered'):
        register('tomato','v2',spec_path)
    assert (tmp_path/'MODEL_RELEASE_HISTORY.jsonl').is_file()


def test_release_rejects_outside_paths_and_label_collisions():
    base={'architecture':'test','version':'test-v2','adapter_type':'python_plugin_v1',
          'classes':['Tomato___Some_class','Some_class'], 'confidence_unit':'probability',
          'preprocessing':{'classifier_input':[224,224]},'weights':'../../bad.pt',
          'implementation':'models/tomato/v2/adapter.py'}
    with pytest.raises(ReleaseError,match='labels collide'):
        _validate_entry('tomato','v2',base,registration=True)
    base['classes']=['Tomato___Some_class']
    with pytest.raises(ReleaseError,match='must be under'):
        _validate_entry('tomato','v2',base,registration=True)


def test_activation_aborts_before_file_change_on_smoke_failure(tmp_path,monkeypatch):
    reg=registry.read_registry()
    reg['models']['tomato']['v2']={**copy.deepcopy(reg['models']['tomato']['v1']),
                                  'version':'tomato-v2-test'}
    path=tmp_path/'model_registry.json'
    path.write_text(json.dumps(reg),encoding='utf-8')
    monkeypatch.setattr(registry,'REGISTRY_PATH',path)
    import agrisense.model_lifecycle as life
    monkeypatch.setattr(life,'preflight',lambda *a,**kw:(_ for _ in ()).throw(ReleaseError('smoke failed')))
    before=path.read_bytes()
    with pytest.raises(ReleaseError,match='smoke failed'):
        activate('tomato','v2')
    assert path.read_bytes()==before
    assert registry.read_registry()['active']['tomato']=='v1'


def test_model_unknown_raw_output_is_not_accepted(monkeypatch):
    class Bad:
        def predict(self,image):
            return {'status':'unexpected','predicted_class':'Tomato___healthy',
                    'confidence':0.99,'model_version':'tomato-model-v1.0.0-integration'}
    monkeypatch.setattr(adapters,'get_adapter',lambda c,v,sha:Bad())
    from PIL import Image
    with pytest.raises(adapters.PredictionContractError,match='Unexpected adapter status'):
        adapters.predict('tomato',Image.new('RGB',(900,800),'green'))


def test_adapter_output_bound_to_registered_public_version(monkeypatch):
    class Bad:
        def predict(self,image):
            return {'status':'accepted','predicted_class':'Tomato___healthy',
                    'confidence':0.99,'model_version':'wrong'}
    monkeypatch.setattr(adapters,'get_adapter',lambda c,v,sha:Bad())
    from PIL import Image
    with pytest.raises(adapters.PredictionContractError,match='different version'):
        adapters.predict('tomato',Image.new('RGB',(900,800),'green'))


def test_plugin_v2_register_preflight_activate_and_return_to_previous_version(tmp_path,monkeypatch):
    """No trained weights needed: checks the technical lifecycle on two mock plugin versions."""
    from agrisense.model_lifecycle import register, preflight, activate
    data=copy.deepcopy(registry.read_registry())
    regpath=tmp_path/'model_registry.json'
    regpath.write_text(json.dumps(data),encoding='utf-8')
    monkeypatch.setattr(registry,'ROOT',tmp_path)
    monkeypatch.setattr(registry,'REGISTRY_PATH',regpath)
    adapters.get_adapter.cache_clear()
    for key in ('v2','v3'):
        folder=tmp_path/'models'/'tomato'/key
        folder.mkdir(parents=True)
        (folder/'weights.bin').write_bytes(('mock-'+key).encode())
        (folder/'inference.py').write_text('''def create_adapter(entry):
    class Adapter:
        def predict(self, image):
            return {'predicted_class':entry['classes'][0], 'confidence':0.75,
                    'status':'accepted', 'model_version':entry['version']}
    return Adapter()
''',encoding='utf-8')
        spec={
            'architecture':'technical plugin fixture','adapter_type':'python_plugin_v1',
            'version':f'tomato-{key}-test','classes':[f'Tomato___Healthy_{key}'],
            'confidence_unit':'probability','preprocessing':{'classifier_input':[224,224]},
            'weights':f'models/tomato/{key}/weights.bin',
            'implementation':f'models/tomato/{key}/inference.py'}
        path=tmp_path/f'{key}.json'
        path.write_text(json.dumps(spec),encoding='utf-8')
        register('tomato',key,path)
    assert registry.read_registry()['active']['tomato']=='v1'
    assert preflight('tomato','v2')['status']=='technical_smoke_passed'
    assert registry.read_registry()['active']['tomato']=='v1'
    assert activate('tomato','v2')['restart_required']
    assert registry.read_registry()['active']['tomato']=='v2'
    # End-to-end V2 plugin: same HTTP endpoint; unknown guidance stays unmapped.
    from io import BytesIO
    from PIL import Image
    img=BytesIO()
    Image.new('RGB',(1200,1000),(60,130,60)).save(img,format='JPEG')
    response=TestClient(app).post('/api/v1/disease/predict',
        data={'crop_type':'tomato','model_version':'v2'},
        files={'file':('leaf.jpg',img.getvalue(),'image/jpeg')})
    assert response.status_code==200,response.text
    body=response.json()
    assert body['prediction']['model_registry_key']=='v2'
    assert body['prediction']['model_release_status']=='development_only_unvalidated'
    assert body['rule_5']['details']['guidance_status']=='not_mapped'
    assert body['rule_5']['details']['automatic_treatment'] is False
    assert activate('tomato','v3')['active_after']=='v3'
    assert registry.read_registry()['active']['tomato']=='v3'
    # Roll back to the last known good registered version without deleting V3.
    assert activate('tomato','v2')['active_after']=='v2'
    assert registry.read_registry()['active']['tomato']=='v2'
    # Integrity check: a plugin file changed in place must fail preflight.
    (tmp_path/'models/tomato/v2/inference.py').write_text('print("tampered")',encoding='utf-8')
    with pytest.raises((RuntimeError,ValueError),match='mismatch'):
        preflight('tomato','v2')
    adapters.get_adapter.cache_clear()
