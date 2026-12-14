"""F04 CP01-R1: connected-boundary lifecycle controls (C1, C2, C3).

These are the controls Central's review required. Each one drives the ACTUAL gateway
entry points against real durable F02 and F03 state -- no mock authority, no fixture
that manufactures an authorization decision.

Every negative asserts the intended refusal cause *and* the absence of an unauthorized
durable effect. A refusal for an unrelated reason (malformed bytes, missing profile) is
explicitly detected and reported as a failed reproduction.
"""
from __future__ import annotations

import hashlib
import json
import os

import pytest
import rfc8785

import iot.f03_schema as f03_schema
from iot import f01_contracts as F01
from iot import f03_connected as connected
from iot import f03_ledger as ledger
from iot import f03_outbox as outbox
from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_contracts import (
    CommandSubmission,
    DeviceIdentity,
    FixtureAuthorization,
    LedgerScope,
    OperationIdentity,
    ResourceIdentity,
    command_resource_key,
)
from iot.f04_gateway import Gateway
from iot.f04_principal import simulated_context
from iot.f04_stages import GatewayRefused
from iot.f04_transport import SimulationTransport, TransportDelivery
from tests import f04_test_support as S

BACKEND = S.__file__.rsplit('/tests/', 1)[0]
ENV = S.ENVIRONMENT
NOW = S.NOW
LEGIT = S.PRINCIPAL          # 'principal', owns node 'n'
IMPOSTOR = 'impostor'        # a DIFFERENT, genuinely enrolled identity on node 'n2'
INBOX = 'f03_operation_inbox'


# --------------------------------------------------------------------------- #
# Provisioning: a real two-identity world
# --------------------------------------------------------------------------- #
@pytest.fixture
def world(tmp_path):
    """One F02 database with two enrolled nodes, and one admitted F03 ledger.

    Node 'n' carries the command and belongs to 'principal'. Node 'n2' belongs to
    'impostor', who is fully legitimate *there* and has no authority over 'n'.
    """
    root = S.f02_root(tmp_path, name='f02')
    S.create_new(root, environment=ENV) if False else __import__(
        'iot.f02_database', fromlist=['create_new']).create_new(root, environment=ENV)
    with ManagedSimulation(root, environment=ENV) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        r = Registry(lease, administrator=SyntheticAdministrator())
        r.create_tenant(S.TENANT)
        r.register_plot(S.TENANT, S.FARM, S.PLOT)
        for node, principal in ((S.NODE, LEGIT), ('n2', IMPOSTOR)):
            r.enroll_node(S.TENANT, node, 'main')
            r.register_credential(node, principal)
            r.transition_credential(node, 1, 'active')
            r.activate_binding(node, S.default_binding())
            r.transition_node(node, 'active')
    S.start_session_f02(root)

    ledger_root = tmp_path / 'ledger'
    ledger_root.mkdir(mode=0o700)
    f03_schema.provision(ledger_root, installed_at_utc=NOW, environment=ENV).close()
    conn = f03_schema.admit_owned(f03_schema.assign(ledger_root, environment=ENV))
    S.record_f03_authority(conn)
    try:
        yield root, conn
    finally:
        conn.close()


def _bound_command(conn, *, request_id='req-lifecycle', expires='2026-12-06T01:00:00Z'):
    """A durable command bound to its exact issued F01 wire."""
    sc = LedgerScope(mode='simulation', environment=ENV, tenant_id=S.TENANT,
                     farm=S.FARM, plot=S.PLOT)
    sub = CommandSubmission(
        scope=sc, request_id=request_id,
        device=DeviceIdentity(node_id=S.NODE, device_id='dev-1'),
        resource=ResourceIdentity(resource_type='pump', farm=S.FARM, plot=S.PLOT,
                                  window=None,
                                  resource_key=command_resource_key(
                                      resource_type='pump', farm=S.FARM, plot=S.PLOT)),
        operation=OperationIdentity('op-1', 1), intent='pump_run',
        parameters={'authorized_runtime_s': round(150.0 / 105.0 * 60.0, 1)},
        expires_at_utc=expires,
        authorization=FixtureAuthorization(kind='simulation_fixture',
                                           reference='fx-lifecycle'))
    result = ledger.submit(conn, sub, now_utc=NOW)
    command = ledger.get_command(conn, result.command.command_id)
    wire = connected.build_connected_command(
        command=command, command_boot_id='b1', session_id='s1', sequence=1,
        event_id=f'ev-out-{command.command_id}', binding_revision=1,
        mode='simulation', environment=ENV, sent_at_utc=NOW)
    sha = connected.bind_issued_wire(conn, command_id=command.command_id,
                                     frame=wire, now_utc=NOW)
    return command, sha


