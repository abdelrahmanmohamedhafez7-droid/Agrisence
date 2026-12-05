"""F02-C projection: isolated simulation, real lease, real accepted evidence.

No test issues a projection write by hand. Evidence arrives only through the
accepted B4 ingress, and the projection is produced only by the worker. Where a
test asserts a durable outcome it reads through the real managed lease.
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing
import os
import sqlite3
from datetime import datetime, timezone

import pytest

from iot.f02_b1_preflight import SnapshotRejected
from iot.f02_database import ProvisioningError, create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding, ChannelBinding, Registry, ResourceBinding, SyntheticAdministrator,
)
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f02_ingest import IngressSession, IngressRejected
import iot.f02c_contracts as contracts
from iot.f02c_contracts import (
    SYNTHETIC_TEST_POLICY, FreshnessPolicy, PolicyError, canonical_instant,
    parse_instant,
)
import iot.f02c_schema as ext
import iot.f02c_worker as worker
import iot.f02c_repository as repo
from iot.f02c_read import ReadScope, ScopeRefused, node_view, published_http_contract

ENVIRONMENT = 'sim'
PRINCIPAL = SyntheticPrincipal(ENVIRONMENT, 'principal', 1)
# A real receipt instant, far enough from the fixtures that age arithmetic is stable.
RECEIPT = '2026-12-04T00:00:00.000Z'


# --------------------------------------------------------------------------- #
# fixtures on the accepted path
# --------------------------------------------------------------------------- #

_SEQ = __import__('itertools').count()


def root_at(tmp_path):
    root = tmp_path / f'private-{next(_SEQ)}'
    root.mkdir(mode=0o700)
    fd = os.open(root / '.f02-b1-startup.lock',
                 os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    return root


# A real, active, exact_units calibration profile whose input and output units are
# identical, so the accepted ingress can legitimately transcribe a value. Chosen as
# the fixture because it is the only shape this checkpoints accepts as "supported".
IDENTITY_PROFILE = ('bme280-air_temperature-c', '1')
CANONICAL_UNIT = '°C'


def _binding(*, measurement_type='air_temperature', canonical=CANONICAL_UNIT,
             profile=IDENTITY_PROFILE, native='°C'):
    return Binding(
        channels=(ChannelBinding(
            'temp', 'farm', 'plot', hardware_inventory_ref='HW-611',
            measurement_type=measurement_type, native_unit=native,
            canonical_unit=canonical, method='driver_compensated',
            profile_id=profile[0], profile_version=profile[1],
            verification_status='synthetic', telemetry=True),),
        resources=(ResourceBinding('pump', 'farm', 'plot', operation_evidence=True),),
        heartbeat=True)


def provision(tmp_path, *, with_extension=True):
    root = root_at(tmp_path)
    create_new(root, environment=ENVIRONMENT)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        if with_extension:
            lease.install_f02c_extension()
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.create_tenant('t')
        r.register_plot('t', 'farm', 'plot')
        r.enroll_node('t', 'n', 'main')
        r.register_credential('n', 'principal')
        r.transition_credential('n', 1, 'active')
        r.activate_binding('n', _binding())
        r.transition_node('n', 'active')
    return root


def start_session(root, *, boot='b1', session='s1', new_boot=False):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            PRINCIPAL, boot, session, authorization=SyntheticAdministrator(),
            new_boot=new_boot)


def _canonical(content):
    import rfc8785
    return hashlib.sha256(rfc8785.dumps(content)).hexdigest()


def envelope(*, kind='telemetry', sequence=0, event_id='e1', boot='b1',
             session='s1', service_value=21.5, observed_at=RECEIPT,
             sent_at=RECEIPT, channel='temp', quality='ok', unit=CANONICAL_UNIT):
    body = ({'readings': [{'channel_id': channel, 'value': service_value,
                           'unit': unit, 'quality': quality,
                           'observed_at': observed_at,
                           'provenance': 'synthetic'}]}
            if kind == 'telemetry'
            else {'status': 'online', 'firmware_version': '1.2.3'})
    content = {
        'protocol_version': 'f01-msg/3.0', 'mode': 'simulation',
        'environment': ENVIRONMENT, 'node_id': 'n', 'boot_id': boot,
        'direction': 'up', 'stream': kind, 'sequence': sequence,
        'event_id': event_id, 'kind': kind, 'binding_revision': 1,
        'sent_at': sent_at, 'body': body,
    }
    return json.dumps({'session_id': session, 'content': content,
                       'sha256': _canonical(content)},
                      separators=(',', ':')).encode()


class Clock:
    """Move the reviewed server-owned receipt seam (the producer of evidence)."""

    def __init__(self, instant):
        self.instant = instant

    def __enter__(self):
        import iot.f02_ingest as ingest
        self._saved = ingest._CLOCK
        ingest._CLOCK = lambda: self.instant
        return self

    def __exit__(self, *exc):
        import iot.f02_ingest as ingest
        ingest._CLOCK = self._saved
        return False


def accept(root, raw, *, now=RECEIPT):
    with Clock(now):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            return IngressSession(lease=lease, environment=ENVIRONMENT).accept(
                raw, principal=PRINCIPAL)


class WorkerClock:
    """Move the worker's own evaluation instant."""

    def __init__(self, instant):
        self.instant = instant

    def __enter__(self):
        self._saved = worker._CLOCK
        worker._CLOCK = (lambda: datetime.fromisoformat(
            self.instant.replace('Z', '+00:00')))
        return self

    def __exit__(self, *exc):
        worker._CLOCK = self._saved
        return False


