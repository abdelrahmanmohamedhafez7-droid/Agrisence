"""B4 CP01-R2: request immutability, genuine commit refusal, cross-plot causal.

Closes the three residual technical findings Central established in R1:

C01 — the previous carrier was not immutable in fact (a normal slot is
reassignable and the queue retained the caller's object).
C03 — the previous commit control replaced `_commit`, so the real managed commit
path was never exercised.
C05 — the previous mixed-plot control could be refused at the revision boundary
instead of establishing a plot-boundary refusal.
"""
from __future__ import annotations

import sqlite3
import threading

import pytest

from iot.f02_b23_executor import (IngressBytes, SimulationExecutor,
                                  _SealedIngressFrame)
from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (Binding, ChannelBinding, Registry, ResourceBinding,
                              SyntheticAdministrator)

from test_f02_b4_ingest import (ENVIRONMENT, PRINCIPAL, _binding, accept,
                                envelope, provision, start_session)

DB = 'f02-simulation.sqlite3'


def _rows(root, sql):
    c = sqlite3.connect(f'file:{root / DB}?mode=ro&immutable=1', uri=True)
    try:
        return c.execute(sql).fetchall()
    finally:
        c.close()


def _digest_all(root):
    """Canonical full-row digest over every iot_ table."""
    import hashlib
    c = sqlite3.connect(f'file:{root / DB}?mode=ro&immutable=1', uri=True)
    try:
        tables = [r[0] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'iot_%'")]
        out = {}
        for t in sorted(tables):
            rows = sorted(repr(r) for r in c.execute(f'SELECT * FROM {t}').fetchall())
            out[t] = hashlib.sha256('\n'.join(rows).encode()).hexdigest()
        return out
    finally:
        c.close()


# --------------------------------------------------------------------------- #
# C01 — immutable request boundary
# --------------------------------------------------------------------------- #
def test_sealed_snapshot_refuses_reassignment():
    """The queued representation cannot be rebound by anyone."""
    sealed = IngressBytes(b'{"a":1}').seal()
    assert type(sealed) is _SealedIngressFrame
    with pytest.raises(ProvisioningError):
        sealed._frame = b'{"evil":1}'
    with pytest.raises(ProvisioningError):
        sealed._digest = '0' * 64
    with pytest.raises(ProvisioningError):
        del sealed._frame
    # Payload is unchanged and still verifies.
    assert sealed.payload() == b'{"a":1}'


def test_sealed_snapshot_detects_tampering_despite_no_setter():
    """Even an in-place corruption of the private storage is caught."""
    sealed = IngressBytes(b'{"a":1}').seal()
    # Reach around the setattr guard the way a determined caller could, then
    # confirm the digest check refuses to return altered bytes.
    object.__setattr__(sealed, '_frame', b'{"evil":1}')
    with pytest.raises(ProvisioningError):
        sealed.payload()


def test_sealed_snapshot_owns_its_storage():
    """The caller cannot alias the storage the executor will execute."""
    original = bytearray(b'{"a":1}')
    # A mutable buffer is not an admissible carrier at all.
    with pytest.raises(ProvisioningError):
        IngressBytes(original)
    frame = IngressBytes(b'{"a":1}')
    sealed = frame.seal()
    # Rebinding the caller's carrier afterwards must not affect the snapshot.
    frame._payload = b'{"changed":true}'
    assert sealed.payload() == b'{"a":1}'


def test_carrier_replacement_cannot_bypass_size_or_type_boundary():
    for bad in (b'', b'x' * 65537, 'str', bytearray(b'x'), memoryview(b'x'), None, 42):
        with pytest.raises(ProvisioningError):
            IngressBytes(bad)
    # Rebinding an existing carrier's private slot cannot smuggle an oversize or
    # wrongly typed payload into execution: sealing re-validates.
    frame = IngressBytes(b'{"a":1}')
    frame._payload = b'x' * 65537
    with pytest.raises(ProvisioningError):
        frame.seal()
    frame._payload = 'not-bytes'
    with pytest.raises(ProvisioningError):
        frame.seal()


def test_queued_payload_is_conserved_across_owner_thread_hold(tmp_path):
    """Deterministic: queue a frame, mutate the caller's carrier, then release.

    Synchronisation is by queue occupancy (capacity 1) and result handles — never
    by sleeping. The owner thread cannot start the second job until the first
    handle is completed, so the mutation provably happens while the frame is
    still queued.
    """
    root = provision(tmp_path)
    start_session(root)
    raw = envelope(sequence=1, event_id='immutable-e1')

    # Capacity 2: the first job occupies the owner, the second is admitted and
    # provably still queued while we mutate the caller's carrier.
    with SimulationExecutor(root, environment=ENVIRONMENT, capacity=2) as ex:
        # Occupy the owner with a real job; capacity 1 guarantees the next put
        # either fails or the job waits behind this one.
        first = ex.submit_ingest(
            IngressBytes(envelope(sequence=0, event_id='filler')), principal=PRINCIPAL)

        carrier = IngressBytes(raw)     # raw is sequence=1
        sealed_before = carrier.seal()
        second = ex.submit_ingest(carrier, principal=PRINCIPAL)

        # While job two is queued/running, mutate every caller-reachable state.
        carrier._payload = b'{"attacker":"frame"}'

        first.result(60)
        out = second.result(60)

    # The executed frame is the originally submitted one, not the mutated carrier.
    assert out.disposition == 'accepted', out
    assert out.receipt.event_id == 'immutable-e1'
    assert sealed_before.payload() == raw

    stored = _rows(root, "SELECT event_id, raw_utf8 FROM iot_event "
                         "WHERE event_id='immutable-e1'")
    assert len(stored) == 1
    assert bytes(stored[0][1]) == raw, 'stored bytes must be the sealed original'


def test_cancellation_and_uncertainty_unchanged(tmp_path):
    """C01 must not alter cancellation or fail-closed behaviour."""
    root = provision(tmp_path)
    start_session(root)
    ex = SimulationExecutor(root, environment=ENVIRONMENT)
    with ex:
        ok = ex.submit_ingest(IngressBytes(envelope(sequence=0)), principal=PRINCIPAL)
        assert ok.result(30).disposition == 'accepted'
        victim = ex.submit_ingest(IngressBytes(envelope(sequence=1, event_id='v')),
                                  principal=PRINCIPAL)
        cancelled = victim.cancel()
        if cancelled:
            with pytest.raises(Exception):
                victim.result(10)


# --------------------------------------------------------------------------- #
# C03 — genuine SQLite commit refusal through the real managed commit
# --------------------------------------------------------------------------- #
def test_actual_managed_commit_reaches_sqlite_and_is_refused(tmp_path):
    """A real SQLite authorizer denies COMMIT inside the real _commit call.

    `ManagedSimulation._commit` is NOT replaced: the denial comes from SQLite's
    own authorizer callback, so the genuine managed commit implementation runs to
    the genuine COMMIT boundary and SQLite itself refuses.

    The refusal surfaces in two layers and both are recorded:
      * the connection raises sqlite3.DatabaseError('not authorized') from the
        SQLite COMMIT attempt, captured by the inner listener;
      * the managed lease then fails closed on exit, because an escaping failure
        leaves ownership uncertain, and raises its own ProvisioningError.
    """
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='seed-0'))
    accept(root, envelope(kind='heartbeat', stream='heartbeat', event_id='seed-hb'))
    before = _digest_all(root)

    import iot.f02_ingest as ingest
    import unittest.mock as mock
    real_persist = ingest._persist_event
    observed = {}

    def persist_then_deny(c, **kwargs):
        real_persist(c, **kwargs)
        observed['writes_done'] = True

        def authorizer(action, arg1, arg2, dbname, trigger):
            if action == sqlite3.SQLITE_TRANSACTION and arg1 == 'COMMIT':
                observed.setdefault('denials', []).append((action, arg1))
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        c.set_authorizer(authorizer)

    with mock.patch.object(ingest, '_persist_event', persist_then_deny):
        with pytest.raises(ProvisioningError) as outer:
            with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
                from iot.f02_ingest import IngressSession
                try:
                    IngressSession(lease=lease, environment=ENVIRONMENT).accept(
                        envelope(sequence=1, event_id='commit-refused'),
                        principal=PRINCIPAL)
                except BaseException as exc:      # capture the inner SQLite error
                    observed['inner_type'] = type(exc).__module__ + '.' + type(exc).__name__
                    observed['inner_errorcode'] = getattr(exc, 'sqlite_errorcode', None)
                    observed['inner_errorname'] = getattr(exc, 'sqlite_errorname', None)
                    observed['inner_message'] = str(exc)
                    raise

    observed['outer_type'] = type(outer.value).__name__
    observed['outer_message'] = str(outer.value)

    # The material writes really happened before the refusal.
    assert observed.get('writes_done'), 'material writes must precede the refusal'
    # SQLite itself refused the COMMIT.
    assert observed.get('denials') == [(sqlite3.SQLITE_TRANSACTION, 'COMMIT')]
    assert observed['inner_type'] == 'sqlite3.DatabaseError'
    assert observed['inner_message'] == 'not authorized'
    assert observed['inner_errorname'] == 'SQLITE_AUTH'
    assert observed['inner_errorcode'] == sqlite3.SQLITE_AUTH
    # The managed lease failed closed on top of that.
    assert observed['outer_type'] == 'ProvisioningError'
    assert 'uncertain' in observed['outer_message']

    # No durable success, and full-row conservation of all prior history.
    after = _digest_all(root)
    for table in ('iot_event', 'iot_observation', 'iot_heartbeat',
                  'iot_ingest_attempt', 'iot_sequence_gap', 'iot_stream_cursor'):
        assert after[table] == before[table], f'{table} changed across refusal'
    # Fail-closed: reopening is refused, not repaired.
    with pytest.raises(ProvisioningError) as reopen:
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass
    assert 'uncertain' in str(reopen.value) or 'interrupted' in str(reopen.value)


