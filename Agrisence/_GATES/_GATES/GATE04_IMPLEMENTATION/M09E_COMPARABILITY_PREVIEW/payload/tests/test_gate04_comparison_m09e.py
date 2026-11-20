"""M09E: only synthetic 3-crop approval fixtures may create a numerical rank."""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from services.crop_comparison_m09e import (
    preplant_comparison_preview, _verified_comparable_ranking, ComparisonUnavailable
)


def soil():
    return {'timestamp':datetime.now(timezone.utc).isoformat(),
            'measurements':{'ph':6.3,'ec':1250,'soil_moisture':42},
            'npk_mode':'device_reported_unverified'}


def client():
    from api.catalog_v2 import router
    app=FastAPI();app.include_router(router)
    return TestClient(app)

@pytest.mark.parametrize('environment',['open_field','greenhouse'])
@pytest.mark.parametrize('scenario,crop',[('recommend_crop',None),('plant_selected_crop','cucumber'),('plant_selected_crop','tomato')])
def test_production_preview_is_unranked_and_safe(environment,scenario,crop):
    result=preplant_comparison_preview(environment=environment,scenario=scenario,crop=crop,soil=soil(),growing_medium='mineral_soil')
    assert result['status']=='provisional_unranked_pending_review'
    assert result['ranked_crop_count']==0 and result['scientifically_validated_ranking']==[]
    assert result['existing_profile_count']==(2 if crop is None else 1)
    assert result['blocked_candidate_count']==(8 if environment=='open_field' else 3)
    assert result['production_multi_crop_ranking_implemented'] is False
    assert result['combined_suitability_score'] is None and result['weather_scored'] is False
    assert result['planting_clearance']['authorized'] is False and not any(result['safety'].values())
    assert all(r['planting_rank'] is None and r['scientifically_validated_score'] is None for r in result['existing_profile_comparison'])
    assert all(r['score'] is None and r['can_recommend'] is False for r in result['blocked_research_candidates'])


def fixtures():
    data=[]; approvals={}
    for cid,states in [('crop1',['suitable_per_available','suitable_per_available']),
                       ('crop2',['suitable_per_available','needs_adjustment']),
                       ('crop3',['suitable_per_available','suitable_per_available'])]:
        criteria={n:{'status':s,'unit':u} for (n,u),s in zip([('ph','pH'),('ec','uS/cm')],states)}
        data.append({'crop_id':cid,'status':'suitable_per_available' if all(s=='suitable_per_available' for s in states) else 'needs_adjustment',
                     'coverage_pct':100.0,'score_basis':'all_configured_criteria','score':100*states.count('suitable_per_available')/len(states), 'criteria':criteria})
        approvals[cid]={'crop_id':cid,'environment':'open_field','approved':True,'approved_at':'2025-01-01T00:00:00+00:00',
                        'reviewer':'synthetic-test-reviewer','source_ids':['test-fixture-only'],
                        'criterion_schema':{'ph':{'unit':'pH','method':'synthetic-lab'},'ec':{'unit':'uS/cm','method':'synthetic-lab'}}}
    return data,approvals


def test_three_crop_approved_fixture_sorts_and_ties_deterministically():
    data,approvals=fixtures()
    result=_verified_comparable_ranking(data,approvals,'open_field')
    assert [(r['crop_id'],r['rank'],r['score']) for r in result]==[('crop1',1,100.0),('crop3',1,100.0),('crop2',3,50.0)]


@pytest.mark.parametrize('mutation',[
    lambda d,a: a['crop1'].update(approved=False),
    lambda d,a: a['crop2'].pop('source_ids'),
    lambda d,a: a['crop2'].update(environment='greenhouse'),
    lambda d,a: a['crop2']['criterion_schema']['ph'].update(unit='other'),
    lambda d,a: a['crop2']['criterion_schema']['ph'].update(method='not-comparable'),
    lambda d,a: a['crop2'].update(approved_at='2099-01-01T00:00:00+00:00'),
    lambda d,a: d[0].update(score=97.3),
    lambda d,a: d[0].update(score=None),
    lambda d,a: d[0].update(coverage_pct=50.0),
    lambda d,a: d[0].update(score_basis='evaluated_criteria_only'),
    lambda d,a: d[0].update(crop_id='crop2'),
    lambda d,a: d[0]['criteria']['ph'].update(status='insufficient_data'),
    lambda d,a: d[0]['criteria']['ph'].update(unit='EC'),
])
def test_invalid_or_incomparable_fixture_abstains(mutation):
    data,approvals=fixtures();mutation(data,approvals)
    with pytest.raises(ComparisonUnavailable):
        _verified_comparable_ranking(data,approvals,'open_field')


def test_registry_is_not_controlled_by_http_payload(monkeypatch):
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    c=client()
    original={'environment':'open_field','scenario':'recommend_crop','soil':soil()}
    for extra in ({'trusted_approvals':{'tomato':{'approved':True}}},
                  {'approved':True}, {'source_ids':['fake']}, {'crop':'wheat'}):
        r=c.post('/api/v2/catalog/research/preplant-comparison-preview',json={**original,**extra})
        assert r.status_code==422,(extra,r.text)
    response=c.post('/api/v2/catalog/research/preplant-comparison-preview',json=original)
    assert response.status_code==200,response.text
    assert response.json()['scientifically_validated_ranking']==[]


def test_development_guard_default_off_and_prior_endpoint_remains(monkeypatch):
    monkeypatch.delenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW',raising=False)
    c=client()
    payload={'environment':'open_field','scenario':'recommend_crop','soil':soil()}
    assert c.post('/api/v2/catalog/research/preplant-comparison-preview',json=payload).status_code==503
    monkeypatch.setenv('AGRISENSE_ENABLE_M09A_CATALOG_PREVIEW','1')
    assert c.post('/api/v2/catalog/research/preplant-candidate-preview',json=payload).status_code==200


def test_upstream_promotion_is_rejected(monkeypatch):
    import services.crop_comparison_m09e as m
    original=m.preplant_candidate_preview
    def fake(**kwargs):
        x=copy.deepcopy(original(**kwargs))
        x['blocked_research_candidates'][0]['can_recommend']=True
        return x
    monkeypatch.setattr(m,'preplant_candidate_preview',fake)
    with pytest.raises(ComparisonUnavailable):
        m.preplant_comparison_preview(environment='open_field',scenario='recommend_crop',crop=None,soil=soil())


def test_no_profile_or_rule2_code_modified():
    from pathlib import Path
    import services.crop_comparison_m09e as m
    project=Path(m.__file__).resolve().parents[1]
    paths=[project/'config/profiles_dynamic_draft.json',project/'rules/rule2_crop_suitability.py',
           project/'config/crop_requirements_m09b_research.json']
    before=[p.read_bytes() for p in paths]
    preplant_comparison_preview(environment='open_field',scenario='recommend_crop',crop=None,soil=soil())
    assert [p.read_bytes() for p in paths]==before
