"""F02-C standalone status projection worker.

A plain one-shot process. It does not import the API, requires no Flutter client,
Swagger, or HTTP request, and holds no in-memory service state that a restart would
lose. Scheduling is external (cron, systemd timer, or ``--interval``); this module
supplies no general scheduler.

    python -m iot.f02c_worker --root <sandbox> --environment <env> [--interval N]

Ownership: every cycle enters an actual ``ManagedSimulation`` lease. A competing
process is never bypassed; the cycle refuses and the previous projection survives
untouched.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from datetime import datetime, timezone

from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02c_contracts import (
    SYNTHETIC_TEST_POLICY, FreshnessPolicy, canonical_instant, project_freshness,
    project_liveness,
)
from iot.f02c_repository import (
    advance_clock_high_water, channel_subjects, latest_accepted_receipt,
    latest_device_claim, measurement_candidates, node_authority,
    read_clock_high_water, write_claim, write_cycle, write_freshness,
    write_liveness,
)
import iot.f02c_schema as ext


# The only clock seam. Tests substitute this; the CLI deliberately has no
# evaluation-instant parameter, so an operator cannot dictate "now".
_CLOCK = lambda: datetime.now(timezone.utc)  # noqa: E731


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


# Bounded, non-disclosing refusal reason produced BEFORE ownership is taken.
PRECONDITION_EXTENSION_ABSENT = (
    'PRECONDITION_NOT_MET: F02-C projection extension is not installed; '
    'run the reviewed installer inside the managed lease first')


def _precondition(root, environment: str) -> str | None:
    """Check the extension on a read-only snapshot before taking the lease.

    This must happen *before* the lease, because ``ManagedSimulation`` treats any
    exception during the context as uncertain ownership and refuses to publish
    afterwards. A predictable, operator-fixable refusal must therefore never be
    raised inside the lease: doing so would wedge a perfectly healthy sandbox.

    The snapshot is immutable/read-only and is only an admissibility pre-check.
    The authoritative validation still runs on the owned connection inside the
    lease, so a stale snapshot can never authorise a write.
    """
    from pathlib import Path

    from iot.f02_b1_preflight import SnapshotRejected, _private_sandbox
    from iot.f02_database import DB_NAME, _readonly

    sandbox = Path(root)
    try:
        _private_sandbox(sandbox)
        conn = _readonly(sandbox / DB_NAME)
    except (ProvisioningError, SnapshotRejected) as exc:
        # Sandbox or lock ownership is unavailable right now. This includes the
        # case where another lease is active: its WAL sidecars make the sandbox
        # non-quiescent, so a snapshot must not be taken. The underlying message is
        # preserved verbatim so the diagnosis stays precise.
        return f'OWNERSHIP: {exc}'
    except OSError as exc:
        return f'OWNERSHIP: {exc.__class__.__name__}: {exc}'
    try:
        ext.validate_extension(conn, required=True)
    except ext.ExtensionError:
        return PRECONDITION_EXTENSION_ABSENT
    finally:
        conn.close()
    return None


def evaluate_once(*, root, environment: str,
                  policy: FreshnessPolicy | None = None) -> dict:
    """One complete cycle inside one managed transaction.

    Returns a bounded summary. Nothing is written when the lease is unavailable, so
    a refusal can never half-update the projection.
    """
    policy = SYNTHETIC_TEST_POLICY if policy is None else policy
    cycle_id = uuid.uuid4().hex

    refusal = _precondition(root, environment)
    if refusal is not None:
        return {'cycle_id': cycle_id, 'environment': environment,
                'outcome': 'refused', 'nodes': 0, 'channels': 0,
                'clock_regressed': False, 'policy_id': policy.policy_id,
                'policy_version': policy.version, 'reason': refusal}

    started = _iso(_CLOCK())
    now = canonical_instant(started)
    summary = {'cycle_id': cycle_id, 'environment': environment,
               'outcome': 'completed', 'nodes': 0, 'channels': 0,
               'clock_regressed': False, 'policy_id': policy.policy_id,
               'policy_version': policy.version}

    try:
        with ManagedSimulation(root, environment=environment) as managed:
            conn = managed._conn
            ext.validate_extension(conn, required=True)

            # One consistent snapshot: the high-water read, every evidence read and
            # every projection write share this single write transaction.
            conn.execute('BEGIN IMMEDIATE')
            try:
                high_water = read_clock_high_water(conn)
                # Approved D5 value: zero grace. Any backward move is anomalous.
                regressed = high_water is not None and now < high_water
                if regressed:
                    summary['clock_regressed'] = True
                    # A regressed clock may not improve any subject: evaluate
                    # against the durable boundary instead of the suspect instant.
                    effective_now = high_water
                else:
                    effective_now = now

                nodes = conn.execute(
                    "SELECT node_id FROM iot_node WHERE mode='simulation' AND "
                    "environment=? ORDER BY node_id", (environment,)).fetchall()

                for (node_id,) in nodes:
                    authority = node_authority(conn, environment=environment,
                                               node_id=node_id)
                    receipt = latest_accepted_receipt(conn, environment=environment,
                                                      node_id=node_id)
                    verdict = project_liveness(
                        policy=policy,
                        last_accepted_receipt_at_utc=receipt[0] if receipt else None,
                        authority_active=authority.active, now=effective_now)
                    write_liveness(conn, {
                        'mode': 'simulation', 'environment': environment,
                        'node_id': node_id, 'tenant_id': authority.tenant_id,
                        'liveness': verdict.state, 'reason_code': verdict.reason,
                        'last_accepted_receipt_at_utc': receipt[0] if receipt else None,
                        'last_accepted_event_id': receipt[1] if receipt else None,
                        'session_id': authority.session_id,
                        'boot_id': authority.boot_id,
                        'binding_revision': authority.binding_revision,
                        'policy_id': policy.policy_id,
                        'policy_version': policy.version,
                        'evaluated_at_utc': effective_now})
                    summary['nodes'] += 1

                    claim = latest_device_claim(conn, environment=environment,
                                                node_id=node_id)
                    if claim is not None and authority.active:
                        write_claim(conn, {
                            'mode': 'simulation', 'environment': environment,
                            'node_id': node_id, 'claim_kind': 'liveness',
                            'channel_id': None, 'claimed_value': claim[0],
                            'source_boot_id': claim[2], 'source_sequence': None,
                            'source_timestamp': None, 'receipt_timestamp': claim[1]})

                    for subject in channel_subjects(conn, environment=environment,
                                                    node_id=node_id):
                        candidates = measurement_candidates(
                            conn, environment=environment, node_id=node_id,
                            channel_id=subject.channel_id,
                            binding_revision=subject.binding_revision)
                        fresh = project_freshness(
                            policy=policy, candidates=candidates,
                            authority_active=authority.active
                            and subject.authority_active,
                            now=effective_now)
                        sel, known = fresh.selected, fresh.last_known
                        attempt = (max(candidates, key=_attempt_order)
                                   if candidates else None)
                        write_freshness(conn, {
                            'mode': 'simulation', 'environment': environment,
                            'node_id': node_id, 'channel_id': subject.channel_id,
                            'tenant_id': subject.tenant_id,
                            'farm_key': subject.farm_key,
                            'plot_key': subject.plot_key,
                            'measurement_type': subject.measurement_type,
                            'freshness': fresh.state, 'reason_code': fresh.reason,
                            'selected_boot_id': sel.boot_id if sel else None,
                            'selected_sequence': sel.sequence if sel else None,
                            'selected_event_id': (f'{sel.boot_id}:{sel.sequence}'
                                                  if sel else None),
                            'selected_received_at_utc':
                                sel.received_at_utc if sel else None,
                            'selected_observed_at_utc':
                                sel.observed_at_utc if sel else None,
                            'selected_normalized_value':
                                sel.normalized_value if sel else None,
                            'selected_normalized_unit':
                                sel.normalized_unit if sel else None,
                            'selected_binding_revision':
                                sel.binding_revision if sel else None,
                            'last_known_observed_at_utc':
                                known.observed_at_utc if known else None,
                            'last_known_normalized_value':
                                known.normalized_value if known else None,
                            'last_known_normalized_unit':
                                known.normalized_unit if known else None,
                            'last_attempt_normalization':
                                attempt.normalization_status if attempt else None,
                            'last_attempt_received_at_utc':
                                attempt.received_at_utc if attempt else None,
                            'policy_id': policy.policy_id,
                            'policy_version': policy.version,
                            'evaluated_at_utc': effective_now})
                        summary['channels'] += 1

                write_cycle(conn, {
                    'cycle_id': cycle_id, 'environment': environment,
                    'started_at_utc': canonical_instant(started),
                    'finished_at_utc': canonical_instant(_iso(_CLOCK())),
                    'outcome': 'completed',
                    'reason_code': 'CLOCK_REGRESSION' if regressed else None,
                    'nodes_evaluated': summary['nodes'],
                    'channels_evaluated': summary['channels'],
                    'clock_regressed': 1 if regressed else 0,
                    'policy_id': policy.policy_id,
                    'policy_version': policy.version})
                if not regressed:
                    advance_clock_high_water(conn, now)
                managed._commit()
            except BaseException:
                try:
                    managed._rollback()
                except BaseException:
                    pass
                raise
    except ProvisioningError as exc:
        # Lease unavailable or ownership uncertain: nothing written.
        summary['outcome'] = 'refused'
        summary['reason'] = f'OWNERSHIP: {exc}'
    except Exception as exc:  # noqa: BLE001 - report, never hide
        summary['outcome'] = 'refused'
        summary['reason'] = f'{exc.__class__.__name__}: {exc}'
    return summary


def _attempt_order(candidate):
    """Latest attempt, by parsed source then receipt instant."""
    from iot.f02c_contracts import parse_instant
    return (parse_instant(candidate.observed_at_utc)
            if candidate.observed_at_utc else _MIN,
            parse_instant(candidate.received_at_utc),
            candidate.sequence, candidate.boot_id)


_MIN = datetime.min.replace(tzinfo=timezone.utc)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog='f02c_worker',
        description='Standalone F02-C status projection worker '
                    '(isolated simulation; no HTTP, no API).')
    parser.add_argument('--root', required=True)
    parser.add_argument('--environment', required=True)
    parser.add_argument('--interval', type=float, default=None,
                        help='seconds between cycles; omit for a single cycle')
    parser.add_argument('--max-cycles', type=int, default=None)
    args = parser.parse_args(argv)

    cycles = 0
    exit_code = 0
    try:
        while True:
            summary = evaluate_once(root=args.root, environment=args.environment)
            cycles += 1
            print(json.dumps({'F02C_CYCLE': summary}, sort_keys=True), flush=True)
            if summary['outcome'] != 'completed':
                exit_code = 3
                break
            if args.interval is None:
                break
            if args.max_cycles is not None and cycles >= args.max_cycles:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
