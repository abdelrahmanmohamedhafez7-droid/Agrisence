"""M08: deterministic, non-actuating evidence/precedence reconciliation.

This is an additive SOFTWARE preview only. It consumes results that existing
routes already produced; it must never run models/rules, fetch weather, save
state, authorize planting, or emit a device/simulator command. "Conflict" in
M08 is limited to structural/safety evidence contradictions. Agronomic conflict
thresholds have NOT been validated and are NOT implemented here.
"""
from __future__ import annotations

from typing import Any

VALID_STATES = frozenset({
    'completed', 'completed_with_limits', 'insufficient_data',
    'blocked', 'failed', 'skipped',
})
_BLOCKED_DECISIONS = frozenset({
    'blocked_unverified_threshold', 'blocked_by_safety',
    'blocked_missing_safety_inputs', 'blocked',
})
_HARD_UNSAFE_FLAGS = ('actuator_execution_performed', 'pump_command_sent',
                      'automatic_treatment', 'hardware_connected')
_SCOPE_FIELDS = ('farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id')


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _normalize(value: Any) -> str:
    """Explicitly fail limited for novel statuses; never treat unknown as OK."""
    if isinstance(value, str) and value in VALID_STATES:
        return value
    if isinstance(value, str):
        if value in ('not_requested', 'not_applicable', 'skipped'):
            return 'skipped'
        if value in ('blocked_unverified_threshold', 'blocked_by_safety', 'blocked'):
            return 'blocked'
        if value in ('needs_adjustment', 'partial_assessment', 'provided_unverified', 'warning', 'needs_review'):
            return 'completed_with_limits'
        if value in ('suitable_per_available', 'ok', 'evaluated'):
            return 'completed'
        if value in ('insufficient', 'awaiting_six_cadenced_readings'):
            return 'insufficient_data'
    return 'insufficient_data'


def _code(items: list[dict], code: str, reason: str, **extra: Any) -> None:
    if not any(item['code'] == code for item in items):
        items.append({'code': code, 'reason': reason, **extra})


def _summary_state(states: list[str], *, hard_block: bool, issues: list) -> str:
    if hard_block or 'blocked' in states:
        return 'blocked'
    if 'failed' in states or 'insufficient_data' in states or 'completed_with_limits' in states or issues:
        return 'completed_with_limits'
    return 'completed'


def _base(interface: str) -> dict:
    return {
        'schema_version': 'm08.preview.1',
        'engine': interface,
        'decision_type': 'read_only_advisory',
        'component_trace': [],
        'issues': [],
        'missing': [],
        'conflicts': [],
        'required_reviews': [],
        'conflict_detection_status': 'structural_safety_only_agronomic_conflicts_not_validated',
        'precedence': ['unsafe_or_unverified_hard_guard', 'dependency_block',
                       'missing_evidence', 'advisory'],
        'safety': {
            'planting_authorized': False,
            'physical_command_authorized': False,
            'simulation_command_authorized': False,
            'automatic_actuation': False,
            'decision_persisted': False,
        },
    }


