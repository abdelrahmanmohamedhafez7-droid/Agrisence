"""Component registration/swap/rollback exercises without installed model weights."""
import copy
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from agrisense.api import app
from agrisense import component_registry as cr
from agrisense import component_lifecycle as life
from agrisense.rules_bridge import evaluate_rule, evaluate_disease_prediction


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    origin = cr.ROOT
    files = [
        'model_registry.json','component_registry.json',
        'agrisense/guidance_v1_4.json', 'agrisense/rule5_guidance.py',
        'agrisense/rule5_guidance_v1_5_frozen.py',
        'components/rule5_guidance/integrated_v1_6/guidance.json',
        'vendor/rules/rule1_suitability.py','vendor/rules/rule2_soil_prep.py',
        'vendor/rules/rule3_greenhouse.py','vendor/rules/rule4_irrigation.py',
    ]
    for rel in files:
        out = tmp_path / rel
        out.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(origin / rel,out)
    monkeypatch.setattr(cr,'ROOT',tmp_path)
    monkeypatch.setattr(cr,'REGISTRY_PATH',tmp_path/'component_registry.json')
    return tmp_path


def spec(sandbox, component, key, filename, data, *, kind, version, trusted=False):
    folder=sandbox/'components'/component/key
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/filename
    if isinstance(data,str):path.write_text(data,encoding='utf-8')
    else:path.write_text(json.dumps(data),encoding='utf-8')
    d={'version':version,'type':kind,
       'artifact':f'components/{component}/{key}/{filename}'}
    if trusted:d['trusted_code_reviewed']=True
    source=sandbox/(component+'-'+key+'-spec.json')
    source.write_text(json.dumps(d),encoding='utf-8')
    return source,path


def good_rule_plugin():
    return '''def evaluate(payload):
    return {'rule':'3_greenhouse','status':'insufficient_data',
            'reasons':['Climate model absent in technical fixture'],
            'missing':['co2'],'references':['test fixture'],
            'data_sources':['simulation'],
            'details':{'climate_model_status':'deferred_not_connected',
                       'device_commands_are_proposals_only':True,
                       'commands':[]}}
'''


def test_original_v1_is_pinned_and_preflight_does_not_switch():
    assert life.preflight('rule3','builtin_v1')['status']=='technical_preflight_passed'
    assert life.preflight('rule5','builtin_v1')['status']=='technical_preflight_passed'
    checked=life.preflight('rule5_guidance','reference_checked_v1_4')
    assert checked['mapped_active_classes']==16
    assert checked['specialist_approved'] is False
    status=life.status()
    assert status['active']['rule3']=='builtin_v1'
    assert status['active']['rule5_guidance']=='integrated_v1_6'


def test_rule3_plugin_swap_rollback_and_api_contract(sandbox):
    source,_=spec(sandbox,'rule3','v2','component.py',good_rule_plugin(),
                  kind='rule_plugin_v1',version='rule3-v2-test',trusted=True)
    assert life.register('rule3','v2',source)['status']=='registered_not_active'
    assert cr.select_component('rule3')[0]=='builtin_v1'
    assert life.preflight('rule3','v2')['sample_status']=='insufficient_data'
    assert life.activate('rule3','v2')['restart_required'] is True
    result=TestClient(app).post('/api/v1/rules/3/evaluate',json={
        'crop_type':'tomato','setting':'greenhouse','stage':'vegetative','readings':{},'context':{}})
    assert result.status_code==200,result.text
    assert result.json()['rule']=='3_greenhouse'
    assert result.json()['details']['device_commands_are_proposals_only'] is True
    assert result.json()['details']['commands']==[]
    assert life.status()['active']['rule3']=='v2'
    assert life.status()['previous_active']['rule3']=='builtin_v1'
    assert life.rollback('rule3')['active_after']=='builtin_v1'
    back=evaluate_rule(3,{'crop_type':'tomato','setting':'greenhouse'})
    assert back['rule']=='3_greenhouse'
    assert back['details']['climate_model_status']=='deferred_not_connected'
    assert (sandbox/'COMPONENT_RELEASE_HISTORY.jsonl').exists()
    assert len(list((sandbox/'component_release_backups').glob('*.json')))==3


