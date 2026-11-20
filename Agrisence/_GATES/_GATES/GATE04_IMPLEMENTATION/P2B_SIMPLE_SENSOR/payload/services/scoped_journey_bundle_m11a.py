"""M11A: bounded read-only six-journey fusion of REAL existing workflow outputs.

The API calls the team's V1 Rule1/2/weather workflow once and optionally M07
scoped real climate/Rule3/Rule4 once. This module ONLY reconciles these outputs.
It never calls models, sources, databases, simulators, or hardware itself.
No agronomic ranking, disease model or irrigation authorization is invented.
"""
from __future__ import annotations

from typing import Any
import os

from services.decision_policy_m08 import reconcile_workflow_v1, reconcile_scoped_m07

_SCOPE = ('farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id')
_BLOCKING = {'blocked', 'failed'}
_FORBIDDEN = ('pump_command_sent','actuator_execution_performed','automatic_treatment','hardware_connected')


def _require(flag: bool, message: str) -> None:
    if not flag:
        raise ValueError(message)


def _safe_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def compose_journey_bundle(workflow: dict, scope: dict, *, scoped_m07: dict | None = None,
                           climate_requested: bool = False,
                           climate_missing: str | None = None,
                           disease_image_supplied: bool = False) -> dict:
    """A contract-forming composition, not another inference or rule engine."""
    _require(isinstance(workflow, dict), 'm11a_workflow_required')
    _require(isinstance(scope, dict) and set(scope)==set(_SCOPE) and
             all(_safe_str(scope[k]) for k in _SCOPE), 'm11a_scope_invalid')
    env, scenario, crop = workflow.get('environment'), workflow.get('scenario'), workflow.get('crop')
    _require(env in {'open_field','greenhouse'} and scenario in {
        'plant_selected_crop','recommend_crop','monitor_existing_crop'}, 'm11a_unknown_journey')
    _require((scope['crop_id']=='discovery' and crop is None) if scenario=='recommend_crop'
             else _safe_str(crop) and crop==scope['crop_id'], 'm11a_scope_crop_mismatch')
    _require(workflow.get('scenario_id')==f'{env}:{scenario}:{crop or "discovery"}',
             'm11a_workflow_scenario_mismatch')
    _require(not disease_image_supplied or scenario=='monitor_existing_crop',
             'm11b_image_only_monitoring')
    safety=workflow.get('safety')
    _require(isinstance(safety, dict) and all(safety.get(k) is False for k in _FORBIDDEN),
             'm11a_unsafe_workflow_source')
    _require(isinstance(workflow.get('decision_summary'),dict),'m11a_m04_trace_missing')
    policy=reconcile_workflow_v1(workflow, workflow['decision_summary'])
    _require(policy.get('safety',{}).get('physical_command_authorized') is False and
             policy.get('safety',{}).get('planting_authorized') is False,
             'm11a_unsafe_v1_policy')
    _require(not (scoped_m07 is not None and (not climate_requested or env!='greenhouse'
                                   or scenario!='monitor_existing_crop')),
             'm11a_scoped_branch_wrong_journey')
    _require(not (climate_missing is not None and scoped_m07 is not None),
             'm11a_conflicting_climate_evidence')
    _require(not (climate_requested and env!='greenhouse'), 'm11a_climate_not_greenhouse')
    scoped_policy=None
    climate_status='not_requested'
    if scoped_m07 is not None:
        _require(scoped_m07.get('scope')==scope,'m11a_climate_scope_mismatch')
        _require(scoped_m07.get('physical_command_sent') is False and
                 scoped_m07.get('simulation_command_sent') is False and
                 scoped_m07.get('persistent_storage') is False,
                 'm11a_unsafe_climate_source')
        scoped_policy=reconcile_scoped_m07(scoped_m07)
        _require(scoped_policy.get('scope')==scope and
                 scoped_policy.get('safety',{}).get('physical_command_authorized') is False,
                 'm11a_unsafe_scoped_policy')
        climate_status=scoped_policy.get('summary_status','completed_with_limits')
    elif climate_requested:
        _require(_safe_str(climate_missing), 'm11a_climate_status_required')
        climate_status='insufficient_data' if climate_missing=='insufficient_scoped_readings' else 'unavailable'
    weather=workflow.get('weather_context')
    _require(isinstance(weather,dict) and _safe_str(weather.get('status')),
             'm11a_weather_evidence_missing')
    # A 'completed' weather fetch is only CURRENT/FORECAST context; never a
    # calibrated agronomic weather score. Supplied weather is unverified.
    weather_status=weather['status']
    rules={'rule1':None,'rule2':None,'rule3':None,'rule4':None,'rule5':None}
    if scenario in ('plant_selected_crop','recommend_crop'):
        pre=workflow.get('pre_planting')
        _require(isinstance(pre,dict) and isinstance(pre.get('results'),dict),
                 'm11a_preplant_evidence_missing')
        rules['rule1']=pre['results'].get('rule1')
        rules['rule2']=pre['results'].get('rule2')
        _require(isinstance(rules['rule1'],dict) and isinstance(rules['rule2'],dict),
                 'm11a_preplant_rule_evidence_missing')
        _require(workflow.get('planting_clearance',{}).get('authorized') is False,
                 'm11a_unsafe_planting_claim')
    else:
        soil=workflow.get('soil_monitoring')
        _require(isinstance(soil,dict),'m11a_monitor_soil_evidence_missing')
        if soil.get('status')!='awaiting_7in1_soil_sensor_data':rules['rule1']=soil
        disease=workflow.get('disease_monitoring',{})
        _require(isinstance(disease, dict), 'm11b_disease_evidence_invalid')
        if disease_image_supplied:
            # The existing V1 multipart monitor invokes the REAL registered
            # image predictor and Rule5. Never synthesize those results here.
            pred=disease.get('prediction')
            rule5=disease.get('rule_5')
            executed=workflow.get('executed_components')
            skipped=workflow.get('skipped_components')
            _require(isinstance(pred,dict) and pred.get('crop_type')==crop and
                     isinstance(rule5,dict) and isinstance(rule5.get('details'),dict) and
                     isinstance(executed,list) and 'disease_model' in executed and
                     'rule5_disease' in executed and isinstance(skipped,list) and
                     'disease_model_no_image' not in skipped,
                     'm11b_unverified_disease_source')
            details=rule5['details']
            _require(details.get('automatic_treatment') is False and
                     details.get('pesticide_use_authorized') is not True and
                     all(x not in details for x in ('pump_on','commands','command',
                                                    'actuators','execute','automatic_actuation')),
                     'm11b_unsafe_disease_evidence')
            plan=details.get('management_plan')
            _require(plan is None or (isinstance(plan,dict) and
                     plan.get('pesticide_use_authorized') is False),
                     'm11b_unsafe_disease_guidance')
            # No inference/mapping happens in the composition itself.
            rules['rule5']=rule5
        else:
            _require(disease.get('status')=='awaiting_leaf_image',
                     'm11a_disease_must_use_image_endpoint')
    if scoped_m07 is not None:
        rules['rule3']=scoped_m07.get('rule3')
        rules['rule4']=scoped_m07.get('rule4')
        _require(isinstance(rules['rule3'],dict) and
                 (rules['rule4'] is None or isinstance(rules['rule4'],dict)),
                 'm11a_invalid_rule3_rule4_evidence')
    # Source status is always advisory. Even when no evidence is missing, there
    # are no field-validated thresholds for crop/weather/irrigation authorization.
    missing=[]
    if weather_status!='completed':missing.append('verified_external_weather')
    if scenario=='monitor_existing_crop':
        if rules['rule1'] is None:missing.append('soil_optional_not_supplied')
        if not disease_image_supplied: missing.append('leaf_image_not_supplied')
        if env=='greenhouse' and climate_requested and scoped_m07 is None:
            missing.append('scoped_climate_'+(climate_missing or 'missing'))
    if scenario=='recommend_crop':missing.append('verified_multi_crop_ranking')
    if scenario in ('recommend_crop','plant_selected_crop'):
        missing.append('verified_crop_weather_thresholds')
    issues=list(policy.get('issues',[]))+list(policy.get('required_reviews',[]))
    conflicts=list(policy.get('conflicts',[]))
    if scoped_policy:
        issues.extend(scoped_policy.get('issues',[]))
        issues.extend(scoped_policy.get('required_reviews',[]))
        conflicts.extend(scoped_policy.get('conflicts',[]))
    if disease_image_supplied:
        advisory=workflow.get('disease_environment_advisory')
        if advisory is not None:
            _require(isinstance(advisory,dict) and
                     advisory.get('status')=='advisory_review_only' and
                     advisory.get('actuator_request_generated') is False and
                     advisory.get('requires_independent_sensor_and_agronomic_review') is True,
                     'm11b_unsafe_environment_advisory')
            issues.append({'code':'independent_environment_review_required',
                           'reason':'Disease-related environment request is advisory only'})
    blocked=(policy.get('summary_status') in _BLOCKING or climate_status in _BLOCKING
             or bool(conflicts))
    out = {
        'interface':'gate04_m11b_scoped_image_journey_bundle_v1' if disease_image_supplied else 'gate04_m11a_scoped_six_journey_bundle_v1',
        'schema_version':'m11b.1' if disease_image_supplied else 'm11a.1',
        'scope':dict(scope), 'environment':env,'scenario':scenario,'crop':crop,
        'source_workflow':workflow.get('workflow_version','unified_v1'),
        'status':'blocked' if blocked else 'completed_with_limits',
        'status_note':'Advisory evidence bundle only; not field/irrigation/planting clearance',
        'weather_context':weather,
        'weather_status':weather_status,
        'weather_evaluated_for_planting':False,
        'rules':rules,
        'v1_policy':policy,
        'scoped_climate_policy':scoped_policy,
        'scoped_climate_status':climate_status,
        'scoped_snapshot_sequence':scoped_m07.get('scope_snapshot_sequence') if scoped_m07 else None,
        'scoped_climate_missing_code':climate_missing,
        'missing':sorted(set(missing)),
        'issues':issues,'conflicts':conflicts,
        'disease_image_endpoint':'/api/v1/workflow/monitor' if scenario=='monitor_existing_crop' else None,
        'safety':{'planting_authorized':False,'irrigation_authorized':False,
                  'physical_command_sent':False,'simulation_command_sent':False,
                  'hardware_used':False,'decision_persisted':False,
                  'real_simulator_executed':False,'disease_treatment_authorized':False},
        'limitations':[
            'Scope is request-bound; V1 soil/rule2 results do not prove sensor identity or measurement calibration',
            'Rule2 still covers enabled legacy profiles only; new M09 research crops are excluded',
            ('Disease inference delegated to pre-existing monitored multipart workflow; image not persisted by M11B'
             if disease_image_supplied else 'No disease inference from this JSON endpoint; use monitored multipart image endpoint'),
            'No verified crop-weather or irrigation field thresholds; no physical actuation',
        ],
    }
    if disease_image_supplied:
        out['disease_monitoring']=workflow.get('disease_monitoring')
        out['disease_environment_advisory']=workflow.get('disease_environment_advisory')
        out['disease_model_inference_reused']=True
    # P2B optional research-only *sensor overlap* panel. Uses already computed
    # Rule1 + weather + greenhouse observations, without another workflow run.
    # No crop activation, plant authorization, or Rule3/4 invocation.
    if scenario == 'recommend_crop' and os.getenv('AGRISENSE_ENABLE_P2B_SENSOR_SCREEN') == '1':
        from services.crop_sensor_screen_p2b import sensor_screening_from_workflow
        out['sensor_research_screening'] = sensor_screening_from_workflow(workflow)
    return out
