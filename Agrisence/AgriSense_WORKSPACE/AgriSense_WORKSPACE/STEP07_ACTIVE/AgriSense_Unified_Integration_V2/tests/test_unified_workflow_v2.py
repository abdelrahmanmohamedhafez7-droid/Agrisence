"""Unified handoff acceptance: all ten concrete user scenarios and safe routing."""
import io
import json
from datetime import datetime, timezone

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from PIL import Image

from api.app import app

client = TestClient(app)


def soil():
    return {"timestamp":datetime.now(timezone.utc).isoformat(),
            "measurements":{"ph":6.2,"ec":1200,"soil_moisture":45,
                            "soil_temperature":23.5},
            "npk_mode":"device_reported_unverified"}


def weather():
    # Fresh, explicit-Celsius weather reading (mirrors a real 7-in-1/IoT adapter or
    # an external weather feed): an ambiguous-key payload cannot be scored.
    return {"air_temperature_c":25,"air_humidity":62,
            "timestamp":datetime.now(timezone.utc).isoformat()}


@pytest.mark.parametrize("environment", ["open_field", "greenhouse"])
@pytest.mark.parametrize("scenario,crop", [
    ("recommend_crop",None),
    ("plant_selected_crop","tomato"),
    ("plant_selected_crop","cucumber"),
    ("monitor_existing_crop","tomato"),
    ("monitor_existing_crop","cucumber"),
])
def test_each_of_ten_scenarios_runs_only_its_branches(environment,scenario,crop):
    request={"environment":environment,"scenario":scenario,"crop":crop,
             "soil":soil(),"soil_type":"sandy","growing_medium":"mineral_soil",
             "weather":weather()}
    res=client.post('/api/v1/workflow/evaluate',json=request)
    assert res.status_code==200,res.text
    data=res.json()
    assert data['environment']==environment
    assert data['scenario']==scenario
    assert data['crop']==crop
    assert data['safety']['actuator_execution_performed'] is False
    assert data['safety']['automatic_treatment'] is False
    assert 'rule1_team_soil_analysis' in data['executed_components']
    if scenario == 'monitor_existing_crop':
        assert data['disease_monitoring']['status']=='awaiting_leaf_image'
        assert 'rule2_team_crop_suitability' not in data['executed_components']
        assert 'disease_model_no_image' in data['skipped_components']
        if environment == 'open_field':
            assert 'rule3_greenhouse' in data['skipped_components']
            assert 'rule4_irrigation_not_requested' in data['skipped_components']
        else:
            assert data['environment_monitoring']['status']=='climate_cycle_not_requested'
    else:
        assert data['pre_planting']['workflow']=='pre_planting'
        assert not data['planting_clearance']['authorized']
        assert 'rule2_team_crop_suitability' in data['executed_components']
        assert 'disease_model' in data['skipped_components']
        assert 'rule4_irrigation' in data['skipped_components']
        # Weather is scored for open-field; advisory-only for greenhouse and not internal.
        if data['environment'] == 'open_field':
            assert data['weather_scored'] is True
        else:
            assert data['weather_scored'] is False
        ranks=data['pre_planting']['results']['rule2']['ranked_crops']
        if crop:assert len(ranks)==1 and ranks[0]['crop_id']==crop
        else:
            # Comprehensive Rule 2 ranks every enabled crop the environment supports.
            import json as _json
            from pathlib import Path as _Path
            _profiles=_json.loads((_Path(__file__).resolve().parents[1]/'config'/'profiles_dynamic_draft.json').read_text())
            _expected={cid for cid,c in _profiles['crops'].items()
                       if c.get('metadata',{}).get('enabled',True) is True
                       and environment in c.get('supported_environments',[])}
            assert {r['crop_id'] for r in ranks}==_expected


def test_preplanting_does_not_activate_climate_or_irrigation():
    data={'environment':'greenhouse','scenario':'plant_selected_crop','crop':'tomato',
          'soil':soil(),'run_climate_cycle':True}
    res=client.post('/api/v1/workflow/evaluate',json=data)
    assert res.status_code==422


def test_open_field_rejects_greenhouse_payload():
    req={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato',
         'greenhouse_observations':{'air_temperature':27}}
    assert client.post('/api/v1/workflow/evaluate',json=req).status_code==422


def test_unknown_crop_is_rejected_in_monitoring_not_mapped_to_tomato():
    # Pepper is now a known catalog crop; use a genuinely unknown crop id.
    req={'environment':'open_field','scenario':'monitor_existing_crop','crop':'not-a-real-crop'}
    assert client.post('/api/v1/workflow/evaluate',json=req).status_code==422


def test_missing_soil_is_rejected_preplant():
    req={'environment':'open_field','scenario':'recommend_crop'}
    assert client.post('/api/v1/workflow/evaluate',json=req).status_code==422