def test_rule5_guidance_swap_restores_previous_text(sandbox):
    original=json.loads((sandbox/'components/rule5_guidance/integrated_v1_6/guidance.json').read_text(encoding='utf-8'))
    v2=copy.deepcopy(original)
    v2['guidance_version']='v1.5-test-overlay'
    v2['classes']['cucumber:powdery_mildew']['actions'][0]='Test-only observation note for cucumber leaves.'
    source,_=spec(sandbox,'rule5_guidance','v2','guidance.json',v2,
                  kind='guidance_json_v1',version='v1.5-test-overlay')
    life.register('rule5_guidance','v2',source)
    assert cr.active_guidance()[2]['guidance_version']==original['guidance_version']
    assert life.preflight('rule5_guidance','v2')['mapped_active_classes']==16
    life.activate('rule5_guidance','v2')
    pred={'crop_type':'cucumber','predicted_class':'Powdery_Mildew','rule_label':'powdery_mildew',
          'confidence':.97,'status':'classified','model_version':'test'}
    details=evaluate_disease_prediction(pred)['details']
    assert details['guidance_version']=='v1.5-test-overlay'
    assert details['guidance_registry_key']=='v2'
    assert details['actions'][0]=='Test-only observation note for cucumber leaves.'
    assert details['automatic_treatment'] is False
    life.rollback('rule5_guidance')
    details=evaluate_disease_prediction(pred)['details']
    assert details['guidance_version']==original['guidance_version']
    assert details['actions'][0] != 'Test-only observation note for cucumber leaves.'
    assert cr.active_guidance()[2] == original


def test_unsafe_rule_plugin_is_rejected_and_existing_version_stays(sandbox):
    malicious=good_rule_plugin().replace("'commands':[]", "'pump_on':True,'commands':[]")
    source,_=spec(sandbox,'rule3','bad','component.py',malicious,
                  kind='rule_plugin_v1',version='rule3-unsafe',trusted=True)
    life.register('rule3','bad',source)
    with pytest.raises(cr.ComponentError,match='forbidden device execution'):
        life.activate('rule3','bad')
    assert cr.select_component('rule3')[0]=='builtin_v1'


def test_tampered_artifact_fails_closed(sandbox):
    source,path=spec(sandbox,'rule3','v2','component.py',good_rule_plugin(),
                     kind='rule_plugin_v1',version='rule3-v2-test',trusted=True)
    life.register('rule3','v2',source)
    path.write_text(path.read_text()+'\n# tampered\n',encoding='utf-8')
    with pytest.raises(cr.ComponentError,match='checksum mismatch'):
        life.activate('rule3','v2')
    assert life.status()['active']['rule3']=='builtin_v1'


def test_bad_guidance_fails_preflight_and_no_activation(sandbox):
    g=json.loads((sandbox/'agrisense/guidance_v1_4.json').read_text(encoding='utf-8'))
    g['guidance_version']='v2-bad'
    g['classes'].pop('tomato:early_blight')
    source,_=spec(sandbox,'rule5_guidance','v2','guidance.json',g,
                  kind='guidance_json_v1',version='v2-bad')
    life.register('rule5_guidance','v2',source)
    with pytest.raises(cr.ComponentError,match='lacks active model classes'):
        life.activate('rule5_guidance','v2')
    assert life.status()['active']['rule5_guidance']=='integrated_v1_6'


def test_guidance_cannot_self_declare_agronomic_approval(sandbox):
    g=json.loads((sandbox/'agrisense/guidance_v1_4.json').read_text(encoding='utf-8'))
    g['guidance_version']='v2-bad'
    g['specialist_signoff']=True
    source,_=spec(sandbox,'rule5_guidance','v2','guidance.json',g,
                  kind='guidance_json_v1',version='v2-bad')
    life.register('rule5_guidance','v2',source)
    with pytest.raises(cr.ComponentError,match='specialist signoff'):
        life.preflight('rule5_guidance','v2')


def test_reject_path_traversal_and_unreviewed_code(sandbox):
    src=sandbox/'spec.json'
    src.write_text(json.dumps({'version':'rule3-v3','type':'rule_plugin_v1',
                                'artifact':'../../outside.py','trusted_code_reviewed':False}),encoding='utf-8')
    with pytest.raises(cr.ComponentError):life.register('rule3','v3',src)
    with pytest.raises(cr.ComponentError,match='escape'):
        cr.artifact_path('../outside.py')


def test_missing_previous_version_is_safe(sandbox):
    data=json.loads((sandbox/'component_registry.json').read_text())
    data['previous_active']['rule5_guidance']=None
    (sandbox/'component_registry.json').write_text(json.dumps(data))
    with pytest.raises(cr.ComponentError,match='No previous'):
        life.rollback('rule5_guidance')