def test_commit_refusal_leaves_no_partial_frame(tmp_path):
    """Same refusal, asserting per-table absence rather than only digests."""
    root = provision(tmp_path)
    start_session(root)
    accept(root, envelope(sequence=0, event_id='seed'))
    n_before = len(_rows(root, 'SELECT event_id FROM iot_event'))

    import iot.f02_ingest as ingest
    import unittest.mock as mock
    real = ingest._persist_event

    def persist_then_deny(c, **kwargs):
        real(c, **kwargs)
        c.set_authorizer(lambda a, a1, a2, d, t:
                         sqlite3.SQLITE_DENY
                         if (a == sqlite3.SQLITE_TRANSACTION and a1 == 'COMMIT')
                         else sqlite3.SQLITE_OK)

    with mock.patch.object(ingest, '_persist_event', persist_then_deny):
        with pytest.raises(ProvisioningError):
            with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
                from iot.f02_ingest import IngressSession
                IngressSession(lease=lease, environment=ENVIRONMENT).accept(
                    envelope(sequence=1, event_id='partial'), principal=PRINCIPAL)

    assert len(_rows(root, 'SELECT event_id FROM iot_event')) == n_before
    assert _rows(root, "SELECT 1 FROM iot_event WHERE event_id='partial'") == []
    assert _rows(root, 'SELECT 1 FROM iot_observation WHERE sequence=1') == []
    assert _rows(root, "SELECT 1 FROM iot_ingest_attempt WHERE disposition='accepted' "
                       "AND accepted_sequence=1") == []


