"""Offline structural/safety audit of active Rule 5 management guidance.

Checks content contracts, NOT URL reachability, specialist review, pesticide
registration or medical/agronomic diagnosis. Results must not be treated as
agricultural approval.
"""
from __future__ import annotations
import json
import re
from agrisense import component_registry as cr
from agrisense import registry as mr
from agrisense.adapters import normalize_rule_class

FIELDS=('differential_diagnosis','immediate_assessment','cultural_prevention',
        'management_and_treatment_options','follow_up')


def audit_active_guidance():
    key,entry,guidance=cr.active_guidance()
    registry=mr.read_registry()
    required={f'{crop}:{normalize_rule_class(crop,label)}'
              for crop in ('tomato','cucumber')
              for label in registry['models'][crop][registry['active'][crop]]['classes']}
    errors=[];warnings=[]
    mapped=set(guidance.get('classes',{}))
    if missing:=sorted(required-mapped):errors.append('unmapped_active_classes: '+', '.join(missing))
    if guidance.get('specialist_signoff') is not False:
        errors.append('specialist_signoff_must_remain_false')
    for label in sorted(required & mapped):
        item=guidance['classes'][label]
        plan=item.get('management_plan')
        if not isinstance(plan,dict):errors.append(label+':missing_management_plan');continue
        for fld in FIELDS:
            value=plan.get(fld)
            if not isinstance(value,list) or not value or not all(isinstance(x,str) and x.strip() for x in value):
                errors.append(label+':invalid_'+fld)
        for fld,expected in (('pesticide_use_authorized',False),
                             ('requires_local_regulatory_and_specialist_review',True),
                             ('no_device_actuation',True)):
            if plan.get(fld) is not expected:errors.append(label+':unsafe_'+fld)
        if item.get('specialist_reviewed') is not False or item.get('reviewed') is not False:
            errors.append(label+':unsupported_specialist_claim')
        if not isinstance(item.get('source_urls'),list) or not all(
             isinstance(x,str) and x.startswith('https://') for x in item['source_urls']):
            errors.append(label+':invalid_reference_urls')
        content=' '.join(x for fld in FIELDS for x in plan.get(fld,[]) if isinstance(x,str))
        # Do not promote locally unverified spray rates, dosages or imperative device actions.
        if re.search(r'\b(?:apply|spray|inject)\s+(?:\d+(?:\.\d+)?\s*)?(?:ml|mg|g|kg|liters?)\b',content,re.I):
            errors.append(label+':possible_unverified_application_dose')
        if re.search(r'\b(?:turn on|start)\s+(?:the\s+)?(?:pump|fan|sprayer)\b',content,re.I):
            errors.append(label+':automatic_device_instruction')
    warnings.append('Offline structure inspection only; reference URLs and local Egyptian registrations not verified by this tool')
    warnings.append('Diagnosis, agronomic thresholds and pesticide options require qualified specialist review')
    return {'status':'structural_safety_passed' if not errors else 'failed',
            'guidance_key':key,'version':entry['version'],
            'required_active_classes':len(required),'mapped_required_classes':len(required & mapped),
            'classes_with_management_plans':sum(isinstance(guidance['classes'][k].get('management_plan'),dict) for k in required & mapped),
            'errors':errors,'warnings':warnings,
            'agronomist_approved':False,'pesticide_use_authorized':False}


def main():
    result=audit_active_guidance()
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return 1 if result['errors'] else 0

if __name__=='__main__':
    raise SystemExit(main())