def test_readonly_component_endpoint_returns_versions():
    res=TestClient(app).get('/api/v1/components')
    assert res.status_code==200
    assert res.json()['active']['rule5_guidance']=='integrated_v1_6'
    assert 'note' in res.json()


def rule5_plugin_fixture():
    return """def evaluate(payload):
    p=payload['prediction']
    low=p.get('status')!='classified' or p.get('confidence',0)<.60
    return {'rule':'5_disease',
            'status':'insufficient_data' if low else 'suitable_per_available',
            'reasons':['Technical mock; not a scientific diagnosis'],
            'missing':[],'references':['technical fixture'], 'data_sources':[],
            'details':{'result_type':'inconclusive' if low else 'disease',
                       'guidance_version':'mock-test-only',
                       'actions':[] if low else ['Observe leaf changes; seek local specialist.'],
                       'guidance_reviewed':False,'automatic_treatment':False,
                       'agronomist_approved':False,'diagnosis_confirmed':False,
                       'guidance_only_no_actuation':True}}
"""


def test_rule5_code_plugin_swap_respects_abstention_and_rollback(sandbox):
    source,_=spec(sandbox,'rule5','v2','component.py',rule5_plugin_fixture(),
                  kind='rule_plugin_v1',version='rule5-v2-technical',trusted=True)
    life.register('rule5','v2',source)
    assert life.preflight('rule5','v2')['abstention_status']=='insufficient_data'
    assert life.activate('rule5','v2')['active_after']=='v2'
    pred={'crop_type':'tomato','predicted_class':'Tomato___Early_blight',
          'rule_label':'early_blight','confidence':.95,'status':'classified','model_version':'mock'}
    out=evaluate_disease_prediction(pred)
    assert out['details']['actions']==['Observe leaf changes; seek local specialist.']
    assert out['details']['automatic_treatment'] is False
    pred['confidence']=.1
    low=evaluate_disease_prediction(pred)
    assert low['status']=='insufficient_data'
    assert not low['details']['actions']
    life.rollback('rule5')
    pred['confidence']=.95
    assert evaluate_disease_prediction(pred)['details']['guidance_version']=='v1.6-integrated-management-draft-20261116'


def test_rule5_code_plugin_cannot_suppress_abstention(sandbox):
    bad=rule5_plugin_fixture().replace('[] if low else', "['unsafe advice'] if low else")
    source,_=spec(sandbox,'rule5','bad','component.py',bad,
                  kind='rule_plugin_v1',version='rule5-bad',trusted=True)
    life.register('rule5','bad',source)
    with pytest.raises(cr.ComponentError,match='abstain'):
        life.activate('rule5','bad')
    assert cr.select_component('rule5')[0]=='integrated_v1_6'


def test_rule5_plugin_swap_preserves_image_api_contract(sandbox,monkeypatch):
    import io
    from PIL import Image
    import agrisense.api as api
    source,_=spec(sandbox,'rule5','v2','component.py',rule5_plugin_fixture(),
                  kind='rule_plugin_v1',version='rule5-v2-http-fixture',trusted=True)
    life.register('rule5','v2',source)
    life.activate('rule5','v2')
    def mock_predict(crop,img,version=None):
        return {'crop_type':crop,'predicted_class':'Tomato___Early_blight',
                'rule_label':'early_blight','confidence':.98,'status':'classified',
                'raw_status':'accepted','model_version':'mock-model',
                'model_registry_key':'v1','model_release_status':'validation_blocked_development_only'}
    monkeypatch.setattr(api,'predict',mock_predict)
    photo=io.BytesIO()
    Image.new('RGB',(1200,900),'green').save(photo,format='JPEG')
    r=TestClient(app).post('/api/v1/disease/predict',data={'crop_type':'tomato'},
                            files={'file':('leaf.jpg',photo.getvalue(),'image/jpeg')})
    assert r.status_code==200,r.text
    data=r.json()
    assert data['prediction']['model_version']=='mock-model'
    assert data['rule_5']['details']['automatic_treatment'] is False
    assert data['rule_5']['details']['guidance_status']=='provisional_unreviewed'
    assert data['rule_5']['details']['actions']==['Observe leaf changes; seek local specialist.']
    life.rollback('rule5')
