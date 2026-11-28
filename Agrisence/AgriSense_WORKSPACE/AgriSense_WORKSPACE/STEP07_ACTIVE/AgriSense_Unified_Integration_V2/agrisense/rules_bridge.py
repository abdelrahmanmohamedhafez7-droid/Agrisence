"""Stable JSON -> original standard-library Rules 1-5 adapter.

This module does NOT activate the hardware driver or climate models 3/4.
Returned commands are PROPOSALS, not executed device actions.
"""
from __future__ import annotations
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
import json
import math
import sys
from typing import Any
from .registry import CROPS, ROOT, select_model
from .adapters import normalize_rule_class
from . import component_registry as cr
from .component_runtime import run_rule_plugin

_RULES_DIR = ROOT / 'vendor' / 'rules'
if str(_RULES_DIR) not in sys.path:
    sys.path.insert(0,str(_RULES_DIR))  # vendor sources use absolute sibling imports

from common import Reading, RH_UNIT, TEMP_UNIT, PPFD_UNIT  # noqa: E402
from rule1_suitability import assess_crop  # noqa: E402
from rule2_soil_prep import soil_prep  # noqa: E402
from rule3_greenhouse import assess_greenhouse  # noqa: E402
from rule4_irrigation import pot_decision, open_field_advice  # noqa: E402
from .rule5_guidance import disease_guidance  # noqa: E402

ALLOWED_SOURCES={'sensor','recorded','simulation'}

class RuleInputError(ValueError):
    pass

def timestamp(value: str|datetime|None, field='timestamp') -> datetime|None:
    if value is None: return None
    if isinstance(value, datetime):dt=value
    elif isinstance(value,str):
        try:dt=datetime.fromisoformat(value.replace('Z','+00:00'))
        except ValueError as exc:raise RuleInputError(f'{field} must be ISO 8601') from exc
    else:raise RuleInputError(f'{field} must be an ISO 8601 string')
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise RuleInputError(f'{field} must include a timezone')
    return dt

def reading(value: dict|None, name: str) -> Reading|None:
    if value is None:return None
    if not isinstance(value,dict):raise RuleInputError(f'{name} must be an object')
    source=value.get('source','recorded')
    if source not in ALLOWED_SOURCES:raise RuleInputError(f'{name}.source must be recorded, simulation or sensor')
    v=value.get('value')
    if v is not None and (isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v)):
        raise RuleInputError(f'{name}.value must be a finite number or null')
    unit=value.get('unit')
    if not isinstance(unit,str) or not unit:
        raise RuleInputError(f'{name}.unit is required')
    return Reading(value=v,unit=unit,method=value.get('method'),
                   timestamp=timestamp(value.get('timestamp'),f'{name}.timestamp'),
                   quality=value.get('quality','ok'),source=source)

def crop_setting(crop: str, setting: str):
    if crop not in CROPS:raise RuleInputError('crop_type must be cucumber or tomato')
    if setting not in ('greenhouse','open_field'):
        raise RuleInputError('setting must be greenhouse or open_field')

def _rule5_classes(crop: str, registry_key: str|None=None) -> list[str]:
    _, entry=select_model(crop,registry_key)
    return [normalize_rule_class(crop,c) for c in entry['classes']]

def guidance_coverage() -> dict:
    _, _, g=cr.active_guidance()
    coverage={}
    for crop in CROPS:
        _,entry=select_model(crop)
        values=[]
        for name in entry['classes']:
            label=normalize_rule_class(crop,name)
            item=g['classes'].get(f'{crop}:{label}')
            values.append({'raw_class':name,'rule_label':label,
                           'guidance_present':item is not None,
                           'specialist_reviewed':item.get('reviewed',False) if item else False,
                           'reference_matched':item.get('research_evidence_checked',False) if item else False})
        coverage[crop]=values
    return coverage

def evaluate_disease_prediction(prediction: dict, *, stage=None, setting=None,
                                rh:dict|None=None, now=None) -> dict:
    from preprocessing.feature_compatibility import guard_consumer_evidence, legacy_consumer_disposition
    guard_consumer_evidence('rule5', prediction, rh=rh)
    crop=prediction['crop_type']
    crop_setting(crop, setting or 'greenhouse')
    label=prediction.get('rule_label')
    confidence=prediction.get('confidence',0.0)
    status=prediction.get('status')
    image_ok=bool(status=='classified' and label)
    # Inconclusive images must not be assigned specific disease guidance.
    _,rule5_entry=cr.active_rule('rule5')
    if rule5_entry['type']=='rule_plugin_v1':
        res=run_rule_plugin(5,{'prediction':dict(prediction),'stage':stage,
                               'setting':setting,'rh':rh,'now':now})
    else:
        res=disease_guidance(
            crop=crop,label=label,confidence=confidence,
            image_ok=image_ok,model_classes=_rule5_classes(crop,prediction.get('model_registry_key')),
            rh=reading(rh,'rh') if rh is not None else None,
            stage=stage,setting=setting,now=timestamp(now,'now') if now else None
        ).to_dict()
    details=res['details']
    details['guidance_registry_key']=cr.select_component('rule5_guidance')[0]
    details['prediction_class_original']=prediction.get('predicted_class')
    details['model_version']=prediction.get('model_version')
    details['model_registry_key']=prediction.get('model_registry_key')
    details['model_release_status']=prediction.get('model_release_status','unverified_external_prediction')
    details['guidance_status']=('no_classification' if not image_ok else
                                'inconclusive' if details.get('result_type')=='inconclusive' else
                                'not_mapped' if details.get('result_type')=='no_approved_guidance' else
                                'provisional_unreviewed' if details.get('guidance_reviewed') is False else
                                'requires_expert_review' if res['status']=='insufficient_data' else 'available')
    details['automatic_treatment']=False
    details['agronomist_approved']=False
    details['diagnosis_confirmed']=False
    details['guidance_only_no_actuation']=True
    details['input_compatibility']=legacy_consumer_disposition()
    return res

