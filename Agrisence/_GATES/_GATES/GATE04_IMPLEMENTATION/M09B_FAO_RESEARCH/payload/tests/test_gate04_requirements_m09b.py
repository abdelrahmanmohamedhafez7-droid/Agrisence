"""M09B non-promotion, provenance and read-only API guard tests."""
from __future__ import annotations
import json
import pytest
from fastapi.testclient import TestClient
from services.crop_requirements_m09b import get_requirements, EvidenceUnavailable, RESEARCH_FILE

def test_all_eight_sources_tracked():
    r=get_requirements()
    assert r['candidate_count']==8
    assert set(r['crops'])=={'wheat','maize','potato','pepper','eggplant','lettuce','onion','faba_bean'}
    assert r['score'] is None and r['new_recommendable_crops_activated'] is False
    for crop,v in r['crops'].items():
        assert v['datasheet_url'].startswith('https://ecocrop.apps.fao.org/')
        assert v['can_recommend'] is False and v['rule2_scoring_enabled'] is False
        assert v['crop_specific_approval'] is False
        assert v['requirements']['rainfall']['time_basis']=='annual'
        assert v['requirements']['soil_ph']['measurement_method']=='not_specified'
    assert r['crops']['lettuce']['taxonomy_scope']=='cultivar_group_limited'

def test_specific_crop_versus_absent():
    assert list(get_requirements('wheat')['crops'])==['wheat']
    with pytest.raises(KeyError):get_requirements('tomato')

def test_read_only_no_profile_changes():
    from services.crop_catalog_m09 import PROFILES
    b=PROFILES.read_bytes()
    assert get_requirements()==get_requirements()
    assert PROFILES.read_bytes()==b

@pytest.mark.parametrize('mutation',[
    lambda d:d.update(status='production_ready'),
    lambda d:d['crops']['pepper'].update(can_recommend=True),
    lambda d:d['crops']['pepper']['requirements']['rainfall'].update(time_basis='weekly'),
    lambda d:d['crops']['pepper']['requirements']['soil_ph'].update(measurement_method='sensor'),
    lambda d:d['crops']['pepper']['requirements']['temperature'].update(optimal=[-50,90]),
    lambda d:d['crops']['lettuce'].update(taxonomy_scope='species_name'),
    lambda d:d['crops']['wheat'].update(ecocrop_id=1971),
    lambda d:d['crops']['pepper'].update(scientific_name='Random species'),
    lambda d:d['crops'].pop('maize'),
])
def test_tampering_fails_closed(mutation,tmp_path):
    raw=json.loads(RESEARCH_FILE.read_text(encoding='utf8'))
    mutation(raw)
    path=tmp_path/'tampered.json';path.write_text(json.dumps(raw),encoding='utf8')
    with pytest.raises(EvidenceUnavailable):get_requirements(evidence_path=path)

def test_api_opt_in_local_client(monkeypatch):
    from fastapi import FastAPI
    from api.catalog_v2 import router
    app=FastAPI()
    app.include_router(router)
    client=TestClient(app)
    monkeypatch.delenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW',raising=False)
    assert client.get('/api/v2/catalog/research/requirements').status_code==503
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    r=client.get('/api/v2/catalog/research/requirements')
    assert r.status_code==200 and r.json()['candidate_count']==8
    assert client.get('/api/v2/catalog/research/requirements/pepper').status_code==200
    assert client.get('/api/v2/catalog/research/requirements/tomato').status_code==404

def test_m09a_routes_still_work(monkeypatch):
    from fastapi import FastAPI
    from api.catalog_v2 import router
    app=FastAPI()
    app.include_router(router)
    client=TestClient(app)
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    assert client.get('/api/v2/catalog/crops/pepper').status_code==200
