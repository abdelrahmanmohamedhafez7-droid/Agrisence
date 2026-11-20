"""M10D: strictly read-only projection of a scoped NO-OP event's lifecycle.

It validates the current 6-frame sensor snapshot and reconciles that with a
previously prepared M10B no-op ACK. No decisions, persistence, model inference,
external simulator, irrigation clearance, telemetry logging, or actuator work.
A completed ACK is not a validated agronomic simulation result.
"""
from __future__ import annotations

import re
from typing import Any

from services.scoped_history_m10a import snapshot_metadata, validate_scope

_SCOPE = ('farm_id', 'plot_id', 'crop_id', 'device_id', 'session_id')
_EVENT = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_VALID_STATES = frozenset({'prepared', 'noop_acknowledged', 'noop_rejected'})
_SHA = re.compile(r'^[a-f0-9]{64}$')


class LifecycleRejected(ValueError):
    def __init__(self, code: str, http_status: int = 422):
        self.code = code
        self.http_status = http_status
        super().__init__(code)


def project_lifecycle(*, scope: dict, event_id: str,
                      readings: list[dict], sequence: int,
                      ack_record: dict[str, Any] | None) -> dict[str, Any]:
    """Project only current scope/snapshot and M10B record, without side effects.

    Missing/expired M10B event is explicitly unobserved, *not* acknowledged.
    Mismatch of a valid old ACK with a new snapshot is 'superseded'; the old ACK
    never gets reinterpreted as approval for new readings.
    """
    try:
        clean_scope = validate_scope(scope)
        meta = snapshot_metadata(readings, sequence)
    except (ValueError, TypeError, KeyError) as exc:
        raise LifecycleRejected('m10d_invalid_scoped_snapshot', 409) from exc
    if not isinstance(event_id, str) or not _EVENT.fullmatch(event_id):
        raise LifecycleRejected('m10d_invalid_event_id')
    phase = 'no_event_or_expired'
    ack_state = 'not_available'
    ack_matches_current = False
    if ack_record is not None:
        if not isinstance(ack_record, dict):
            raise LifecycleRejected('m10d_invalid_ack_record', 409)
        if (ack_record.get('interface') != 'm10b_scoped_noop_simulation_ack_preview'
                or ack_record.get('scope') != clean_scope
                or ack_record.get('event_id') != event_id
                or ack_record.get('state') not in _VALID_STATES
                or ack_record.get('readings_used') != 6
                or type(ack_record.get('snapshot_sequence')) is not int
                or ack_record.get('snapshot_sequence') < 0
                or not isinstance(ack_record.get('snapshot_sha256'), str)
                or not _SHA.fullmatch(ack_record['snapshot_sha256'])):
            raise LifecycleRejected('m10d_ack_identity_or_shape_mismatch', 409)
        if (ack_record.get('no_op_only') is not True
                or any(ack_record.get(field) is not False for field in
                       ('simulator_executed','physical_command_sent',
                        'simulation_command_sent','irrigation_authorized',
                        'lifecycle_state_persisted','raw_readings_persisted',
                        'model_inference_performed','external_simulator_ack_verified'))):
            raise LifecycleRejected('m10d_ack_not_safe_noop', 409)
        ack_state = ack_record['state']
        ack_matches_current = (ack_record['snapshot_sequence'] == sequence
                               and ack_record['snapshot_sha256'] == meta['snapshot_sha256'])
        if not ack_matches_current:
            phase = 'snapshot_superseded'
        else:
            phase = {'prepared': 'awaiting_noop_ack',
                     'noop_acknowledged': 'noop_observed',
                     'noop_rejected': 'noop_rejected'}[ack_state]
    return {
        'interface': 'm10d_scoped_lifecycle_projection_preview',
        'scope': clean_scope, 'event_id': event_id,
        'snapshot_sequence': sequence,
        'snapshot_sha256': meta['snapshot_sha256'],
        'readings_used': 6,
        'lifecycle_phase': phase, 'ack_state': ack_state,
        'ack_matches_current_snapshot': ack_matches_current,
        'no_op_observation_only': True,
        'historical_checkpoint_status': 'not_queried',
        'decision_history_status': 'not_recorded',
        'agronomic_decision': 'not_evaluated',
        'real_simulator_executed': False,
        'external_simulator_feedback_verified': False,
        'physical_command_sent': False,
        'simulation_command_sent': False,
        'irrigation_authorized': False,
        'lifecycle_state_persisted': False,
        'raw_readings_persisted': False,
        'model_inference_performed': False,
    }
