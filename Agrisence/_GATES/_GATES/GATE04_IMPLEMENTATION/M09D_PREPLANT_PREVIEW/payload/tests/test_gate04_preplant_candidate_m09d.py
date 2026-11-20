"""M09D: protected execution of existing profiles without candidate promotion."""
from __future__ import annotations
import copy
from datetime import datetime, timezone
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from services.preplant_candidate_m09d import preplant_candidate_preview, PreviewUnavailable


def soil():
    return {'timestamp':datetime.now(timezone.utc).isoformat(),
            'measurements':{'ph':6.3,'ec':1250,'soil_moisture':42},
            'npk_mode':'device_reported_unverified'}


def app_client():
    from api.catalog_v2 import router
    app=FastAPI(); app.include_router(router)
    return TestClient(app)


@pytest.mark.parametrize('environment',['open_field','greenhouse'])
@pytest.mark.parametrize('scenario,crop',[('recommend_crop',None),('plant_selected_crop','tomato'),('plant_selected_crop','cucumber')])
def test_real_rule1_rule2_with_candidate_exclusion(environment,scenario,crop):
    report=preplant_candidate_preview(environment=environment,scenario=scenario,crop=crop,soil=soil(),growing_medium='mineral_soil')
    assert report['rule1_status'] in ('partial_assessment','needs_adjustment','suitable_per_available','insufficient_data')
    assert {x['crop_id'] for x in report['existing_profile_evaluations']}==({crop} if crop else {'tomato','cucumber'})
    assert report['blocked_candidate_count']==(8 if environment == 'open_field' else 3)
    assert all(row['score'] is None and row['can_recommend'] is False for row in report['blocked_research_candidates'])
    assert report['weather_context']['status']=='location_required'
    assert report['combined_suitability_score'] is None and report['weather_scored'] is False
    assert report['planting_clearance']['authorized'] is False
    assert not any(report['safety'].values())


@pytest.mark.parametrize('crop',['wheat','maize','pepper','potato','eggplant','lettuce','onion','faba_bean'])
def test_unapproved_crops_rejected_for_selected_evaluation(crop):
    from services.preplant_candidate_m09d import CropNotActive
    with pytest.raises(CropNotActive):
        preplant_candidate_preview(environment='open_field',scenario='plant_selected_crop',crop=crop,soil=soil())


def test_prior_research_changed_fails_closed(monkeypatch):
    import services.preplant_candidate_m09d as m
    original=m.get_rule2_readiness
    def fake(*, environment):
        d=copy.deepcopy(original(environment=environment))
        d['new_recommendable_crops_activated']=True
        return d
    monkeypatch.setattr(m,'get_rule2_readiness',fake)
    with pytest.raises(PreviewUnavailable):
        m.preplant_candidate_preview(environment='greenhouse',scenario='recommend_crop',crop=None,soil=soil())


def test_weather_is_fetched_in_both_environments_with_coordinates(monkeypatch):
    import services.preplant_candidate_m09d as m
    called=[]
    def fake(lat,lon,provided):
        called.append((lat,lon,provided))
        return {'status':'completed','weather':{'air_temperature_c':25},'hourly_forecast':[], 'weather_scored':False}
    monkeypatch.setattr(m.weather_service,'resolve',fake)
    for environment in ('open_field','greenhouse'):
        out=m.preplant_candidate_preview(environment=environment,scenario='recommend_crop',crop=None,soil=soil(),latitude=30.0,longitude=31.0)
        assert out['weather_context']['status']=='completed'
    assert called==[(30.0,31.0,None),(30.0,31.0,None)]


def test_no_claim_when_provider_unavailable(monkeypatch):
    import services.preplant_candidate_m09d as m
    monkeypatch.setattr(m.weather_service,'resolve',lambda lat,lon,provided: {'status':'provider_unavailable','weather':None,'hourly_forecast':[],'weather_scored':False})
    out=m.preplant_candidate_preview(environment='greenhouse',scenario='recommend_crop',crop=None,soil=soil(),latitude=30,longitude=31)
    assert out['weather_context']['status']=='provider_unavailable'
    assert out['planting_clearance']['authorized'] is False


def test_weather_contract_violation_fails_closed(monkeypatch):
    import services.preplant_candidate_m09d as m
    monkeypatch.setattr(m.weather_service,'resolve',lambda *a: {'status':'completed','weather_scored':True})
    with pytest.raises(PreviewUnavailable):
        m.preplant_candidate_preview(environment='open_field',scenario='recommend_crop',crop=None,soil=soil())


def test_api_default_off_and_guard(monkeypatch):
    client=app_client()
    monkeypatch.delenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW',raising=False)
    response=client.post('/api/v2/catalog/research/preplant-candidate-preview',json={'environment':'open_field','scenario':'recommend_crop','soil':soil()})
    assert response.status_code==503
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    res=client.post('/api/v2/catalog/research/preplant-candidate-preview',json={'environment':'open_field','scenario':'recommend_crop','soil':soil()})
    assert res.status_code==200,res.text
    assert res.json()['existing_profile_count']==2


def test_api_invalid_and_candidate_rejected(monkeypatch):
    client=app_client();monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    base={'environment':'open_field','scenario':'recommend_crop','soil':soil()}
    for change in ({'latitude':30}, {'greenhouse_observations':{'stage':'vegetative'}},
                   {'crop':'wheat'}, {'secret':7}, {'latitude':95,'longitude':31},
                   {'scenario':'monitor_existing_crop'}):
        result=client.post('/api/v2/catalog/research/preplant-candidate-preview',json={**base,**change})
        assert result.status_code==422, (change,result.text)
    result=client.post('/api/v2/catalog/research/preplant-candidate-preview',json={**base,'scenario':'plant_selected_crop','crop':'pepper'})
    assert result.status_code==422


def test_prior_endpoints_unchanged(monkeypatch):
    client=app_client();monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    for url in ('/api/v2/catalog/crops','/api/v2/catalog/research/requirements','/api/v2/catalog/research/rule2-readiness'):
        assert client.get(url).status_code==200


def test_no_files_changed_during_evaluation():
    from services.crop_catalog_m09 import PROFILES, CATALOG
    from services.crop_requirements_m09b import RESEARCH_FILE
    files=[PROFILES,CATALOG,RESEARCH_FILE]
    before=[f.read_bytes() for f in files]
    preplant_candidate_preview(environment='open_field',scenario='recommend_crop',crop=None,soil=soil())
    assert [f.read_bytes() for f in files]==before