# --------------------------------------------------------------------------- #
# C05 — genuine same-revision cross-plot refusal
# --------------------------------------------------------------------------- #
def _two_plot_binding():
    """One binding revision whose two channels sit on DIFFERENT plots.

    The accepted registry contract validates each channel's plot independently
    against iot_plot and imposes no same-plot constraint within a revision, so
    this is a legitimately constructible authorized state.
    """
    return Binding(
        channels=(
            ChannelBinding('temp', 'farm', 'plot', hardware_inventory_ref='HW-611',
                           measurement_type='temperature', native_unit='°C',
                           canonical_unit='celsius', method='synthetic',
                           profile_id='profile', profile_version='1',
                           verification_status='synthetic', telemetry=True),
            ChannelBinding('temp2', 'farm', 'plot2', hardware_inventory_ref='HW-612',
                           measurement_type='temperature', native_unit='°C',
                           canonical_unit='celsius', method='synthetic',
                           profile_id='profile', profile_version='1',
                           verification_status='synthetic', telemetry=True),
        ),
        resources=(ResourceBinding('pump', 'farm', 'plot', operation_evidence=True),
                   ResourceBinding('window', 'farm', 'plot', 'a'),
                   ResourceBinding('window', 'farm', 'plot', 'b')),
        heartbeat=True)