def project(root, *, now, policy=SYNTHETIC_TEST_POLICY):
    """Run one cycle with the *explicitly selected* synthetic policy.

    C03: there is no implicit default any more, so the test states its choice.
    """
    with WorkerClock(now):
        return worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                    policy=policy)


def liveness_of(root, node='n'):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        return lease._conn.execute(
            "SELECT liveness, reason_code FROM f02c_node_liveness "
            "WHERE node_id=?", (node,)).fetchone()


def freshness_of(root, channel='temp'):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        return lease._conn.execute(
            "SELECT freshness, reason_code, selected_normalized_value, "
            "       selected_observed_at_utc, last_known_normalized_value "
            "FROM f02c_channel_freshness WHERE channel_id=?", (channel,)).fetchone()


def scalar(root, sql, params=()):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        return lease._conn.execute(sql, params).fetchall()


# --------------------------------------------------------------------------- #
# 1. extension: exact inventory, atomic install, genuine refusal
# --------------------------------------------------------------------------- #

def test_extension_is_five_objects_in_its_own_namespace(tmp_path):
    root = provision(tmp_path, with_extension=False)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        assert lease._conn.execute(
            "SELECT count(*) FROM sqlite_schema WHERE lower(name) GLOB 'f02c_*'"
        ).fetchone() == (0,)
        lease.install_f02c_extension()
        ext.validate_extension(lease._conn, required=True)
        names = sorted(r[0] for r in lease._conn.execute(
            "SELECT name FROM sqlite_schema "
            "WHERE lower(name) GLOB 'f02c_*' AND type='table'").fetchall())
        # R4/A04 added the durable policy-identity registry as a sixth, additive
        # object in the same disjoint namespace.
        assert names == ['f02c_channel_freshness', 'f02c_device_claim',
                         'f02c_evaluation_cycle', 'f02c_node_liveness',
                         'f02c_policy_registry', 'f02c_projection_meta']
        # The reviewed synthetic identity is registered durably, atomically with the DDL.
        assert lease._conn.execute(
            "SELECT policy_id, version, qualification FROM f02c_policy_registry"
        ).fetchall() == [('f02c-synthetic-simulation', 1, 'synthetic_simulation')]
        # The accepted iot_ inventory is untouched: the new namespace is disjoint.
        assert lease._conn.execute(
            "SELECT count(*) FROM sqlite_schema "
            "WHERE lower(name) GLOB 'iot_*' AND lower(name) GLOB 'f02c_*'"
        ).fetchone() == (0,)


def test_extension_install_is_idempotent_refused_not_silently_reapplied(tmp_path):
    root = provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ext.ExtensionError, match='already exists'):
            lease.install_f02c_extension()
        ext.validate_extension(lease._conn, required=True)


@pytest.mark.parametrize('fault', ['ddl:0', 'ddl:2', 'ddl:4', 'marker'])
def test_extension_install_fault_leaves_no_partial_state(tmp_path, fault):
    root = provision(tmp_path, with_extension=False)
    with pytest.raises(RuntimeError, match='synthetic extension fault'):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            lease.install_f02c_extension(_fail_at=fault)
    # The lease refused to publish; reopening fails closed rather than admitting a
    # half-installed extension.
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass


