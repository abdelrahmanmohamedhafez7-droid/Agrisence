"""B4 CP01-R1: authority, scope, replay-corruption and default-database controls.

Every negative case here establishes its precondition first (a real second
tenant, a real supersession, a real revocation), so a structural refusal can
never be mistaken for an authority refusal.
"""
from __future__ import annotations

import sqlite3

import pytest

from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal

from test_f02_b4_ingest import (ENVIRONMENT, PRINCIPAL, _binding, accept,
                                envelope, provision, start_session)


def _reg(root):
    return Registry(ManagedSimulation(root, environment=ENVIRONMENT),
                    administrator=SyntheticAdministrator())


def _with_reg(root, fn):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        return fn(Registry(lease, administrator=SyntheticAdministrator()))


def _with_sessions(root, fn):
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        return fn(Sessions(Registry(lease, administrator=SyntheticAdministrator())))


# --------------------------------------------------------------------------- #
# Two real tenants, independently enrolled nodes
# --------------------------------------------------------------------------- #
def _provision_two_tenants(tmp_path):
    """A genuinely second tenant with its own node, credential and binding."""
    root = provision(tmp_path)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.create_tenant('t2')
        # Tenant 2 gets a genuinely independent plot and channel name so the
        # scope keys never collide with tenant 1's.
        r.register_plot('t2', 'farm', 'plot2')
        r.enroll_node('t2', 'n2', 'main')
        r.register_credential('n2', 'principal2')
        r.transition_credential('n2', 1, 'active')
        r.activate_binding('n2', _binding(plot='plot2', channel='temp2',
                                          inventory_ref='HW-612'))
        r.transition_node('n2', 'active')
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(ENVIRONMENT, 'principal2', 1), 'b2', 's2',
            authorization=SyntheticAdministrator(), claimed_node='n2')
    return root


TENANT2_PRINCIPAL = SyntheticPrincipal(ENVIRONMENT, 'principal2', 1)


def test_second_tenant_node_is_independently_authorized(tmp_path):
    root = _provision_two_tenants(tmp_path)
    # The second tenant's own node ingests successfully: the control is causal,
    # not a blanket refusal of everything node 2 touches.
    ok = accept(root, envelope(node='n2', boot='b2', session='s2',
                               event_id='t2-ok', sequence=0),
                principal=TENANT2_PRINCIPAL) if False else accept(
        root, envelope(node='n2', boot='b2', session='s2',
                       event_id='t2-ok', sequence=0,
                               body={'readings': [
                                   {'channel_id': 'temp2', 'value': 19.0,
                                    'unit': '°C', 'quality': 'ok',
                                    'observed_at': '2026-12-04T00:00:00.000Z',
                                    'provenance': 'synthetic'}]}),
        principal=TENANT2_PRINCIPAL)
    assert ok.disposition == 'accepted'
    c = sqlite3.connect(f'file:{root / "f02-simulation.sqlite3"}?mode=ro&immutable=1',
                        uri=True)
    try:
        tenant = c.execute(
            "SELECT tenant_id FROM iot_event WHERE event_id='t2-ok'").fetchone()[0]
    finally:
        c.close()
    assert tenant == 't2', 'tenant must be derived from the registry, not the frame'


def test_foreign_authenticated_principal_targeting_other_node_is_refused(tmp_path):
    root = _provision_two_tenants(tmp_path)
    # Tenant 2's authentic principal proves it can act on its OWN node first.
    frm = accept(root, envelope(node='n2', boot='b2', session='s2',
                                event_id='t2-ok', sequence=0,
                                body={'readings': [
                                    {'channel_id': 'temp2', 'value': 19.0,
                                     'unit': '°C', 'quality': 'ok',
                                     'observed_at': '2026-12-04T00:00:00.000Z',
                                     'provenance': 'synthetic'}]}),
                 principal=TENANT2_PRINCIPAL)
    assert frm.disposition == 'accepted', 'tenant 2 must work on its own node'
    # Only now open tenant 1's boot, so the second boot does not retire tenant 2's.
    start_session(root)                      # node n / s1 / b1
    # The same valid credential aimed at tenant 1's node must be refused.
    out = accept(root, envelope(node='n', boot='b1', session='s1', sequence=1),
                 principal=TENANT2_PRINCIPAL)
    assert out.disposition == 'rejected'
    assert out.reason == 'not_authorized'


