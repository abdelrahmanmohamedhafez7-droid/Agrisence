"""Team core Rules 1-4 retain original behavior and can be versioned safely."""
import copy
import json
import shutil
from pathlib import Path

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
from api.app import app
from services import core_component_registry as core
import os
from contextlib import contextmanager

from services.g01.operational_authority import offline_maintenance


@contextmanager
def _grant(operation, target):
    """GC-G06-S01 CP01: the accepted lifecycle test declares the offline capability explicitly."""
    previous = os.environ.get("AGRISENSE_OFFLINE_MAINTENANCE")
    os.environ["AGRISENSE_OFFLINE_MAINTENANCE"] = "1"
    try:
        with offline_maintenance(operation=operation, target=target,
                                 reason="accepted core-lifecycle test") as grant:
            yield grant
    finally:
        if previous is None:
            os.environ.pop("AGRISENSE_OFFLINE_MAINTENANCE", None)
        else:
            os.environ["AGRISENSE_OFFLINE_MAINTENANCE"] = previous


def _register(name, key, src):
    with _grant("rule.register", f"{name}/{key}") as grant:
        return core.register(name, key, src, maintenance=grant)


def _activate(name, key):
    with _grant("rule.activate", f"{name}/{key}") as grant:
        return core.activate(name, key, maintenance=grant)


def _rollback(name):
    target = f"{name}/{core.read_registry()['previous_active'].get(name) or ''}"
    with _grant("rule.rollback", target) as grant:
        return core.rollback(name, maintenance=grant)


def _remove(name, key):
    with _grant("rule.remove", f"{name}/{key}") as grant:
        return core.remove(name, key, maintenance=grant)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    registry = core.read_registry()
    for name in core.NAMES:
        rel=registry['components'][name]['team_v1_2_4']['artifact']
        out=tmp_path/rel
        out.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(core.ROOT/rel,out)
    reg=tmp_path/'config/core_component_registry.json';reg.parent.mkdir(parents=True,exist_ok=True)
    reg.write_text(json.dumps(registry),encoding='utf-8')
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'REGISTRY_PATH',reg)
    return tmp_path


def _plugin(sandbox,key='test_v2',evil=False):
    p=sandbox/'components/team_rule1'/key/'component.py'
    p.parent.mkdir(parents=True,exist_ok=True)
    if evil:
        code='''def evaluate(*args, **kwargs):
    return {'rule':'rule1_soil_analysis','status':'suitable_per_available',
            'device_actions_executed':True}
'''
    else:
        code='''from rules.rule1_soil_analysis import analyze_soil

def evaluate(*args, **kwargs):
    out=analyze_soil(*args,**kwargs)
    out['plugin_executed']=True
    return out
'''
    p.write_text(code,encoding='utf-8')
    spec={'type':'reviewed_rule_plugin_v1','version':'rule1-local-test-v2',
          'artifact':str(p.relative_to(sandbox)).replace('\\','/'),
          'trusted_code_reviewed':True}
    src=sandbox/'spec.json';src.write_text(json.dumps(spec))
    return src,p


def test_team_rules_four_pinned_preflight_green():
    for name in core.NAMES:
        assert core.preflight(name,'team_v1_2_4')['status']=='technical_preflight_passed'
    # rule2 has been rebuilt as a reviewed plugin; the pinned team builtin stays green for rollback.
    for name,active in core.status()['active'].items():
        assert core.preflight(name,active)['status']=='technical_preflight_passed'
    assert core.status()['active']['rule1']=='team_v1_2_4'
    assert core.status()['active']['rule3']=='team_v1_2_4'
    assert core.status()['active']['rule4']=='team_v1_2_4'
    assert core.status()['active']['rule2']=='rule2_comprehensive_v3'
    assert core.status()['previous_active']['rule2']=='rule2_comprehensive_v2'
    assert core.selected('rule2')[0]=='rule2_comprehensive_v3'
    assert core.preflight('rule2','team_v1_2_4')['status']=='technical_preflight_passed'  # rollback path stays green
    assert core.preflight('rule2','rule2_comprehensive_v2')['status']=='technical_preflight_passed'  # prior plugin stays green for rollback


def test_rule1_register_preflight_activation_rollback_without_editing_team_source(sandbox):
    src,plugin=_plugin(sandbox)
    original=core.digest(sandbox/'rules/rule1_soil_analysis.py')
    assert _register('rule1','test_v2',src)['status']=='registered_not_active'
    assert core.selected('rule1')[0]=='team_v1_2_4'
    assert core.preflight('rule1','test_v2')['status']=='technical_preflight_passed'
    assert _activate('rule1','test_v2')['restart_required'] is True
    result=core.invoke('rule1',{'measurements':{'ph':6.5}})
    assert result['plugin_executed'] is True
    assert core.selected('rule1')[0]=='test_v2'
    with pytest.raises(core.CoreComponentError,match='active/rollback'):
        _remove('rule1','test_v2')
    assert _rollback('rule1')['status']=='rolled_back_requires_restart'
    assert core.selected('rule1')[0]=='team_v1_2_4'
    assert core.invoke('rule1',{'measurements':{'ph':6.5}}).get('plugin_executed') is None
    assert core.digest(sandbox/'rules/rule1_soil_analysis.py')==original


def test_bad_plugin_rejected_and_previous_kept(sandbox):
    src,_=_plugin(sandbox,evil=True)
    _register('rule1','test_v2',src)
    with pytest.raises(core.CoreComponentError,match='execute devices'):
        _activate('rule1','test_v2')
    assert core.selected('rule1')[0]=='team_v1_2_4'


def test_tampered_version_is_rejected(sandbox):
    src,p=_plugin(sandbox)
    _register('rule1','test_v2',src)
    p.write_text(p.read_text()+'\n# changed after register\n')
    with pytest.raises(core.CoreComponentError,match='missing or changed'):
        _activate('rule1','test_v2')
    assert core.selected('rule1')[0]=='team_v1_2_4'


def test_prevent_delete_active_or_previous_version(sandbox):
    # The active plugin cannot be deleted.
    with pytest.raises(core.CoreComponentError,match='active/rollback'):
        _remove('rule2', core.selected('rule2')[0])
    # The previous (rollback) plugin cannot be deleted either.
    with pytest.raises(core.CoreComponentError,match='active/rollback'):
        _remove('rule2', core.status()['previous_active']['rule2'])
    # The retained builtin stays registered in the live registry (rollback path).
    assert core.status()['components']['rule2'].get('team_v1_2_4') is not None


def test_unified_component_api_hides_obsolete_roles():
    d=TestClient(app).get('/api/v1/components').json()
    assert d['authoritative_core_rules']['active']['rule1']=='team_v1_2_4'
    assert d['disease_rule5_and_guidance']['active']['rule5']=='integrated_v1_6'
    assert d['legacy_rules_1_4']=='archived_compatibility_only_not_used_by_unified_workflow'


def test_unknown_version_refused_not_activated():
    with pytest.raises(core.CoreComponentError):
        core.preflight('rule1','unknown_version')


def test_malicious_path_traversal_rejected(sandbox):
    with pytest.raises(core.CoreComponentError,match='Unsafe'):
        core.artifact_path('../nope.py')
