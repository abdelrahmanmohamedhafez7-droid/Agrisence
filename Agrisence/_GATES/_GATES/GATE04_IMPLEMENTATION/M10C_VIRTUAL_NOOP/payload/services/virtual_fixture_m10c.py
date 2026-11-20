"""M10C: in-process *NO-OP* virtual fixture; no crop or irrigation simulation.

For development verification only, this executes a deterministic local synthetic
observation step and records an M10B no-op ACK against the SAME live snapshot.
It is not an external irrigation simulator, actuator driver, or farm forecast.
"""
from __future__ import annotations

import hashlib
from typing import Callable

from services.simulation_ack_m10b import AckRejected, NoopAckRegistry


def _receipt(prepared: dict) -> str:
    """Non-secret, deterministic provenance digest without disclosing ACK token."""
    msg = '|'.join(('m10c_virtual_noop_v1', prepared['event_id'],
                    prepared['snapshot_sha256'], str(prepared['snapshot_sequence']),
                    *(prepared['scope'][x] for x in ('farm_id','plot_id','crop_id','device_id','session_id'))))
    return hashlib.sha256(msg.encode('utf-8')).hexdigest()


def execute_local_noop(*, registry: NoopAckRegistry, scope: dict, event_id: str,
                       readings: list[dict], sequence: int,
                       live_snapshot: Callable[[], tuple[list[dict], int] | None]) -> dict:
    """Prepare -> execute metadata-only local fixture -> correlate live M10B ACK.

    Re-reads the live snapshot immediately before acknowledgement. M10B enforces
    SHA and sequence against current readings, even after a competing ingestion.
    On a stale/absent snapshot, acknowledgement is rejected (fail-closed).
    """
    prepared = registry.prepare(scope, event_id, readings, sequence)
    if prepared['state'] not in ('prepared', 'noop_acknowledged'):
        raise AckRejected('m10c_event_already_rejected', 409)
    # This is the ENTIRE virtual fixture: a deterministic no-op observation.
    # No agronomic dynamics, no pumps, no simulated fluid or device commands.
    trace = _receipt(prepared)
    current = live_snapshot()
    if current is None or not isinstance(current, tuple) or len(current) != 2:
        raise AckRejected('m10c_live_snapshot_unavailable', 409)
    rows, live_sequence = current
    observed = registry.acknowledge(
        scope, event_id, sequence=prepared['snapshot_sequence'],
        sha256=prepared['snapshot_sha256'], receipt_token=prepared['receipt_token'],
        outcome='noop_acknowledged', source='local_simulator_fixture',
        readings=rows, current_sequence=live_sequence)
    if observed['state'] != 'noop_acknowledged':
        raise AckRejected('m10c_ack_failed_closed', 409)
    return {
        'interface': 'm10c_local_virtual_noop_fixture_preview',
        'fixture_mode': 'deterministic_metadata_noop',
        'fixture_executed_in_process': True,
        'external_simulator_executed': False,
        'execution_trace_sha256': trace,
        'scope': dict(observed['scope']),
        'event_id': observed['event_id'],
        'snapshot_sequence': observed['snapshot_sequence'],
        'snapshot_sha256': observed['snapshot_sha256'],
        'readings_used': observed['readings_used'],
        'ack': observed,
        'physical_command_sent': False,
        'simulation_command_sent': False,
        'irrigation_authorized': False,
        'agronomic_outcome_computed': False,
        'raw_readings_persisted': False,
        'state_persisted': False,
        'model_inference_performed': False,
    }