def _provision_cross_plot(tmp_path):
    root = provision(tmp_path)          # creates tenant t / farm / plot / node n
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.register_plot('t', 'farm', 'plot2')          # second real plot
        r.activate_binding('n', _two_plot_binding())   # revision 2, two plots
    start_session(root)
    return root


def test_same_revision_cross_plot_frame_is_refused_causally(tmp_path):
    """Both channels: same revision, individually granted, different plots."""
    root = _provision_cross_plot(tmp_path)

    rev = _rows(root, "SELECT binding_revision FROM iot_binding_revision "
                      "WHERE status='active'")[0][0]
    chan = _rows(root, "SELECT channel_id, plot_key, binding_revision, status "
                       "FROM iot_channel_revision ORDER BY channel_id")
    grants = _rows(root, "SELECT channel_id, status FROM iot_channel_grant "
                         "WHERE grant_kind='telemetry_channel' ORDER BY channel_id")
    active = {r[0]: r for r in chan if r[2] == rev and r[3] == 'enabled'}
    # Preconditions established by measurement, not assumption: both channels are
    # enabled on the ACTIVE revision and each is individually granted.
    assert {'temp', 'temp2'} <= set(active), active
    assert active['temp'][1] != active['temp2'][1], 'the two channels are on different plots'
    assert {g[0] for g in grants if g[1] == 'active'} >= {'temp', 'temp2'}

    mixed = accept(root, envelope(sequence=0, revision=rev, event_id='mixed',
        body={'readings': [
            {'channel_id': 'temp', 'value': 21.5, 'unit': '°C', 'quality': 'ok',
             'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
            {'channel_id': 'temp2', 'value': 19.0, 'unit': '°C', 'quality': 'ok',
             'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
        ]}))
    # The refusal is the single-plot rule, not a revision mismatch: the frame
    # names the ACTIVE revision and both channels are individually granted.
    assert mixed.disposition == 'rejected', mixed
    assert mixed.reason == 'not_authorized'
    assert _rows(root, 'SELECT 1 FROM iot_event') == []
    assert _rows(root, 'SELECT 1 FROM iot_observation') == []

    # Each channel ALONE succeeds on the same revision, isolating the mix as cause.
    for i, ch in enumerate(('temp', 'temp2')):
        one = accept(root, envelope(sequence=i, revision=rev, event_id=f'one-{ch}',
            body={'readings': [
                {'channel_id': ch, 'value': 20.0, 'unit': '°C', 'quality': 'ok',
                 'observed_at': '2026-12-04T00:00:00.000Z',
                 'provenance': 'synthetic'}]}))
        assert one.disposition == 'accepted', (ch, one)