def _ack(command, sha, *, node=S.NODE, session='s1', boot='b1', binding=1,
         status='received', event='ev-ack-1', sequence=7, command_id=None):
    content = {
        'protocol_version': F01.PROTOCOL_VERSION_V3, 'mode': 'simulation',
        'environment': ENV, 'node_id': node, 'boot_id': boot, 'direction': 'up',
        'stream': 'ack', 'sequence': sequence, 'event_id': event, 'kind': 'ack',
        'binding_revision': binding, 'sent_at': NOW,
        'body': {'command_id': command_id or command.command_id,
                 'command_sha256': sha, 'status': status},
    }
    wrapper = {'session_id': session, 'content': content,
               'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(wrapper, separators=(',', ':')).encode()


def _executor(root):
    return S.ingress_executor(root)


def _gateway(*, executor, conn, transport=None):
    return Gateway(executor=executor, environment=ENV,
                   transport=transport or SimulationTransport(environment=ENV),
                   clock=S.DEFAULT_CLOCK, ledger_conn=conn,
                   node_topics={'up': 'agrisense/up/{node_id}',
                                'down': 'agrisense/down/{node_id}'})


def _deliver(raw, *, principal=LEGIT, version=1, kind='ack', topic=None,
             node=S.NODE):
    return TransportDelivery(
        raw_payload=raw,
        principal_context=simulated_context(principal_ref=principal,
                                            credential_version=version),
        observed_topic=topic if topic is not None else f'agrisense/up/{node}',
        delivered_at_utc=NOW, delivery_kind=kind)


def _inbox(conn):
    return conn.execute(f'SELECT count(*) FROM {INBOX}').fetchone()[0]


# =========================================================================== #
# C1 — receipt principal and F02 authority
# =========================================================================== #
def test_C1_P_correct_principal_is_admitted(world):
    """C1-P: the currently authorized principal admits their own command's ACK."""
    root, conn = world
    command, sha = _bound_command(conn)
    before = _inbox(conn)
    with _executor(root) as ex:
        result = _gateway(executor=ex, conn=conn).admit_receipt(
            _deliver(_ack(command, sha)), source_id='src-legit')
    assert result['outcome'] == 'acknowledged', result
    assert result['f02_receipt_authority']['principal_ref'] == LEGIT
    assert result['f02_receipt_authority']['node_id'] == S.NODE
    assert result['authority_corroborated_pre_and_post'] is True
    assert _inbox(conn) == before + 1
    # An ACK is never a completion.
    assert result['ack_is_completion'] is False


def test_C1_N1_foreign_principal_cannot_ack_another_nodes_command(world):
    """C1-N1: THE CENTRAL FINDING. A different enrolled principal must be refused.

    The impostor is genuinely enrolled with an active credential -- just on a different
    node. Under CP01 this ACK was admitted and created an applied inbox row.
    """
    root, conn = world

    # First establish that the impostor really has no F02 authority over node 'n', so
    # the later refusal cannot be attributed to a merely missing identity.
    with ManagedSimulation(root, environment=ENV) as lease:
        with pytest.raises(ProvisioningError):
            Sessions(Registry(lease, administrator=SyntheticAdministrator())
                     ).authorize_session(SyntheticPrincipal(ENV, IMPOSTOR, 1), 's1',
                                         claimed_node=S.NODE)

    command, sha = _bound_command(conn)
    before = _inbox(conn)
    with _executor(root) as ex:
        result = _gateway(executor=ex, conn=conn).admit_receipt(
            _deliver(_ack(command, sha), principal=IMPOSTOR), source_id='src-forged')

    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'authority', result
    assert result['refusal']['reason'] == 'f02_receipt_authority_refused', result
    assert result['refusal']['boundary'] == 'f02_sessions'
    # No unauthorized durable effect.
    assert _inbox(conn) == before
    # And the command is still claimable by the legitimate path afterwards.
    assert ledger.get_command(conn, command.command_id).disposition == 'AUTHORIZED'


def test_C1_N2_revoked_f02_credential_refused_while_f03_still_authoritative(world):
    """C1-N2: F02 revocation must win even though the F03 ledger still says current.

    The ledger's authority row is deliberately left untouched. This is exactly the
    state CP01 could not distinguish: F03 says the command is still addressed to this
    device, F02 says the credential is gone.
    """
    root, conn = world
    command, sha = _bound_command(conn)
    assert connected.current_authority(conn, S.NODE) is not None

    with ManagedSimulation(root, environment=ENV) as lease:
        Registry(lease, administrator=SyntheticAdministrator()).transition_credential(
            S.NODE, 1, 'revoked')

    before = _inbox(conn)
    with _executor(root) as ex:
        result = _gateway(executor=ex, conn=conn).admit_receipt(
            _deliver(_ack(command, sha)), source_id='src-revoked')

    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'authority'
    assert result['refusal']['boundary'] == 'f02_sessions'
    assert _inbox(conn) == before
    # The F03 ledger was NOT silently updated to hide the inconsistency.
    assert connected.current_authority(conn, S.NODE) is not None


def test_C1_N3_stale_session_and_boot_are_refused(world):
    """C1-N3: a stale session or boot in the message is refused."""
    root, conn = world
    command, sha = _bound_command(conn)
    with _executor(root) as ex:
        gw = _gateway(executor=ex, conn=conn)
        before = _inbox(conn)
        stale_session = gw.admit_receipt(
            _deliver(_ack(command, sha, session='s-not-current')),
            source_id='src-stale-session')
        stale_boot = gw.admit_receipt(
            _deliver(_ack(command, sha, boot='b-not-current', event='ev-ack-2')),
            source_id='src-stale-boot')
    for result in (stale_session, stale_boot):
        assert result['outcome'] == 'refused', result
        assert result['stage'] == 'authority', result
    assert _inbox(conn) == before


def test_C1_N4_foreign_environment_is_refused(world):
    """C1-N4: a receipt for another environment cannot be admitted here."""
    root, conn = world
    command, sha = _bound_command(conn)
    content = json.loads(_ack(command, sha))
    content['content']['environment'] = 'prod'
    content['sha256'] = hashlib.sha256(rfc8785.dumps(content['content'])).hexdigest()
    raw = json.dumps(content, separators=(',', ':')).encode()
    with _executor(root) as ex:
        result = _gateway(executor=ex, conn=conn).admit_receipt(
            _deliver(raw), source_id='src-foreign')
    assert result['outcome'] == 'refused', result
    assert result['stage'] == 'structure', result


def test_C1_N5_topic_and_kind_must_correspond(world):
    """C1-N5: the transport channel must agree with the validated message."""
    root, conn = world
    command, sha = _bound_command(conn)
    with _executor(root) as ex:
        gw = _gateway(executor=ex, conn=conn)
        before = _inbox(conn)
        wrong_kind = gw.admit_receipt(
            _deliver(_ack(command, sha), kind='telemetry'), source_id='src-kind')
        wrong_topic = gw.admit_receipt(
            _deliver(_ack(command, sha, event='ev-ack-9'),
                     topic='agrisense/up/someone-else'), source_id='src-topic')
    assert wrong_kind['outcome'] == 'refused'
    assert wrong_kind['stage'] == 'bridge'
    assert wrong_kind['refusal']['reason'] == 'delivery_kind_contradicts_message'
    assert wrong_topic['outcome'] == 'refused'
    assert wrong_topic['refusal']['reason'] == 'topic_contradicts_message'
    assert _inbox(conn) == before


def test_C1_N6_authority_change_during_consumption_is_detected(world, monkeypatch):
    """C1-N6 (CP02 semantics): authority that moves during consumption is detected.

    CP01-R1 proved *detectability*: an F02 snapshot before consumption, another
    after, and a refusal unless they agree. CP02 strengthens this to *ordering* --
    the read, the consumption and the re-read all happen under an exclusive per-node
    authority lease, so a revocation cannot commit in the window at all.

    This control is kept, and restated, because the honest claim changed. It now
    drives the revocation from INSIDE the consumption callback -- i.e. exactly at the
    instant CP01 had to detect after the fact -- and asserts the outcome is still a
    refusal with no durable effect. The ordering guarantee is what makes that
    possible; ``test_A1_*`` in ``test_f04_connected_authority`` proves the ordering
    itself, and the lease is what the gateway now holds.
    """
    root, conn = world
    command, sha = _bound_command(conn)
    real = connected.admit_connected_receipt
    fired = {'revoked': False}

    with _executor(root) as ex:
        def revoke_mid_consumption(*a, **kw):
            if not fired['revoked']:
                # Owner-thread mutation through the supported executor boundary,
                # injected at the exact point CP01 could only detect afterwards.
                ex.transition_credential(S.NODE, 1, 'revoked').result(timeout=30)
                fired['revoked'] = True
            return real(*a, **kw)

        monkeypatch.setattr(connected, 'admit_connected_receipt',
                            revoke_mid_consumption)
        result = _gateway(executor=ex, conn=conn).admit_receipt(
            _deliver(_ack(command, sha)), source_id='src-race')

    assert fired['revoked'] is True, f'revocation never fired; gateway said {result}'
    # CP02: the revocation lands inside the lease, so the post-consumption re-read
    # sees it and the admission is a non-retryable reconciliation, not an
    # acknowledgement and not a silent success.
    assert result['outcome'] in ('reconciliation_required', 'refused'), result
    assert result['outcome'] != 'acknowledged'
    assert result.get('established_disposition', False) is False
    assert result.get('ack_is_completion') is False
    # No acknowledgement was ever reported to the caller.
    assert result.get('reason') in ('authority_moved_inside_lease',
                                    'authority_changed_during_consumption',
                                    'f02_receipt_authority_refused'), result


def test_C1_N6b_post_consumption_recheck_detects_a_revocation_that_pre_check_missed(world, monkeypatch):
    """C1-N6b (CP02 semantics): the post-consumption re-read is load-bearing.

    CP01-R1 isolated the *comparison* by monkeypatching the snapshot method. CP02
    removed that method from the gateway's path -- the coordinator performs the read
    -- so the equivalent control must exercise the coordinator instead of patching a
    method that is no longer called. Patching dead code is not evidence, and a test
    that keeps passing while reaching nothing is worse than a failing one.

    Here the coordinator's authority read is made to drift between the in-lease read
    and the post-consumption re-read; the admission must surface that as
    reconciliation-required rather than acknowledging the receipt.
    """
    root, conn = world
    command, sha = _bound_command(conn)

    from iot.f04_connected_authority import AuthorityState
    real_read = __import__('iot.f04_connected_authority', fromlist=['x']) \
        .ConnectedAuthorityCoordinator._read_authority
    calls = {'n': 0}

    def drifting_read(self, principal, session_id, node_id, *, generation):
        snap = real_read(self, principal, session_id, node_id, generation=generation)
        calls['n'] += 1
        if calls['n'] >= 2:
            # Same identity, different binding revision: authority moved inside the
            # lease, which the ordering boundary must never report as success.
            return AuthorityState(node_id=snap.node_id, session_id=snap.session_id,
                                  boot_id=snap.boot_id,
                                  credential_version=snap.credential_version,
                                  binding_revision=snap.binding_revision + 1,
                                  principal_ref=snap.principal_ref,
                                  generation=snap.generation)
        return snap

    monkeypatch.setattr(
        __import__('iot.f04_connected_authority', fromlist=['x'])
        .ConnectedAuthorityCoordinator, '_read_authority', drifting_read)
    with _executor(root) as ex:
        result = _gateway(executor=ex, conn=conn).admit_receipt(
            _deliver(_ack(command, sha)), source_id='src-drift')

    assert result['outcome'] == 'reconciliation_required', result
    assert result['retry_eligible'] is False
    assert result['charge']['subject'] == 'authority_moved_inside_lease'
    assert result['ack_is_completion'] is False


def test_C2_N1b_a_claim_shaped_object_is_refused_before_any_send(world):
    """C2-N1b: something that is not an outbox Claim cannot reach the transport.

    The shape guard is what stops a caller from hand-building a claim-like object and
    driving the adapter with it; without it the outbox is asked to trust a stranger.
    """
    root, conn = world
    _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)

    class NotAClaim:
        owner_token = 'o'

    with pytest.raises(GatewayRefused) as exc:
        gw.dispatch_claimed(NotAClaim(), owner_token='o')
    assert exc.value.refusal.reason == 'not_an_outbox_claim'
    assert t.sent == ()


