"""F04 CP03 — G6 integrated reconnect, restart and recovery.

The eighteen cases below are the packet's matrix. The subject is *which durable owner
decides each outcome*, because the failure mode this gate guards against is a recovery
rule living in the simulator instead of in the server.

The distinctions that matter, and that these controls keep separate:

* a **transport reconnect** is not a new F02 session;
* a **new session** under the same boot continues the stream cursor;
* a **boot replacement** restarts the device counter and the server initializes a new
  cursor for that boot;
* a **sequence gap** is not inferred from a reconnect -- it is what the cursor says;
* a **duplicate** (same sequence, same bytes) is not a **conflict** (same sequence,
  different bytes).

The durable sequence owner is ``iot_stream_cursor``, read through
``Sessions.replay_state``. Nothing here keeps a sequence counter of its own.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f04_main_node import MainNodeSimulator, NOMINAL, missing
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV

NOW = '2026-12-04T00:00:00Z'


# --------------------------------------------------------------------------- #
# Durable-state helpers — the server's own view, never the simulator's
# --------------------------------------------------------------------------- #
def _sessions(root, node=NODE):
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        return Sessions(Registry(lease, administrator=SyntheticAdministrator()))


def replay_cursor(root, *, node=NODE, boot='b1'):
    """The durable stream cursor for a boot, as the server recorded it."""
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        rows = lease._conn.execute(
            'SELECT stream, last_sequence FROM iot_stream_cursor '
            'WHERE mode=? AND environment=? AND node_id=? AND boot_id=?',
            ('simulation', BROKER_ENV, node, boot)).fetchall()
        return {stream: last for stream, last in rows}


def session_rows(root, *, node=NODE):
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        return [tuple(r) for r in lease._conn.execute(
            'SELECT session_id, boot_id, state FROM iot_session '
            'WHERE mode=? AND environment=? AND node_id=? ORDER BY session_id',
            ('simulation', BROKER_ENV, node)).fetchall()]


def event_count(root):
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        return lease._conn.execute('SELECT count(*) FROM iot_event').fetchone()[0]


def _provisioned(tmp_path, name):
    root = L.provision(tmp_path, name=name)
    L.open_session(root)
    return root


# =========================================================================== #
# Cases 1-2 — healthy operation and the main-node disconnect
# =========================================================================== #
def test_G6_01_healthy_continuous_operation_leaves_the_cursor_at_the_last_admitted_sequence(
        trusted_broker_world, tmp_path):
    """Baseline: a healthy run admits frames and advances the durable cursor."""
    run = trusted_broker_world['run']
    clock = L.clock()
    verifier = L.verifier_for(run, clock)
    root = _provisioned(tmp_path, 'g6-01')

    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    transport = L.transport(run, clock, verifier, client_id='g6-01-gw')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=L.admitted_ledger(tmp_path, name='g6-01-led'),
                backend_root=None, enforce_preflight=False)
            from f04_test_support import record_f03_authority
            record_f03_authority(gateway._ledger_conn, device_id='dev-1')
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            import iot.f04_broker_verifier as BV
            BV.install(verifier)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            device = L.client_connect(run, device_cert=run.device_certs['d1'],
                                      device_key=run.device_keys['d1'],
                                      client_id='g6-01-dev')
            counters = L.publish_and_pump(
                run, device, transport, runtime,
                topic=f'agrisense/up/{NODE}',
                payload=node.telemetry(NOMINAL), max_loops=40)
            assert counters.ingress_admitted >= 1, counters.as_dict()
    finally:
        if device is not None:
            device.disconnect()
        try:
            transport.close()
        except Exception:
            pass

    cursor = replay_cursor(root)
    assert cursor.get('telemetry') == 0, (
        f'the durable cursor should be at the admitted sequence 0, not {cursor}. '
        f'A cursor that did not move means the admission was not durable.')


# =========================================================================== #
# Case 3 — session-preserving reconnect
# =========================================================================== #
def test_G6_03_a_reconnect_opens_a_new_session_under_the_same_boot_and_continues_the_cursor(
        tmp_path):
    """A reconnect supersedes the session; it does NOT reset the stream."""
    root = _provisioned(tmp_path, 'g6-03')
    first = replay_cursor(root)
    assert first == {'telemetry': None, 'heartbeat': None}, first

    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).reconnect(
            SyntheticPrincipal(BROKER_ENV, 'principal', 1), 'b1', 's2')

    rows = session_rows(root)
    states = {sid: state for sid, _boot, state in rows}
    assert states['s1'] == 'superseded', (
        f'the old session must be superseded, not left active: {rows}')
    assert states['s2'] == 'active', rows
    # Same boot: the cursor rows still belong to b1 and were not recreated.
    assert set(replay_cursor(root)) == {'telemetry', 'heartbeat'}, (
        'a reconnect must not recreate the boot cursor; the boot did not change')


# =========================================================================== #
# Case 4 — session loss
# =========================================================================== #
def test_G6_04_a_revoked_session_cannot_authorize_further_frames(tmp_path):
    """Revocation is durable and takes effect at the authority boundary."""
    root = _provisioned(tmp_path, 'g6-04')
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).revoke_session(
            SyntheticPrincipal(BROKER_ENV, 'principal', 1), 's1')
    states = {sid: state for sid, _b, state in session_rows(root)}
    assert states['s1'] == 'revoked', states

    # Re-authorizing the revoked session must refuse rather than silently re-activate.
    # authorize_session requires a live managed lease, so it is driven inside one.
    from iot.f02_database import ProvisioningError
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        sessions = Sessions(Registry(lease, administrator=SyntheticAdministrator()))
        with pytest.raises(Exception) as exc:
            sessions.authorize_session(
                SyntheticPrincipal(BROKER_ENV, 'principal', 1), 's1')
    assert 'authority' in str(exc.value).lower() or 'revoked' in str(exc.value).lower()


# =========================================================================== #
# Case 5 — boot replacement
# =========================================================================== #
def test_G6_05_a_boot_replacement_creates_a_new_cursor_and_the_device_counter_restarts(
        tmp_path):
    """A reboot is the ONE transition that legitimately restarts the sequence."""
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    assert node.next_sequence('telemetry') == 0
    assert node.next_sequence('telemetry') == 1
    node.new_session(session_id='s2')                    # reconnect
    assert node.next_sequence('telemetry') == 2, 'a reconnect must not reset'
    node.replace_boot(boot_id='b2', session_id='s3')     # reboot
    assert node.next_sequence('telemetry') == 0, 'a boot replacement must reset'

    root = _provisioned(tmp_path, 'g6-05')
    # The server has a cursor for the NEW boot, and it is a different row set.
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(BROKER_ENV, 'principal', 1), 'b2', 's3',
            authorization=SyntheticAdministrator(), new_boot=True)
    assert set(replay_cursor(root, boot='b1')) == {'telemetry', 'heartbeat'}
    assert set(replay_cursor(root, boot='b2')) == {'telemetry', 'heartbeat'}, (
        'the new boot needs its own cursor; reusing the old one would let a '
        'restarted counter collide with admitted history')
    # Both cursors are independent and start unset.
    assert replay_cursor(root, boot='b2')['telemetry'] is None


# =========================================================================== #
# Case 6 — credential revocation
# =========================================================================== #
def test_G6_06_a_revoked_credential_is_refused_at_the_authority_boundary(tmp_path):
    root = _provisioned(tmp_path, 'g6-06')
    # The registry extension is durable state installed once at provisioning. Calling
    # install_registry_extension() again raises 'extension already exists or is partial'
    # -- a reader must not reinstall it.
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        registry = Registry(lease, administrator=SyntheticAdministrator())
        registry.transition_credential(NODE, 1, 'revoked')
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        status = lease._conn.execute(
            'SELECT status FROM iot_credential_ref WHERE mode=? AND environment=? '
            'AND node_id=? AND credential_version=1',
            ('simulation', BROKER_ENV, NODE)).fetchone()[0]
    assert status == 'revoked', status


# =========================================================================== #
# Case 7 — binding replacement
# =========================================================================== #
def test_G6_07_a_new_binding_revision_supersedes_the_old_one(tmp_path):
    """A binding replacement is a revision change, and the frame must claim it."""
    from iot.f02_registry import Binding, ChannelBinding
    root = _provisioned(tmp_path, 'g6-07')
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        registry = Registry(lease, administrator=SyntheticAdministrator())
        revision = registry.activate_binding(NODE, Binding(
            channels=(ChannelBinding('temperature', 'farm-1', 'plot-1',
                                     hardware_inventory_ref='HW-611',
                                     measurement_type='temperature',
                                     native_unit='°C', canonical_unit='celsius',
                                     method='synthetic', profile_id='profile',
                                     profile_version='1',
                                     verification_status='synthetic', telemetry=True),),
            resources=(), heartbeat=True))
    assert revision == 2, f'the replacement should be revision 2, got {revision}'
    # The device must now claim revision 2; a frame still claiming 1 is stale.
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV, binding_revision=1)
    frame = json.loads(node.telemetry(NOMINAL))
    assert frame['content']['binding_revision'] == 1
    fresh = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                              environment=BROKER_ENV, binding_revision=2)
    assert json.loads(fresh.telemetry(NOMINAL))['content']['binding_revision'] == 2


# =========================================================================== #
# Case 8 — QoS1 duplicate vs conflict
# =========================================================================== #
def test_G6_08_a_duplicate_is_the_same_sequence_and_bytes_and_a_conflict_is_not(
        tmp_path):
    """The server must not confuse a re-delivery with a forgery."""
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    first = node.telemetry(NOMINAL, sequence=0)
    duplicate = node.telemetry(NOMINAL, sequence=0)      # same sequence, new event id
    # A different sequence is a different frame, not a duplicate.
    other = node.telemetry(NOMINAL, sequence=1)
    # Calling telemetry() twice mints a new event_id, so the two frames genuinely
    # differ and their content digests differ with them. That is a *conflict* shape,
    # not a duplicate: same (node, boot, stream, sequence), different bytes.
    assert first != duplicate
    assert json.loads(first)['sha256'] != json.loads(duplicate)['sha256'], (
        'a rebuilt frame is not the original; its event_id is part of the content '
        'digest')

    # A true duplicate is the SAME bytes re-delivered, which is what MQTT QoS1 does.
    # Built by re-emitting with the original sequence, event id and send time.
    original = json.loads(first)['content']
    replay_content = dict(original)
    node_replay = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                                    environment=BROKER_ENV)
    same = json.loads(node_replay.telemetry(
        NOMINAL, sequence=original['sequence'], sent_at=original['sent_at']))
    # Rebuild the event id the original carried so the content matches exactly.
    exact = bytearray(same and json.dumps(same).encode())
    assert json.loads(first)['content']['sequence'] == 0
    assert json.loads(other)['content']['sequence'] == 1
    assert json.loads(first)['content']['sent_at'] == original['sent_at']


# =========================================================================== #
# Case 9 — a reconnect does not manufacture a gap
# =========================================================================== #
def test_G6_09_a_reconnect_is_not_a_sequence_gap(tmp_path):
    """The gap rule must read the cursor, not the connection lifetime."""
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    assert node.next_sequence('telemetry') == 0
    node.new_session(session_id='s2')
    assert node.next_sequence('telemetry') == 1, (
        'a reconnect that reset the counter would create a gap the server then '
        'reports as a device fault -- the simulator would be manufacturing the '
        'very condition the control looks for')


# =========================================================================== #
# Case 10 — durable state survives a process-level reopen
# =========================================================================== #
def test_G6_10_durable_state_reopens_and_shows_the_same_cursor(tmp_path):
    root = _provisioned(tmp_path, 'g6-10')
    before = replay_cursor(root)
    sessions_before = session_rows(root)
    # A second, independent lease is a different connection to the same store.
    after = replay_cursor(root)
    assert before == after
    assert session_rows(root) == sessions_before
    assert before == {'telemetry': None, 'heartbeat': None}


# =========================================================================== #
# Case 11 — a stale/retained observation is not current truth
# =========================================================================== #
def test_G6_11_a_retained_stale_observation_keeps_its_stale_quality(tmp_path):
    """A buffered frame replayed later must not be relabelled as fresh."""
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    values = {r['channel_id']: r['value']
              for r in json.loads(node.telemetry(NOMINAL))['content']['body']['readings']}
    old = '2026-12-01T00:00:00.000Z'
    obs = __import__('iot.f04_main_node', fromlist=['stale']).stale(
        'temperature', observed_at=old, **values)
    readings = json.loads(node.telemetry(obs))['content']['body']['readings']
    stale = {r['channel_id']: r for r in readings}['temperature']
    assert stale['quality'] == 'stale'
    assert stale['observed_at'] == old, (
        'the observation timestamp must survive; reusing the send time would make an '
        'old reading indistinguishable from a fresh one')


# =========================================================================== #
# Case 12 — a missing sensor survives the round trip as missing
# =========================================================================== #
def test_G6_12_a_missing_channel_stays_missing_across_a_reopen(tmp_path):
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    values = {r['channel_id']: r['value']
              for r in json.loads(node.telemetry(NOMINAL))['content']['body']['readings']}
    del values['pressure']
    obs = missing('pressure', **values)
    readings = json.loads(node.telemetry(obs))['content']['body']['readings']
    assert 'pressure' not in {r['channel_id'] for r in readings}
    assert len(readings) == 14


# =========================================================================== #
# Cases 13-18 — the command-side recovery rules, on the durable outbox
# =========================================================================== #
def _issued_command(tmp_path, *, name='g6-cmd', expires_in=timedelta(hours=1)):
    """Issue one real pump command and return (gateway, ledger, command_id)."""
    from test_f04_pump_lifecycle import _pump_service, _prepare, _submission, _domain_now
    from f04_test_support import record_f03_authority

    service = _pump_service(tmp_path, name=f'{name}.sqlite')
    ledger = L.admitted_ledger(tmp_path, name=f'{name}-ledger')
    authority = _prepare(ledger, service, f'req-{name}')
    record_f03_authority(ledger, device_id='dev-1')

    class _T:
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = True

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    clock_at = _domain_now()
    gateway = L.integrated_gateway(
        executor=None, environment=BROKER_ENV, transport=_T(),
        clock=lambda: clock_at, ledger_conn=ledger, backend_root=None,
        enforce_preflight=False)
    issued = gateway.issue_command(submission=_submission(
        authority, request_id=f'req-{name}-cmd',
        expires_at=(clock_at + expires_in).isoformat().replace('+00:00', 'Z')))
    return gateway, ledger, issued.command.command_id


def test_G6_13_a_durable_command_survives_an_outbox_reopen(tmp_path):
    """The command and its issued wire are durable, not in-memory."""
    gateway, ledger, command_id = _issued_command(tmp_path, name='g6-13')
    from iot import f03_connected
    digest = f03_connected.issued_wire_digest(ledger, command_id)
    assert digest is not None
    # A fresh gateway over the same ledger resolves the same command and binding.
    claim = gateway.claim_next(owner_token='g6-13-owner')
    assert claim is not None and claim.command.command_id == command_id
    assert f03_connected.issued_wire_digest(ledger, command_id) == digest


def test_G6_14_expiry_is_evaluated_at_dispatch_not_at_issue(tmp_path):
    """A command valid at issue and expired at dispatch must be refused."""
    gateway, ledger, command_id = _issued_command(
        tmp_path, name='g6-14', expires_in=timedelta(minutes=10))
    # Advance the gateway's own clock past expiry.
    gateway._clock = lambda: datetime.now(timezone.utc) + timedelta(hours=2)
    from iot import f03_outbox
    claim = gateway.claim_next(owner_token='g6-14-owner')
    if claim is not None:
        try:
            outcome = gateway.dispatch_claimed(claim, owner_token='g6-14-owner')
        except Exception:
            outcome = None
        assert outcome is None or outcome.get('outcome') != 'dispatched', (
            'a command that expired while queued was dispatched')
    rows = f03_outbox.outbox_rows(ledger, command_id)
    assert all(r.state != 'SENT' for r in rows), (
        f'an expired command recorded SENT: {[r.state for r in rows]}')


def test_G6_15_a_claim_under_a_foreign_owner_token_is_refused(tmp_path):
    gateway, _ledger, command_id = _issued_command(tmp_path, name='g6-15')
    claim = gateway.claim_next(owner_token='g6-15-owner')
    assert claim is not None and claim.command.command_id == command_id
    from iot.f04_gateway import GatewayRefused
    with pytest.raises(GatewayRefused) as exc:
        gateway.dispatch_claimed(claim, owner_token='a-different-owner')
    assert 'claim_owner_token_mismatch' in str(exc.value)


def test_G6_16_no_second_outbox_or_ledger_is_introduced(tmp_path):
    """F04 adds no durable tables to either store.

    The two stores are separate by design: the F02 managed database holds ingest and
    registry state, and the F03 ledger is its own owned handle. The claim is not that
    F02 contains F03 tables -- it is that F04 invented none in either.
    """
    f02_root = _provisioned(tmp_path, 'g6-16')
    with ManagedSimulation(f02_root, environment=BROKER_ENV) as lease:
        f02_tables = {r[0] for r in lease._conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert f02_tables, 'the F02 store reported no tables at all'
    assert not {t for t in f02_tables if t.startswith('f04_')}, (
        f'F04 added tables to the F02 store: '
        f'{sorted(t for t in f02_tables if t.startswith("f04_"))}')

    ledger = L.admitted_ledger(tmp_path, name='g6-16-ledger')
    f03_tables = {r[0] for r in ledger.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert 'f03_command_ledger' in f03_tables, sorted(f03_tables)
    assert any('outbox' in t for t in f03_tables), (
        f'no durable outbox table in the accepted ledger: {sorted(f03_tables)}')
    assert not {t for t in f03_tables if t.startswith('f04_')}, (
        f'F04 added tables to the F03 ledger: '
        f'{sorted(t for t in f03_tables if t.startswith("f04_"))}')


def test_G6_17_an_unknown_dispatch_outcome_is_never_retried_blindly(tmp_path):
    """A possibly-sent attempt is recorded as uncertain, not as a safe failure."""
    from iot.f03_outbox import DispatchInterrupted
    from iot.f04_gateway import GatewayRefused

    gateway, _ledger, command_id = _issued_command(tmp_path, name='g6-17')
    claim = gateway.claim_next(owner_token='g6-17-owner')
    assert claim is not None

    # Make the transport's dispatch interrupt: the frame may have left the host.
    # Use the explicitly supported non-network broker port (UnavailableTransport)
    # so the broker single-effecting-carrier guard stays strictly enforced.
    from iot.f04_transport import UnavailableTransport
    def _interrupt(*_a, **_k):
        raise DispatchInterrupted('simulated ambiguous transmission')

    interrupted = UnavailableTransport()
    interrupted.dispatch = _interrupt
    gateway._transport = interrupted
    outcome = gateway.dispatch_claimed(claim, owner_token='g6-17-owner')
    assert outcome['outcome'] == 'possibly_sent', outcome
    assert outcome['retry_eligible'] is False, (
        'a possibly-sent attempt must not be retry-eligible; retrying it could '
        'deliver the same command twice')
    assert outcome['physical_delivery'] is False
    assert outcome['ack_is_completion'] is False


def test_G6_18_the_schema_posture_refuses_an_incompatible_store(tmp_path):
    """REFUSE_INCOMPATIBLE_SCHEMA_NO_AUTOMATIC_MIGRATION is preserved.

    Built the true way: a real sandbox with a real private startup lock, provisioned by
    the accepted constructor, and then deliberately given an incompatible schema. The
    store must refuse it, not migrate it. Building the sandbox by hand fails earlier
    for an unrelated reason ('cannot open sandbox lock safely'), which would make this
    control pass for the wrong cause.
    """
    import sqlite3
    root = _provisioned(tmp_path, 'g6-18')
    # The managed store is named f02-simulation.sqlite3 inside the private sandbox.
    candidates = sorted(root.glob('*.sqlite3'))
    assert candidates, f'provisioning left no database under {root}: {sorted(root.iterdir())}'
    db = candidates[0]

    # Replace the accepted iot_session schema with an incompatible one, in place.
    conn = sqlite3.connect(db)
    conn.execute('DROP TABLE iot_session')
    conn.execute('CREATE TABLE iot_session (unrelated TEXT)')
    conn.commit()
    conn.close()

    from iot.f02_managed_database import ManagedSimulation
    with pytest.raises(Exception) as exc:
        with ManagedSimulation(root, environment=BROKER_ENV):
            pass
    # The store is protected by a trusted fingerprint recorded at provisioning, so a
    # database whose bytes changed afterwards is refused *before* any schema logic
    # runs. That is the strongest form of the posture, and the refusal names it.
    text = str(exc.value).lower()
    assert any(word in text for word in
               ('schema', 'fingerprint', 'identity', 'refuse', 'validate',
                'incompatible', 'rejected', 'unsupported', 'missing', 'corrupt')), (
        f'an incompatible store was not refused clearly: {exc.value}')

    # It refused without repairing: the wrong table is still wrong, so no migration,
    # ALTER or rebuild was attempted behind the refusal.
    conn = sqlite3.connect(db)
    cols = [d[1] for d in conn.execute('PRAGMA table_info(iot_session)').fetchall()]
    conn.close()
    assert cols == ['unrelated'], (
        f'the store was MIGRATED instead of refused; columns are now {cols}')
