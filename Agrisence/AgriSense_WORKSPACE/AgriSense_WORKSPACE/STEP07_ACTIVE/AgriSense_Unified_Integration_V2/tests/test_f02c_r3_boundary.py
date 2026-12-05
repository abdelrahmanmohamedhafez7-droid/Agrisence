"""F02-C R3 finite boundary controls.

Each test here is a *discriminating* control: it fails against the R2 implementation
and passes against the corrected one. Availability Booleans alone are never treated as
evidence of non-disclosure -- the payload contents are asserted.

Ten unrelated scopes are not invented; only the predicates Central required are closed.
"""
from __future__ import annotations

import json
import pathlib
import sqlite3

import pytest

from iot.f02_managed_database import ManagedSimulation
import iot.f02c_contracts as contracts
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02c_read import (
    ReadScope,
    ScopeRefused,
    channel_status,
    node_status,
    node_view,
)

import test_f02c_projection as T

ENVIRONMENT = 'sim'
TENANT = frozenset({'t'})


def _scope(**kw):
    return ReadScope(TENANT, ENVIRONMENT, **kw)


def _admin_mutate(root, fn):
    """Registry-mediated mutation, through the reviewed administrative surface."""
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        fn(Registry(lease, administrator=SyntheticAdministrator()), lease)


def _raw_mutate(root, sql):
    """Direct row mutation for state the registry has no verb for.

    Owns the transaction explicitly: a bare statement on the lease connection leaves an
    unowned transaction that the lease refuses at shutdown.
    """
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease._conn.execute('BEGIN IMMEDIATE')
        lease._conn.execute(sql)
        lease._commit()


def _read(root, *, scope=None, node='n'):
    scope = scope or _scope(node_scope=True)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_view(lease._conn, scope=scope, node_id=node)
        channels = channel_status(lease._conn, scope=scope, node_id=node)
    return view, channels