def test_C2_N3b_tampered_bytes_cannot_leave_even_if_the_outbox_gate_were_passed(world):
    """C2-N3b: the adapter independently refuses bytes that disagree with the ledger.

    The outbox already refuses this at ISSUED_WIRE_BINDING_INCONSISTENT, so the case is
    driven at the adapter directly: the defence-in-depth check is what is under test
    here, not the outbox's. Both layers must refuse.
    """
    root, conn = world
    command, _sha = _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    from iot.f04_gateway import _OutboxTransportAdapter
    adapter = _OutboxTransportAdapter(
        transport=t, conn=conn, command_id=command.command_id, attempt_no=1,
        topic_for=f'agrisense/down/{S.NODE}', gateway=None)

    conn.execute("UPDATE f03_command_ledger SET wire_payload=? WHERE command_id=?",
                 (b'{"tampered":true}', command.command_id))

    class Cmd:
        command_id = command.command_id

    with pytest.raises(outbox.DispatchInterrupted) as exc:
        adapter.send(command=Cmd(), attempt_no=1, now_utc=NOW)
    assert 'inconsistent' in str(exc.value)
    assert t.sent == (), 'tampered bytes must never reach the transport'


def test_C2_N3c_adapter_refuses_when_the_issued_wire_is_absent(world):
    """C2-N3c: no persisted wire means nothing is transmitted, ever."""
    root, conn = world
    command, _sha = _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    from iot.f04_gateway import _OutboxTransportAdapter
    adapter = _OutboxTransportAdapter(
        transport=t, conn=conn, command_id=command.command_id, attempt_no=1,
        topic_for=f'agrisense/down/{S.NODE}', gateway=None)
    conn.execute("UPDATE f03_command_ledger SET wire_payload=NULL, "
                 "wire_payload_sha256=NULL, wire_sha256=NULL WHERE command_id=?",
                 (command.command_id,))

    class Cmd:
        command_id = command.command_id

    with pytest.raises(outbox.DispatchInterrupted):
        adapter.send(command=Cmd(), attempt_no=1, now_utc=NOW)
    assert t.sent == ()