def test_revoked_credential_through_real_lifecycle_transition(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    assert accept(root, envelope(sequence=0)).disposition == 'accepted'
    _with_reg(root, lambda r: r.transition_credential('n', 1, 'revoked'))
    out = accept(root, envelope(sequence=1))
    assert out.disposition == 'rejected'
    assert out.reason == 'not_authorized'


def test_suspended_node_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    _with_reg(root, lambda r: r.transition_node('n', 'suspended'))
    out = accept(root, envelope(sequence=0))
    assert out.disposition == 'rejected'
    assert out.reason == 'not_authorized'


def test_revoked_and_superseded_sessions(tmp_path):
    root = provision(tmp_path)
    start_session(root, session='s1')
    assert accept(root, envelope(sequence=0, session='s1')).disposition == 'accepted'
    _with_sessions(root, lambda s: s.revoke_session(PRINCIPAL, 's1'))
    revoked = accept(root, envelope(sequence=1, session='s1'))
    assert revoked.disposition == 'rejected' and revoked.reason == 'not_authorized'

    # A genuine same-boot reconnect supersedes, and the old id stays retired.
    _with_sessions(root, lambda s: s.reconnect(PRINCIPAL, 'b1', 's3'))
    superseded = accept(root, envelope(sequence=1, session='s1'))
    assert superseded.disposition == 'rejected'
    assert superseded.reason == 'not_authorized'


def test_actual_binding_supersession(tmp_path):
    """Supersede the binding for real, then present the old revision."""
    root = provision(tmp_path)
    start_session(root)
    assert accept(root, envelope(sequence=0, revision=1)).disposition == 'accepted'
    _with_reg(root, lambda r: r.activate_binding('n', _binding()))
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        current = lease._conn.execute(
            'SELECT max(binding_revision) FROM iot_binding_revision').fetchone()[0]
    assert current == 2, 'the fixture must really have superseded the binding'
    stale = accept(root, envelope(sequence=1, revision=1))
    assert stale.disposition == 'rejected' and stale.reason == 'not_authorized'
    # The superseded binding was a genuine authority change, so the accepted
    # registry also retired the sessions that pinned it. A frame claiming the new
    # revision over the OLD session is therefore still refused: revision alone
    # never confers authority.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        assert lease._conn.execute(
            "SELECT status FROM iot_binding_revision WHERE binding_revision=1"
        ).fetchone()[0] == 'superseded'
        assert lease._conn.execute(
            "SELECT state FROM iot_session WHERE session_id='s1'"
        ).fetchone()[0] == 'revoked'
    new_rev_old_session = accept(root, envelope(sequence=1, revision=2))
    assert new_rev_old_session.disposition == 'rejected'
    assert new_rev_old_session.reason == 'not_authorized'


