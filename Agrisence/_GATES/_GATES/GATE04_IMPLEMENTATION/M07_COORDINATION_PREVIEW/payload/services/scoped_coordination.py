"""M07: simulation-only, read-only coordination of scoped Rule3 + Rule4.

This preview does NOT persist irrigation state, evaluate devices, authorize dosing,
or control simulators. Irrigation samples are caller-provided SIMULATION data;
never mistake them for measured hardware facts or for the six climate-model inputs.
"""
from __future__ import annotations

from datetime import datetime, timezone

from config.settings import BASE_DIR
from rules.common import Reading, RESULT_STATUSES
from rules.rule4_dynamic import greenhouse_irrigation_decision
from services.scoped_climate import ScopedClimateError
from services.scoped_readings import ScopeKey, ScopedReadingStore
from services.scoped_rule3 import review_scoped_environment

_FORBIDDEN_KEYS = frozenset({
    'pump_on', 'irrigating_next', 'commands', 'actuators', 'command',
    'dose_command', 'automatic_control_enabled', 'automatic_actuation',
    'execute', 'controller_executed', 'pump_command_sent',
})


def _advisory_rule4(result: dict) -> dict:
    if result.get('status') not in RESULT_STATUSES:
        raise ScopedClimateError(503, 'invalid_rule4_result', 'Rule 4 returned an unknown status')
    details = result.get('details')
    if not isinstance(details, dict):
        raise ScopedClimateError(503, 'invalid_rule4_result', 'Rule 4 details invalid')
    # Fail closed: a later rule implementation cannot accidentally publish
    # executable commands through the preview endpoint.
    if details.get('pump_on') is True or details.get('automatic_actuation') is True:
        raise ScopedClimateError(503, 'unsafe_rule4_output', 'An unsafe irrigation action was blocked')
    for item in details.get('commands', []):
        if not isinstance(item, dict) or item.get('executable') is not False:
            raise ScopedClimateError(503, 'unsafe_rule4_output', 'An unsafe irrigation command was blocked')
    return {
        'rule': result['rule'], 'status': result['status'],
        'reasons': result.get('reasons', []), 'missing': result.get('missing', []),
        'references': result.get('references', []),
        'details': {k: v for k, v in details.items() if k not in _FORBIDDEN_KEYS},
        'data_sources': result.get('data_sources', []),
        'mode': 'simulation_only_read_only_preview',
    }


def coordinate_scoped_preview(
    store: ScopedReadingStore, scope: ScopeKey, *, stage: str,
    local_datetime: datetime, irrigation: dict | None = None,
) -> dict:
    env = review_scoped_environment(store, scope, stage=stage,
                                    local_datetime=local_datetime)
    rule4 = None
    if irrigation is not None:
        if irrigation['scope'] != scope.as_dict():
            raise ScopedClimateError(422, 'irrigation_scope_mismatch',
                                     'Irrigation observations must declare the exact same five-part scope')
        if irrigation['source'] != 'simulation':
            raise ScopedClimateError(422, 'irrigation_source_not_simulation',
                                     'Only simulation-sourced irrigation observations are accepted')
        now = datetime.now(timezone.utc)
        sample_ts = irrigation['moisture']['timestamp']
        tank_ts = irrigation['tank']['timestamp']
        snapshot_ts = datetime.fromisoformat(env['climate']['latest_reading_timestamp'])
        # An external observation cannot be silently paired with a different
        # time frame; Rule4 also validates its own per-reading freshness.
        if any(abs((ts.astimezone(timezone.utc) - snapshot_ts).total_seconds()) > 600
               or (now - ts.astimezone(timezone.utc)).total_seconds() < -30
               or (now - ts.astimezone(timezone.utc)).total_seconds() > 600
               for ts in (sample_ts, tank_ts)):
            raise ScopedClimateError(409, 'irrigation_observation_out_of_window',
                                     'Irrigation observations must be fresh and aligned to scoped climate window')
        try:
            moisture = Reading(value=irrigation['moisture']['value'], unit='%VWC',
                               timestamp=sample_ts, method=irrigation['method'],
                               quality='ok', source='caller_supplied_simulation')
            water_level = Reading(value=irrigation['tank']['value'], unit='%',
                                  timestamp=tank_ts, quality='ok',
                                  source='caller_supplied_simulation')
            raw = greenhouse_irrigation_decision(
                crop=scope.crop_id, stage=stage,
                medium=irrigation['medium'], method=irrigation['method'],
                moisture=moisture, water_level=water_level,
                dose=irrigation['dose'], state=irrigation['state'],
                tank_unit='%', now=now,
                profile_file=BASE_DIR / 'config' / 'profiles_dynamic_draft.json',
            ).to_dict()
            rule4 = _advisory_rule4(raw)
        except ScopedClimateError:
            raise
        except Exception as exc:
            raise ScopedClimateError(503, 'rule4_review_unavailable',
                                     'Read-only irrigation preview could not be completed') from exc

    rule3 = env['rule3']
    missing = sorted(set(rule3.get('missing', []) + (rule4.get('missing', []) if rule4 else [])))
    trace = [
        {'component': 'climate_model', 'status': 'completed'},
        {'component': 'rule3', 'status': rule3['status']},
        {'component': 'rule4', 'status': rule4['status'] if rule4 else 'not_requested'},
        {'component': 'rule5', 'status': 'not_requested'},
    ]
    # This is a read-only trace, NOT final agronomic conflict-resolution.
    result = {
        'status': 'completed_with_limits' if missing else 'completed',
        'interface': 'development_scoped_rule3_rule4_coordination_preview_v2',
        'scope': scope.as_dict(),
        'scope_snapshot_sequence': env['scope_snapshot_sequence'],
        'readings_used': env['readings_used'],
        'climate': env['climate'], 'rule3': rule3,
        'rule4': rule4,
        'decision_summary': {
            'engine': 'm07_scoped_read_only_coordination_preview',
            'component_trace': trace,
            'missing': missing,
            'conflicts': [],
            'conflict_detection_status': 'not_implemented',
            'physical_command_authorized': False,
            'simulation_command_authorized': False,
            'automatic_actuation': False,
            'decision_persisted': False,
            'irrigation_preview_basis': 'explicit_caller_supplied_simulation_only' if rule4 else 'not_requested',
        },
        'rule3_evaluated': True,
        'rule4_evaluated': rule4 is not None,
        'irrigation_state_persisted': False,
        'legacy_v1_cycle_used': False,
        'simulation_command_sent': False,
        'physical_command_sent': False,
        'persistent_storage': False,
        'source_notes': [
            'Rule3 uses the same scoped six-row climate snapshot',
            'Rule4 receives separate caller-supplied simulation observations; it does not consume Rule3 outputs',
            'Rule4 moisture threshold must be verified in crop profiles or the result is blocked',
            'No effect on the shared legacy v1 buffer, simulation engine, real devices or irrigation state',
            'Agronomic conflict detection and actuation remain outside this preview',
        ],
    }
    return result
