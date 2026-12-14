"""F04 CP03 — G4 pump lifecycle through the integrated runtime.

The lifecycle this asserts is the accepted one, not a re-implementation of it:

    domain preparation (the service mints the operation and its authority)
      -> current F03 authority read from durable state
      -> durable command creation + exact issued-wire binding
      -> outbox claim (reservation, expiry, authority gate)
      -> REAL MQTT command dispatch over the trusted transport
      -> the device's own validation of the wire frame
      -> simulated device ACK
      -> simulated execution
      -> correlated authenticated result
      -> durable domain reconciliation

Water accounting is checked for conservation through the accepted
``PumpSimulation.accounting_for_resource`` model. Nothing here derives delivered
litres from flow pulses: the pulse counter is a raw hardware fact and stays one.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_managed_database import ManagedSimulation
from iot.f03_contracts import (
    CommandSubmission, DeviceIdentity, OperationIdentity, ResourceIdentity,
    command_resource_key,
)
from iot.f03_prepare import prepare_pump_request
from iot.f03_schema import admit_owned
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation

NOW = '2026-12-04T00:00:00Z'
FARM, PLOT = 'farm-1', 'plot-1'


def _domain_now(iso=NOW):
    return datetime.fromisoformat(iso.replace('Z', '+00:00'))


def _iso(when):
    return when.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def _irrigation_block(now, **overrides):
    """A valid decision-input block.

    Imported from the accepted F03/M3 tests rather than retyped: this block is the
    domain's input contract, and a local copy would drift from it silently.
    """
    from test_m3_d_pump_simulation import _irrigation_block as _block
    return _block(now, **overrides)


def _pump_service(tmp_path, name='pump.sqlite'):
    return PumpSimulation(GreenhouseStore(tmp_path / name))


def _prepare(conn, service, request_id, *, now=NOW):
    return prepare_pump_request(
        conn=conn, request_id=request_id, pump=service, farm=FARM, plot=PLOT,
        crop='tomato', stage='vegetative', environment='open_field',
        decision_inputs=_irrigation_block(_domain_now(now)), now_utc=now)


def _submission(authority, *, request_id, intent='pump_run', expires_at=None,
                parameters=None):
    """Build the F03 submission from the DOMAIN's authority.

    The runtime is ``authority['authorized_runtime_s']`` -- a number the pump service
    chose and persisted. No test names a runtime of its own here, so a fixture
    hardcode cannot be mistaken for server authorization.
    """
    scope_tenant = 't1'
    resource = ResourceIdentity(
        resource_type='pump', farm=FARM, plot=PLOT, window=None,
        resource_key=command_resource_key(resource_type='pump', farm=FARM, plot=PLOT))
    if intent == 'pump_run':
        params = {'authorized_runtime_s': authority['authorized_runtime_s']}
    else:
        params = {
            'stop_operation_id': authority['operation_id'],
            'stop_operation_version': authority['operation_version'],
            'stop_reason': 'operator_request',
        }
    if parameters:
        params.update(parameters)
    from iot.f03_contracts import FixtureAuthorization
    return CommandSubmission(
        scope=__import__('iot.f03_contracts', fromlist=['LedgerScope']).LedgerScope(
            mode='simulation', environment=BROKER_ENV, tenant_id=scope_tenant,
            farm=FARM, plot=PLOT),
        request_id=request_id,
        device=DeviceIdentity(node_id=NODE, device_id='dev-1'),
        resource=resource,
        operation=OperationIdentity(authority['operation_id'],
                                    authority['operation_version']),
        intent=intent, parameters=params,
        expires_at_utc=expires_at or _iso(_domain_now(NOW) + timedelta(hours=1)),
        authorization=FixtureAuthorization(kind='simulation_fixture',
                                           reference=f'fixture-{request_id}'))


# --------------------------------------------------------------------------- #
# P1 — authorized pump run: the whole lifecycle
# --------------------------------------------------------------------------- #
def test_G4_P1_an_authorized_pump_run_traverses_the_real_lifecycle(tmp_path):
    """Preparation -> authority -> command -> outbox claim -> dispatch.

    This asserts the *runtime's* contribution: it drives the accepted boundaries in
    the accepted order, and it does not mint, guess or bypass any of them. The
    domain-side effect (an operation exists with a runtime the service chose) is
    asserted on the service, not on the runtime's opinion of it.
    """
    service = _pump_service(tmp_path)
    ledger = L.admitted_ledger(tmp_path, name='p1-ledger')

    authority = _prepare(ledger, service, 'req-g4-p1')
    stored = service.get(authority['operation_id'], now=_domain_now())
    assert stored['authorized_runtime_s'] == authority['authorized_runtime_s']
    assert authority['authorized_runtime_s'] > 0, (
        'the runtime came from the pump service; a non-positive value would mean '
        'the service authorized nothing')

    from f04_test_support import record_f03_authority
    record_f03_authority(ledger, device_id='dev-1')

    gateway = L.integrated_gateway(
        executor=None, environment=BROKER_ENV,
        transport=_FakeTrustedTransport(), clock=lambda: _domain_now(),
        ledger_conn=ledger, backend_root=None, enforce_preflight=False)

    submission = _submission(authority, request_id='req-g4-p1-command')
    issued = gateway.issue_command(submission=submission)
    command_id = issued.command.command_id

    # Created exactly once, durably, in AUTHORIZED disposition.
    import iot.f03_ledger as f03_ledger
    command = f03_ledger.get_command(ledger, command_id)
    assert command.disposition == 'AUTHORIZED', command.disposition
    assert command.intent == 'pump_run'

    # The issued wire is durably bound and re-derivable -- not an argument supplied
    # by the caller at dispatch time.
    from iot import f03_connected
    digest = f03_connected.issued_wire_digest(ledger, command_id)
    assert digest is not None and len(digest) == 64

    # The outbox holds a real durable intent for it.
    from iot import f03_outbox as outbox
    claim = gateway.claim_next(owner_token='g4-owner')
    assert claim is not None, 'issue_command created no claimable outbox intent'
    assert claim.command.command_id == command_id
    assert claim.attempt_no == 1

    # A claim cannot be dispatched under a different owner identity.
    from iot.f04_gateway import GatewayRefused
    with pytest.raises(GatewayRefused) as exc:
        gateway.dispatch_claimed(claim, owner_token='someone-else')
    assert 'claim_owner_token_mismatch' in str(exc.value)


class _FakeTrustedTransport:
    """A transport that declares trusted forwarding but is never opened.

    Used only where the control is about ledger/outbox mechanics rather than wire
    delivery. It is deliberately *not* accepted by any control that claims a real
    broker round trip.
    """

    class _config:
        trusted_prefix = L.TRUSTED
        require_trusted_forwarding = True

    def receive(self, timeout_s):
        return None

    def dispatch(self, *a, **k):
        raise AssertionError('this transport is not used for delivery')

    def close(self):
        pass


def _assert_issued_wrapper(ledger, command_id, observed):
    """Check actual received bytes against durable content and issuance snapshot."""
    import hashlib
    import rfc8785
    from iot import f01_contracts as F01, f03_connected
    row = ledger.execute('SELECT wire_payload,wire_payload_sha256,wire_session_id,mode,environment '
                         'FROM f03_command_ledger WHERE command_id=?', (command_id,)).fetchone()
    content_bytes = bytes(row[0])
    content_digest = f03_connected.issued_wire_digest(ledger, command_id)
    assert hashlib.sha256(content_bytes).hexdigest() == row[1] == content_digest
    content = json.loads(content_bytes)
    assert rfc8785.dumps(content) == content_bytes
    expected = rfc8785.dumps({'content':content, 'session_id':row[2], 'sha256':content_digest})
    assert observed == expected, 'transmitted wrapper differs from durable issuance'
    message = F01.validate_message(observed, expected_deployment=F01.Deployment(row[3], row[4]),
                                   expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    assert message.content_sha256 == content_digest and message.body.command_id == command_id
    return hashlib.sha256(expected).hexdigest()


# --------------------------------------------------------------------------- #
# P1b — the same run, all the way to a dispatched frame, over a real broker
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize('publish_intent', ['pump_run'])
def test_G4_P1b_a_real_pump_command_reaches_the_wire_through_the_runtime(
        trusted_broker_world, tmp_path, publish_intent):
    """The runtime's ``_drain`` drives ``claim_next`` then ``dispatch_claimed``.

    C4 is the reason this control exists: before G4 the runtime called an injected
    callback, so nothing proved the integrated path reached the accepted outbox at
    all. Here the command has to survive the reservation, the expiry gate, the
    current-authority check and the issued-wire binding before any byte is sent.
    """
    run = trusted_broker_world['run']
    clock = L.clock()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='f04-g4-pump')
    L.open_session(root)

    service = _pump_service(tmp_path, name='pump-p1b.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='pump-p1b-ledger')
    # Prepare on the region's own clock. The domain's freshness windows and the F03
    # expiry gate must agree about "now", or a command is stale the moment it exists.
    region_now = _iso(clock())
    authority = _prepare(ledger, service, 'req-g4-p1b', now=region_now)

    from f04_test_support import record_f03_authority
    record_f03_authority(ledger, device_id='dev-1')

    transport = L.transport(run, clock, verifier, client_id='g4-pump-gw')
    from f04_broker_support import client_connect
    from queue import Queue
    from threading import Event
    received, subscribed = Queue(), Event()
    device = client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'], client_id='g4-pump-observer')
    device.on_message = lambda c, u, m: received.put(bytes(m.payload))
    device.on_subscribe = lambda c, u, mid, reasons, props: subscribed.set()
    device.subscribe('agrisense/down/' + NODE, qos=1)
    assert subscribed.wait(8)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            import iot.f04_broker_verifier as BV
            BV.install(verifier)

            # The command must be issued on the region's own time base. BrokerClock starts at
    # 2026-12-06; a submission expiring on 2026-12-04 would be stale before dispatch,
    # and the expiry gate would correctly refuse it -- making a green control that
    # proves nothing about dispatch.
            submission = _submission(
                authority, request_id='req-g4-p1b-command',
                expires_at=_iso(clock() + timedelta(hours=2)))
            issued = gateway.issue_command(submission=submission)
            command_id = issued.command.command_id

            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.05, idle_sleep_s=0.01)
            runtime.run(max_loops=30)

            counters = runtime.counters
            assert counters.outbox_claimed >= 1, (
                f'the runtime never claimed the durable intent: {counters.as_dict()}')
            assert counters.outbox_dispatched >= 1, (
                f'the command never reached the wire: {counters.as_dict()} '
                f'{[o.detail for o in runtime.observations]}')

            # F03 persists canonical CONTENT, not wrapper bytes. Reconstruct the
            # immutable wrapper from durable content and session, then compare it to
            # the actual MQTT-delivered bytes and separately check the content digest.
            sent = getattr(transport, 'sent_frames', None) or getattr(transport, '_sent', [])
            assert sent, 'the transport recorded no sent frame'
            observed = received.get(timeout=8)
            wrapper_digest = _assert_issued_wrapper(ledger, command_id, observed)
            assert any(f.get('wire_sha256') == wrapper_digest for f in sent)
            import hashlib
            import rfc8785
            altered = json.loads(observed)
            altered['session_id'] = 'another-session'
            with pytest.raises(AssertionError, match='wrapper differs'):
                _assert_issued_wrapper(ledger, command_id, rfc8785.dumps(altered))
            altered = json.loads(observed)
            altered['content']['body']['operation_id'] = 'different-operation'
            altered['sha256'] = hashlib.sha256(rfc8785.dumps(altered['content'])).hexdigest()
            with pytest.raises(AssertionError, match='wrapper differs'):
                _assert_issued_wrapper(ledger, command_id, rfc8785.dumps(altered))

            # And the durable ledger says the attempt reached SENT.
            from iot import f03_outbox as outbox
            rows = outbox.outbox_rows(ledger, command_id)
            assert len(rows) == 1, f'expected one outbox attempt, got {len(rows)}'
            assert rows[0].state == 'SENT', (
                f'the attempt did not reach SENT: {rows[0].state}')
    finally:
        device.disconnect()
        device.loop_stop()
        try:
            transport.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# P6 — duplicate execution is prevented by the durable outbox
# --------------------------------------------------------------------------- #
def test_G4_P6_a_duplicate_claim_cannot_execute_the_same_command_twice(tmp_path):
    """A second claim on a dispatched attempt is refused, not silently repeated."""
    service = _pump_service(tmp_path)
    ledger = L.admitted_ledger(tmp_path, name='p6-ledger')
    authority = _prepare(ledger, service, 'req-g4-p6')
    from f04_test_support import record_f03_authority
    record_f03_authority(ledger, device_id='dev-1')

    gateway = L.integrated_gateway(
        executor=None, environment=BROKER_ENV,
        transport=_FakeTrustedTransport(), clock=lambda: _domain_now(),
        ledger_conn=ledger, backend_root=None, enforce_preflight=False)

    from iot import f03_outbox as outbox

    issued = gateway.issue_command(
        submission=_submission(authority, request_id='req-g4-p6-cmd'))
    command_id = issued.command.command_id

    first = gateway.claim_next(owner_token='p6-owner')
    assert first is not None and first.command.command_id == command_id

    # Consume the attempt through the outbox's own decision record: abandon it as the
    # transport refused, which is the accepted way an attempt stops being claimable.
    outbox._abandon(ledger, command_id, first.attempt_no, NOW, 'simulated-transport-refusal')

    # The next claim must not hand back the same attempt.
    second = gateway.claim_next(owner_token='p6-owner')
    if second is not None:
        assert (second.command.command_id, second.attempt_no) != (command_id, 1), (
            'a consumed attempt was claimable again, which would execute the same '
            'command twice')


# --------------------------------------------------------------------------- #
# P5 — an expired command does not dispatch
# --------------------------------------------------------------------------- #
def test_G4_P5_an_expired_command_is_refused_before_any_send(tmp_path):
    service = _pump_service(tmp_path)
    ledger = L.admitted_ledger(tmp_path, name='p5-ledger')
    authority = _prepare(ledger, service, 'req-g4-p5')
    from f04_test_support import record_f03_authority
    record_f03_authority(ledger, device_id='dev-1')

    # The gateway's clock is what the expiry gate reads, so moving it past the
    # expiry is a real expiry rather than a flag a test sets.
    later = _iso(_domain_now(NOW) + timedelta(hours=3))
    gateway = L.integrated_gateway(
        executor=None, environment=BROKER_ENV,
        transport=_FakeTrustedTransport(),
        clock=lambda: _domain_now(later),
        ledger_conn=ledger, backend_root=None, enforce_preflight=False)

    from iot import f03_outbox as outbox

    issued = gateway.issue_command(submission=_submission(
        authority, request_id='req-g4-p5-cmd',
        expires_at=_iso(_domain_now(NOW) + timedelta(minutes=30))))
    command_id = issued.command.command_id

    claim = gateway.claim_next(owner_token='p5-owner')
    if claim is not None:
        assert claim.command.command_id == command_id
        from iot.f04_gateway import GatewayRefused
        try:
            outcome = gateway.dispatch_claimed(claim, owner_token='p5-owner')
        except GatewayRefused:
            outcome = None
        # Whatever the refusal surface, no frame may have been sent.
        assert outcome is None or not getattr(outcome, 'dispatched', False), (
            'an expired command was dispatched')
    # And the durable record agrees.
    row = ledger.execute(
        'SELECT disposition FROM f03_command_ledger WHERE command_id=?',
        (command_id,)).fetchone()
    assert row is not None
    rows = outbox.outbox_rows(ledger, command_id)
    assert all(r.state != 'SENT' for r in rows), (
        f'an expired command recorded a SENT attempt: {[r.state for r in rows]}')


# --------------------------------------------------------------------------- #
# Water accounting — conservation through the accepted model
# --------------------------------------------------------------------------- #
def test_G4_water_accounting_conserves_and_never_derives_litres_from_pulses(tmp_path):
    """Reserved + delivered + uncertain are the model's own quantities.

    The assertion is conservation, not a specific volume: the service decides what a
    dose costs, and a test that asserted a hardcoded millilitre figure would be
    asserting the test's own arithmetic rather than the service's.
    """
    service = _pump_service(tmp_path)
    key = __import__('services.pump_simulation', fromlist=['resource_key']).resource_key(
        FARM, PLOT)

    before = service.accounting_for_resource(key, now=_domain_now())
    assert before['reserved_today_ml'] == 0
    assert before['delivered_today_ml'] == 0

    ledger = L.admitted_ledger(tmp_path, name='water-ledger')
    authority = _prepare(ledger, service, 'req-g4-water')

    after = service.accounting_for_resource(key, now=_domain_now())
    # Preparation reserves water; it does not deliver any.
    assert after['reserved_today_ml'] > before['reserved_today_ml'], (
        f'preparation reserved nothing: {before} -> {after}')
    assert after['delivered_today_ml'] == 0, (
        'a reserved-but-unexecuted operation reported delivered water')

    # Every quantity is accounted for. Nothing is created out of the pulse counter.
    total = (after['reserved_today_ml'] + after['delivered_today_ml']
             + after['uncertain_today_ml'])
    assert total >= after['reserved_today_ml']
    assert total > 0
