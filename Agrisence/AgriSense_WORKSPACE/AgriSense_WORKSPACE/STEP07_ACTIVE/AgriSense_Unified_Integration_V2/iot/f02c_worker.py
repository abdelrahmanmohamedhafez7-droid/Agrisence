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
    PolicyError,
    verify_policy_identity_durable,
    SYNTHETIC_TEST_POLICY, FreshnessPolicy, canonical_instant, parse_instant,
    project_freshness, project_liveness,
)
from iot.f02c_repository import (
    advance_clock_high_water, channel_subjects, eligible_node_liveness_evidence,
    select_liveness_evidence, withdraw_channel,
    measurement_candidates, node_authority, read_clock_high_water, withdraw_absent_subjects,
    write_claim, write_cycle, write_freshness, write_liveness,
)
import iot.f02c_schema as ext

# R05 test seam. When set to a durable constraint name, the worker installs a
# deferred foreign key against it inside its own projection transaction, so the
# statements succeed and SQLite itself refuses the COMMIT. This exercises the real
# ``managed._commit()`` path rather than a stand-in table pair. It is only ever set
# by a test; the CLI has no way to arm it.
_COMMIT_REFUSAL_PROBE: str | None = None


def _arm_commit_refusal(parent_table: str) -> None:
    global _COMMIT_REFUSAL_PROBE
    _COMMIT_REFUSAL_PROBE = parent_table


