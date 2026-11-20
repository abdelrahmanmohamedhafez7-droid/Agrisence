"""P5 independent, offline, non-production lifecycle/dependency acceptance matrix.
All attempted CRUD writes are directed to pytest tmp_path, never the active project.
"""
from __future__ import annotations
import copy
import json
from pathlib import Path
import pytest
from services.integration_dependency_gate import check_profile_change, check_model_change
from services.profile_service import ProfileService
from services import unified_release as rel

@pytest.mark.parametrize('crop', ['cucumber','tomato'])
def test_canonical_profile_deletion_blocked(crop):
    result = check_profile_change(crop, 'delete')
    assert result['allowed'] is False
    assert 'crop_required_by_active_workflow' in result['dependencies']

@pytest.mark.parametrize('crop', ['cucumber','tomato'])
def test_canonical_profile_disable_blocked(crop):
    original=ProfileService().get_crop(crop)
    candidate=copy.deepcopy(original)
    candidate['metadata']['enabled']=False
    result=check_profile_change(crop,'upsert',candidate)
    assert result['allowed'] is False
    assert 'active_workflow_crop_profile_cannot_be_disabled' in result['dependencies']

@pytest.mark.parametrize('crop', ['cucumber','tomato'])
def test_enabled_climate_model_deletion_blocked(crop):
    result=check_model_change(crop,'delete')
    assert result['allowed'] is False
    assert 'crop_profile_enabled_for_workflow' in result['dependencies']

@pytest.mark.parametrize('crop', ['cucumber','tomato'])
def test_climate_model_pipeline_hotswap_blocked(crop):
    result=check_model_change(crop,'upsert',{'enabled':True,'pipeline':'unreviewed.module:FakePipeline'})
    assert result['allowed'] is False
    assert 'active_crop_pipeline_replacement_needs_staged_release_preflight' in result['dependencies']

@pytest.mark.parametrize('crop', ['cucumber','tomato'])
def test_canonical_profile_non_destructive_update_gate(crop):
    original=ProfileService().get_crop(crop)
    assert check_profile_change(crop,'upsert',copy.deepcopy(original))['allowed'] is True


def test_research_candidate_not_promoted_to_active_profile():
    profiles={p['id'] for p in ProfileService().list_crops() if p['enabled']}
    assert profiles == {'cucumber','tomato'}


def test_optional_crop_add_edit_remove_on_temp_registry(tmp_path):
    src=Path(__file__).resolve().parent # this file is outside project, root is explicit env or CWD
    real=Path.cwd()/'config'/'profiles_dynamic_draft.json'
    path=tmp_path/'profiles.json'
    path.write_bytes(real.read_bytes())
    svc=ProfileService(path)
    sample=copy.deepcopy(svc.get_crop('tomato'))
    sample['metadata']['id']='temporary_demo_crop'
    sample['metadata']['display_name']='Temporary demo crop'
    sample['metadata']['enabled']=False
    svc.upsert_crop('temporary_demo_crop',sample)
    assert svc.get_crop('temporary_demo_crop')['metadata']['enabled'] is False
    sample['metadata']['display_name']='Updated demo crop'
    svc.upsert_crop('temporary_demo_crop',sample)
    assert svc.get_crop('temporary_demo_crop')['metadata']['display_name']=='Updated demo crop'
    svc.delete_crop('temporary_demo_crop')
    assert 'temporary_demo_crop' not in {x['id'] for x in svc.list_crops()}
    assert len(svc.list_crops())==2


def test_invalid_temp_profile_update_is_atomic(tmp_path):
    real=Path.cwd()/'config'/'profiles_dynamic_draft.json'
    path=tmp_path/'profiles.json';path.write_bytes(real.read_bytes())
    svc=ProfileService(path);before=path.read_bytes()
    invalid=copy.deepcopy(svc.get_crop('tomato'))
    invalid['metadata']['id']='mismatched'
    with pytest.raises(ValueError):svc.upsert_crop('temporary_demo_crop',invalid)
    assert path.read_bytes()==before

@pytest.mark.parametrize('bad_plan',[
    {'schema_version':'1.0','activate':{'unknown_role':'test'}},
    {'schema_version':'1.0','activate':{}},
    {'schema_version':'2.0','activate':{'rule1':'team_v1_2_4'}},
    {'schema_version':'1.0','activate':{'rule1':'../escape'}},
])
def test_release_plan_invalid_or_unrecognized(bad_plan,tmp_path):
    f=tmp_path/'plan.json';f.write_text(json.dumps(bad_plan),encoding='utf-8')
    with pytest.raises(rel.UnifiedReleaseError):rel._load_plan(f)


def test_release_activation_needs_explicit_confirmation(tmp_path):
    f=tmp_path/'plan.json';f.write_text(json.dumps({'schema_version':'1.0','activate':{'rule1':'team_v1_2_4'}}))
    with pytest.raises(rel.UnifiedReleaseError,match='confirm'):
        rel.activate(f)


def test_rollback_and_recovery_need_confirmation():
    with pytest.raises(rel.UnifiedReleaseError,match='confirm'):
        rel.rollback_committed('unknown')
    with pytest.raises(rel.UnifiedReleaseError,match='confirm-recovery'):
        rel.recover()