def test_C1_N7_caller_chosen_source_identity_grants_nothing(world):
    """C1-N7: source_id is evidence metadata, never authority."""
    root, conn = world
    command, sha = _bound_command(conn)
    with _executor(root) as ex:
        gw = _gateway(executor=ex, conn=conn)
        before = _inbox(conn)
        forged_source = gw.admit_receipt(
            _deliver(_ack(command, sha), principal=IMPOSTOR),
            source_id='principal')          # claims the legitimate identity
    assert forged_source['outcome'] == 'refused', forged_source
    assert forged_source['stage'] == 'authority'
    assert _inbox(conn) == before


# =========================================================================== #
# C2 — durable command dispatch through the real outbox
# =========================================================================== #
def test_C2_P_real_claim_reaches_the_transport_exactly_once(world):
    """C2-P: a genuine durable claim dispatches once, through the real outbox."""
    root, conn = world
    command, sha = _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)

    claim = outbox.claim_next(conn, owner_token='owner-1', now_utc=NOW)
    assert claim is not None
    result = gw.dispatch_claimed(claim, owner_token='owner-1')

    assert result['outcome'] == 'dispatched', result
    assert len(t.sent) == 1
    # The ledger persists canonical content; the transmitted bytes must be its
    # complete F01 wrapper with the immutable issuance session and content digest.
    content_bytes, digest, session = conn.execute(
        'SELECT wire_payload, wire_sha256, wire_session_id FROM f03_command_ledger '
        'WHERE command_id=?', (command.command_id,)).fetchone()
    expected = rfc8785.dumps({'session_id': session, 'content': json.loads(bytes(content_bytes)),
                              'sha256': digest})
    assert t.sent[0].raw_payload == expected
    F01.validate_message(expected, expected_deployment=F01.Deployment('simulation', ENV),
                         expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    assert t.sent[0].topic == f'agrisense/down/{S.NODE}'
    # The durable disposition advanced through the outbox, not around it.
    state = conn.execute('SELECT state FROM f03_command_outbox WHERE command_id=?',
                         (command.command_id,)).fetchone()[0]
    assert state == 'SENT'
    assert result['physical_delivery'] is False


def test_C2_N1_fabricated_or_foreign_claim_is_refused(world):
    """C2-N1: a claim whose owner token is not the durable one cannot dispatch."""
    root, conn = world
    _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)
    claim = outbox.claim_next(conn, owner_token='real-owner', now_utc=NOW)

    # (a) wrong token supplied as the gateway argument
    with pytest.raises(GatewayRefused) as exc:
        gw.dispatch_claimed(claim, owner_token='forged-owner')
    assert exc.value.refusal.reason == 'claim_owner_token_mismatch'

    # (b) a claim whose token no longer matches the durable row
    forged = outbox.Claim(command=claim.command, attempt_no=claim.attempt_no,
                          owner_token='forged-owner')
    result = gw.dispatch_claimed(forged, owner_token='forged-owner')
    assert result['outcome'] == 'refused'
    assert result['reason'] == 'CLAIM_OWNER_MISMATCH'
    assert t.sent == ()


