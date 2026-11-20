"""Trusted versioned rule execution; never write device outputs or import remote code."""
from __future__ import annotations

import importlib.util
import json
import threading
from functools import lru_cache

from . import component_registry as cr

_PLUGIN_LOCK = threading.RLock()


def validate_rule_output(number: int, output: dict, payload: dict | None=None) -> dict:
    name = f'rule{number}'
    expected = cr.RULE_NAMES[name]
    if not isinstance(output, dict) or output.get('rule') != expected:
        raise cr.ComponentError(f'Rule plugin must return a JSON object with rule={expected}')
    if output.get('device_actions_executed') is True:
        raise cr.ComponentError('Rule plugin may not claim device execution')
    if output.get('status') not in ('suitable_per_available', 'needs_adjustment', 'insufficient_data'):
        raise cr.ComponentError('Rule plugin returned an invalid status')
    for k in ('reasons','missing','references','data_sources'):
        if not isinstance(output.get(k),list) or not all(isinstance(x,str) for x in output[k]):
            raise cr.ComponentError(f'Rule plugin output {k} must be a list of strings')
    details = output.get('details')
    if not isinstance(details,dict):
        raise cr.ComponentError('Rule plugin output details must be a JSON object')
    if any(details.get(k) is True for k in ('pump_on','device_actions_executed','automatic_treatment','automatic_irrigation')):
        raise cr.ComponentError('Rule plugin claims forbidden device execution')
    # Conservative output contract: no live commands. An actuator proposal may
    # pass only as explicitly advisory data for the separate safety layer.
    if number in (3,4):
        if details.get('device_commands_are_proposals_only') is not True:
            raise cr.ComponentError('Rule 3/4 plugin must explicitly be advisory-only')
    if number == 3 and details.get('climate_model_status') is None:
        raise cr.ComponentError('Rule 3 plugin must declare climate_model_status')
    if number == 5:
        if (details.get('automatic_treatment') is not False or
                details.get('agronomist_approved') is not False or
                details.get('diagnosis_confirmed') is not False or
                details.get('guidance_only_no_actuation') is not True or
                details.get('guidance_reviewed') is not False):
            raise cr.ComponentError('Rule 5 plugin may not claim diagnosis, approval, or treatment')
        prediction=(payload or {}).get('prediction',{})
        raw_status=prediction.get('status')
        confidence=prediction.get('confidence',0)
        label=prediction.get('rule_label')
        crop=prediction.get('crop_type')
        from .registry import select_model
        from .adapters import normalize_rule_class
        _, model_entry=select_model(crop,prediction.get('model_registry_key'))
        known_class=label in [normalize_rule_class(crop,c) for c in model_entry['classes']]
        low_or_invalid=(not known_class or raw_status!='classified' or isinstance(confidence,bool)
                        or not isinstance(confidence,(int,float))
                        or not 0.60<=confidence<=1)
        if low_or_invalid and (details.get('actions') or output['status'] != 'insufficient_data'):
            raise cr.ComponentError('Rule 5 plugin must abstain on low-confidence/invalid predictions')
        if details.get('actions'):
            if not isinstance(details['actions'],list) or not all(isinstance(s,str) for s in details['actions']):
                raise cr.ComponentError('Rule 5 actions must be a list of text advisories')
            combined=' '.join(details['actions']).lower()
            if any(s in combined for s in ('apply pesticide','spray fungicide','turn on pump',
                                           'turn on fan','apply fertilizer',' mg/',' ml/',' kg/')):
                raise cr.ComponentError('Unsafe Rule 5 advisory content')
    try:
        json.dumps(output,allow_nan=False)
    except (TypeError,ValueError) as exc:
        raise cr.ComponentError('Rule plugin response must be finite JSON') from exc
    return output


@lru_cache(maxsize=32)
def _load_plugin(name: str, key: str, digest: str, artifact: str):
    path = cr.artifact_path(artifact)
    # The caller checked the pinned digest before each load/invocation.
    if path.suffix.lower() != '.py':
        raise cr.ComponentError('Rule plugin must be a Python source file')
    module_name = f'agrisense_trusted_{name}_{key}_{digest[:12]}'
    spec = importlib.util.spec_from_file_location(module_name,path)
    if spec is None or spec.loader is None:
        raise cr.ComponentError('Cannot import rule plugin')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    handler = getattr(module,'evaluate',None)
    if not callable(handler):
        raise cr.ComponentError('Rule plugin must export evaluate(payload)')
    return handler


def run_rule_plugin(number: int, payload: dict, *, key: str | None = None) -> dict:
    name = f'rule{number}'
    selected, entry = cr.select_component(name,key)
    if entry['type'] != 'rule_plugin_v1':
        raise cr.ComponentError('Selected rule version is not a Python plugin')
    if entry.get('trusted_code_reviewed') is not True:
        raise cr.ComponentError('Rule plugin source must be reviewed before execution')
    cr.verified_artifact(entry)
    with _PLUGIN_LOCK:
        fn = _load_plugin(name, selected, entry['artifact_sha256'], entry['artifact'])
        output = fn(dict(payload))
    return validate_rule_output(number,output,payload)