def test_monitoring_climate_not_started_without_six_readings():
    from api import app as m
    m.buffer.clear()
    req={'environment':'greenhouse','scenario':'monitor_existing_crop','crop':'cucumber',
         'run_climate_cycle':True}
    resp=client.post('/api/v1/workflow/evaluate',json=req)
    assert resp.status_code==200
    dat=resp.json()
    assert dat['environment_monitoring']['status']=='awaiting_six_cadenced_readings'
    assert dat['environment_monitoring']['prediction_performed'] is False


def _png():
    image=Image.new('RGB',(256,256),'green')
    buf=io.BytesIO();image.save(buf,format='PNG');return buf.getvalue()


@pytest.mark.parametrize('environment,crop,disease,confidence,result_type',[
 ('open_field','cucumber','Powdery_Mildew',.99,'disease'),
 ('greenhouse','tomato','Tomato___Early_blight',.53,'inconclusive'),
])
def test_multipart_monitor_routes_real_image_to_existing_rule5_without_model_load(
    monkeypatch,environment,crop,disease,confidence,result_type,
):
    # Mock the expensive ML inference only; the *real* image validation,
    # class mapping, Rule 5 confidence gate and management plan are exercised.
    from agrisense import api as disease_api
    from agrisense.adapters import normalize_rule_class
    def stub_predict(crop_arg,image,version=None):
        assert crop_arg == crop
        return {'crop_type':crop,'predicted_class':disease,'raw_predicted_class':disease,
                'rule_label':normalize_rule_class(crop,disease),'confidence':confidence,
                'status':'classified','model_version':'stub-for-integration',
                'model_registry_key':'v1'}
    monkeypatch.setattr(disease_api,'predict',stub_predict)
    req={'environment':environment,'scenario':'monitor_existing_crop',
         'crop':crop,'soil':soil()}
    res=client.post('/api/v1/workflow/monitor',
        data={'request_json':json.dumps(req)},
        files={'file':('leaf.png',_png(),'image/png')})
    assert res.status_code==200,res.text
    dat=res.json()
    assert dat['disease_monitoring']['prediction']['crop_type']==crop
    assert dat['disease_monitoring']['rule_5']['details']['result_type']==result_type
    assert dat['disease_monitoring']['rule_5']['details']['automatic_treatment'] is False
    assert 'rule5_disease' in dat['executed_components']
    if result_type=='inconclusive':
        assert not dat['disease_monitoring']['rule_5']['details'].get('management_plan')
    else:
        plan=dat['disease_monitoring']['rule_5']['details']['management_plan']
        assert plan['management_and_treatment_options']
        assert plan['pesticide_use_authorized'] is False


def test_bad_image_is_rejected_and_no_fake_diagnosis(monkeypatch):
    req={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato'}
    res=client.post('/api/v1/workflow/monitor',data={'request_json':json.dumps(req)},
                    files={'file':('bad.png',b'not an image','image/png')})
    assert res.status_code==422


def test_unified_api_contains_both_domains_and_only_one_server():
    from fastapi.routing import APIRoute
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:
        paths = [route.path for route in app.routes if isinstance(route, APIRoute)]
    else:
        paths = [context.path for context in iter_route_contexts(app.routes)
                 if isinstance(context.route, APIRoute)]
    routes = set(paths)
    for route in ('/api/v1/cycle','/api/v1/pre-planting/evaluate',
                  '/api/v1/disease/predict','/api/v1/components',
                  '/api/v1/workflow/evaluate','/api/v1/workflow/monitor'):
        assert route in routes
    assert paths.count('/api/v1/disease/predict') == 1
    from main import app as main_app
    assert main_app is app


def test_guidance_v16_covers_all_classes_but_no_automatic_doses():
    from agrisense import component_lifecycle as life
    from agrisense.registry import select_model
    from agrisense.adapters import normalize_rule_class
    from agrisense.rules_bridge import evaluate_disease_prediction
    assert life.preflight('rule5_guidance','integrated_v1_6')['mapped_active_classes']==16
    assert life.preflight('rule5','integrated_v1_6')['status']=='technical_preflight_passed'
    for crop in ('cucumber','tomato'):
        for label in select_model(crop)[1]['classes']:
            norm=normalize_rule_class(crop,label)
            data=evaluate_disease_prediction({
                'crop_type':crop,'predicted_class':label,'rule_label':norm,
                'confidence':.98,'status':'classified','model_registry_key':'v1',
            })
            plan=data['details']['management_plan']
            assert plan['pesticide_use_authorized'] is False
            assert plan['immediate_assessment']
            assert plan['management_and_treatment_options']
            assert data['details']['agronomist_approved'] is False
            assert data['details']['automatic_treatment'] is False
            low=evaluate_disease_prediction({
                'crop_type':crop,'predicted_class':label,'rule_label':norm,
                'confidence':.12,'status':'classified','model_registry_key':'v1',
            })
            assert low['status']=='insufficient_data'
            assert low['details'].get('management_plan') is None