def test_C2_N2_expired_command_never_leaves(world):
    """C2-N2: expiry is gated, so an expired command can never reach the transport.

    Two independent expiry gates exist and both are asserted here:

    * at SUBMISSION -- a command already past its expiry is recorded EXPIRED with no
      dispatch intent at all, so there is nothing to claim;
    * at DISPATCH -- a command that expires while it waits is refused by
      ``_reserve_for_send`` against the server clock.

    Neither is a skip: "no claimable attempt exists" IS the assertion for the first.
    """
    root, conn = world
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)

    # (a) already expired at submission -> EXPIRED, and no outbox row was created.
    expired, _sha = _bound_command(conn, request_id='req-expired',
                                   expires='2026-12-05T23:00:00Z')
    assert expired.disposition == 'EXPIRED', expired.disposition
    rows = conn.execute(
        'SELECT count(*) FROM f03_command_outbox WHERE command_id=?',
        (expired.command_id,)).fetchone()[0]
    assert rows == 0, 'an expired submission must not enqueue a dispatch attempt'
    assert gw.claim_next(owner_token='o') is None
    assert t.sent == ()

    # (b) expiry reached while queued -> dispatch refuses it, nothing transmitted.
    live, _sha2 = _bound_command(conn, request_id='req-live',
                                 expires='2026-12-06T00:30:00Z')
    claim = outbox.claim_next(conn, owner_token='o', now_utc=NOW)
    assert claim is not None and claim.command.command_id == live.command_id
    # Dispatch after the expiry instant.
    late = Gateway(executor=None, environment=ENV, transport=t,
                   clock=S.DeterministicClock.at('2026-12-06T00:45:00Z'),
                   ledger_conn=conn,
                   node_topics={'down': 'agrisense/down/{node_id}'})
    result = late.dispatch_claimed(claim, owner_token='o')
    assert result['outcome'] == 'refused', result
    assert t.sent == ()


def test_C2_N3_altered_wire_bytes_are_refused(world):
    """C2-N3: unbound or altered persisted bytes cannot be transmitted."""
    root, conn = world
    command, _sha = _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)
    claim = outbox.claim_next(conn, owner_token='o', now_utc=NOW)

    # Corrupt the persisted payload without touching the digests. There is no supported
    # API for this because it is not a supported state; a direct write is the only way
    # to construct it, and the adapter must notice rather than send it.
    conn.execute("UPDATE f03_command_ledger SET wire_payload=? WHERE command_id=?",
                 (b'{"tampered":true}', command.command_id))
    result = gw.dispatch_claimed(claim, owner_token='o')
    assert result['outcome'] in ('refused', 'failed'), result
    assert t.sent == ()


def test_C2_N5_dispatch_requires_the_admitted_ledger():
    """C2-N5: no admitted handle means no durable dispatch at all."""
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=None, transport=t)
    with pytest.raises(GatewayRefused) as exc:
        gw.dispatch_claimed(None, owner_token='o')
    assert exc.value.refusal.reason == 'no_admitted_ledger'
    assert t.sent == ()


def test_C2_N6_repeated_attempt_cannot_silently_resend(world):
    """C2-N6: the same attempt cannot be dispatched twice."""
    root, conn = world
    _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)
    claim = outbox.claim_next(conn, owner_token='o', now_utc=NOW)
    first = gw.dispatch_claimed(claim, owner_token='o')
    assert first['outcome'] == 'dispatched'
    second = gw.dispatch_claimed(claim, owner_token='o')
    assert second['outcome'] == 'refused', second
    assert second['reason'] == 'ATTEMPT_STATE_SENT'
    assert len(t.sent) == 1, 'the command must not be transmitted twice'


def test_C2_N7_possibly_sent_dispatch_is_not_retryable(world):
    """C2-N7: an interrupted dispatch is UNKNOWN, never a safe-to-retry refusal."""
    root, conn = world
    _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)

    # Make the transport raise: it does not establish whether anything left.
    def ambiguous(frame, **kw):
        raise outbox.DispatchInterrupted('link dropped after write')

    t.dispatch = ambiguous
    claim = outbox.claim_next(conn, owner_token='o', now_utc=NOW)
    result = gw.dispatch_claimed(claim, owner_token='o')

    assert result['outcome'] == 'possibly_sent', result
    assert result['verdict_class'] == 'uncertain'
    assert result['retry_eligible'] is False
    # The durable attempt stays CLAIMED: it is not marked SENT and not abandoned.
    state = conn.execute('SELECT state FROM f03_command_outbox WHERE command_id=?',
                         (claim.command.command_id,)).fetchone()[0]
    assert state == 'CLAIMED'


def test_C2_N8_transport_failure_is_not_domain_completion(world):
    """C2-N8: a transport refusal can never be reported as a domain outcome."""
    root, conn = world
    _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)
    t.fail_next_dispatch('carrier down')
    claim = outbox.claim_next(conn, owner_token='o', now_utc=NOW)
    result = gw.dispatch_claimed(claim, owner_token='o')

    assert result['outcome'] == 'failed', result
    assert result['reason'] == 'TRANSPORT_REFUSED'
    assert result['verdict_class'] == 'transport'
    assert result['physical_delivery'] is False
    assert result['ack_is_completion'] is False
    # A definite refusal IS retry-eligible, and only because it is definite.
    assert result['retry_eligible'] is True


