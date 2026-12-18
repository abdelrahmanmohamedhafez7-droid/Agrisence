"""B3.2 service/adapter boundary tests against the real component registry."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from iot.sensor_math_reference import source_result
from preprocessing.feature_compatibility import EvidenceNotEligible
from rules.common import Reading
from services import core_component_registry as core
from services import preplanting_service as preplant
from rules import backend_adapter
from test_f02_b3_2_feature_compatibility import sample
from test_six_journey_contracts import _req

NOW = datetime.now(timezone.utc)


def test_registered_rules_and_rollback_hashes_are_not_modified():
    reg = core.read_registry()
    assert reg['active'] == {'rule1':'team_v1_2_4','rule2':'rule2_comprehensive_v3',
                             'rule3':'team_v1_2_4','rule4':'team_v1_2_4'}
    for name, versions in reg['components'].items():
        for entry in versions.values():
            assert core.verified(name, entry).is_file()


def test_rule1_assessment_happens_before_real_registry_load(tmp_path, monkeypatch):
    # Failure injection changes a temporary registry copy only. No component
    # loader is mocked: an ordinary scalar invocation really fails integrity.
    registry = core.read_registry()
    registry['components']['rule1']['team_v1_2_4']['artifact_sha256'] = '0'*64
    temporary = tmp_path / 'registry.json'; temporary.write_text(json.dumps(registry))
    monkeypatch.setattr(core, 'REGISTRY_PATH', temporary)
    with pytest.raises(core.CoreComponentError, match='missing or changed'):
        preplant.analyze_soil({'measurements': {'ph': 6.2}})
    evidence = source_result(sample(kind='soil_ph', unit='pH', value=6.2, sensor='ZTS-3002', method='unverified'))
    with pytest.raises(EvidenceNotEligible) as exc:
        preplant.analyze_soil({'measurements': {'ph': evidence}})
    assert exc.value.consumer == 'rule1' and exc.value.decision.evidence is evidence
    assert exc.value.decision.dimensional_match and not exc.value.decision.physical_model_eligible


def test_active_rule2_v3_runs_via_real_wrapper_and_typed_input_is_rejected():
    assert core.selected('rule2')[0] == 'rule2_comprehensive_v3'
    from config.settings import BASE_DIR
    profiles = backend_adapter._load_profile_data(BASE_DIR/'config'/'profiles_dynamic_draft.json')
    soil = preplant.analyze_soil({'measurements': {'ph': 6.2}, 'growing_medium':'mineral_soil'}, now=NOW)
    result = preplant.evaluate_crops(profiles, environment='open_field', soil_result=soil, target_crop='tomato')
    assert result['rule'] == 'rule2_crop_suitability'
    evidence = source_result(sample(kind='soil_ph', unit='pH', value=6.2, sensor='ZTS-3002', method='unverified'))
    soil['readings']['ph']['value'] = evidence
    with pytest.raises(EvidenceNotEligible) as exc:
        preplant.evaluate_crops(profiles, environment='open_field', soil_result=soil, target_crop='tomato')
    assert exc.value.consumer == 'rule2' and exc.value.decision.evidence is evidence


@pytest.mark.parametrize('rule', ['rule3', 'rule4'])
def test_backend_rule_wrappers_block_nested_typed_reading_before_registry(rule):
    evidence = source_result(sample())
    reading = Reading(evidence, '°C', NOW)
    if rule == 'rule3':
        call = lambda: backend_adapter.assess_greenhouse('tomato','vegetative',NOW,reading,None,now=NOW)
    else:
        call = lambda: backend_adapter.greenhouse_irrigation_decision('tomato','vegetative','mineral_soil',reading,None,{}, {}, now=NOW)
    with pytest.raises(EvidenceNotEligible) as exc:
        call()
    assert exc.value.consumer == rule and exc.value.decision.evidence is evidence


def test_backend_request_rejects_evidence_before_scalar_parsing():
    evidence = source_result(sample())
    with pytest.raises(EvidenceNotEligible) as exc:
        backend_adapter.evaluate_request({'api_version':'1.0','mode':'greenhouse_monitoring',
            'context':{},'readings':{'air_temperature':{'value':evidence}},'config':{}})
    assert exc.value.decision.evidence is evidence


@pytest.mark.parametrize('environment', ['open_field', 'greenhouse'])
@pytest.mark.parametrize('scenario', ['plant_selected_crop', 'recommend_crop', 'monitor_existing_crop'])
def test_six_legacy_journeys_expose_unverified_boundary(environment, scenario, tmp_path, monkeypatch):
    import api.app as api_module
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, 'store', GreenhouseStore(tmp_path/'app.sqlite'))
    req = _req(environment, scenario, None if scenario == 'recommend_crop' else 'tomato')
    with TestClient(api_module.app) as client:
        response = client.post('/api/v1/workflow/evaluate', json=req)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['input_compatibility']['input_classification'] == 'legacy_scalar_unverified'
    assert not body['input_compatibility']['physical_model_eligible']
    assert not body['safety']['actuator_execution_performed']
    if scenario == 'monitor_existing_crop':
        assert 'rule2_team_crop_suitability' not in body['executed_components']
    else:
        assert 'rule2_team_crop_suitability' in body['executed_components']
        assert 'rule4_team_irrigation' not in body['executed_components']
        assert not body['pre_planting']['input_compatibility']['physical_model_eligible']


@pytest.mark.parametrize('environment', ['open_field', 'greenhouse'])
def test_monitoring_rejects_typed_soil_without_suppressing_independent_components(environment, tmp_path, monkeypatch):
    import api.app as api_module
    from api.unified_workflow import WorkflowRequest, _result
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, 'store', GreenhouseStore(tmp_path/'app.sqlite'))
    req = _req(environment, 'monitor_existing_crop', 'tomato')
    # The required core field remains fail-closed. Optional nutrient handling
    # is tested separately now that partial monitoring is supported.
    evidence = source_result(sample(kind='soil_ph', unit='pH', value=6.2, sensor='ZTS-3002', method='unverified'))
    req['soil']['measurements']['ph'] = evidence
    out = _result(WorkflowRequest.model_validate(req))
    assert out['soil_monitoring']['status'] == 'input_evidence_unavailable'
    assert 'rule1_team_soil_analysis' not in out['executed_components']
    assert out['rule4_independent']['status'] == 'not_requested'
    assert out['disease_monitoring']['status'] == 'awaiting_leaf_image'
    assert out['safety']['actuator_execution_performed'] is False


@pytest.mark.parametrize('environment', ['open_field','greenhouse'])
@pytest.mark.parametrize('scenario', ['plant_selected_crop','recommend_crop'])
def test_preplanting_typed_soil_is_not_passed_to_registered_rule(environment, scenario):
    from api.unified_workflow import WorkflowRequest, _result
    req = _req(environment, scenario, None if scenario == 'recommend_crop' else 'tomato')
    evidence = source_result(sample(kind='soil_ph', unit='pH', value=6.2, sensor='ZTS-3002', method='unverified'))
    req['soil']['measurements']['ph'] = evidence
    with pytest.raises(EvidenceNotEligible) as exc:
        _result(WorkflowRequest.model_validate(req))
    assert exc.value.decision.evidence is evidence and not exc.value.decision.physical_model_eligible


def test_rule4_typed_irrigation_is_degraded_not_actuated(tmp_path, monkeypatch):
    import api.app as api_module
    from api.unified_workflow import WorkflowRequest, _result
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module, 'store', GreenhouseStore(tmp_path/'app.sqlite'))
    req = _req('greenhouse', 'monitor_existing_crop', 'tomato')
    evidence = source_result(sample(kind='soil_vwc', unit='%VWC', value=30, sensor='ZTS-3002', method='unverified'))
    req['irrigation'] = {'moisture': {'value': evidence, 'unit':'%VWC'}}
    out = _result(WorkflowRequest.model_validate(req))
    assert out['rule4_independent']['status'] == 'insufficient_data'
    assert 'B3.1 evidence' in out['rule4_independent']['reason']
    assert out['rule4_independent']['pump_command_sent'] is False
    assert out['disease_monitoring']['status'] == 'awaiting_leaf_image'


def test_rule5_boundary_rejects_typed_confidence_and_retains_evidence():
    from agrisense.rules_bridge import evaluate_disease_prediction
    evidence = source_result(sample())
    prediction = {'crop_type':'tomato', 'confidence':evidence, 'status':'classified', 'rule_label':'healthy'}
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_disease_prediction(prediction, setting='greenhouse')
    assert exc.value.consumer == 'rule5' and exc.value.decision.evidence is evidence


def test_rule5_scalar_guidance_remains_unverified_and_non_actuating():
    from agrisense.rules_bridge import evaluate_disease_prediction
    prediction = {'crop_type':'tomato', 'confidence':0.9, 'status':'classified', 'rule_label':'healthy',
                  'predicted_class':'Tomato___healthy', 'model_registry_key':'v1'}
    out = evaluate_disease_prediction(prediction, setting='greenhouse')
    assert out['details']['input_compatibility']['input_classification'] == 'legacy_scalar_unverified'
    assert not out['details']['input_compatibility']['actuator_authorized']
    assert not out['details']['automatic_treatment']


_ARCHIVES = {
    'build-native.sh': {
        'zlib.tar.gz':'17e88863f3600672ab49182f217281b6fc4d3c762bde361935e436a95214d05c',
        'openssl.tar.gz':'ae5ca65c744cc402e49dadd6c2bce599cb6601687898bef79cc783f1ef801ece',
        'sqlite.tar.gz':'33b67f7b24829f36517922892089d0038c05f2a673b527f02be64552a5f2a1e4',
        'sqlite-header.tar.gz':'6791cbe6a8232acd046dca71e70f44a287620e68066e2897c79f91932e926e9d',
        'bzip.tar.gz':'db106b740252669664fd8f3a1c69fe7f689d5cd4b132f82ba82b9afba27627df',
        'xz.tar.gz':'65909aecb4a82556b19cead60ea6b10ae93332162ad2406f9639c10ac62d2ad1',
        'ffi.tar.gz':'828639972716ed18833df7b659b32060591fe0eb625a8d34078920d33c2dc867',
    },
    'build-python.sh': {'cpython-3.12.12.tar.gz':'75fb57ada69fbd9c95964508a0ebb37aa4086dde48debb22771cd8cc4338226c'},
    'build-gl.sh': {
        'chromium-net.tar.gz':'cb742411df4f6ad5ebcfc67ab7248a144bd1978bb389e166bbf2aefc604f6e01',
        'xorgproto.tar.gz':'78217ba3acd517ed5b12933ee24e5c41fb7409ced8e9b4c0fa7bf08464e6d675',
        'glvnd.tar.gz':'e31dd71441604cf7467397e740af8070caa84133b5ed71241d3d5ca84c950baf',
    },
}


@pytest.mark.parametrize('script,target', [(script, name) for script, names in _ARCHIVES.items() for name in names])
def test_every_archive_mutation_fails_before_extraction_in_private_root(tmp_path, script, target):
    """Test checksum control flow using temporary copies with toy pins, no network.

    Original scripts retain their exact expected hashes; only a temporary copy
    substitutes a matching digest for controlled toy files. Each named file is
    then independently corrupted, and no tar extraction or compilation runs.
    """
    import hashlib, os, subprocess
    root = tmp_path/'runtime'; src = root/'src'; src.mkdir(parents=True)
    (root/'deps'/'include').mkdir(parents=True)
    path = Path(__file__).resolve().parents[1]/'scripts'/'f02_b3_2_runtime'/script
    content = path.read_text()
    for name, approved_digest in _ARCHIVES[script].items():
        assert approved_digest in content
        toy = ('test archive '+name).encode()
        content = content.replace(approved_digest, hashlib.sha256(toy).hexdigest())
        destination = root/name if script == 'build-python.sh' else src/name
        destination.write_bytes(toy if name != target else toy+b'changed')
    copied = tmp_path/script; copied.write_text(content)
    run = subprocess.run(['bash',str(copied)], env=dict(os.environ, AGRISENCE_RUNTIME_ROOT=str(root)),
                         capture_output=True, text=True, timeout=15)
    assert run.returncode != 0 and f'{target}: FAILED' in run.stdout + run.stderr
    for extracted in ('zlib','openssl','sqlite','bzip','xz','ffi','cpython','glvnd','xorgproto'):
        assert not (src/extracted).exists()