def reconcile_workflow_v1(result: dict, m04_summary: dict) -> dict:
    """Reconcile an already-executed V1 workflow, never touching original data.

    V1 greenhouse climate remains UNscoped; this output does NOT upgrade it to
    a safe multi-farm device path. The M04 summary is treated as evidence, not
    authorization. This preview never updates existing decision_summary.
    """
    if not isinstance(result, dict) or not isinstance(m04_summary, dict):
        raise ValueError('Invalid workflow reconciliation inputs')
    env = result.get('environment')
    scenario = result.get('scenario')
    if env not in ('open_field', 'greenhouse') or scenario not in (
        'recommend_crop', 'plant_selected_crop', 'monitor_existing_crop'
    ):
        raise ValueError('Unknown workflow environment or scenario')
    out = _base('gate04_m08_v1_workflow_read_only_policy')
    out['scenario_id'] = result.get('scenario_id')
    out['environment'] = env
    out['scenario'] = scenario
    out['scope_mode'] = 'legacy_v1_unscoped'
    out['source_engine'] = m04_summary.get('engine')
    originals = m04_summary.get('component_trace')
    if not isinstance(originals, list):
        raise ValueError('M04 trace missing')
    names = ('external_weather', 'rule1', 'rule2', 'climate_model', 'rule3',
             'rule4', 'disease_model', 'rule5')
    trace = {item.get('component'): item for item in originals if isinstance(item, dict)}
    if set(trace) != set(names) or len(originals) != len(names):
        raise ValueError('M04 trace must include the eight unique components')
    for name in names:
        row = trace[name]
        out['component_trace'].append({
            'component': name,
            'status': _normalize(row.get('status')),
            'source_status': str(row.get('source_status', 'unknown')),
            'execution': ('skipped' if _normalize(row.get('status')) == 'skipped' else 'observed'),
        })
    states = {item['component']: item['status'] for item in out['component_trace']}
    issues, conflicts, reviews = out['issues'], out['conflicts'], out['required_reviews']
    for item in m04_summary.get('issues', []):
        if isinstance(item, dict) and isinstance(item.get('code'), str):
            _code(issues, item['code'], str(item.get('reason', 'M04 flagged this evidence')))
    weather = _dict(result.get('weather_context'))
    if weather.get('status') not in ('completed', 'provided_unverified'):
        _code(reviews, 'verify_external_weather', 'Weather is unavailable or not verified for an agronomic conclusion')
        out['missing'].append('usable_external_weather')
    elif weather.get('status') == 'provided_unverified':
        _code(reviews, 'validate_supplied_weather', 'Caller-supplied weather is not independent provider evidence')
    if scenario != 'monitor_existing_crop':
        for name in ('climate_model', 'rule3', 'rule4', 'disease_model', 'rule5'):
            if states[name] != 'skipped':
                _code(conflicts, 'preplant_monitoring_branch_' + name,
                      'Monitoring or device-control branch reported during pre-planting')
        if states['rule1'] in ('insufficient_data', 'blocked', 'failed'):
            _code(reviews, 'review_soil_before_suitability', 'Soil evidence is incomplete; do not authorize planting')
        if states['rule2'] in ('insufficient_data', 'blocked', 'failed'):
            _code(reviews, 'review_crop_suitability', 'Crop suitability assessment incomplete')
        clearance = _dict(result.get('planting_clearance'))
        if clearance.get('authorized') is True:
            _code(conflicts, 'unvalidated_planting_authorization',
                  'Existing workflow output claims planting authorization outside M08 validation scope')
        _code(issues, 'crop_weather_score_not_calibrated',
              'Rule2 has no validated combined soil/weather crop score')
        out['safety']['original_planting_authorization_claim'] = clearance.get('authorized') is True
    else:
        if states['rule2'] != 'skipped':
            _code(conflicts, 'rule2_in_existing_crop', 'Pre-planting Rule2 reported during monitoring')
        if env == 'open_field':
            for name in ('climate_model', 'rule3', 'rule4'):
                if states[name] != 'skipped':
                    _code(conflicts, 'greenhouse_branch_in_open_field_' + name,
                          'Greenhouse-only control component appeared in open_field monitoring')
        else:
            if _dict(result.get('environment_monitoring')).get('status') == 'completed':
                _code(issues, 'legacy_unscoped_climate',
                      'V1 greenhouse cycle uses shared unscoped buffer; not safe for multi-farm control')
                _code(reviews, 'migrate_to_scoped_v2', 'Use scoped V2 for plot/device/session-isolated climate evidence')
        if states['rule4'] in ('blocked', 'insufficient_data'):
            _code(reviews, 'irrigation_guard_review', 'No validated irrigation permission can be inferred')
        if _dict(result.get('disease_environment_advisory')).get('advisory_review_only') is True or (
            _dict(result.get('disease_environment_advisory')).get('status') == 'advisory_review_only'
        ):
            _code(reviews, 'independent_environment_review',
                  'Rule5 requests independent environmental review, not a climate diagnosis or device command')
            if states['rule3'] != 'completed':
                _code(issues, 'environment_review_evidence_missing',
                      'Independent environment review not completed in the same validated scope')
    irrigation = _dict(_dict(_dict(result.get('environment_monitoring')).get('decisions')).get('results')).get('rule4')
    if isinstance(irrigation, dict):
        details = _dict(irrigation.get('details'))
        if details.get('decision') in _BLOCKED_DECISIONS:
            _code(issues, 'rule4_hard_guard', 'Rule4 irrigation guard takes precedence over advisory findings')
            out['missing'].append('irrigation_safety_clearance')
    elif states['rule4'] == 'blocked':
        out['missing'].append('irrigation_safety_clearance')
    safety = _dict(result.get('safety'))
    if any(safety.get(k) is True for k in _HARD_UNSAFE_FLAGS):
        _code(conflicts, 'unexpected_physical_execution',
              'Original workflow reports physical activity outside software-only scope')
    disease_details = _dict(_dict(_dict(result.get('disease_monitoring')).get('rule_5')).get('details'))
    if disease_details.get('automatic_treatment') is True or disease_details.get('pesticide_use_authorized') is True:
        _code(conflicts, 'unsafe_disease_control_claim', 'Rule5 returned an unsafe automatic treatment/authorization claim')
    rule4_guard = any(x['code'] == 'rule4_hard_guard' for x in issues)
    out['summary_status'] = _summary_state(list(states.values()),
        hard_block=bool(conflicts) or rule4_guard, issues=issues + reviews)
    out['missing'] = sorted(set(out['missing']))
    out['safety']['original_physical_activity_claim'] = any(safety.get(k) is True for k in _HARD_UNSAFE_FLAGS)
    out['weather_scored'] = False
    out['scoped_climate_isolation_claimed'] = False
    return out