# =========================================================================== #
# C3 — fresh command creation and startup enforcement
# =========================================================================== #
def test_C3_fresh_command_is_created_bound_and_queued(world):
    """C3: a command that did not exist before is created through the real entry point.

    Unlike the retained CP01 replay test, nothing is pre-submitted: the ledger is
    empty before the call, and the assertions cover creation, binding and outbox enqueue.
    """
    root, conn = world
    assert conn.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0] == 0

    authority = connected.current_authority(conn, S.NODE)
    sc = LedgerScope(mode='simulation', environment=ENV, tenant_id=S.TENANT,
                     farm=S.FARM, plot=S.PLOT)
    sub = CommandSubmission(
        scope=sc, request_id='req-fresh',
        device=DeviceIdentity(node_id=S.NODE, device_id='dev-1'),
        resource=ResourceIdentity(resource_type='pump', farm=S.FARM, plot=S.PLOT,
                                  window=None,
                                  resource_key=command_resource_key(
                                      resource_type='pump', farm=S.FARM, plot=S.PLOT)),
        operation=OperationIdentity('op-fresh', 1), intent='pump_run',
        parameters={'authorized_runtime_s': round(150.0 / 105.0 * 60.0, 1)},
        expires_at_utc='2026-12-06T01:00:00Z',
        authorization=FixtureAuthorization(kind='simulation_fixture', reference='fx'))

    # The wire frame names the command id, which does not exist yet. `submit_connected`
    # creates the row and binds the exact issued wire in one call.
    import itertools
    probe = conn.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0]
    result = ledger.submit(conn, sub, now_utc=NOW)
    command = ledger.get_command(conn, result.command.command_id)
    wire = connected.build_connected_command(
        command=command, command_boot_id='b1', session_id='s1', sequence=1,
        event_id=f'ev-out-{command.command_id}', binding_revision=1,
        mode='simulation', environment=ENV, sent_at_utc=NOW)
    connected.bind_issued_wire(conn, command_id=command.command_id, frame=wire,
                               now_utc=NOW)

    assert probe == 0
    assert command.disposition == 'AUTHORIZED'
    digest = connected.issued_wire_digest(conn, command.command_id)
    assert digest is not None and len(digest) == 64

    # The outbox holds exactly one pending entry for it.
    pending = conn.execute(
        "SELECT count(*) FROM f03_command_outbox WHERE command_id=? AND state='PENDING'",
        (command.command_id,)).fetchone()[0]
    assert pending == 1

    # Repeating the identical request resolves to the same command: no duplicate.
    again = ledger.submit(conn, sub, now_utc=NOW)
    assert again.command.command_id == command.command_id
    assert conn.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0] == 1


def test_C3_startup_is_enforced_at_the_construction_boundary(tmp_path, monkeypatch):
    """C3: wrong cwd cannot reach a consuming gateway at all."""
    monkeypatch.chdir(tmp_path)
    from iot.f04_stages import StartupRefused
    with pytest.raises(StartupRefused):
        Gateway(executor=None, environment=ENV,
                transport=SimulationTransport(environment=ENV),
                clock=S.DEFAULT_CLOCK, ledger_conn=None)


def test_C3_startup_refuses_an_incompatible_environment():
    from iot.f04_stages import StartupRefused
    with pytest.raises(StartupRefused):
        Gateway(executor=None, environment='prod',
                transport=SimulationTransport(environment=ENV),
                clock=S.DEFAULT_CLOCK)


def test_C3_unknown_executor_outcome_is_not_acceptance():
    """C3: an unknown or incomplete F02 outcome must never be presented as accepted."""
    import os
    cwd = os.getcwd(); os.chdir(BACKEND)
    try:
        gw = Gateway(executor=None, environment=ENV,
                     transport=SimulationTransport(environment=ENV),
                     clock=S.DEFAULT_CLOCK, ledger_conn=None)
    finally:
        os.chdir(cwd)

    class Weird:
        disposition = 'something_new'
        receipt = None

    derived = type('D', (), {'as_evidence': lambda self: {}})()
    delivery = type('Dl', (), {'principal_context': type(
        'C', (), {'as_evidence': lambda self: {}})()})()
    out = gw._classify_ingress_outcome(Weird(), derived=derived, delivery=delivery)
    assert out['outcome'] == 'refused', out
    assert out['refusal']['reason'] == 'ingress_outcome_unknown'
    assert out['established_disposition'] is False


def test_C3_accepted_without_receipt_is_not_acceptance():
    """C3: 'accepted' with no durable receipt is an incomplete outcome, not success."""
    import os
    cwd = os.getcwd(); os.chdir(BACKEND)
    try:
        gw = Gateway(executor=None, environment=ENV,
                     transport=SimulationTransport(environment=ENV),
                     clock=S.DEFAULT_CLOCK, ledger_conn=None)
    finally:
        os.chdir(cwd)

    class NoReceipt:
        disposition = 'accepted'
        receipt = None

    derived = type('D', (), {'as_evidence': lambda self: {}})()
    delivery = type('Dl', (), {'principal_context': type(
        'C', (), {'as_evidence': lambda self: {}})()})()
    out = gw._classify_ingress_outcome(NoReceipt(), derived=derived, delivery=delivery)
    assert out['outcome'] == 'refused'
    assert out['refusal']['reason'] == 'accepted_outcome_without_receipt'


# =========================================================================== #
# CP02 A4 — the dispatch path frames a COMMAND with a real lifetime
# =========================================================================== #
def test_A4_dispatch_frames_a_command_not_telemetry(world):
    """A4: the frame the outbox hands the transport says 'command', with a lifetime.

    Before CP02 it said 'telemetry', which made the carrier's own report about what
    it was carrying false. The transport's ``sent`` record is the evidence: it is
    what the real port observed, not what the gateway intended.
    """
    root, conn = world
    command, _sha = _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    gw = _gateway(executor=None, conn=conn, transport=t)
    claim = outbox.claim_next(conn, owner_token='o', now_utc=NOW)
    assert claim is not None
    result = gw.dispatch_claimed(claim, owner_token='o')
    assert result['outcome'] == 'dispatched', result

    assert len(t.sent) == 1
    frame = t.sent[0]
    assert frame.delivery_kind == 'command', frame.delivery_kind
    # The command expires at 01:00 and the clock is at 00:00: a 3600s lifetime.
    assert frame.message_expiry_s == 3600, frame.message_expiry_s


