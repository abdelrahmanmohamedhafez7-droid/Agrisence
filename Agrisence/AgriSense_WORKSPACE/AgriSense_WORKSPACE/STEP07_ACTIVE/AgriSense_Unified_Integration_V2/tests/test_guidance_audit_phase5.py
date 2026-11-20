import copy
from services import guidance_audit


def test_active_guidance_has_management_plans_for_all_sixteen_classes():
    result=guidance_audit.audit_active_guidance()
    assert result['status']=='structural_safety_passed',result
    assert result['mapped_required_classes']==16
    assert result['classes_with_management_plans']==16
    assert result['agronomist_approved'] is False
    assert result['pesticide_use_authorized'] is False


def test_audit_rejects_local_claim_and_device_instruction(monkeypatch):
    from agrisense import component_registry as cr
    original=cr.active_guidance
    def unsafe():
        k,e,g=original();g=copy.deepcopy(g)
        first=next(iter(g['classes'].values()))
        first['management_plan']['pesticide_use_authorized']=True
        first['management_plan']['management_and_treatment_options'].append('Turn on pump automatically')
        return k,e,g
    monkeypatch.setattr(cr,'active_guidance',unsafe)
    result=guidance_audit.audit_active_guidance()
    assert result['status']=='failed'
    assert any('pesticide_use_authorized' in item for item in result['errors'])
    assert any('automatic_device_instruction' in item for item in result['errors'])