def test_validate_extension_rejects_tampered_ddl(tmp_path):
    root = provision(tmp_path)
    with pytest.raises(ext.ExtensionError, match='absent, partial or malformed'):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            lease._conn.execute('DROP TABLE f02c_device_claim')
            with pytest.raises(ext.ExtensionError,
                               match='absent, partial or malformed'):
                ext.validate_extension(lease._conn)
    # The lease refused to publish, so the corruption cannot reach a later reader.
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass


def test_extension_version_cannot_be_bumped_past_the_check_constraint(tmp_path):
    """Two independent layers: the table CHECK, and the validator's comparison."""
    root = provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(sqlite3.IntegrityError, match='CHECK constraint failed'):
            lease._conn.execute("UPDATE f02c_projection_meta SET version=99")
        # The lease requires the transaction to be owned explicitly; a refused
        # statement leaves one open, so the test must close it.
        lease._rollback()


def test_validate_extension_rejects_missing_version_marker(tmp_path):
    root = provision(tmp_path)
    with pytest.raises(ext.ExtensionError, match='unsupported'):
        with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
            lease._conn.execute('DELETE FROM f02c_projection_meta')
            with pytest.raises(ext.ExtensionError, match='unsupported'):
                ext.validate_extension(lease._conn)
            lease._commit()          # publication itself re-validates and refuses


def test_extension_is_absent_until_explicitly_installed(tmp_path):
    root = provision(tmp_path, with_extension=False)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ext.ExtensionError):
            ext.validate_extension(lease._conn, required=True)


# --------------------------------------------------------------------------- #
# 2. the worker refuses rather than half-writing, and never bypasses a lease
# --------------------------------------------------------------------------- #

def test_worker_refuses_when_extension_absent_without_wedging_the_sandbox(tmp_path):
    """A predictable refusal must happen before the lease, not inside it.

    Raising inside ``ManagedSimulation`` marks ownership uncertain and the sandbox
    can never publish again. So the extension check runs on a read-only snapshot
    first, and this test asserts both halves: the refusal is bounded, and the
    sandbox is still healthy afterwards.
    """
    root = provision(tmp_path, with_extension=False)
    summary = project(root, now='2026-12-04T00:01:00.000Z')
    assert summary['outcome'] == 'refused'
    assert summary['reason'].startswith('PRECONDITION_NOT_MET')
    # The sandbox still admits a lease, and the extension was not conjured.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        with pytest.raises(ext.ExtensionError):
            ext.validate_extension(lease._conn, required=True)
    # Installing it explicitly then makes the very next cycle succeed.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease.install_f02c_extension()
    assert project(root, now='2026-12-04T00:01:00.000Z')['outcome'] == 'completed'


def test_worker_refuses_while_another_lease_is_held(tmp_path):
    root = provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT):
        summary = project(root, now='2026-12-04T00:01:00.000Z')
    assert summary['outcome'] == 'refused'
    assert summary['reason'].startswith('OWNERSHIP:')


def _competing_lease(root, queue):
    """A real second process contending for the same lease."""
    try:
        with ManagedSimulation(root, environment=ENVIRONMENT):
            queue.put('acquired')
    except BaseException as exc:                       # noqa: BLE001
        queue.put(f'refused:{exc.__class__.__name__}')


def test_two_actual_processes_contend_and_one_loses(tmp_path):
    root = provision(tmp_path)
    ctx = multiprocessing.get_context('spawn')
    queue = ctx.Queue()
    with ManagedSimulation(root, environment=ENVIRONMENT):
        proc = ctx.Process(target=_competing_lease, args=(root, queue))
        proc.start()
        outcome = queue.get(timeout=60)
        proc.join(timeout=60)
        assert proc.exitcode == 0
    assert outcome.startswith('refused:'), outcome
    # The winner's lease is intact and still admits a normal cycle afterwards.
    assert project(root, now='2026-12-04T00:01:00.000Z')['outcome'] == 'completed'


# --------------------------------------------------------------------------- #
# 3. liveness: four reachable states, authority and clock before age
# --------------------------------------------------------------------------- #

def test_no_evidence_is_unknown_not_offline(tmp_path):
    root = provision(tmp_path)
    assert project(root, now='2026-12-04T00:01:00.000Z')['outcome'] == 'completed'
    # C01: no active session is not a permissive predicate, so the node is
    # explicitly not-current rather than merely evidence-free.
    assert liveness_of(root)[0] == 'UNKNOWN'
    assert liveness_of(root)[1] in ('NO_ACCEPTED_EVIDENCE', 'AUTHORITY_NOT_ACTIVE')


