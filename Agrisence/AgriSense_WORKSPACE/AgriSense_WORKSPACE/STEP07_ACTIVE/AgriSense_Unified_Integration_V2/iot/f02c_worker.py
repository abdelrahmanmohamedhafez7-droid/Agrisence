"""F02-C standalone status projection worker.

A plain one-shot process. It does not import the API, requires no Flutter client,
Swagger, or HTTP request, and holds no in-memory service state that a restart would
lose. Scheduling is external (cron, systemd timer, or ``--interval``); this module
supplies no general scheduler.

    python -m iot.f02c_worker --root <sandbox> --environment <env> --synthetic-policy

Policy selection is explicit. There is no default: omitting the policy yields the
approved non-permissive status rather than silently activating fixture thresholds.
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
import time
import uuid
from datetime import datetime, timezone

from iot.f02_b1_preflight import SnapshotRejected, _private_sandbox
from iot.f02_database import DB_NAME, ProvisioningError, _readonly
from iot.f02_managed_database import ManagedSimulation
from iot.f02c_contracts import (
    SYNTHETIC_TEST_POLICY, FreshnessPolicy, canonical_instant, parse_instant,
    project_freshness, project_liveness,
)
from iot.f02c_repository import (
    advance_clock_high_water, channel_subjects, eligible_node_liveness_evidence,
    measurement_candidates, node_authority, read_clock_high_water, withdraw_absent_subjects,
    write_claim, write_cycle, write_freshness, write_liveness,
)
import iot.f02c_schema as ext

PRECONDITION_EXTENSION_ABSENT = (
    'PRECONDITION_NOT_MET: F02-C projection extension is not installed; '
    'install it inside the managed lease first')

# The only clock seam. Tests substitute this; the CLI deliberately has no
# evaluation-instant parameter, so an operator cannot dictate "now".
_CLOCK = lambda: datetime.now(timezone.utc)  # noqa: E731

_MIN_INTERVAL_SECONDS = 0.05
_MAX_CYCLES = 1_000_000


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def validate_schedule(*, interval: float | None, max_cycles: int | None) -> None:
    """C03: refuse a zero, negative, non-finite or unbounded schedule.

    A zero or negative interval is a busy loop; NaN/inf defeat every comparison. Both
    are refused before any cycle runs.
    """
    if interval is not None:
        if not isinstance(interval, (int, float)) or isinstance(interval, bool):
            raise ValueError('interval must be numeric')
        if not math.isfinite(float(interval)):
            raise ValueError('interval must be finite')
        if interval < _MIN_INTERVAL_SECONDS:
            raise ValueError(
                f'interval must be >= {_MIN_INTERVAL_SECONDS}s to avoid a busy loop')
        if interval > 86400:
            raise ValueError('interval must be <= 86400s')
    if max_cycles is not None:
        if type(max_cycles) is not int or max_cycles < 1:
            raise ValueError('max_cycles must be a positive integer')
        if max_cycles > _MAX_CYCLES:
            raise ValueError(f'max_cycles must be <= {_MAX_CYCLES}')


def _precondition(root, environment: str) -> str | None:
    """Check the extension on a read-only snapshot before taking the lease.

    A predictable refusal must never be raised *inside* ``ManagedSimulation``: the
    lease treats any exception during the context as uncertain ownership and refuses
    to publish afterwards, which would wedge a healthy sandbox.

    The snapshot is a read-only admissibility pre-check only. Authoritative
    validation still runs on the owned connection inside the lease.
    """
    from pathlib import Path
    sandbox = Path(root)
    try:
        _private_sandbox(sandbox)
        conn = _readonly(sandbox / DB_NAME)
    except (ProvisioningError, SnapshotRejected) as exc:
        return f'OWNERSHIP: {exc}'
    except sqlite3.OperationalError as exc:
        # G02: an unavailable database is a reported refusal, on stdout and with a
        # nonzero exit, never an uncaught traceback, and never a reason to create a
        # second database.
        return f'DATABASE_UNAVAILABLE: {exc}'
    except OSError as exc:
        return f'OWNERSHIP: {exc.__class__.__name__}: {exc}'
    try:
        ext.validate_extension(conn, required=True)
    except ext.ExtensionError:
        return PRECONDITION_EXTENSION_ABSENT
    finally:
        conn.close()
    return None


def _resolve_policy(policy: FreshnessPolicy | None) -> FreshnessPolicy | None:
    """C03: no implicit policy. The caller must name one.

    Returning the caller's policy unchanged (or None) means an unapproved or absent
    policy flows into the projection and yields THRESHOLD_POLICY_UNAPPROVED, which is
    the approved non-permissive disposition.
    """
    return policy


def evaluate_once(*, root, environment: str,
                  policy: FreshnessPolicy | None = None) -> dict:
    """One complete cycle inside one managed transaction.

    Nothing is written when the lease is unavailable, so a refusal can never
    half-update the projection.
    """
    policy = _resolve_policy(policy)
    cycle_id = uuid.uuid4().hex
    started = _iso(_CLOCK())
    now = canonical_instant(started)
    summary = {'cycle_id': cycle_id, 'environment': environment,
               'outcome': 'completed', 'nodes': 0, 'channels': 0,
               'clock_regressed': False,
               'policy_id': policy.policy_id if policy else None,
               'policy_version': policy.version if policy else None}

    refusal = _precondition(root, environment)
    if refusal is not None:
        summary.update(outcome='refused', reason=refusal)
        return summary

    try:
        # C05: require the accepted B2.3 history-validation authority at admission,
        # and take the connection only through the extension-admission gate. The
        # workload cannot write before admission is proven.
        with ManagedSimulation(root, environment=environment,
                               require_b23=True) as managed:
            conn = managed.extension_connection(require_extension=True)

            # One consistent snapshot: high-water read, evidence reads and writes.
            conn.execute('BEGIN IMMEDIATE')
            try:
                high_water = read_clock_high_water(conn)
                # D5: zero grace. Any backward move is an anomaly.
                regressed = high_water is not None and parse_instant(now) < parse_instant(high_water)
                if regressed:
                    summary['clock_regressed'] = True

                nodes = conn.execute(
                    "SELECT node_id FROM iot_node WHERE mode='simulation' AND "
                    "environment=? ORDER BY node_id", (environment,)).fetchall()

                for (node_id,) in nodes:
                    _evaluate_node(conn, environment=environment, node_id=node_id,
                                   policy=policy, now=now, regressed=regressed,
                                   summary=summary)

                write_cycle(conn, {
                    'cycle_id': cycle_id, 'environment': environment,
                    'started_at_utc': canonical_instant(started),
                    'finished_at_utc': canonical_instant(_iso(_CLOCK())),
                    'outcome': 'completed',
                    'reason_code': 'CLOCK_REGRESSION' if regressed else None,
                    'nodes_evaluated': summary['nodes'],
                    'channels_evaluated': summary['channels'],
                    'clock_regressed': 1 if regressed else 0,
                    'policy_id': policy.policy_id if policy else None,
                    'policy_version': policy.version if policy else None})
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
        summary.update(outcome='refused', reason=f'OWNERSHIP: {exc}')
    except Exception as exc:  # noqa: BLE001 - report, never hide
        summary.update(outcome='refused', reason=f'{exc.__class__.__name__}: {exc}')
    return summary


def _evaluate_node(conn, *, environment, node_id, policy, now, regressed, summary):
    """Evaluate one node. During clock regression nothing may improve."""
    authority = node_authority(conn, environment=environment, node_id=node_id)

    # C01: eligibility is per current chain, not per node.
    evidence = eligible_node_liveness_evidence(
        conn, environment=environment, node_id=node_id,
        authority=authority, stream='telemetry')
    if evidence is None:
        hb = eligible_node_liveness_evidence(
            conn, environment=environment, node_id=node_id,
            authority=authority, stream='heartbeat')
        if hb is not None and (evidence is None or parse_instant(
                hb['received_at_utc']) > parse_instant(evidence['received_at_utc'])):
            evidence = hb

    if regressed:
        # C03: explicit anomaly disposition. The regressed instant is not
        # substituted for "now"; the durable boundary is preserved and the subject
        # reports an explicit UNKNOWN until trusted time is consistent again.
        verdict_state, verdict_reason = 'UNKNOWN', 'CLOCK_REGRESSION'
    else:
        verdict = project_liveness(
            policy=policy,
            last_accepted_receipt_at_utc=evidence['received_at_utc'] if evidence else None,
            authority_active=authority.eligible_for_evidence,
            now=now)
        verdict_state, verdict_reason = verdict.state, verdict.reason

    write_liveness(conn, {
        'mode': 'simulation', 'environment': environment, 'node_id': node_id,
        'tenant_id': authority.tenant_id,
        'liveness': verdict_state, 'reason_code': verdict_reason,
        'last_accepted_receipt_at_utc': evidence['received_at_utc'] if evidence else None,
        'last_accepted_event_id': evidence['event_id'] if evidence else None,
        'session_id': authority.session_id,
        'boot_id': authority.boot_id,
        'binding_revision': authority.binding_revision,
        'policy_id': policy.policy_id if policy else 'none',
        'policy_version': policy.version if policy else 0,
        'evaluated_at_utc': now})
    summary['nodes'] += 1

    # Device claim: attributed to the originating session, never to a dead one.
    claim = conn.execute(
        "SELECT status, received_at_utc, boot_id, sequence "
        "FROM iot_heartbeat WHERE mode='simulation' AND environment=? AND node_id=? "
        "  AND boot_id=? AND binding_revision=?",
        (environment, node_id, authority.boot_id,
         authority.binding_revision)).fetchall() if authority.eligible_for_evidence else []
    if claim:
        latest = max(claim, key=lambda r: (parse_instant(r[1]), r[2], r[3]))
        write_claim(conn, {
            'mode': 'simulation', 'environment': environment, 'node_id': node_id,
            'claimed_value': latest[0], 'source_boot_id': latest[2],
            'source_sequence': latest[3], 'source_timestamp': None,
            'receipt_timestamp': latest[1],
            'session_id': authority.session_id,
            'credential_version': authority.credential_version})

    present: list[str] = []
    for subject in channel_subjects(conn, environment=environment, node_id=node_id):
        if subject.eligible:
            present.append(subject.channel_id)
        if regressed:
            continue
        candidates = measurement_candidates(
            conn, environment=environment, node_id=node_id,
            channel_id=subject.channel_id,
            binding_revision=subject.binding_revision,
            authority=authority, subject=subject)
        fresh = project_freshness(
            policy=policy, candidates=candidates,
            authority_active=authority.eligible_for_evidence and subject.eligible,
            now=now)
        sel, known, attempt = fresh.selected, fresh.last_known, fresh.latest_attempt
        write_freshness(conn, {
            'mode': 'simulation', 'environment': environment, 'node_id': node_id,
            'channel_id': subject.channel_id, 'tenant_id': subject.tenant_id,
            'farm_key': subject.farm_key, 'plot_key': subject.plot_key,
            'measurement_type': subject.measurement_type,
            'freshness': fresh.state, 'reason_code': fresh.reason,
            'selected_boot_id': sel.boot_id if sel else None,
            'selected_sequence': sel.sequence if sel else None,
            'selected_event_id': sel.event_id if sel else None,
            'selected_received_at_utc': sel.received_at_utc if sel else None,
            'selected_observed_at_utc': sel.observed_at_utc if sel else None,
            'selected_normalized_value': sel.normalized_value if sel else None,
            'selected_normalized_unit': sel.normalized_unit if sel else None,
            'selected_binding_revision': sel.binding_revision if sel else None,
            'selected_event_identity':
                (f"{sel.boot_id}/telemetry/{sel.sequence}" if sel else None),
            'selected_quality': sel.quality if sel else None,
            'selected_verification_status': sel.verification_status if sel else None,
            'selected_profile_id': sel.calibration_profile_id if sel else None,
            'selected_profile_version':
                sel.calibration_profile_version if sel else None,
            'current_available': 1 if fresh.current_available else 0,
            'last_known_observed_at_utc': known.observed_at_utc if known else None,
            'last_known_normalized_value': known.normalized_value if known else None,
            'last_known_normalized_unit': known.normalized_unit if known else None,
            'last_attempt_normalization': attempt.normalization_status if attempt else None,
            'last_attempt_received_at_utc': attempt.received_at_utc if attempt else None,
            'policy_id': policy.policy_id if policy else 'none',
            'policy_version': policy.version if policy else 0,
            'evaluated_at_utc': now})
        summary['channels'] += 1

    if not regressed:
        # A channel that left the current inventory must not keep presenting a
        # current value.
        withdraw_absent_subjects(conn, environment=environment, node_id=node_id,
                                 present_channels=present)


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
    parser.add_argument('--synthetic-policy', action='store_true',
                        help='explicitly select the labelled SYNTHETIC simulation '
                             'policy. Without it no numeric thresholds are active '
                             'and the projection reports THRESHOLD_POLICY_UNAPPROVED.')
    args = parser.parse_args(argv)

    try:
        validate_schedule(interval=args.interval, max_cycles=args.max_cycles)
    except ValueError as exc:
        print(json.dumps({'F02C_ERROR': f'invalid schedule: {exc}'}), flush=True)
        return 2

    # C03: explicit selection. The default is genuinely absence of policy.
    policy = SYNTHETIC_TEST_POLICY if args.synthetic_policy else None

    cycles = 0
    exit_code = 0
    try:
        while True:
            summary = evaluate_once(root=args.root,
                                    environment=args.environment,
                                    policy=policy)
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
