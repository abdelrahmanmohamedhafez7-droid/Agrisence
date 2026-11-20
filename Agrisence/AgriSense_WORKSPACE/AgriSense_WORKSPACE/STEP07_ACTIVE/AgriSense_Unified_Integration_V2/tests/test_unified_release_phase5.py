"""Isolated multi-registry release safety: real source artifacts; no model inference/hardware."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from services import core_component_registry as core
from services import unified_release as rel
from agrisense import component_registry as guidance
from agrisense import model_lifecycle, registry as disease


@pytest.fixture
def sandbox(tmp_path,monkeypatch):
    regdata=rel._read_configs()
    paths={x:tmp_path/(x+'.json') for x in ('core','guidance','disease')}
    for name,p in paths.items():p.write_text(json.dumps(regdata[name]),encoding='utf-8')
    monkeypatch.setattr(core,'REGISTRY_PATH',paths['core'])
    monkeypatch.setattr(guidance,'REGISTRY_PATH',paths['guidance'])
    monkeypatch.setattr(disease,'REGISTRY_PATH',paths['disease'])
    monkeypatch.setattr(rel,'TRANSACTIONS_DIR',tmp_path/'transactions')
    # Mock only expensive smoke inference for a future explicitly reviewed version;
    # routing and all actual source digest/class checks remain real.
    monkeypatch.setattr(model_lifecycle,'preflight',lambda crop,key:{'status':'technical_smoke_passed'})
    regdata['core']['components']['rule1']['team_v2_test']=copy.deepcopy(regdata['core']['components']['rule1']['team_v1_2_4'])
    regdata['guidance']['components']['rule5_guidance']['same_guidance_v2_test']=copy.deepcopy(regdata['guidance']['components']['rule5_guidance']['integrated_v1_6'])
    regdata['disease']['models']['tomato']['v2_test']=copy.deepcopy(regdata['disease']['models']['tomato']['v1'])
    regdata['disease']['models']['tomato']['v2_test']['version']='test-model-v2'
    for name,p in paths.items():p.write_text(json.dumps(regdata[name]),encoding='utf-8')
    def plan(updates):
        file=tmp_path/'plan.json';file.write_text(json.dumps({'schema_version':'1.0','activate':updates}))
        return file
    return paths,plan,regdata


def test_current_active_release_preflights_without_writes(sandbox):
    paths,plan,_=sandbox
    before={k:p.read_bytes() for k,p in paths.items()}
    result=rel.preflight(plan({'rule1':'team_v1_2_4','rule5_guidance':'integrated_v1_6'}))
    assert result['changed']=={}
    assert result['mapped_classes']==16
    assert result['workflow_plans_validated']==6
    assert {k:p.read_bytes() for k,p in paths.items()}==before


def test_candidate_model_with_unmapped_class_is_rejected_before_switch(sandbox):
    paths,plan,data=sandbox
    data['disease']['models']['tomato']['v2_test']['classes']=['Tomato___FutureNewDisease']
    paths['disease'].write_text(json.dumps(data['disease']))
    before={k:p.read_bytes() for k,p in paths.items()}
    with pytest.raises(rel.UnifiedReleaseError,match='missing from selected guidance'):
        rel.preflight(plan({'tomato_disease_model':'v2_test'}))
    assert {k:p.read_bytes() for k,p in paths.items()}==before


def test_activation_requires_explicit_confirmation(sandbox):
    paths,plan,_=sandbox
    before={k:p.read_bytes() for k,p in paths.items()}
    with pytest.raises(rel.UnifiedReleaseError,match='confirm'):
        rel.activate(plan({'rule1':'team_v2_test'}))
    assert {k:p.read_bytes() for k,p in paths.items()}==before


def test_three_registry_swap_and_snapshot_restore(sandbox):
    paths,plan,_=sandbox
    path=plan({'rule1':'team_v2_test','rule5_guidance':'same_guidance_v2_test',
               'tomato_disease_model':'v2_test'})
    out=rel.activate(path,confirm=True)
    assert out['status']=='activated_requires_restart'
    assert out['restart_required'] is True
    assert json.loads(paths['core'].read_text())['active']['rule1']=='team_v2_test'
    assert json.loads(paths['guidance'].read_text())['active']['rule5_guidance']=='same_guidance_v2_test'
    assert json.loads(paths['disease'].read_text())['active']['tomato']=='v2_test'
    assert not rel._pending_path().exists()
    assert (rel.TRANSACTIONS_DIR/out['transaction_id']/'COMMITTED.json').exists()
    for name in paths:
        original=rel.TRANSACTIONS_DIR/out['transaction_id']/(name+'.json.before')
        assert original.exists()
        assert rel._hash(original.read_bytes())


def test_release_failure_compensates_all_prior_registry_writes(sandbox,monkeypatch):
    paths,plan,_=sandbox
    before={k:p.read_bytes() for k,p in paths.items()}
    write=rel._write_json_atomic
    def fail_second_registry(path,data):
        if path==paths['guidance']:
            raise OSError('Injected second registry write failure')
        return write(path,data)
    monkeypatch.setattr(rel,'_write_json_atomic',fail_second_registry)
    with pytest.raises(rel.UnifiedReleaseError,match='restored'):
        rel.activate(plan({'rule1':'team_v2_test','rule5_guidance':'same_guidance_v2_test',
                           'tomato_disease_model':'v2_test'}),confirm=True)
    assert {k:p.read_bytes() for k,p in paths.items()}==before
    assert not rel._pending_path().exists()


def test_pending_release_requires_explicit_recovery(sandbox):
    paths,plan,_=sandbox
    original=paths['core'].read_bytes()
    txid='manual-crash-simulation';directory=rel.TRANSACTIONS_DIR/txid;directory.mkdir(parents=True)
    (directory/'core.json.before').write_bytes(original)
    altered=json.loads(original);altered['active']['rule1']='team_v2_test'
    paths['core'].write_text(json.dumps(altered))
    rel._write_json_atomic(rel._pending_path(),{'transaction_id':txid,'files':{'core':{'before_sha256':rel._hash(original)}},'state':'committing'})
    with pytest.raises(rel.UnifiedReleaseError,match='Pending'):
        rel.preflight(plan({'rule1':'team_v1_2_4'}))
    with pytest.raises(rel.UnifiedReleaseError,match='confirm-recovery'):
        rel.recover()
    assert rel.recover(confirm=True)['status']=='restored_pre_release_registries'
    assert paths['core'].read_bytes()==original
    assert not rel._pending_path().exists()


def test_invalid_plans_fail_closed(sandbox):
    paths,plan,_=sandbox
    with pytest.raises(rel.UnifiedReleaseError,match='Unknown'):
        rel.preflight(plan({'nonexistent_rule':'v2'}))
    with pytest.raises(rel.UnifiedReleaseError,match='Unregistered'):
        rel.preflight(plan({'rule3':'unregistered_v999'}))


def test_paired_new_disease_taxonomy_and_guidance_can_preflight(sandbox,tmp_path,monkeypatch):
    """Old class can retire only when the same staged release maps the new class."""
    import shutil
    paths,plan,data=sandbox
    current=guidance.ROOT
    for key in ('integrated_v1_6','reference_checked_v1_4'):
        entry=data['guidance']['components']['rule5_guidance'][key]
        src=current/entry['artifact'];dst=tmp_path/entry['artifact']
        dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
    for entry in data['guidance']['components']['rule5'].values():
        src=current/entry['artifact'];dst=tmp_path/entry['artifact']
        dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
    candidate=copy.deepcopy(json.loads((current/'components/rule5_guidance/integrated_v1_6/guidance.json').read_text()))
    candidate['guidance_version']='paired_v2_test'
    candidate['classes']['tomato:new_blight']=candidate['classes'].pop('tomato:early_blight')
    new_path=tmp_path/'components/rule5_guidance/paired_v2_test/guidance.json'
    new_path.parent.mkdir(parents=True,exist_ok=True)
    new_path.write_text(json.dumps(candidate),encoding='utf-8')
    data['guidance']['components']['rule5_guidance']['paired_v2_test']={
        'version':'paired_v2_test','type':'guidance_json_v1',
        'artifact':'components/rule5_guidance/paired_v2_test/guidance.json',
        'artifact_sha256':guidance.sha256(new_path),
        'release_status':'development_only_unvalidated'}
    data['disease']['models']['tomato']['v2_test']['classes']=[
        'Tomato___New_blight' if x=='Tomato___Early_blight' else x
        for x in data['disease']['models']['tomato']['v2_test']['classes']]
    for name,p in paths.items():p.write_text(json.dumps(data[name]),encoding='utf-8')
    monkeypatch.setattr(guidance,'ROOT',tmp_path)
    release=plan({'tomato_disease_model':'v2_test','rule5_guidance':'paired_v2_test'})
    result=rel.preflight(release)
    assert result['status']=='technical_preflight_passed'
    assert result['mapped_classes']==16
    assert set(result['changed'])=={'tomato_disease_model','rule5_guidance'}


def test_committed_multi_registry_release_can_be_rolled_back(sandbox):
    paths,plan,_=sandbox
    out=rel.activate(plan({'rule1':'team_v2_test',
                           'rule5_guidance':'same_guidance_v2_test',
                           'tomato_disease_model':'v2_test'}),confirm=True)
    response=rel.rollback_committed(out['transaction_id'],confirm=True)
    assert response['status']=='rolled_back_requires_restart'
    assert json.loads(paths['core'].read_text())['active']['rule1']=='team_v1_2_4'
    assert json.loads(paths['guidance'].read_text())['active']['rule5_guidance']=='integrated_v1_6'
    assert json.loads(paths['disease'].read_text())['active']['tomato']=='v1'
    assert not rel._pending_path().exists()


def test_stale_release_rollback_cannot_overwrite_later_active_version(sandbox):
    paths,plan,_=sandbox
    old=rel.activate(plan({'rule1':'team_v2_test'}),confirm=True)
    rel.activate(plan({'rule1':'team_v1_2_4'}),confirm=True)
    with pytest.raises(rel.UnifiedReleaseError,match='stale rollback'):
        rel.rollback_committed(old['transaction_id'],confirm=True)


def test_release_status_is_read_only(sandbox):
    paths,plan,_=sandbox
    before={k:p.read_bytes() for k,p in paths.items()}
    result=rel.status()
    assert result['active_versions']['tomato_disease_model']=='v1'
    assert result['pending_recovery'] is False
    assert {k:p.read_bytes() for k,p in paths.items()}==before