def evaluate_rule(rule_number:int, payload:dict) -> dict:
    if not isinstance(payload,dict):raise RuleInputError('Body must be a JSON object')
    crop=payload.get('crop_type')
    setting=payload.get('setting','greenhouse')
    crop_setting(crop,setting)
    stage=payload.get('stage')
    if stage is not None and not isinstance(stage,str):
        raise RuleInputError('stage must be text')
    now=timestamp(payload.get('now'),'now') or datetime.now(timezone.utc)
    rd=payload.get('readings') or {}
    ctx=payload.get('context') or {}
    if not isinstance(rd,dict) or not isinstance(ctx,dict):
        raise RuleInputError('readings and context must be JSON objects')
    r=lambda key: reading(rd.get(key),key)
    # The API contract stays stable even when a trusted rule adapter is switched.
    # Builtin source checks are fail-closed; plugins are additionally validated.
    if rule_number in (1,2,3,4):
        _, component_entry=cr.active_rule(f'rule{rule_number}')
        if component_entry['type']=='rule_plugin_v1':
            return run_rule_plugin(rule_number,payload)
    if rule_number==1:
        return assess_crop(crop,setting,r('ph'),r('ec'),now=now,stage=stage,
                           medium=ctx.get('medium'),weather=ctx.get('weather')).to_dict()
    if rule_number==2:
        nutrients={k:reading(v,f'nutrients.{k}') for k,v in (ctx.get('nutrients') or {}).items()}
        return soil_prep(crop,setting,stage,ctx.get('medium'),r('ph'),r('ec'),
                         nutrients=nutrients,now=now).to_dict()
    if rule_number==3:
        if setting != 'greenhouse':
            raise RuleInputError('Rule 3 applies only to greenhouse')
        local_dt=timestamp(payload.get('local_datetime'),'local_datetime')
        if local_dt is None:
            local_dt=now.astimezone(ZoneInfo('Africa/Cairo'))
        ppfd_series=[]
        for idx,row in enumerate(ctx.get('ppfd_series') or []):
            if not isinstance(row,dict):raise RuleInputError('ppfd_series items must be objects')
            ppfd_series.append((timestamp(row.get('timestamp'),f'ppfd_series[{idx}].timestamp'),
                                reading(row.get('reading'),f'ppfd_series[{idx}].reading')))
        if len(ppfd_series)>4000:raise RuleInputError('ppfd_series is too large')
        forecast=ctx.get('forecast')
        if forecast is not None and not isinstance(forecast,dict):
            raise RuleInputError('forecast must be an object')
        out=assess_greenhouse(crop,stage,local_dt,r('air_t'),r('air_rh'),
                              ppfd_series=ppfd_series,co2=r('co2'),outside_t=r('outside_t'),
                              outside_rh=r('outside_rh'),forecast=forecast,
                              devices=ctx.get('devices'),now=now,
                              ppfd_log=ctx.get('ppfd_log','24h'),
                              lamp_hours_today=ctx.get('lamp_hours_today')).to_dict()
        out['details']['device_commands_are_proposals_only']=True
        out['details']['climate_model_status']='deferred_not_connected'
        return out
    if rule_number==4:
        if setting=='open_field':
            return open_field_advice(crop=crop,stage=stage,
                                      area_m2=ctx.get('area_m2'),
                                      eto_mm_day=ctx.get('eto_mm_day'),kc=ctx.get('kc'),
                                      efficiency=ctx.get('efficiency'),
                                      rain_mm=ctx.get('rain_mm',0.0)).to_dict()
        state=ctx.get('state') or {}
        if not isinstance(state,dict):raise RuleInputError('context.state must be an object')
        state=state.copy()
        if 'last_dose_time' in state:
            state['last_dose_time']=timestamp(state['last_dose_time'],'last_dose_time')
        result=pot_decision(r('soil_moisture'),ctx.get('thresholds'),ctx.get('tank'),
                            ctx.get('dose'),state,now=now).to_dict()
        result['details']['device_commands_are_proposals_only']=True
        result['details']['state_is_caller_managed']=True
        return result
    if rule_number==5:
        raw=payload.get('prediction') or {}
        if not isinstance(raw,dict):raise RuleInputError('prediction must be an object')
        label=raw.get('predicted_class')
        if label is not None and not isinstance(label,str):
            raise RuleInputError('predicted_class must be text')
        confidence=raw.get('confidence',0.0)
        if isinstance(confidence,bool) or not isinstance(confidence,(float,int)) or not math.isfinite(confidence) or not 0<=confidence<=1:
            raise RuleInputError('confidence must be a probability between 0 and 1')
        registry_key=raw.get('model_registry_key')
        if registry_key is not None and not isinstance(registry_key,str):
            raise RuleInputError('model_registry_key must be text')
        class_list=_rule5_classes(crop,registry_key)
        normalized=normalize_rule_class(crop,label) if label else None
        pred={'crop_type':crop,'predicted_class':label,'rule_label':normalized,
              'confidence':float(confidence),
              'status':raw.get('status','classified'),
              'model_version':raw.get('model_version','external'),
              'model_registry_key':registry_key}
        return evaluate_disease_prediction(pred,stage=stage,setting=setting,rh=rd.get('air_rh'),now=now)
    raise RuleInputError('rule_number must be 1..5')
