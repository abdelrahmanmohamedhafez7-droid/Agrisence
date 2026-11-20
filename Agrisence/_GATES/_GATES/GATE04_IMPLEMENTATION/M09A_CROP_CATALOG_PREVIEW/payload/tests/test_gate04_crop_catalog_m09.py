"""M09A independent acceptance: candidate discovery must remain non-executable."""
from __future__ import annotations
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.catalog_v2 import router, _guard
from services.crop_catalog_m09 import get_catalog, CatalogUnavailable

@pytest.fixture
def app_client(monkeypatch):
    api=FastAPI()
    api.include_router(router)
    return TestClient(api)

def test_catalog_has_eight_unscored_candidates_and_legacy_profiles():
    report=get_catalog()
    assert report['active_profile_count']==2
    assert report['research_candidate_count']==8
    assert report['status']=='research_catalog_not_agronomic_approval'
    assert report['hardware_command_sent'] is False
    assert report['model_inference_performed'] is False
    for row in report['crops']:
        if row['record_kind']=='research_candidate':
            assert not row['can_recommend_v1'] and not row['can_select_v1']
            assert row['scoring_policy']=='not_scored'
            assert row['supported_environments']==[]
            assert row['has_disease_model'] is False and row['has_climate_model'] is False
        else:
            assert row['crop_id'] in {'cucumber','tomato'}
            assert row['model_capabilities_verified_by_catalog'] is False

def test_crops_are_environment_filtered_without_promoting_candidacy():
    for env in ('open_field','greenhouse'):
        report=get_catalog(environment=env)
        for row in report['crops']:
            if row['record_kind']=='research_candidate':
                assert env in row['research_environments']
                assert row['can_recommend_v1'] is False
            else:
                assert env in row['supported_environments']

def test_invalid_environment_is_rejected():
    with pytest.raises(ValueError):get_catalog(environment='lab')

def test_catalog_is_repeatable_and_does_not_modify_profiles():
    from services.crop_catalog_m09 import PROFILES
    before=PROFILES.read_bytes()
    assert get_catalog()==get_catalog()
    assert PROFILES.read_bytes()==before

def test_unreviewed_candidate_collision_does_not_become_enabled(tmp_path):
    from services.crop_catalog_m09 import PROFILES
    profile=json.loads(PROFILES.read_text(encoding='utf8'))
    profile['crops']['pepper']=copy.deepcopy(profile['crops']['tomato'])
    profile['crops']['pepper']['metadata']['id']='pepper'
    path=tmp_path/'profiles.json'
    path.write_text(json.dumps(profile),encoding='utf8')
    with pytest.raises(CatalogUnavailable):get_catalog(profile_path=path)

@pytest.mark.parametrize('mutation',[lambda d: d['candidates'][0].update({'score':95}),
   lambda d: d['candidates'][0].update({'crop_id':'potato'}),
   lambda d: d['references']['fao_ecocrop'].update({'agronomic_thresholds_approved':True}),
   lambda d: d.update({'status':'production_ready'})])
def test_registry_invalid_or_unsafe_changes_fail_closed(tmp_path, mutation):
    from services.crop_catalog_m09 import CATALOG
    data=json.loads(CATALOG.read_text(encoding='utf8'))
    mutation(data)
    p=tmp_path/'invalid.json';p.write_text(json.dumps(data),encoding='utf8')
    with pytest.raises(CatalogUnavailable):get_catalog(catalog_path=p)

def test_api_disabled_by_default(monkeypatch,app_client):
    monkeypatch.delenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW',raising=False)
    assert app_client.get('/api/v2/catalog/crops').status_code==503

def test_api_enabled_loopback_only(monkeypatch,app_client):
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    res=app_client.get('/api/v2/catalog/crops?environment=greenhouse')
    assert res.status_code==200
    assert res.json()['research_candidate_count']>=3
    assert app_client.get('/api/v2/catalog/crops?environment=wrong').status_code==422
    found=app_client.get('/api/v2/catalog/crops/pepper')
    assert found.status_code==200 and found.json()['crop']['can_select_v1'] is False
    assert app_client.get('/api/v2/catalog/crops/not_a_crop').status_code==404

def test_guard_rejects_remote_address(monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    with pytest.raises(HTTPException) as err:
        _guard(SimpleNamespace(client=SimpleNamespace(host='192.0.2.50')))
    assert err.value.status_code==403

def test_no_sensitive_or_agronomic_numeric_fields_in_research_data():
    from services.crop_catalog_m09 import CATALOG
    source=json.loads(CATALOG.read_text(encoding='utf8'))
    for candidate in source['candidates']:
        assert set(candidate)=={'crop_id','name_en','name_ar','potential_environments_for_research','basis_refs'}
        assert all(not isinstance(x,(int,float)) for x in candidate.values())