def test_receipt_in_the_future_is_never_online(tmp_path):
    """D4: clock validity is evaluated before age.

    A negative age trivially satisfies ``age <= online_seconds``, so a naive
    implementation would report ONLINE for evidence that has not happened yet.
    """
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'), now='2026-12-04T00:10:00Z')
    # Evaluate 5 minutes BEFORE the receipt instant was recorded.
    summary = project(root, now='2026-12-04T00:05:00.000Z')
    assert summary['outcome'] == 'completed'
    assert liveness_of(root) == ('UNKNOWN', 'RECEIPT_IN_FUTURE')


def test_future_receipt_is_never_fresh(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'), now='2026-12-04T00:10:00Z')
    project(root, now='2026-12-04T00:05:00.000Z')
    state, reason, value, _, _ = freshness_of(root)
    assert (state, reason) == ('UNKNOWN', 'RECEIPT_IN_FUTURE')
    assert value is None


def test_liveness_reaches_online_degraded_and_offline(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))

    assert project(root, now='2026-12-04T00:00:30.000Z')['outcome'] == 'completed'
    assert liveness_of(root)[0] == 'ONLINE'

    # 61s > 60s online window, still <= 180s degraded window.
    assert project(root, now='2026-12-04T00:01:01.000Z')['outcome'] == 'completed'
    assert liveness_of(root) == ('DEGRADED', 'EVIDENCE_AGING')

    # 181s > degraded window.
    assert project(root, now='2026-12-04T00:03:01.000Z')['outcome'] == 'completed'
    assert liveness_of(root) == ('OFFLINE', 'EVIDENCE_EXPIRED')