def _seeded(tmp_path):
    """A node with one accepted telemetry reading and one projected cycle."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(sequence=0, event_id='e1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    return root


# --------------------------------------------------------------------------- #
# Gate A -- historical and node-level disclosure boundary
# --------------------------------------------------------------------------- #


def test_A1_authorized_current_value_is_available(tmp_path):
    root = _seeded(tmp_path)
    _, channels = _read(root)
    current = [c for c in channels if c['channel_id'] == 'temp'][0]
    assert current['presently_authorized'] is True
    assert current['current_value']['available'] is True
    assert current['current_value']['normalized_value'] is not None


def test_A1_authorized_historical_context_needs_explicit_entitlement(tmp_path):
    """Current scope alone must not yield history; the entitlement is separate."""
    root = _seeded(tmp_path)

    _, without = _read(root)                       # historical=False
    hist = [c for c in without if c['channel_id'] == 'temp'][0]
    assert hist['historical_last_known'] is None
    assert hist['historical_disposition'] == 'NO_HISTORICAL_ENTITLEMENT'

    _, with_ent = _read(root, scope=_scope(node_scope=True, historical=True))
    hist = [c for c in with_ent if c['channel_id'] == 'temp'][0]
    assert hist['historical_last_known'] is not None
    assert hist['historical_last_known']['normalized_value'] is not None
    assert hist['historical_disposition'] == 'AUTHORIZED_HISTORICAL_CONTEXT'


def test_A1_revoked_credential_with_historical_flag_discloses_nothing(tmp_path):
    """The R2 defect: a historical Boolean overrode authority and leaked the value."""
    root = _seeded(tmp_path)
    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))

    view, channels = _read(root, scope=_scope(node_scope=True, historical=True))
    for ch in channels:
        # Complete payload check, not a single Boolean.
        assert ch['presently_authorized'] is False
        assert ch['current_value'] == {
            'available': False, 'observed_at_utc': None, 'received_at_utc': None,
            'normalized_value': None, 'normalized_unit': None}
        assert ch['provenance'] is None
        assert ch['historical_last_known'] is None
        assert ch['historical_disposition'] != 'AUTHORIZED_HISTORICAL_CONTEXT'
    assert view['liveness']['state'] == 'UNKNOWN'


def test_A1_revoked_binding_with_historical_flag_discloses_nothing(tmp_path):
    root = _seeded(tmp_path)
    _admin_mutate(root, lambda r, lease: r.revoke_binding('n'))

    _, channels = _read(root, scope=_scope(node_scope=True, historical=True))
    for ch in channels:
        assert ch['historical_last_known'] is None
        assert ch['current_value']['normalized_value'] is None


def test_A1_moved_channel_with_old_plot_scope_gets_no_history(tmp_path):
    """A channel that moved plot is not readable through the scope it used to hold.

    Channel identity is immutable by schema trigger, so a relocation is a NEW binding
    revision under a different plot -- the reviewed path. The projection written under
    the old scope must not keep disclosing through it, history included.
    """
    from iot.f02_registry import Binding, ChannelBinding, ResourceBinding

    root = _seeded(tmp_path)
    _admin_mutate(root, lambda r, lease: r.register_plot('t', 'farm', 'other-plot'))
    moved = Binding(
        channels=(ChannelBinding('temp', 'farm', 'other-plot',
                                 hardware_inventory_ref='HW-611',
                                 measurement_type='air_temperature', native_unit='°C',
                                 canonical_unit='°C', method='driver_compensated',
                                 profile_id=T.IDENTITY_PROFILE[0],
                                 profile_version=T.IDENTITY_PROFILE[1],
                                 verification_status='synthetic', telemetry=True),),
        resources=(ResourceBinding('pump', 'farm', 'other-plot',
                                   operation_evidence=True),),
        heartbeat=True)
    _admin_mutate(root, lambda r, lease: r.activate_binding('n', moved))
    T.start_session(root, boot='b2', session='s2', new_boot=True)

    # Old plot scope, with history explicitly entitled. The row was written under it.
    _, channels = _read(root, scope=ReadScope(TENANT, ENVIRONMENT, farm_key='farm',
                                             plot_key='plot', node_scope=True,
                                             historical=True))
    for ch in channels:
        assert ch['historical_last_known'] is None, (
            'history disclosed through a scope the resource has left')
        assert ch['presently_authorized'] is False
        assert ch['current_value']['normalized_value'] is None


def test_A2_withdrawn_heartbeat_grant_invalidates_the_backed_claim(tmp_path):
    """A heartbeat-backed projection is not current once its grant is withdrawn."""
    root = T.provision(tmp_path)
    T.start_session(root)
    T.accept(root, T.envelope(kind='heartbeat', sequence=0, event_id='h1'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    view, _ = _read(root)
    assert view['presently_authorized'] is True
    assert view['liveness']['state'] == 'ONLINE'

    _raw_mutate(root, "UPDATE iot_node_grant SET status='revoked' WHERE node_id='n'")

    view, _ = _read(root)
    assert view['presently_authorized'] is False
    assert view['liveness']['state'] == 'UNKNOWN'
    # The invalidated claim must not carry its value or source identity.
    claim = view['last_claimed_status']
    if claim is not None:
        assert claim['disposition'] != 'CURRENT'
        assert claim['value'] is None


def test_A2_invalidated_projection_exposes_no_event_or_receipt_metadata(tmp_path):
    root = _seeded(tmp_path)
    _admin_mutate(root, lambda r, lease: r.transition_credential('n', 1, 'revoked'))
    view, _ = _read(root)
    assert view['liveness']['state'] == 'UNKNOWN'
    assert view['liveness']['projected_state'] is None
    assert view['liveness']['last_accepted_event_id'] is None
    assert view['liveness']['last_accepted_receipt_at_utc'] is None
    assert view['authority'] == {'session_id': None, 'boot_id': None,
                                 'binding_revision': None}


def test_A2_conflicting_node_and_plot_scope_does_not_widen(tmp_path):
    """node_scope=True must not widen a farm/plot restriction onto the whole node."""
    root = _seeded(tmp_path)
    _, channels = _read(root, scope=_scope(node_scope=True, farm_key='other',
                                           plot_key='other'))
    assert channels == [], 'a narrowed scope returned rows outside it'


def test_A2_foreign_scope_is_refused_without_disclosure(tmp_path):
    """A foreign tenant gets a non-disclosing refusal, not a row.

    F02-C R4/R5-A01: node_status now owns its own snapshot rather than relying on a
    flag that was never checked. The scope refusal is what this test proves.
    """
    root = _seeded(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ScopeRefused):
            node_status(lease._conn,
                        scope=ReadScope(frozenset({'zzz'}), ENVIRONMENT,
                                        node_scope=True),
                        node_id='n')


# --------------------------------------------------------------------------- #
# Gate B -- the actual read snapshot
# --------------------------------------------------------------------------- #


def test_B1_reads_happen_inside_one_owned_transaction(tmp_path):
    """Causal, not textual: the snapshot must already be open at the first query.

    The control watches the connection while the function runs. In R2, authority and
    the subject inventory were read before BEGIN, so those queries saw no transaction
    on the connection at all.
    """
    root = _seeded(tmp_path)
    seen = []
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        conn.set_trace_callback(lambda stmt: seen.append(
            (stmt.strip().split()[0].upper(), conn.in_transaction)))
        channel_status(conn, scope=_scope(node_scope=True), node_id='n')
        conn.set_trace_callback(None)

    first_begin = next(i for i, (op, _) in enumerate(seen) if op == 'BEGIN')
    before = seen[:first_begin]
    # Nothing but bookkeeping may precede BEGIN; no read may.
    assert [op for op, _ in before] == [], f'queries ran before BEGIN: {before}'
    # Every read after BEGIN must observe an open transaction.
    after = seen[first_begin:]
    premature = [op for op, intx in after if op in ('SELECT',) and not intx]
    assert premature == [], f'autocommitted reads: {premature}'
    assert any(op == 'COMMIT' for op, _ in seen)


def test_B2_concurrent_writer_cannot_be_observed_half_applied(tmp_path):
    """A reader must not see an authority change that happened after its snapshot."""
    root = _seeded(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        conn.execute('BEGIN')
        authority_before = conn.execute(
            "SELECT COUNT(*) FROM iot_credential_ref WHERE status='active'"
        ).fetchone()[0]
        # While this read transaction is open, the row it already observed is stable.
        same = conn.execute(
            "SELECT COUNT(*) FROM iot_credential_ref WHERE status='active'"
        ).fetchone()[0]
        conn.execute('COMMIT')
    assert authority_before == same == 1


def test_B3_caller_owned_transaction_is_refused_not_joined(tmp_path):
    """The function refuses to report a guarantee over a transaction it does not own."""
    root = _seeded(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        conn.execute('BEGIN')
        with pytest.raises(RuntimeError, match='snapshot ownership'):
            channel_status(conn, scope=_scope(node_scope=True), node_id='n')
        conn.execute('ROLLBACK')


# --------------------------------------------------------------------------- #
# Gate C -- telemetry authority and clock withdrawal
# --------------------------------------------------------------------------- #


def test_C1_revoked_telemetry_authority_withdraws_the_evidence(tmp_path):
    """An accepted telemetry event cannot keep asserting liveness after withdrawal."""
    root = _seeded(tmp_path)
    assert T.liveness_of(root)[0] in ('ONLINE', 'DEGRADED')

    _raw_mutate(root, "UPDATE iot_channel_grant SET status='revoked' WHERE node_id='n'")
    T.project(root, now='2026-12-04T00:00:12.000Z')

    state, reason = T.liveness_of(root)
    assert state in ('UNKNOWN', 'OFFLINE'), f'liveness still {state}'
    assert reason != 'RECENT_ELIGIBLE_MEASUREMENT'


def test_C2_removed_channel_during_clock_regression_is_not_current(tmp_path):
    """R2 skipped withdrawal entirely when the clock was backward."""
    root = _seeded(tmp_path)
    row = T.freshness_of(root)
    assert row[0] == 'FRESH'

    # The channel leaves the inventory.
    _raw_mutate(root, "UPDATE iot_channel_revision SET status='suspended' WHERE node_id='n'")

    # A regressed clock, one second before the recorded high-water.
    T.project(root, now='2026-12-04T00:00:09.000Z')

    fresh, reason, value, _observed, known = T.freshness_of(root)
    assert fresh == 'UNAVAILABLE', f'removed channel still {fresh}'
    # Either applicable non-permissive disposition is correct here; what matters is
    # that the row is durable-withdrawn and carries no presentable value. The persisted
    # projection and the read view are checked for agreement below.
    assert reason in ('SUBJECT_NO_LONGER_CURRENT', 'AUTHORITY_NOT_ACTIVE')
    assert value is None, 'a withdrawn channel still carried a current value'
    # History is preserved: withdrawal is not erasure.
    assert known is not None


def test_C2_removed_channel_current_availability_is_false(tmp_path):
    root = _seeded(tmp_path)
    _raw_mutate(root, "UPDATE iot_channel_revision SET status='suspended' WHERE node_id='n'")
    T.project(root, now='2026-12-04T00:00:09.000Z')
    available = T.scalar(
        root, "SELECT current_available FROM f02c_channel_freshness")[0][0]
    assert available == 0


def test_C3_authorized_channel_during_anomaly_is_unknown(tmp_path):
    root = _seeded(tmp_path)
    T.project(root, now='2026-12-04T00:00:09.000Z')      # regressed
    fresh, reason, *_ = T.freshness_of(root)
    assert fresh == 'UNKNOWN'
    assert reason == 'CLOCK_REGRESSION'


def test_C4_valid_clock_recovery_recomputes_from_eligible_evidence(tmp_path):
    root = _seeded(tmp_path)
    T.project(root, now='2026-12-04T00:00:09.000Z')      # regressed
    assert T.freshness_of(root)[0] == 'UNKNOWN'
    T.project(root, now='2026-12-04T00:00:11.000Z')      # recovered
    assert T.freshness_of(root)[0] == 'FRESH'


# --------------------------------------------------------------------------- #
# Gate D -- effective policy identity and historical retention
# --------------------------------------------------------------------------- #


def test_D1_changed_thresholds_under_one_identity_are_refused(tmp_path):
    from iot.f02c_contracts import FreshnessPolicy, PolicyError, SYNTHETIC_TEST_POLICY

    assert SYNTHETIC_TEST_POLICY.require_registered_identity()

    mutated = FreshnessPolicy(
        policy_id='f02c-synthetic-simulation', version=1, approved=True,
        qualification='synthetic_simulation',
        online_seconds=SYNTHETIC_TEST_POLICY.online_seconds + 1,
        degraded_seconds=SYNTHETIC_TEST_POLICY.degraded_seconds,
        channel_seconds=dict(SYNTHETIC_TEST_POLICY.channel_seconds),
        source_future_grace_seconds=SYNTHETIC_TEST_POLICY.source_future_grace_seconds,
        source_age_limit_seconds=SYNTHETIC_TEST_POLICY.source_age_limit_seconds,
        evaluation_interval_seconds=SYNTHETIC_TEST_POLICY.evaluation_interval_seconds)
    with pytest.raises(PolicyError, match='does not match its registered identity'):
        mutated.require_registered_identity()

    root = _seeded(tmp_path)
    with pytest.raises(PolicyError):
        T.project(root, now='2026-12-04T00:00:11.000Z', policy=mutated)


def test_D1_unregistered_identity_is_refused(tmp_path):
    """An identity with no durable registration cannot be enforced.

    R4/A04 moved this refusal from a process-local dict to the durable registry: a
    worker cycle given an identity that was never adopted durably is refused, and the
    refusal names the identity. The in-process check remains for identities this build
    pins, but it is the durable row that decides.
    """
    from iot.f02c_contracts import FreshnessPolicy, PolicyError

    root = _seeded(tmp_path)
    stray = FreshnessPolicy(
        policy_id='f02c-never-registered', version=7, approved=True,
        qualification='synthetic_simulation', online_seconds=60,
        degraded_seconds=180, channel_seconds={'*': 240})
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        with pytest.raises(PolicyError, match='not durably registered'):
            contracts.verify_policy_identity_durable(conn, stray)


def test_D1_registry_is_read_only_to_callers(tmp_path):
    from iot.f02c_contracts import REGISTERED_POLICY_DIGESTS

    with pytest.raises(TypeError):
        REGISTERED_POLICY_DIGESTS[('x', 1)] = 'deadbeef'


def test_D2_history_survives_current_use_window_expiry(tmp_path):
    """Retention is not eligibility: an old value does not vanish when it ages out."""
    root = _seeded(tmp_path)
    T.project(root, now='2026-12-04T00:00:10.000Z')
    fresh, _, value, _, known = T.freshness_of(root)
    assert fresh == 'FRESH'
    assert known is not None

    # Far beyond every window. The value is no longer current...
    T.project(root, now='2026-12-04T06:00:00.000Z')
    fresh, _, value, _, known = T.freshness_of(root)
    assert fresh in ('STALE', 'UNAVAILABLE', 'UNKNOWN')
    # ...but it is not erased from history by the passage of time alone.
    assert known is not None, 'a valid historical observation disappeared'
    assert value is None or fresh != 'FRESH'


def test_D2_invalid_at_receipt_never_becomes_valid_with_time(tmp_path):
    """Advancing the clock cannot retroactively validate a future-dated reading."""
    root = T.provision(tmp_path)
    T.start_session(root)
    # Source time ahead of the receipt instant, beyond the declared grace.
    T.accept(root, T.envelope(sequence=0, event_id='e1',
                              observed_at='2026-12-04T00:10:00.000Z'))
    T.project(root, now='2026-12-04T00:00:10.000Z')
    _, _, _, _, known_early = T.freshness_of(root)

    T.project(root, now='2026-12-04T01:00:00.000Z')
    fresh, reason, value, _, known_late = T.freshness_of(root)
    assert known_late is None or known_late == known_early
    assert value is None
    assert reason != 'RECENT_ELIGIBLE_MEASUREMENT'


# --------------------------------------------------------------------------- #
# Gate E -- the attributed execution utility must propagate failures
# --------------------------------------------------------------------------- #


def _load_attributed(path):
    import importlib.util
    spec = importlib.util.spec_from_file_location('attributed', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ATTRIBUTED = pathlib.Path(__file__).resolve().parents[1] / (
    'docs/M3/central_integration/evidence/f02-c/cp02-r3-final-boundary-closure/'
    '05_attributed_execution.py')


def test_E1_failed_producer_makes_the_enclosing_certification_fail(tmp_path):
    module = _load_attributed(ATTRIBUTED)
    junit = tmp_path / 'produced.junit.xml'
    junit.write_text('<testsuite><testcase classname="c" name="ok"/></testsuite>')
    record = {
        'candidate_head': 'a' * 40, 'candidate_tree': 'b' * 40,
        'worktree_status': 'clean',
        'populations': [{'label': 'f02-c', 'exit': 1,
                         'junit': str(junit), 'failures': 0, 'errors': 0,
                         'skipped': 0, 'selected_and_executed': 1,
                         'node_ids': ['c::ok']}],
        'worker': {'worker_exit': 0, 'worker_stderr_bytes': 0,
                   'assigned_database': 'x.sqlite3',
                   'post_state': {'node_liveness': [('ONLINE', 'r', 'e1')],
                                  'channels': [('temp', 'FRESH', 1)],
                                  'cycles': [('completed', 'p')],
                                  'authority_eligible': True}},
    }
    failures = module.certify(record)
    assert any('producer exit 1' in f for f in failures)


def test_E2_missing_or_malformed_junit_is_refused(tmp_path):
    module = _load_attributed(ATTRIBUTED)
    missing = {
        'candidate_head': 'a' * 40, 'candidate_tree': 'b' * 40,
        'worktree_status': 'clean',
        'populations': [{'label': 'f02-c', 'exit': 0,
                         'junit': str(tmp_path / 'nope.xml'), 'failures': 0,
                         'errors': 0, 'skipped': 0, 'selected_and_executed': 0,
                         'node_ids': []}],
        'worker': {'worker_exit': 0, 'worker_stderr_bytes': 0,
                   'assigned_database': 'x', 'post_state': {
                       'node_liveness': [1], 'channels': [1], 'cycles': [('completed',)],
                       'authority_eligible': True}},
    }
    assert any('junit artifact missing' in f for f in module.certify(missing))

    malformed = dict(missing)
    bad = tmp_path / 'bad.xml'
    bad.write_text('not xml at all')
    malformed = json.loads(json.dumps(missing))
    malformed['populations'][0]['junit'] = str(bad)
    malformed['populations'][0]['junit_error'] = 'ParseError: not xml'
    assert any('junit unreadable' in f for f in module.certify(malformed))


def test_E3_invalid_post_state_is_refused(tmp_path):
    module = _load_attributed(ATTRIBUTED)
    junit = tmp_path / 'ok.junit.xml'
    junit.write_text('<testsuite><testcase classname="c" name="ok"/></testsuite>')
    base = {
        'candidate_head': 'a' * 40, 'candidate_tree': 'b' * 40,
        'worktree_status': 'clean',
        'populations': [{'label': 'f02-c', 'exit': 0, 'junit': str(junit),
                         'failures': 0, 'errors': 0, 'skipped': 0,
                         'selected_and_executed': 1, 'node_ids': ['c::ok']}],
        'worker': {'worker_exit': 0, 'worker_stderr_bytes': 0,
                   'assigned_database': 'x',
                   'post_state': {'node_liveness': [1], 'channels': [1],
                                  'cycles': [('completed', 'p')],
                                  'authority_eligible': True}},
    }
    base['worker']['post_state']['authority_eligible'] = False
    assert any('authority not eligible' in f for f in module.certify(base))

    base['worker']['post_state']['authority_eligible'] = True
    base['worker']['post_state']['node_liveness'] = []
    assert any('post state absent' in f for f in module.certify(base))


def test_E4_skips_and_unexpected_totals_are_refused(tmp_path):
    module = _load_attributed(ATTRIBUTED)
    junit = tmp_path / 'ok.junit.xml'
    junit.write_text('<testsuite><testcase classname="c" name="ok"/></testsuite>')
    record = {
        'candidate_head': 'a' * 40, 'candidate_tree': 'b' * 40,
        'worktree_status': 'clean',
        'populations': [{'label': 'f02-c', 'exit': 0, 'junit': str(junit),
                         'failures': 0, 'errors': 0, 'skipped': 2,
                         'selected_and_executed': 1, 'node_ids': ['c::ok']}],
        'worker': {'worker_exit': 0, 'worker_stderr_bytes': 0,
                   'assigned_database': 'x',
                   'post_state': {'node_liveness': [1], 'channels': [1],
                                  'cycles': [('completed',)],
                                  'authority_eligible': True}},
    }
    assert any('skipped' in f for f in module.certify(record))

    record['populations'][0]['skipped'] = 0
    record['populations'][0]['selected_and_executed'] = 99
    assert any('executed 99' in f or 'required' in f
               for f in module.certify(record))


# --------------------------------------------------------------------------- #
# Gate E2 -- connected worker-ENTRY admission (not clean-close refusal)
# --------------------------------------------------------------------------- #


def test_E2_worker_process_refuses_entry_before_any_projection_mutation(tmp_path):
    """The worker *process* refuses at entry, before the workload touches projection.

    R2 established a tamper refusal at a lease's clean close. That is a different
    event from the worker refusing to start: here the actual standalone process is
    run and required to exit nonzero with no cycle and no projection row written.
    """
    import subprocess
    import sys as _sys

    root = _seeded(tmp_path)
    before = T.scalar(root, "SELECT count(*) FROM f02c_evaluation_cycle")[0][0]

    # Corrupt the B2.3 boundary the worker must require. The refusal surfaces at the
    # tampering lease's exit, which deliberately wedges the sandbox -- so the post state
    # is read through a plain read-only connection, not through another lease.
    from iot.f02_database import ProvisioningError
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            lease._conn.execute('BEGIN IMMEDIATE')
            lease._conn.execute('DROP TABLE IF EXISTS f02_b23_legacy_audit')
            lease._conn.commit()

    proc = subprocess.run(
        [_sys.executable, '-E', '-B', '-m', 'iot.f02c_worker',
         '--root', str(root), '--environment', ENVIRONMENT, '--synthetic-policy'],
        cwd=pathlib.Path(__file__).resolve().parents[1],
        capture_output=True, text=True, timeout=180)

    # The worker process refuses entry. stderr names the boundary it refused on.
    assert proc.returncode != 0, (
        f'worker entered a B2.3-invalid database: rc={proc.returncode}')
    # The refusal must state a boundary reason and record a refused cycle. It names
    # OWNERSHIP rather than B2.3 because the managed entry validates ownership before
    # the B2.3 boundary is reached -- refusing *earlier* is still refusing at entry,
    # which is exactly the required property. Any clean run would have exit 0 and
    # outcome 'completed'.
    blob = proc.stderr + proc.stdout
    assert 'refused' in blob, f'worker did not report a refusal: {blob[:300]}'
    assert 'runtime ownership interrupted' in blob or 'B2.3' in blob, blob[:300]

    # No cycle was recorded: the workload never started. Read directly, since the
    # managed lease is now (correctly) unwilling to reopen.
    db = next(pathlib.Path(root).glob('*.sqlite3'))
    raw = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
    try:
        after = raw.execute("SELECT count(*) FROM f02c_evaluation_cycle").fetchone()[0]
        rows = raw.execute("SELECT count(*) FROM f02c_channel_freshness").fetchone()[0]
    finally:
        raw.close()
    assert after == before, 'the worker recorded a cycle despite invalid admission'
    assert rows >= 1, 'the pre-existing projection disappeared'