def reconcile_scoped_m07(m07: dict) -> dict:
    """Reconcile SAME scope and SAME six-frame snapshot from the M07 preview.

    Never calls a model, Rule3, Rule4, data-store or adapter itself. Fail-closed
    if downstream results do not preserve the M07 scope/snapshot identity.
    """
    if not isinstance(m07, dict) or m07.get('interface') != 'development_scoped_rule3_rule4_coordination_preview_v2':
        raise ValueError('Expected M07 coordination preview output')
    scope = _dict(m07.get('scope'))
    climate = _dict(m07.get('climate'))
    if any(not isinstance(scope.get(k), str) or not scope[k] for k in _SCOPE_FIELDS):
        raise ValueError('Missing five-part scope')
    if climate.get('scope') != scope:
        raise ValueError('Climate/snapshot scope mismatch')
    sequence = m07.get('scope_snapshot_sequence')
    if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 0 or climate.get('last_sequence') != sequence:
        raise ValueError('Climate/snapshot sequence mismatch')
    if m07.get('readings_used') != 6 or climate.get('readings_used') != 6:
        raise ValueError('Unexpected climate window size')
    if m07.get('legacy_v1_cycle_used') is not False:
        raise ValueError('Scoped preview cannot consume legacy V1 buffer')
    if any(m07.get(key) is not False for key in (
        'physical_command_sent', 'simulation_command_sent', 'irrigation_state_persisted', 'persistent_storage'
    )):
        raise ValueError('M07 preview reports forbidden action or persistence')
    summary = _dict(m07.get('decision_summary'))
    if summary.get('physical_command_authorized') is not False or summary.get('simulation_command_authorized') is not False:
        raise ValueError('M07 preview reports authorization')
    rule3 = _dict(m07.get('rule3'))
    rule4 = m07.get('rule4')
    if not rule3 or rule4 is not None and not isinstance(rule4, dict):
        raise ValueError('Invalid Rule3/Rule4 result')
    if (m07.get('rule4_evaluated') is True) != (rule4 is not None):
        raise ValueError('Rule4 evaluation mismatch')
    # M07 scrubs device-command structures. Enforce that boundary again here
    # rather than accidentally forwarding a novel actuator key in the full
    # source_coordination object returned by the M08 development endpoint.
    forbidden = {'pump_on', 'irrigating_next', 'commands', 'command',
                 'execute', 'actuators', 'automatic_actuation'}
    for component in (rule3, rule4 or {}):
        details = _dict(component.get('details'))
        if set(details).intersection(forbidden):
            raise ValueError('Executable fields reached read-only M08 policy')
    out = _base('gate04_m08_scoped_coordination_policy_preview')
    out.update({
        'scope': dict(scope),
        'scope_snapshot_sequence': sequence,
        'readings_used': 6,
        'scope_mode': 'five_part_scoped_snapshot',
        'weather_source': 'not_fetched_in_scoped_preview',
        'agronomic_conflicts_evaluated': False,
        'model_inference_reused': True,
    })
    states = {'climate_model': 'completed', 'rule3': _normalize(rule3.get('status')),
              'rule4': _normalize(rule4.get('status')) if rule4 else 'skipped',
              'rule5': 'skipped'}
    # The known Rule3/4 advisory statuses are not inherently authorizations.
    for name in ('climate_model', 'rule3', 'rule4', 'rule5'):
        raw = (rule3 if name == 'rule3' else (rule4 or {}) if name == 'rule4' else {})
        out['component_trace'].append({
            'component': name,
            'status': states[name],
            'source_status': str(raw.get('status', 'not_requested' if name == 'rule5' or rule4 is None and name == 'rule4' else 'completed')),
            'execution': 'skipped' if states[name] == 'skipped' else 'observed',
        })
    issues, reviews = out['issues'], out['required_reviews']
    for name, raw in (('rule3', rule3), ('rule4', rule4 or {})):
        for item in raw.get('missing', []) if isinstance(raw.get('missing'), list) else []:
            if isinstance(item, str) and item:
                out['missing'].append(item)
                _code(reviews, f'{name}_missing_{item}', f'{name} is missing independent evidence: {item}')
    if states['rule3'] in ('insufficient_data', 'blocked', 'failed'):
        _code(issues, 'environment_assessment_incomplete', 'Rule3 environmental assessment is incomplete or blocked')
    hard_guard = False
    if rule4 is not None:
        details = _dict(rule4.get('details'))
        # A blocked_* decision is a hard guard EVEN when the Rule4 canonical
        # status is insufficient_data rather than blocked.
        if details.get('decision') in _BLOCKED_DECISIONS:
            hard_guard = True
            _code(issues, 'rule4_hard_guard',
                  'Unverified/missing irrigation safety thresholds override climate advisory')
            out['missing'].append('irrigation_safety_clearance')
        if states['rule4'] in ('blocked', 'insufficient_data', 'failed'):
            _code(reviews, 'irrigation_safety_review',
                  'Rule4 is not a verified irrigation authorization; review missing guards')
        if details.get('automatic_actuation') is True or details.get('pump_on') is True:
            raise ValueError('Executable irrigation output reached read-only M08 policy')
    out['missing'] = sorted(set(out['missing']))
    out['summary_status'] = _summary_state(list(states.values()), hard_block=hard_guard,
                                            issues=issues + reviews)
    out['safety']['physical_command_reported'] = False
    out['safety']['simulation_command_reported'] = False
    out['safety']['irrigation_state_persisted'] = False
    return out