def test_exact_window_boundaries_are_inclusive(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:01:00.000Z')     # exactly 60s
    assert liveness_of(root)[0] == 'ONLINE'
    project(root, now='2026-12-04T00:03:00.000Z')     # exactly 180s
    assert liveness_of(root)[0] == 'DEGRADED'


def test_inactive_authority_overrides_recent_evidence(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Registry(lease, administrator=SyntheticAdministrator()).transition_node(
            'n', 'suspended')
    project(root, now='2026-12-04T00:00:10.000Z')
    assert liveness_of(root) == ('UNKNOWN', 'AUTHORITY_NOT_ACTIVE')


def test_unapproved_policy_never_yields_permissive_status(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    unapproved = FreshnessPolicy(
        policy_id='f02c-unapproved', version=1, approved=False,
        qualification='synthetic_simulation', online_seconds=60,
        degraded_seconds=180, channel_seconds={'*': 240})
    with WorkerClock('2026-12-04T00:00:10.000Z'):
        summary = worker.evaluate_once(root=root, environment=ENVIRONMENT,
                                       policy=unapproved)
    assert summary['outcome'] == 'completed'
    assert liveness_of(root) == ('UNKNOWN', 'THRESHOLD_POLICY_UNAPPROVED')


def test_synthetic_policy_is_labelled_synthetic():
    assert SYNTHETIC_TEST_POLICY.qualification == 'synthetic_simulation'
    assert SYNTHETIC_TEST_POLICY.usable is True


def test_unapproved_or_production_qualified_policy_is_inert():
    """A non-synthetic policy must never produce a permissive status.

    Refusing to *construct* it would be weaker than this: an inert policy cannot
    yield ONLINE/FRESH even if it reaches the projection by another route.
    """
    from iot.f02c_contracts import project_liveness
    production = FreshnessPolicy(
        policy_id='f02c-production', version=1, approved=True,
        qualification='production', online_seconds=60, degraded_seconds=180,
        channel_seconds={'*': 240})
    unapproved = FreshnessPolicy(
        policy_id='f02c-unapproved', version=1, approved=False,
        qualification='synthetic_simulation', online_seconds=60,
        degraded_seconds=180, channel_seconds={'*': 240})
    for policy in (production, unapproved):
        assert policy.usable is False
        verdict = project_liveness(
            policy=policy, last_accepted_receipt_at_utc=RECEIPT,
            authority_active=True, now=RECEIPT)
        assert verdict.state == 'UNKNOWN'
        assert verdict.reason == 'THRESHOLD_POLICY_UNAPPROVED'


def test_inverted_bands_are_refused_at_construction():
    with pytest.raises(PolicyError, match='strictly greater'):
        FreshnessPolicy(policy_id='x', version=1, approved=True,
                        qualification='synthetic_simulation', online_seconds=60,
                        degraded_seconds=60, channel_seconds={'*': 240})
    with pytest.raises(PolicyError, match="explicit '\\*' fallback"):
        FreshnessPolicy(policy_id='x', version=1, approved=True,
                        qualification='synthetic_simulation', online_seconds=60,
                        degraded_seconds=180, channel_seconds={'a': 240})


# --------------------------------------------------------------------------- #
# 4. clock regression is detected and may never improve a subject
# --------------------------------------------------------------------------- #

def test_clock_regression_is_explicit_unknown_not_clamped(tmp_path):
    """C03: regression must not be implemented by substituting the boundary.

    The previous behaviour evaluated against the durable high-water, which could let
    *newly accepted* evidence appear recent. The corrected behaviour reports an
    explicit anomaly and refuses to state any confident status.
    """
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:02:00.000Z')
    assert liveness_of(root)[0] == 'DEGRADED'

    summary = project(root, now='2026-12-04T00:00:10.000Z')   # move backwards
    assert summary['outcome'] == 'completed'
    assert summary['clock_regressed'] is True
    assert liveness_of(root) == ('UNKNOWN', 'CLOCK_REGRESSION')
    rows = scalar(root, "SELECT outcome, reason_code, clock_regressed "
                        "FROM f02c_evaluation_cycle ORDER BY started_at_utc")
    assert ('completed', 'CLOCK_REGRESSION', 1) in rows


def test_high_water_survives_restart_and_never_regresses(tmp_path):
    root = provision(tmp_path)
    project(root, now='2026-12-04T05:00:00.000Z')
    hw = scalar(root, 'SELECT clock_high_water_utc FROM f02c_projection_meta')
    assert hw == [('2026-12-04T05:00:00.000000Z',)]
    # A later, genuinely-forward cycle advances it.
    project(root, now='2026-12-04T06:00:00.000Z')
    assert scalar(root, 'SELECT clock_high_water_utc FROM f02c_projection_meta') == [
        ('2026-12-04T06:00:00.000000Z',)]
    # A backward cycle must not lower it.
    project(root, now='2026-12-04T01:00:00.000Z')
    assert scalar(root, 'SELECT clock_high_water_utc FROM f02c_projection_meta') == [
        ('2026-12-04T06:00:00.000000Z',)]


def test_high_water_writer_itself_refuses_to_regress(tmp_path):
    """The monotonicity guard must live in the write, not only in the caller."""
    root = provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        conn.execute('BEGIN IMMEDIATE')
        repo.advance_clock_high_water(conn, '2026-12-04T05:00:00.000000Z')
        repo.advance_clock_high_water(conn, '2026-12-04T01:00:00.000000Z')
        assert repo.read_clock_high_water(conn) == '2026-12-04T05:00:00.000000Z'
        repo.advance_clock_high_water(conn, '2026-12-04T06:00:00.000000Z')
        assert repo.read_clock_high_water(conn) == '2026-12-04T06:00:00.000000Z'
        lease._commit()


def test_recovery_after_clock_is_corrected(tmp_path):
    """D5: a regression must not freeze the projection permanently."""
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:10:00.000Z')
    assert liveness_of(root)[0] == 'OFFLINE'
    project(root, now='2026-12-04T00:00:05.000Z')             # regress
    assert liveness_of(root) == ('UNKNOWN', 'CLOCK_REGRESSION')
    # Trusted time becomes consistent again and new evidence is accepted.
    accept(root, envelope(sequence=1, event_id='e2'),
           now='2026-12-04T00:10:30.000Z')
    project(root, now='2026-12-04T00:10:35.000Z')
    assert liveness_of(root)[0] == 'ONLINE'


# --------------------------------------------------------------------------- #
# 5. canonical instants: the text-ordering defect is closed
# --------------------------------------------------------------------------- #

def test_canonical_instant_orders_text_correctly():
    whole = canonical_instant('2026-12-04T00:00:00Z')
    half = canonical_instant('2026-12-04T00:00:00.5Z')
    assert whole == '2026-12-04T00:00:00.000000Z'
    assert half == '2026-12-04T00:00:00.500000Z'
    assert (whole < half) is (parse_instant(whole) < parse_instant(half))
    # The raw accepted rendering really would have inverted.
    assert '2026-12-04T00:00:00.5Z' < '2026-12-04T00:00:00Z'


def test_latest_receipt_ranks_by_parsed_instant_not_text(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    # A sub-second receipt, then a whole-second receipt that is genuinely later.
    accept(root, envelope(sequence=0, event_id='e1'), now='2026-12-04T00:00:00.500Z')
    accept(root, envelope(sequence=1, event_id='e2'), now='2026-12-04T00:00:01Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        receipt, event = repo.latest_accepted_receipt(
            lease._conn, environment=ENVIRONMENT, node_id='n')
    assert event is not None
    assert parse_instant(receipt) == parse_instant('2026-12-04T00:00:01Z')


# --------------------------------------------------------------------------- #
# 6. freshness: source-time ordering, three-way value separation
# --------------------------------------------------------------------------- #

def test_fresh_measurement_is_selected_with_its_value(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1', service_value=21.5))
    project(root, now='2026-12-04T00:00:10.000Z')
    state, reason, value, observed, last_known = freshness_of(root)
    assert (state, reason) == ('FRESH', 'RECENT_ELIGIBLE_MEASUREMENT')
    assert value == pytest.approx(21.5)
    assert last_known == pytest.approx(21.5)


def test_old_measurement_arriving_late_does_not_displace_newer_one(tmp_path):
    """§10 binding correction: current measurement is ordered by source time."""
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='new',
                          observed_at='2026-12-04T00:00:00Z',
                          sent_at='2026-12-04T00:00:00Z', service_value=30.0),
           now='2026-12-04T00:00:05Z')
    # An older reading arrives afterwards, crucially with a LATER receipt time, so
    # receipt-time ordering would pick it. It is deliberately only 5 minutes older
    # so the separate 3600s source-age limit cannot be what rejects it: the only
    # rule that can produce the right answer here is source-time ordering.
    accept(root, envelope(sequence=1, event_id='old',
                          observed_at='2026-12-03T23:55:00Z',
                          sent_at='2026-12-03T23:55:00Z', service_value=99.0),
           now='2026-12-04T00:00:06Z')
    project(root, now='2026-12-04T00:00:10.000Z')
    state, _, value, observed, _ = freshness_of(root)
    assert value == pytest.approx(30.0), 'a newly received old value displaced the newer one'
    assert parse_instant(observed) == parse_instant('2026-12-04T00:00:00Z')


def test_measurement_becomes_stale_with_historical_value_retained(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1', service_value=21.5))
    project(root, now='2026-12-04T00:10:00.000Z')     # beyond the 120s window
    state, reason, value, _, last_known = freshness_of(root)
    assert (state, reason) == ('STALE', 'MEASUREMENT_EXPIRED')
    # Current value is retained as the selected eligible measurement, and the
    # historical last-known value is separately preserved.
    assert value == pytest.approx(21.5)
    assert last_known == pytest.approx(21.5)


def test_raw_only_measurement_is_unavailable_not_fresh(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    # A wire unit that is not the profile's declared input: the ingress stores the
    # source faithfully and refuses to claim a normalized value, so it is raw_only.
    accept(root, envelope(sequence=0, event_id='e1', unit='°F'))
    project(root, now='2026-12-04T00:00:10.000Z')
    state, reason, value, _, _ = freshness_of(root)
    assert state == 'UNAVAILABLE'
    assert value is None
    last_attempt = scalar(root, 'SELECT last_attempt_normalization '
                                'FROM f02c_channel_freshness')
    assert last_attempt == [('raw_only',)]


def test_ambiguous_source_order_refuses_to_choose(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    same = '2026-12-04T00:00:00Z'
    accept(root, envelope(sequence=0, event_id='a', observed_at=same, service_value=10.0))
    accept(root, envelope(sequence=1, event_id='b', observed_at=same, service_value=20.0))
    project(root, now='2026-12-04T00:00:05.000Z')
    state, reason, value, _, _ = freshness_of(root)
    assert (state, reason) == ('UNAVAILABLE', 'AMBIGUOUS_MEASUREMENT_ORDER')
    assert value is None


def test_channel_revoked_grant_withdraws_current_eligibility(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:00:10.000Z')
    assert freshness_of(root)[0] == 'FRESH'
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease._conn.execute('BEGIN IMMEDIATE')
        lease._conn.execute(
            "UPDATE iot_channel_grant SET status='revoked' "
            "WHERE grant_kind='telemetry_channel'")
        lease._commit()
    project(root, now='2026-12-04T00:00:20.000Z')
    assert freshness_of(root)[:2] == ('UNAVAILABLE', 'AUTHORITY_NOT_ACTIVE')


# --------------------------------------------------------------------------- #
# 7. evidence-bound upsert: no rewrites, no stale overwrite, real transitions
# --------------------------------------------------------------------------- #

def test_repeated_identical_evaluation_does_not_rewrite(tmp_path):
    """Two cycles on unchanged evidence must leave the row byte-identical."""
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:00:10.000Z')
    first = scalar(root, 'SELECT liveness, reason_code, evaluated_at_utc, '
                         'last_accepted_event_id FROM f02c_node_liveness')
    snapshot = scalar(root, 'SELECT * FROM f02c_node_liveness')
    project(root, now='2026-12-04T00:00:10.000Z')     # identical instant
    assert scalar(root, 'SELECT liveness, reason_code, evaluated_at_utc, '
                        'last_accepted_event_id FROM f02c_node_liveness') == first
    assert scalar(root, 'SELECT * FROM f02c_node_liveness') == snapshot
    # Two cycles still ran: the cycle journal is append-only evidence, not state.
    assert scalar(root, 'SELECT count(*) FROM f02c_evaluation_cycle') == [(2,)]


def test_stale_evidence_cannot_displace_newer_stored_evidence(tmp_path):
    root = provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease._conn
        conn.execute('BEGIN IMMEDIATE')
        base = {
            'mode': 'simulation', 'environment': ENVIRONMENT, 'node_id': 'n',
            'tenant_id': 't', 'liveness': 'ONLINE',
            'reason_code': 'RECENT_ACCEPTED_EVIDENCE',
            'last_accepted_receipt_at_utc': '2026-12-04T00:05:00.000000Z',
            'last_accepted_event_id': 'e-new', 'session_id': 's1', 'boot_id': 'b1',
            'binding_revision': 1, 'policy_id': 'f02c-synthetic-simulation',
            'policy_version': 1, 'evaluated_at_utc': '2026-12-04T00:05:10.000000Z'}
        assert repo.write_liveness(conn, base) == 'insert'
        stale = dict(base, last_accepted_receipt_at_utc='2026-12-04T00:01:00.000000Z',
                     last_accepted_event_id='e-old', liveness='OFFLINE',
                     reason_code='EVIDENCE_EXPIRED')
        assert repo.write_liveness(conn, stale) == 'skip'
        assert conn.execute(
            'SELECT liveness, last_accepted_event_id FROM f02c_node_liveness'
        ).fetchone() == ('ONLINE', 'e-new')
        # Identical re-run is also a skip.
        assert repo.write_liveness(conn, base) == 'skip'
        lease._commit()


def test_legitimate_degradation_is_not_blocked_by_the_guard(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:00:10.000Z')
    assert liveness_of(root)[0] == 'ONLINE'
    # Same evidence, later evaluation: the guard must permit the state change.
    project(root, now='2026-12-04T00:02:00.000Z')
    assert liveness_of(root)[0] == 'DEGRADED'


def test_policy_change_permits_transition_on_unchanged_evidence(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:00:10.000Z')
    assert liveness_of(root)[0] == 'ONLINE'
    tighter = FreshnessPolicy(
        policy_id='f02c-synthetic-simulation', version=2, approved=True,
        qualification='synthetic_simulation', online_seconds=1,
        degraded_seconds=30, channel_seconds={'*': 60})
    # R3/D: a legitimate policy change is an explicit, reviewable registration of a new
    # immutable identity. It is not a silent side effect of constructing an object, and
    # it cannot reuse version 1's identity with different thresholds.
    # R4/A04: a new identity must be adopted *durably*; an in-process registration is
    # no longer sufficient, which is the point of the correction.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        conn = lease.extension_connection(require_extension=True)
        conn.execute('BEGIN IMMEDIATE')
        try:
            contracts.register_policy_identity_durable(
                conn, tighter, registered_at_utc='2026-12-04T00:00:10.000Z')
            lease._commit()
        except BaseException:
            lease._rollback()
            raise
    with WorkerClock('2026-12-04T00:00:10.000Z'):
        worker.evaluate_once(root=root, environment=ENVIRONMENT, policy=tighter)
    state, reason = liveness_of(root)
    assert state == 'DEGRADED'
    assert scalar(root, 'SELECT policy_version FROM f02c_node_liveness') == [(2,)]


# --------------------------------------------------------------------------- #
# 8. device claims stay claims
# --------------------------------------------------------------------------- #

def test_device_claim_is_stored_separately_and_labelled(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(kind='heartbeat', sequence=0, event_id='h1'))
    project(root, now='2026-12-04T00:00:10.000Z')
    row = scalar(root, "SELECT claimed_value, authority FROM f02c_device_claim "
                       "WHERE claim_kind='liveness' AND channel_id=''")
    assert row == [('online', 'device_claim')]
    # The server verdict is derived from receipts, not from the claim.
    assert liveness_of(root)[0] == 'ONLINE'


def test_offline_never_implies_physical_state(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T05:00:00.000Z')
    assert liveness_of(root)[0] == 'OFFLINE'
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        cols = [r[1] for r in lease._conn.execute(
            'PRAGMA table_info(f02c_node_liveness)')]
    for forbidden in ('pump', 'valve', 'window', 'actuation', 'physical',
                      'irrigation'):
        assert not any(forbidden in c for c in cols), forbidden


# --------------------------------------------------------------------------- #
# 9. scoped internal read
# --------------------------------------------------------------------------- #

def test_scope_read_returns_labelled_view(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        view = node_view(lease._conn, scope=ReadScope(
            tenant_ids=frozenset({'t'}), environment=ENVIRONMENT,
            node_scope=True), node_id='n')
    assert view['liveness']['state'] == 'ONLINE'
    assert view['physical_state'] == 'NOT_DETERMINED'
    assert view['policy']['production_thresholds_approved'] is False
    assert view['channels'][0]['scope']['plot_key'] == 'plot'


def test_foreign_scope_is_refused_without_disclosure(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        foreign = ReadScope(tenant_ids=frozenset({'someone-else'}),
                            environment=ENVIRONMENT)
        with pytest.raises(ScopeRefused) as exc:
            node_view(lease._conn, scope=foreign, node_id='n')
        # Non-disclosing: the message reveals nothing about the node.
        assert 'n' not in str(exc.value)
        assert 't' not in str(exc.value).replace('scope', '')


def test_channel_scope_filter_cannot_widen_results(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='e1'))
    project(root, now='2026-12-04T00:00:10.000Z')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        other = ReadScope(tenant_ids=frozenset({'t'}), environment=ENVIRONMENT,
                          farm_key='other-farm')
        from iot.f02c_read import channel_status
        assert channel_status(lease._conn, scope=other, node_id='n') == []


def test_no_http_route_is_defined_in_this_checkpoint():
    contract = published_http_contract()
    assert contract['status'] == 'DEFERRED_TO_G01'
    assert contract['authorization'].startswith('REQUIRES_')
    assert len(contract['prohibitions']) == 3
    import iot.f02c_read as read
    assert not hasattr(read, 'router')
    assert not hasattr(read, 'app')


# --------------------------------------------------------------------------- #
# 10. standalone worker entrypoint
# --------------------------------------------------------------------------- #

def test_entrypoint_runs_one_cycle_and_exits_zero(tmp_path):
    root = provision(tmp_path)
    assert worker.main(['--root', str(root), '--environment', ENVIRONMENT]) == 0
    assert scalar(root, 'SELECT count(*) FROM f02c_evaluation_cycle') == [(1,)]


def test_entrypoint_reports_ownership_failure_with_nonzero_exit(tmp_path):
    root = provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT):
        code = worker.main(['--root', str(root), '--environment', ENVIRONMENT])
    assert code == 3


def test_worker_module_imports_no_api_or_web_dependency():
    """The worker must be runnable with no API, Flutter or HTTP stack present."""
    source = open(worker.__file__, encoding='utf-8').read()
    for forbidden in ('import api', 'from api', 'fastapi', 'flask', 'uvicorn',
                      'starlette', 'requests', 'httpx'):
        assert forbidden not in source, forbidden


def test_worker_does_not_open_its_own_writer(tmp_path):
    """Ownership proof: the worker can only write through the leased connection.

    The worker does read one immutable snapshot, but only to decide up-front whether
    it should run at all. It must never obtain a writable connection of its own.
    """
    source = open(worker.__file__, encoding='utf-8').read()
    for forbidden in ('sqlite3.connect', '_writer', 'mode=rw', 'mode=rwc',
                      'PRAGMA writable_schema'):
        assert forbidden not in source, forbidden
    # The only SQLite opener it names is the read-only snapshot helper.
    assert '_readonly' in source
    assert source.count('sqlite3') <= 2