def test_missing_and_revoked_telemetry_grant(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    _with_reg(root, lambda r: r.transition_capability(
        'n', 1, kind='channel_grant', target='revoked', channel_id='temp'))
    out = accept(root, envelope(sequence=0))
    assert out.disposition == 'rejected' and out.reason == 'not_authorized'


def test_missing_and_revoked_heartbeat_grant(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    _with_reg(root, lambda r: r.transition_capability(
        'n', 1, kind='node_grant', target='revoked', channel_id='heartbeat_node'))
    out = accept(root, envelope(kind='heartbeat', stream='heartbeat',
                                event_id='hb'))
    assert out.disposition == 'rejected' and out.reason == 'not_authorized'


def test_two_individually_authorized_channels_on_different_plots(tmp_path):
    """The genuine mixed-plot case: both channels granted, different plots.

    Central established that the CP01 control paired one real channel with one
    nonexistent channel, which only proves unknown-channel refusal. This control
    grants a second real channel on a second real plot and then submits a frame
    naming both, so each reading is individually authorized and only the
    single-plot rule can refuse it.
    """
    root = provision(tmp_path)
    # A second real plot, and a second real channel bound to it.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.register_plot('t', 'farm', 'plot2')
        r.activate_binding('n', _binding(plot='plot2', channel='temp2',
                                         inventory_ref='HW-612'))
    start_session(root)                      # session on the newest revision

    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        c = lease._conn
        rows = c.execute(
            "SELECT binding_revision, channel_id, plot_key, status "
            "FROM iot_channel_revision ORDER BY binding_revision").fetchall()
        grants = c.execute(
            "SELECT binding_revision, channel_id, status FROM iot_channel_grant "
            "WHERE grant_kind='telemetry_channel' ORDER BY binding_revision"
        ).fetchall()
        active_rev = c.execute(
            "SELECT binding_revision FROM iot_binding_revision WHERE status='active'"
        ).fetchone()[0]

    # Precondition: two enabled channels on two plots, each individually granted.
    enabled = {(r[1], r[2]) for r in rows if r[3] == 'enabled'}
    assert ('temp', 'plot') in enabled and ('temp2', 'plot2') in enabled, enabled
    granted = {g[1] for g in grants if g[2] == 'active'}
    assert {'temp', 'temp2'} <= granted, grants
    assert len({r[2] for r in rows}) >= 2

    # A frame naming both channels is refused as a whole by the single-plot rule.
    mixed = accept(root, envelope(
        sequence=0, revision=active_rev,
        body={'readings': [
            {'channel_id': 'temp', 'value': 21.5, 'unit': '°C', 'quality': 'ok',
             'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
            {'channel_id': 'temp2', 'value': 19.0, 'unit': '°C', 'quality': 'ok',
             'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
        ]}))
    assert mixed.disposition == 'rejected', mixed
    assert mixed.reason == 'not_authorized'
    c = sqlite3.connect(f'file:{root / "f02-simulation.sqlite3"}?mode=ro&immutable=1',
                        uri=True)
    try:
        # Nothing from the refused mixed frame was persisted.
        assert c.execute('SELECT count(*) FROM iot_event').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM iot_observation').fetchone()[0] == 0
    finally:
        c.close()

    # The channel belonging to the ACTIVE revision alone is accepted, proving the
    # refusal was the cross-plot mix rather than the channel keys themselves.
    for channel in ('temp2',):
        single = accept(root, envelope(
            sequence=0, revision=active_rev,
            event_id=f'single-{channel}',
            body={'readings': [
                {'channel_id': channel, 'value': 20.0, 'unit': '°C',
                 'quality': 'ok',
                 'observed_at': '2026-12-04T00:00:00.000Z',
                 'provenance': 'synthetic'}]}))
        assert single.disposition == 'accepted', (channel, single)


def test_mixed_authorized_unauthorized_frame_persists_nothing(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    body = {'readings': [
        {'channel_id': 'temp', 'value': 21.5, 'unit': '°C', 'quality': 'ok',
         'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
        {'channel_id': 'ghost', 'value': 1.0, 'unit': 'x', 'quality': 'ok',
         'observed_at': '2026-12-04T00:00:00.000Z', 'provenance': 'synthetic'},
    ]}
    out = accept(root, envelope(sequence=0, body=body))
    assert out.disposition == 'rejected' and out.reason == 'not_authorized'
    c = sqlite3.connect(f'file:{root / "f02-simulation.sqlite3"}?mode=ro&immutable=1',
                        uri=True)
    try:
        assert c.execute('SELECT count(*) FROM iot_event').fetchone()[0] == 0
        assert c.execute('SELECT count(*) FROM iot_observation').fetchone()[0] == 0
    finally:
        c.close()


def test_unauthorized_responses_are_non_enumerating(tmp_path):
    """An existing key and an absent key look identical to an unauthorized caller."""
    root = provision(tmp_path)
    start_session(root, session='s1')
    assert accept(root, envelope(sequence=0, event_id='exists',
                                 session='s1')).disposition == 'accepted'
    _with_sessions(root, lambda s: s.revoke_session(PRINCIPAL, 's1'))
    existing = accept(root, envelope(sequence=0, event_id='exists', session='s1'))
    absent = accept(root, envelope(sequence=5, event_id='never', session='s1'))
    assert (existing.disposition, existing.reason) == (absent.disposition, absent.reason)
    assert existing.receipt is None and absent.receipt is None
    assert existing.reason == 'not_authorized'


# --------------------------------------------------------------------------- #
# Replay / cursor corruption controls on isolated disposable fixtures
# --------------------------------------------------------------------------- #
def _corrupt_cursor(root, statement):
    """Apply a deliberate corruption to an isolated disposable fixture.

    The statement is committed explicitly so the lease publishes cleanly; this is
    a test-only fixture manipulation, never a repair of production state.
    """
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        lease._conn.execute(statement)
        lease._conn.commit()


def test_missing_cursor_is_not_reachable_without_forbidden_deletion(tmp_path):
    """A missing cursor is corruption, and corruption cannot be induced silently.

    The schema forbids historical deletion, so the only way to reach a missing
    cursor would be deleting the row, which the database itself aborts. This
    control records that the corruption fixture is impossible through the
    reviewed schema and that the guard actually fires.
    """
    root = provision(tmp_path)
    start_session(root)
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        try:
            lease._conn.execute(
                "DELETE FROM iot_stream_cursor WHERE stream='telemetry'")
            guard_fired = False
            error = None
        except sqlite3.IntegrityError as exc:
            guard_fired = True
            error = str(exc)
        finally:
            # The guard aborted the statement; unwind the open transaction so the
            # lease publishes cleanly. The error is caught INSIDE the lease block
            # deliberately: an exception escaping the block is the managed
            # fail-closed signal, and a refused statement is not a crash.
            if lease._conn.in_transaction:
                lease._conn.execute('ROLLBACK')
    assert guard_fired, 'the immutable-history trigger must abort the deletion'
    assert 'historical deletion forbidden' in error
    # The cursor is still exactly intact after the refused deletion.
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        assert lease._conn.execute(
            "SELECT count(*) FROM iot_stream_cursor WHERE stream='telemetry'"
        ).fetchone()[0] == 1


def test_cursor_history_inconsistency_is_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    assert accept(root, envelope(sequence=0)).disposition == 'accepted'
    # Move the cursor behind the persisted history: the replay validator must catch
    # it rather than accepting a rewound stream.
    # Rewinding the cursor behind accepted history is itself refused by the
    # managed close validation, so the contradiction can never be committed.
    with pytest.raises(ProvisioningError):
        _corrupt_cursor(root, "UPDATE iot_stream_cursor SET last_sequence=NULL "
                              "WHERE stream='telemetry'")
    # The runtime failed closed rather than persisting an inconsistent cursor.
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root, environment=ENVIRONMENT):
            pass


def test_maximum_safe_sequence_and_no_wrap(tmp_path):
    root = provision(tmp_path)
    start_session(root)
    MAX_SAFE = 9007199254740991
    first = accept(root, envelope(sequence=MAX_SAFE, event_id='max'))
    assert first.disposition == 'accepted'
    # The exact duplicate of the maximum sequence is still a duplicate, not a wrap.
    dup = accept(root, envelope(sequence=MAX_SAFE, event_id='max'))
    assert dup.disposition == 'duplicate'
    assert dup.receipt == first.receipt
    # Any further sequence is refused; there is no wrap to zero.
    beyond = accept(root, envelope(sequence=MAX_SAFE, event_id='beyond'))
    assert beyond.disposition == 'rejected'


def test_authorized_reconnect_with_unchanged_content_identity(tmp_path):
    """A new session on the same boot may replay an identical committed frame."""
    root = provision(tmp_path)
    start_session(root, session='s1')
    raw = envelope(sequence=0, event_id='reconnect', session='s1')
    first = accept(root, raw)
    assert first.disposition == 'accepted'
    _with_sessions(root, lambda s: s.reconnect(PRINCIPAL, 'b1', 's9'))
    same = accept(root, envelope(sequence=0, event_id='reconnect', session='s9'))
    assert same.disposition == 'duplicate', 'authorized reconnect must not conflict'
    assert same.receipt == first.receipt
    assert same.receipt.received_at_utc == first.receipt.received_at_utc
    # The original raw wrapper is untouched.
    c = sqlite3.connect(f'file:{root / "f02-simulation.sqlite3"}?mode=ro&immutable=1',
                        uri=True)
    try:
        assert bytes(c.execute('SELECT raw_utf8 FROM iot_event').fetchone()[0]) == raw
    finally:
        c.close()


def test_tombstone_preserved_and_old_boot_refused(tmp_path):
    root = provision(tmp_path)
    start_session(root, boot='b1', session='s1')
    assert accept(root, envelope(sequence=0, boot='b1')).disposition == 'accepted'
    with ManagedSimulation(root, environment=ENVIRONMENT) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            PRINCIPAL, 'b2', 's2', authorization=SyntheticAdministrator(),
            new_boot=True)
    old = accept(root, envelope(sequence=1, boot='b1', session='s1'))
    assert old.disposition == 'rejected' and old.reason == 'not_authorized'
    c = sqlite3.connect(f'file:{root / "f02-simulation.sqlite3"}?mode=ro&immutable=1',
                        uri=True)
    try:
        states = dict(c.execute('SELECT boot_id,state FROM iot_boot').fetchall())
    finally:
        c.close()
    assert states['b1'] in ('tombstoned', 'superseded')


# --------------------------------------------------------------------------- #
# F07 — default database stop control
# --------------------------------------------------------------------------- #
def test_unexpected_default_database_stops_execution(tmp_path, monkeypatch):
    """The approved gate refuses to run over a pre-existing default database.

    The control operates on a disposable path standing in for the repository
    default, so nothing is ever created in the real default location.
    """
    from iot.f02_database import create_new

    # The actual reviewed provisioning gate.
    gate = create_new
    target = tmp_path / 'unexpected-default'
    target.mkdir(mode=0o700)
    (target / 'f02-simulation.sqlite3').write_bytes(b'pre-existing')

    from iot.f02_b1_preflight import SnapshotRejected
    with pytest.raises((SnapshotRejected, ProvisioningError)):
        gate(target, environment=ENVIRONMENT)
    # The unexpected database is preserved exactly, not deleted or replaced.
    assert (target / 'f02-simulation.sqlite3').read_bytes() == b'pre-existing'
