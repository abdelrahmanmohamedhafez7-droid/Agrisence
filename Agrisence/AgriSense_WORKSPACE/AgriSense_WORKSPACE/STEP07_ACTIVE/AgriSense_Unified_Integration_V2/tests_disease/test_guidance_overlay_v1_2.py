"""V1.2: Each active class has a mapping; no specialist signoff or treatment implied."""
import json
from pathlib import Path
import pytest
from agrisense.rules_bridge import guidance_coverage, evaluate_disease_prediction
from agrisense.registry import ROOT, select_model
from agrisense.adapters import normalize_rule_class

def test_all_active_classes_have_draft_mapping():
    c=guidance_coverage()
    assert len(c['cucumber'])==6 and len(c['tomato'])==10
    assert all(row['guidance_present'] for rows in c.values() for row in rows)
    assert all(not row['specialist_reviewed'] for rows in c.values() for row in rows)

@pytest.mark.parametrize('crop', ['cucumber','tomato'])
def test_each_class_refuses_automatic_treatment(crop):
    _, entry=select_model(crop)
    for name in entry['classes']:
        result=evaluate_disease_prediction({'crop_type':crop,'predicted_class':name,'rule_label':normalize_rule_class(crop,name),'confidence':.91,'status':'classified','model_version':'v1-test'})
        details=result['details']
        assert details['guidance_status']=='provisional_unreviewed',name
        assert details['automatic_treatment'] is False,name
        assert details['guidance_reviewed'] is False,name
        assert details['guidance_version']=='v1.6-integrated-management-draft-20261116',name

def test_low_confidence_still_has_no_actions_for_new_mapping():
    result=evaluate_disease_prediction({'crop_type':'tomato','predicted_class':'Tomato___Septoria_leaf_spot','rule_label':'septoria_leaf_spot','confidence':0.1,'status':'classified','model_version':'v1'})
    assert result['details']['guidance_status']=='inconclusive'
    assert 'actions' not in result['details']

def test_upstream_guidance_file_is_pristine():
    upstream=ROOT/'vendor'/'rules'/'guidance.json'
    original=json.loads(upstream.read_text(encoding='utf-8'))
    assert 'cucumber:anthracnose' not in original['classes']
    assert 'tomato:septoria_leaf_spot' not in original['classes']

def test_development_overlay_has_no_pesticide_dosing():
    overlay=json.loads((ROOT/'agrisense'/'guidance_v1_4.json').read_text(encoding='utf-8'))
    for item in overlay['classes'].values():
        assert item['reviewed'] is False
        assert item['actions']
        assert item.get('provisional_only') is True