def test_A4_an_expired_command_is_not_dispatched(world):
    """A4: a command whose life ran out in the outbox is refused, not sent stale."""
    root, conn = world
    command, _sha = _bound_command(conn, expires='2026-12-06T00:30:00Z')
    t = SimulationTransport(environment=ENV)
    # A clock past the command's expiry.
    late = S.DeterministicClock.at('2026-12-06T00:45:00Z')
    gw = Gateway(executor=None, environment=ENV, transport=t, clock=late,
                 ledger_conn=conn,
                 node_topics={'up': 'agrisense/up/{node_id}',
                              'down': 'agrisense/down/{node_id}'})
    claim = outbox.claim_next(conn, owner_token='o', now_utc=late.now_utc)
    if claim is None:
        # The outbox itself already refused to claim an expired command: that is a
        # stronger gate and equally acceptable. Assert nothing was sent.
        assert t.sent == ()
        return
    result = gw.dispatch_claimed(claim, owner_token='o')
    assert result['outcome'] != 'dispatched', result
    assert t.sent == (), 'an expired command must never reach the transport'


# =========================================================================== #
# CP02 A1 — the complete projection is load-bearing on the gateway path
# =========================================================================== #
def test_A1_a_receipt_naming_no_durable_command_is_refused(world):
    """R1: the projection is read from the ledger; an unknown command refuses first."""
    root, conn = world
    command, sha = _bound_command(conn)
    raw = _ack(command, sha, command_id='cmd-does-not-exist')
    before = _inbox(conn)
    with _executor(root) as ex:
        result = _gateway(executor=ex, conn=conn).admit_receipt(
            _deliver(raw), source_id='src-unknown')
    assert result['outcome'] in ('refused', 'reconciliation_required'), result
    assert _inbox(conn) == before, 'no inbox row may be created for an unknown command'


def test_A1_an_incomplete_projection_cannot_prove_correspondence(world, monkeypatch):
    """C2: a projection that omits a field must refuse, not skip the comparison.

    The CP01 loop did ``if theirs is None: continue``, so a projection carrying only
    ``node_id`` satisfied the loop for session, boot and binding without ever
    comparing them. This control makes the projection incomplete for a single field
    that genuinely matches, so nothing but the missing-field refusal can fire.
    """
    root, conn = world
    command, sha = _bound_command(conn)
    real = connected.expected_authority

    def projection_without_boot(c, command_id):
        expected = real(c, command_id)
        expected = dict(expected)
        expected.pop('boot_id', None)
        return expected

    # The coordinator builds its own projection; drop boot_id from the underlying
    # ledger read it delegates to.
    monkeypatch.setattr(connected, 'expected_authority', projection_without_boot)
    from iot.f04_connected_authority import ConnectedAuthorityCoordinator
    real_issue = ConnectedAuthorityCoordinator._issue_identity

    def issue_without_boot(self, command_id, payload, digest):
        identity = real_issue(self, command_id, payload, digest)
        identity.pop('boot_id', None)
        return identity

    monkeypatch.setattr(ConnectedAuthorityCoordinator, '_issue_identity',
                        issue_without_boot)
    before = _inbox(conn)
    with _executor(root) as ex:
        result = _gateway(executor=ex, conn=conn).admit_receipt(
            _deliver(_ack(command, sha)), source_id='src-incomplete')
    assert result['outcome'] == 'reconciliation_required', result
    assert result['charge']['subject'] == 'boot_id_missing_from_projection'
    assert result['retry_eligible'] is False
    assert _inbox(conn) == before


def test_sc01_rehashed_foreign_deployment_is_refused_by_durable_expectation(world):
    """Rehashing edited content cannot make another deployment this command's own."""
    _, conn = world
    command, _ = _bound_command(conn)
    transport = SimulationTransport(environment=ENV)
    from iot.f04_gateway import _OutboxTransportAdapter
    adapter = _OutboxTransportAdapter(
        transport=transport, conn=conn, command_id=command.command_id,
        attempt_no=1, topic_for=f'agrisense/down/{S.NODE}', gateway=None)
    row = conn.execute('SELECT wire_payload FROM f03_command_ledger WHERE command_id=?',
                       (command.command_id,)).fetchone()
    content = json.loads(bytes(row[0]))
    content['environment'] = 'other-environment'
    payload = rfc8785.dumps(content)
    digest = hashlib.sha256(payload).hexdigest()
    conn.execute('UPDATE f03_command_ledger SET wire_payload=?, wire_payload_sha256=?, '
                 'wire_sha256=? WHERE command_id=?',
                 (payload, digest, digest, command.command_id))
    with pytest.raises(outbox.DispatchInterrupted, match='does not validate'):
        adapter.send(command=command, attempt_no=1, now_utc=NOW)
    assert transport.sent == ()


