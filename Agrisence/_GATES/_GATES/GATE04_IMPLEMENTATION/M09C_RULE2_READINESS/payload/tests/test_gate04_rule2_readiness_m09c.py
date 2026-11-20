"""M09C: M09A+M09B-to-Rule2 readiness contract, no changes to scoring."""
from __future__ import annotations
import copy
import json
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from services.crop_rule2_readiness_m09c import get_rule2_readiness, ReadinessUnavailable


def test_eight_research_candidates_blocked_and_v1_unaffected():
    result = get_rule2_readiness()
    assert result['status'] == 'blocked_for_new_crops_pending_evidence'
    assert result['existing_profile_count'] == 2
    assert result['blocked_candidate_count'] == 8
    assert {x['crop_id'] for x in result['existing_v1_provisional']} == {'cucumber','tomato'}
    assert result['new_recommendable_crops_activated'] is False
    assert result['scoring_or_inference_performed'] is False
    assert result['physical_command_sent'] is False
    assert result['simulation_command_sent'] is False
    assert all(x['rule2_scoring_enabled'] is False and x['rule2_score'] is None for x in result['research_candidates'])
    assert all(len(x['missing_for_activation']) >= 6 for x in result['research_candidates'])

@pytest.mark.parametrize('env', ['open_field', 'greenhouse'])
def test_environment_filter_retains_all_safety_guards(env):
    result=get_rule2_readiness(environment=env)
    assert result['environment']==env
    assert 1 <= result['blocked_candidate_count'] <= 8
    assert all(x['state'].startswith('blocked_') for x in result['research_candidates'])

@pytest.mark.parametrize('env', ['', 'invalid','field',42])
def test_invalid_environment_rejected(env):
    with pytest.raises(ValueError):get_rule2_readiness(environment=env)


def test_failed_data_validation_fails_closed(monkeypatch):
    import services.crop_rule2_readiness_m09c as m
    monkeypatch.setattr(m, 'get_requirements', lambda: {'status':'trusted','score':95})
    with pytest.raises(ReadinessUnavailable):get_rule2_readiness()


def test_source_cannot_promote_one_crop(monkeypatch):
    import services.crop_rule2_readiness_m09c as m
    original=m.get_requirements
    def unsafe():
        d=copy.deepcopy(original())
        d['crops']['pepper']['can_recommend']=True
        return d
    monkeypatch.setattr(m, 'get_requirements', unsafe)
    with pytest.raises(ReadinessUnavailable):get_rule2_readiness()


def test_catalog_candidate_collision_fails_closed(monkeypatch):
    import services.crop_rule2_readiness_m09c as m
    original=m.get_catalog
    def unsafe(*,environment=None):
        d=copy.deepcopy(original(environment=environment))
        for row in d['crops']:
            if row.get('crop_id')=='pepper':row['can_recommend_v1']=True
        return d
    monkeypatch.setattr(m,'get_catalog',unsafe)
    with pytest.raises(ReadinessUnavailable):get_rule2_readiness()


def test_no_changes_to_real_v1_profiles_or_rules():
    from services.crop_catalog_m09 import PROFILES
    from rules.rule2_crop_suitability import evaluate_crops
    original=PROFILES.read_bytes()
    report=get_rule2_readiness()
    assert report['scoring_or_inference_performed'] is False
    assert PROFILES.read_bytes()==original
    assert evaluate_crops.__module__=='rules.rule2_crop_suitability'


def test_synthetic_only_multi_crop_evaluator_contract():
    from rules.rule2_crop_suitability import evaluate_crops
    from services.crop_catalog_m09 import PROFILES
    profiles=json.loads(PROFILES.read_text(encoding='utf8'))
    # Third crop exists ONLY inside this local test fixture; never written to config.
    synthetic=copy.deepcopy(profiles)
    synthetic['crops']['fixture_only_NOT_REAL']=copy.deepcopy(profiles['crops']['cucumber'])
    soil={'readings': {'ph':{'value':6.5,'unit':'pH','quality':'ok'}, 'ec':{'value':1.5,'unit':'mS/cm','quality':'ok'}},
          'soil_context':{},'invalid':{}}
    result=evaluate_crops(synthetic,environment='open_field',soil_result=soil)
    assert {x['crop_id'] for x in result['ranked_crops']}=={'cucumber','tomato','fixture_only_NOT_REAL'}
    assert 'fixture_only_NOT_REAL' not in profiles['crops']


def test_opt_in_api_guard(monkeypatch):
    from api.catalog_v2 import router
    app=FastAPI();app.include_router(router);client=TestClient(app)
    monkeypatch.delenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW',raising=False)
    assert client.get('/api/v2/catalog/research/rule2-readiness').status_code==503
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    r=client.get('/api/v2/catalog/research/rule2-readiness')
    assert r.status_code==200 and r.json()['blocked_candidate_count']==8
    assert client.get('/api/v2/catalog/research/rule2-readiness?environment=invalid').status_code==422


def test_existing_research_endpoints_preserved(monkeypatch):
    from api.catalog_v2 import router
    app=FastAPI();app.include_router(router);client=TestClient(app)
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    assert client.get('/api/v2/catalog/crops').status_code==200
    assert client.get('/api/v2/catalog/research/requirements').status_code==200
    assert client.get('/api/v2/catalog/research/rule2-readiness').status_code==200