def _disarm_commit_refusal() -> None:
    global _COMMIT_REFUSAL_PROBE
    _COMMIT_REFUSAL_PROBE = None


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

    Returning ``None`` means an absent policy flows into the projection and yields
    THRESHOLD_POLICY_UNAPPROVED, which is the approved non-permissive disposition.

    R3/D: a policy that *is* named must also prove that its effective configuration
    matches its immutable identity. Computing a digest and never consulting it would
    leave different threshold sets attributed to the same identity; the worker refuses
    such a policy here, before any projection is written.
    """
    if policy is None:
        return None
    policy.require_registered_identity()
    return policy


def _durable_identity_refusal(root, environment: str, policy) -> str | None:
    """Return a bounded refusal reason, or ``None`` when the identity is durable.

    Uses its own lease so the cycle's transaction is untouched either way.

    F02-C CP02-R5/A02. The previous version let ``PolicyError`` propagate out of the
    ``with`` block and caught it outside. That reads correctly and is wrong: the
    managed lease's ``__exit__`` distinguishes "closed normally" from "closed because
    something escaped", and only publishes the runtime record back to ``clean`` in the
    first case. An escaping ``PolicyError`` -- the ordinary, expected outcome of
    verifying a policy that conflicts with the durable registry -- therefore left the
    record at ``state='active'``. The very next valid worker, with a perfectly good
    policy, was refused with::

        OWNERSHIP: runtime ownership interrupted or malformed

    A separate lease was necessary but not sufficient. The lease must also *close
    cleanly*, which means the expected refusal has to be caught while still inside it.
    Ownership uncertainty from commits, connections or the closing fingerprint checks
    is deliberately NOT caught here: those are genuine uncertainty and must stay
    fail-closed, so ``ProvisioningError`` raised by ``__exit__`` itself still propagates.
    """
    try:
        with ManagedSimulation(root, environment=environment,
                               require_b23=True) as managed:
            conn = managed.extension_connection(require_extension=True)
            # Catch inside the block: the lease must observe a normal exit so it can
            # publish a clean runtime record. Returning the reason from within the
            # ``with`` body is what makes ``__exit__`` receive ``typ is None``.
            try:
                verify_policy_identity_durable(conn, policy)
            except PolicyError as exc:
                return f'{exc.__class__.__name__}: {exc}'
    except ProvisioningError as exc:
        return f'OWNERSHIP: {exc}'
    return None


def evaluate_once(*, root, environment: str,
                  policy: FreshnessPolicy | None = None,
                  cycle_id: str | None = None) -> dict:
    """One complete cycle inside one managed transaction.

    Nothing is written when the lease is unavailable, so a refusal can never
    half-update the projection.
    """
    policy = _resolve_policy(policy)
    # GC-G02 S02: an invoker may supply the cycle identity so the durable cycle row is
    # attributable to the scheduled occurrence that asked for it. The default is
    # unchanged (a fresh identifier), so the existing external-cron usage is untouched.
    cycle_id = cycle_id or uuid.uuid4().hex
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

    # F02-C R4/A04: bind the effective configuration to its durable identity before
    # anything is projected. The in-process mapping in ``f02c_contracts`` is a reviewed
    # seed, not proof: the check that two differently-sourced processes cannot enforce
    # different thresholds under one identity is a comparison against the durable row.
    #
    # The check runs on its own short-lived lease, before the cycle's transaction is
    # opened. A refusal therefore leaves runtime ownership clean -- returning from
    # inside the cycle's ``with`` block would tear the lease down with the exception
    # still active and mark ownership uncertain, which is a real operational hazard and
    # not an acceptable way to report "wrong thresholds".
    if policy is not None and policy.usable:
        reason = _durable_identity_refusal(root, environment, policy)
        if reason is not None:
            summary.update(outcome='refused', reason=reason)
            return summary

    try:
        # C05: require the accepted B2.3 history-validation authority at admission,
        # and take the connection only through the extension-admission gate. The
        # workload cannot write before admission is proven.
        with ManagedSimulation(root, environment=environment,
                               require_b23=True) as managed:
            conn = managed.extension_connection(require_extension=True)

            # GC-G02 S02 / CP04: the projection itself is one reusable operation on an
            # already-owned lease. The supervised gateway's executor calls exactly this
            # function on its own owner thread, so the scheduler does not open a second
            # owner: one code path, one transaction boundary, one lease.
            project_once_on_lease(managed, conn, environment=environment, policy=policy,
                                  cycle_id=cycle_id, now=now, started=started,
                                  summary=summary)
    except ProvisioningError as exc:
        summary.update(outcome='refused', reason=f'OWNERSHIP: {exc}')
    except Exception as exc:  # noqa: BLE001 - report, never hide
        summary.update(outcome='refused', reason=f'{exc.__class__.__name__}: {exc}')
    return summary


def _evaluate_node(conn, *, environment, node_id, policy, now, regressed, summary):
    """Evaluate one node. During clock regression nothing may improve."""
    authority = node_authority(conn, environment=environment, node_id=node_id)

    # C01: eligibility is per current chain, not per node.
    # R01: both streams are resolved independently and the latest eligible receipt
    # wins, so an older telemetry receipt cannot suppress a newer heartbeat. Stream
    # authority is applied per candidate before selection.
    evidence = select_liveness_evidence(
        conn, environment=environment, node_id=node_id, authority=authority)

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

    # Device claim: attributed to the *originating* event, never to a dead one.
    # R01: the claim's session and credential version are read from the iot_event row
    # that produced it. Stamping the current session onto a heartbeat merely because
    # its boot and binding happened to match would let a superseded device claim be
    # presented as current.
    claim = []
    if authority.eligible_for_evidence:
        claim = conn.execute(
            "SELECT h.status, h.received_at_utc, h.boot_id, h.sequence, "
            "       e.event_id, e.session_id, e.credential_version "
            "FROM iot_heartbeat h "
            "JOIN iot_event e "
            "  ON e.mode=h.mode AND e.environment=h.environment "
            " AND e.node_id=h.node_id AND e.boot_id=h.boot_id "
            " AND e.stream=h.stream AND e.sequence=h.sequence "
            "WHERE h.mode='simulation' AND h.environment=? AND h.node_id=? "
            "  AND h.boot_id=? AND h.binding_revision=? "
            "  AND e.disposition='accepted' "
            "  AND e.session_id=? AND e.credential_version=? "
            "  AND e.binding_revision=?",
            (environment, node_id, authority.boot_id,
             authority.binding_revision, authority.session_id,
             authority.credential_version,
             authority.binding_revision)).fetchall()
    if claim:
        latest = max(claim, key=lambda r: (parse_instant(r[1]), r[2], r[3]))
        write_claim(conn, {
            'mode': 'simulation', 'environment': environment, 'node_id': node_id,
            'claimed_value': latest[0], 'source_boot_id': latest[2],
            'source_sequence': latest[3], 'source_timestamp': None,
            'receipt_timestamp': latest[1],
            # The originating event's identity, not the currently active one.
            'session_id': latest[5],
            'credential_version': latest[6]})

    present: list[str] = []
    for subject in channel_subjects(conn, environment=environment, node_id=node_id):
        if subject.eligible:
            present.append(subject.channel_id)
        if not (authority.eligible_for_evidence and subject.eligible):
            # R02: authority withdrawal is never postponed because the clock is odd.
            # It is evaluated first and stated plainly, so a regressed clock cannot
            # mask a revocation behind an anomaly label.
            withdraw_channel(conn, environment=environment, node_id=node_id,
                             channel_id=subject.channel_id,
                             reason='AUTHORITY_NOT_ACTIVE',
                             state='UNAVAILABLE')
            summary['channels'] += 1
            continue
        if regressed:
            # R02: a consistent node verdict of UNKNOWN is not enough. A channel row
            # materialised before the clock went backwards would otherwise keep
            # asserting FRESH and currently-available while the very time base that
            # justified it is unknown. During the anomaly the channel is explicitly
            # non-permissive.
            #
            # What is deliberately *not* done here:
            #   * the high-water mark is not advanced (the caller does that only when
            #     the clock is consistent);
            #   * no receipt instant is refreshed and no source timestamp rewritten;
            #   * historical evidence is not erased -- the last-known value stays in
            #     its own columns and remains distinguishable from "current";
            #   * nothing is frozen permanently: this is a per-cycle disposition, so a
            #     recovered clock simply re-evaluates from the same evidence.
            withdraw_channel(conn, environment=environment, node_id=node_id,
                             channel_id=subject.channel_id,
                             reason='CLOCK_REGRESSION')
            summary['channels'] += 1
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
            # R4/A02: record *which* observation produced the retained value, so the
            # historical read can resolve an exact origin instead of matching instants.
            'last_known_boot_id': known.boot_id if known else None,
            'last_known_sequence': known.sequence if known else None,
            'last_attempt_normalization': attempt.normalization_status if attempt else None,
            'last_attempt_received_at_utc': attempt.received_at_utc if attempt else None,
            'policy_id': policy.policy_id if policy else 'none',
            'policy_version': policy.version if policy else 0,
            'evaluated_at_utc': now})
        summary['channels'] += 1

    # R3/C: absence is a fact about the current inventory, not about the time base.
    # Previously this ran only when the clock had NOT regressed, so a channel that
    # vanished entirely while the clock was backward kept a durable FRESH row
    # presenting a current value. A clock anomaly cannot make a removed channel current.
    #
    # Only ``current_available`` and the current-selection columns are cleared; the
    # authorised immutable history (``iot_observation`` and the ``last_known_*``
    # columns) is untouched, and the trusted-time high-water is not modified.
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


def project_once_on_lease(managed, conn, *, environment: str, policy, cycle_id: str,
                          now: str, started: str, summary: dict) -> dict:
    """Run one projection cycle inside a lease the caller already owns.

    This is the *only* implementation of a projection cycle. ``evaluate_once`` takes the
    lease itself and calls it; a supervised owner thread that already holds the lease
    calls it directly. Extracting it is what makes owner-thread execution possible
    without a second F02 owner, a second transaction boundary or a second implementation.

    The transaction (`BEGIN IMMEDIATE` … commit/rollback) is owned here, so the cycle is
    atomic whether the caller is a cron-like invoker or an executor owner thread.
    """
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
        if _COMMIT_REFUSAL_PROBE is not None:
            # Deferred: the INSERT succeeds now and SQLite refuses at COMMIT. The probe
            # lives in the main schema because a TEMP table cannot reference a
            # main-schema parent. It is created inside this same transaction, so a
            # refused commit discards it with everything else and a successful commit
            # never publishes it (the rollback path drops it explicitly).
            conn.execute(
                f'CREATE TABLE IF NOT EXISTS _r05_probe '
                f'(audit_id TEXT REFERENCES {_COMMIT_REFUSAL_PROBE}(audit_id) '
                f'DEFERRABLE INITIALLY DEFERRED)')
            conn.execute("INSERT INTO _r05_probe VALUES ('no-such-audit-r05')")
        managed._commit()
    except BaseException:
        try:
            managed._rollback()
        except BaseException:
            pass
        raise
    return summary