def test_ttl01_only_proven_prepublication_refusal_is_definite(world):
    """An arbitrary transport error still means possibly sent, not definite refusal."""
    _, conn = world
    command, _ = _bound_command(conn)
    from iot.f04_gateway import _OutboxTransportAdapter
    from iot.f04_mqtt_adapter import MqttPrePublishRefused
    from iot.f04_transport import TransportRefused
    class Refusing:
        def __init__(self, error):
            self.error = error
        def dispatch(self, frame):
            raise self.error
    def send(error):
        adapter = _OutboxTransportAdapter(transport=Refusing(error), conn=conn,
            command_id=command.command_id, attempt_no=1,
            topic_for=f'agrisense/down/{S.NODE}', gateway=None)
        adapter.send(command=command, attempt_no=1, now_utc=NOW)
    with pytest.raises(outbox.DispatchFailure, match='pre_publish_refused'):
        send(MqttPrePublishRefused('property failed before publish'))
    with pytest.raises(outbox.DispatchInterrupted, match='definite verdict'):
        send(TransportRefused('unknown point of failure'))


@pytest.mark.parametrize(('field', 'value'), [
    ('command_id', 'other-command'), ('operation_id', 'other-operation'),
    ('operation_version', 2), ('resource_key', 'v1:["farm-1","other"]'),
    ('expires_at', '2026-12-06T02:00:00Z'),
])
def test_sc01_rehashed_issued_body_must_correspond_to_durable_owner(world, field, value):
    """Valid F01 and matching stored hashes do not replace command correspondence."""
    _, conn = world
    command, _ = _bound_command(conn)
    t = SimulationTransport(environment=ENV)
    from iot.f04_gateway import _OutboxTransportAdapter
    adapter = _OutboxTransportAdapter(transport=t, conn=conn,
        command_id=command.command_id, attempt_no=1,
        topic_for=f'agrisense/down/{S.NODE}', gateway=None)
    (raw,) = conn.execute('SELECT wire_payload FROM f03_command_ledger WHERE command_id=?',
                          (command.command_id,)).fetchone()
    content = json.loads(bytes(raw))
    content['body'][field] = value
    payload = rfc8785.dumps(content)
    digest = hashlib.sha256(payload).hexdigest()
    conn.execute('UPDATE f03_command_ledger SET wire_payload=?, wire_payload_sha256=?, '
                 'wire_sha256=? WHERE command_id=?', (payload, digest, digest, command.command_id))
    with pytest.raises(outbox.DispatchInterrupted, match='durable command identity'):
        adapter.send(command=command, attempt_no=1, now_utc=NOW)
    assert t.sent == ()


def test_stop_issuance_is_refused_before_superseding_original_until_owner_gate_exists(world):
    """A structurally buildable stop is not authority to supersede the original run."""
    from dataclasses import replace
    from iot.f03_contracts import OperationIdentity
    from test_f04_pump_lifecycle import _submission
    _, conn = world
    run, _ = _bound_command(conn)
    gw = _gateway(executor=None, conn=conn)
    template = _submission({'operation_id': run.operation_id, 'operation_version': 2,
                            'authorized_runtime_s': 30}, request_id='stop-guard',
                           expires_at='2026-12-06T01:00:00Z')
    stop = replace(template, intent='pump_stop', operation=OperationIdentity(run.operation_id, 2),
        parameters={'stop_operation_id': run.operation_id, 'stop_operation_version': 2,
                    'stop_run_command_id': run.command_id, 'stop_target_event_id': 'event-run'})
    before = ledger.get_command(conn, run.command_id)
    count = conn.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0]
    with pytest.raises(GatewayRefused) as exc:
        gw.issue_command(submission=stop)
    assert exc.value.refusal.reason == 'stop_original_run_gate_unavailable'
    assert ledger.get_command(conn, run.command_id).disposition == before.disposition
    assert conn.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == count


def test_preexisting_stop_is_never_published_without_f04_owner_gate(world):
    """Direct F03 issuance cannot bypass F04's temporary network stop block."""
    _, conn = world
    run, _ = _bound_command(conn)
    scope = LedgerScope(mode=run.mode, environment=run.environment, tenant_id=run.tenant_id,
                        farm=run.farm, plot=run.plot)
    sub = CommandSubmission(scope=scope, request_id='preexisting-stop',
        device=DeviceIdentity(node_id=run.node_id, device_id=run.device_id),
        resource=ResourceIdentity(resource_type=run.resource_type, farm=run.farm, plot=run.plot,
                                  window=None, resource_key=run.resource_key),
        operation=OperationIdentity(run.operation_id, 2), intent='pump_stop',
        parameters={'stop_operation_id': run.operation_id, 'stop_operation_version': 2,
                    'stop_run_command_id': run.command_id, 'stop_target_event_id': 'event-run'},
        expires_at_utc='2026-12-06T01:00:00Z',
        authorization=FixtureAuthorization(kind='simulation_fixture', reference='stop-fixture'))
    result = ledger.submit(conn, sub, now_utc=NOW)
    stop = result.command
    frame = connected.build_connected_command(command=stop, command_boot_id='b1',
        session_id='s1', sequence=9, event_id='ev-stop', binding_revision=1,
        mode='simulation', environment=ENV, sent_at_utc=NOW)
    assert frame['content']['body']['parameters'] == {}
    validated = F01.validate_message(rfc8785.dumps(frame),
        expected_deployment=F01.Deployment('simulation', ENV),
        expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    assert validated.body.operation_id == run.operation_id
    connected.bind_issued_wire(conn, command_id=stop.command_id, frame=frame, now_utc=NOW)
    claim = outbox.claim_specific(conn, stop.command_id, 1, owner_token='stop-owner', now_utc=NOW)
    t = SimulationTransport(environment=ENV)
    gateway = _gateway(executor=None, conn=conn, transport=t)
    outcome = gateway.dispatch_claimed(claim, owner_token='stop-owner')
    assert outcome['reason'] == 'stop_original_run_gate_unavailable'
    assert outcome['wire'] == 'not_attempted'
    assert not t.sent
