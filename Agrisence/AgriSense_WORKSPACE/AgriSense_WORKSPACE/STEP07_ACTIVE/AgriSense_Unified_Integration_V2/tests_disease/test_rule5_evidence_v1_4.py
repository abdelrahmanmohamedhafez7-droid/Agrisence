
"""Rule 5 references, scope and no-auto-treatment gate; no agronomist signoff implied."""
import json
from pathlib import Path
import pytest
from agrisense.registry import ROOT, select_model
from agrisense.adapters import normalize_rule_class
from agrisense.rules_bridge import evaluate_disease_prediction, guidance_coverage
from agrisense.component_registry import active_guidance

DATA=json.loads((ROOT/'agrisense/guidance_v1_4.json').read_text(encoding='utf-8'))

def all_active():
    return [(crop,raw,normalize_rule_class(crop,raw))
            for crop in ('cucumber','tomato') for raw in select_model(crop)[1]['classes']]

def test_all_sixteen_mapped_exactly_and_documented():
    assert len(DATA['classes'])==16
    assert set(DATA['classes'])=={f'{crop}:{norm}' for crop,raw,norm in all_active()}
    assert DATA['specialist_signoff'] is False
    for name,row in DATA['classes'].items():
        assert row['source_urls'],name
        assert row['research_evidence_checked'] is True,name
        assert row['source_verified'] is True,name
        assert row['reviewed'] is False and row['specialist_reviewed'] is False,name
        assert row['provisional_only'] is True,name
        assert row['verification_checks'],name
        assert row['actions'],name
        for url in row['source_urls']:
            assert url.startswith('https://'),(name,url)
            assert any(host in url for host in ('ipm.ucanr.edu/','extension.umn.edu/','extension.umd.edu/','ask.ifas.ufl.edu/')),(name,url)
    assert all(x['reference_matched'] for rows in guidance_coverage().values() for x in rows)

@pytest.mark.parametrize('crop,raw,norm',all_active())
def test_each_class_returns_reference_while_suppressing_diagnosis_and_treatment(crop,raw,norm):
    pred={'crop_type':crop,'predicted_class':raw,'rule_label':norm,
          'confidence':.97,'status':'classified','model_version':'mock-v1'}
    d=evaluate_disease_prediction(pred,stage='vegetative',setting='greenhouse')['details']
    assert d['label']==norm
    assert d['guidance_version']==active_guidance()[2]['guidance_version']
    assert d['evidence_status']=='reference_checked_nonchemical_specialist_signoff_pending'
    assert d['guidance_status']=='provisional_unreviewed'  # stable existing API contract
    assert d['guidance_reviewed'] is False
    assert d['automatic_treatment'] is False
    assert d['agronomist_approved'] is False
    assert d['diagnosis_confirmed'] is False
    assert d['guidance_only_no_actuation'] is True
    assert d['source_urls']
    assert len(d['confirmation_checks'])>0

def test_no_humidity_logic_for_virus_mite_or_bacterial_wilt():
    for key in ('tomato:tomato_yellow_leaf_curl_virus','tomato:tomato_mosaic_virus',
                'tomato:spider_mites_two_spotted_spider_mite','cucumber:bacterial_wilt'):
        assert DATA['classes'][key]['humidity_linked'] is False

def test_no_single_rh_value_claims_to_rule_out_leaf_disease():
    pred={'crop_type':'tomato','predicted_class':'Tomato___Late_blight',
          'rule_label':'late_blight','confidence':.9,'status':'classified'}
    d=evaluate_disease_prediction(pred)['details']
    assert d['note']['single_rh_reading_is_not_diagnostic'] is True
    assert d['note']['advisory_only'] is True
    assert 'conflict' not in d['note']

def test_inconclusive_and_invalid_image_give_no_actions():
    for confidence,status in ((0.2,'classified'),(0.95,'invalid_image')):
        pred={'crop_type':'tomato','predicted_class':'Tomato___Early_blight',
              'rule_label':'early_blight','confidence':confidence,'status':status}
        d=evaluate_disease_prediction(pred)['details']
        assert not d.get('actions')
        assert d['automatic_treatment'] is False
        assert d['diagnosis_confirmed'] is False

def test_no_unconditional_chemical_doses_or_eradication_orders():
    banned=[' ml/',' mg/',' kg/',' g/',' per acre','spray fungicide',
            'apply pesticide','use pesticide','destroy infected plant','remove entire plant',
            'turn on pump','turn on fan','apply fertilizer']
    for key,item in DATA['classes'].items():
        messages=' '.join(item['actions']).lower()
        assert all(term not in messages for term in banned),key


def test_healthy_class_does_not_certify_plant_health():
    for crop in ('tomato','cucumber'):
        item=DATA['classes'][crop+':healthy']
        assert item['kind']=='healthy'
        assert 'not' in item['actions'][0].lower()


def test_powdery_mildew_does_not_wrongly_require_free_leaf_water():
    item=DATA['classes']['cucumber:powdery_mildew']
    assert 'without free water' in item['source_summary'].lower()


def test_upstream_rules_remain_unchanged():
    upstream=json.loads((ROOT/'vendor/rules/guidance.json').read_text(encoding='utf-8'))
    assert 'cucumber:anthracnose' not in upstream['classes']
