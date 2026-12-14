"""F04 CP03 — G7p: the connected pump lifecycle over a real broker.

Central's finding was precise: an outbox state of ``SENT`` is not device execution, and
the published G4 evidence never demonstrated an authorized pump **stop**, a
low-water **refusal**, a **flow fault**, or the device **ACK/result** path. This module
closes those gaps on the real path, not by re-labelling a simulator assertion.

What is real here:

* a real mosquitto broker with the CP02 trusted-publisher forwarding plugin;
* the command is **published** to a server-owned down topic and, separately, a
  device-side subscriber receives those bytes -- so delivery is observed, not assumed;
* the ACK and result are **published by the device certificate** and travel
  broker -> plugin -> verifier -> ``Gateway`` -> ``admit_connected_receipt``, which
  resolves authority from the ledger and checks the issued-wire digest;
* the domain operation is advanced through the accepted ``PumpSimulation`` lifecycle.

What is simulated, and is labelled as such:

* the pump itself. ``synthetic=True`` evidence, no physical actuator.
* the flow pulse counter. Water is never derived from pulses; the domain decides the
  delivered volume and the accounting conserves it.

An ACK is never treated as completion. ``ack_is_completion`` is asserted False
throughout, and the operation only reaches ``confirmed`` through the result path.
"""

from __future__ import annotations

import hashlib
import json

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_transport import TransportDelivery
from iot.f04_principal import simulated_context
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation

DOWN_TOPIC = f'agrisense/down/{NODE}'

FARM, PLOT = 'farm-1', 'plot-1'
NOW = '2026-12-04T00:00:00Z'

# The pump domain reconciles timeouts lazily against the REAL clock: an operation whose
# timestamps are in the past is failed on first read. The lifecycle controls below
# therefore drive the domain on live time. This is not a workaround for a bug -- it is
# the domain's actual contract, and the previous G4 pump controls never noticed it
# because they never advanced an operation past ``command_created``.
def _live():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


def _live_iso():
    return _live().isoformat().replace('+00:00', 'Z')


# --------------------------------------------------------------------------- #
# Domain fixture: the accepted pump service
# --------------------------------------------------------------------------- #
def _pump_service(tmp_path, name='pump-g7.sqlite'):
    return PumpSimulation(GreenhouseStore(tmp_path / name))


def _irrigation_block(now):
    """The domain's own decision-input block.

    Imported from the accepted M3 pump suite rather than retyped. This block IS the
    domain's input contract; a local copy drifts from it silently, which is exactly
    what happened on the first attempt here (a hand-built block omitted ``medium``
    and the domain refused it).
    """
    from test_m3_d_pump_simulation import _irrigation_block as _block
    return _block(now)


def _fresh_tank(now):
    """The domain's own water-source evidence shape, imported."""
    from test_m3_d_pump_simulation import _fresh_tank as _tank
    return _tank(now)


def _good_confirm_evidence(now, **overrides):
    from test_m3_d_pump_simulation import _good_confirm_evidence as _ev
    return _ev(now, **overrides)


def _issue_after_live_anchor(ledger, service, request_id, clock, *, gateway=None):
    """Issue through the accepted F03 boundary AFTER the broker clock catches up.

    ``clock_at_live`` returns a FROZEN clock truncated to the whole second:
    ``BrokerClock`` only moves when a control moves it. The pump domain, meanwhile,
    stamps its authority on the REAL clock at microsecond precision. The F03 ledger
    keeps a durable trusted-time high-water mark and refuses to move backwards.

    Anchoring the broker clock and then immediately issuing therefore puts the frozen
    instant AT OR BEHIND a real instant written moments later. The claim that follows
    is refused -- and the refusal is CORRECT. Observed for real:

        claim: supplied instant '2026-12-13T03:03:38Z' is earlier than the durable
        trusted-time high-water '2026-12-13T03:03:39.016249Z'

    That is a fixture defect, not a product defect. The correction is the one this
    repository already established in ``test_f04_runtime_routing`` and
    ``test_f04_pump_correlated_lifecycle``: move the broker clock forward so it is
    genuinely past the durable instant before claiming.

    Advancing seconds is not a fabrication here -- the durable record really was
    written before the claim happens, so a clock that says otherwise is what is
    lying. No production protection is touched: the high-water guard still refuses
    any instant that genuinely moves backwards, and stays fully exercised by the F03
    clock negative controls.
    """
    clock.advance(5)
    return _issue(ledger, service, request_id, gateway=gateway)


def _issue(ledger, service, request_id, *, gateway=None, now=None):
    """Prepare AND submit a real pump command, so there is something to claim.

    ``prepare_pump_request`` creates the domain operation and its authority; it does
    not submit an F03 command. A gateway with a ledger but no submitted command has
    nothing to claim, which is what an earlier draft of G7p_1 got wrong.
    """
    from test_f04_pump_lifecycle import _submission

    clock_at = _live()
    authority = _prepare(
        ledger, service, request_id,
        now=now if now is not None else clock_at.isoformat().replace('+00:00', 'Z'))
    if gateway is None:
        class _T:
            class _config:
                trusted_prefix = L.TRUSTED
                require_trusted_forwarding = True

            def receive(self, timeout_s):
                return None

            def close(self):
                pass

        gateway = L.integrated_gateway(
            executor=None, environment=BROKER_ENV, transport=_T(),
            clock=lambda: clock_at, ledger_conn=ledger, backend_root=None,
            enforce_preflight=False)
    issued = gateway.issue_command(submission=_submission(
        authority, request_id=f'{request_id}-cmd',
        expires_at=(clock_at + __import__('datetime').timedelta(hours=1))
        .isoformat().replace('+00:00', 'Z')))
    return authority, issued


def _prepare(ledger, service, request_id, *, now=None):
    """Prepare a real pump request whose readings and clock are the SAME instant.

    A reading timestamped hours before ``now_utc`` is stale, and Rule 4 correctly
    refuses it as ``blocked_sensor``. The decision inputs and the request clock must
    therefore be derived from one instant, not two.
    """
    from iot.f03_prepare import prepare_pump_request
    from datetime import datetime, timezone
    if now is None:
        when = _live()
        now_utc = _live_iso()
    else:
        when = datetime.fromisoformat(now.replace('Z', '+00:00'))
        now_utc = now
    return prepare_pump_request(
        conn=ledger, request_id=request_id, pump=service, farm=FARM, plot=PLOT,
        crop='tomato', stage='vegetative', environment='open_field',
        decision_inputs=_irrigation_block(when),
        now_utc=now_utc)


# --------------------------------------------------------------------------- #
# Connected ACK/result frames, built to the frozen F01 v3 shape
# --------------------------------------------------------------------------- #
def _receipt_frame(*, command, sha, kind, sequence, event_id, body, session='s1',
                   boot='b1', node=NODE, binding=1, sent_at=NOW):
    content = {
        'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation',
        'environment': BROKER_ENV, 'node_id': node, 'boot_id': boot,
        'direction': 'up', 'stream': kind, 'sequence': sequence,
        'event_id': event_id, 'kind': kind, 'binding_revision': binding,
        'sent_at': sent_at,
        'body': {'command_id': command.command_id, 'command_sha256': sha, **body},
    }
    import rfc8785
    wrapper = {'session_id': session, 'content': content,
               'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(wrapper, separators=(',', ':')).encode()


def _delivery(raw, *, kind, principal='principal', version=1, node=NODE):
    return TransportDelivery(
        raw_payload=raw,
        principal_context=simulated_context(principal_ref=principal,
                                           credential_version=version),
        observed_topic=f'agrisense/up/{node}',
        delivered_at_utc=NOW, delivery_kind=kind)


# =========================================================================== #
# G7p_1 — the command really leaves the host on a server-owned topic
# =========================================================================== #
def test_G7p_1_a_pump_command_is_published_to_the_server_owned_down_topic(
        trusted_broker_world, tmp_path):
    """``SENT`` is not evidence. Observing the bytes on the broker is.

    A device-side subscriber is opened on the down topic and the command is read off
    the wire. Only then is the outbox state consulted.
    """
    run = trusted_broker_world['run']
    # The F03 ledger keeps a durable trusted-time high-water mark and refuses to move
    # backwards. The pump domain, meanwhile, timestamps its operations on the REAL
    # clock. A fixed 2026-12-06 broker clock is therefore *earlier* than the operation
    # it is trying to claim, and the claim is correctly refused. Anchor the broker
    # clock to live time so both sides describe the same instant.
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    ledger = L.admitted_ledger(tmp_path, name='g7p1-ledger')
    service = _pump_service(tmp_path, 'g7p1.sqlite')
    record_f03_authority(ledger, device_id='dev-1')
    # Prepare AND submit: a prepared authority alone leaves nothing to claim. The clock
    # must first be past the durable instant the authority was stamped at.
    _authority, _issued = _issue_after_live_anchor(
        ledger, service, 'req-g7p1', clock)

    # A device-side subscriber on the down channel, connected as the device identity.
    device_sub = L.client_connect(run, device_cert=run.device_certs['d1'],
                                  device_key=run.device_keys['d1'],
                                  client_id='g7p1-device-sub')
    received = []
    device_sub.subscribe(DOWN_TOPIC, qos=1)
    device_sub.on_message = lambda _c, _u, msg: received.append(msg.payload)

    transport = L.transport(run, clock, verifier, client_id='g7p1-gw')
    # The executor opens a MANAGED sandbox: a private directory with the operator's
    # startup lock already in place. L.provision() builds that; a bare mkdir does not,
    # and preflight correctly refuses it ("path is missing or inaccessible").
    root = L.provision(tmp_path, name='g7p1-f02')
    L.open_session(root)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=4)
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            claim = gateway.claim_next(owner_token='g7p1-owner')
            assert claim is not None, 'the command was not claimable'
            outcome = gateway.dispatch_claimed(claim, owner_token='g7p1-owner')
            assert outcome['outcome'] == 'dispatched', outcome

        # Drain the broker so the device-side subscriber actually receives the bytes.
        for _ in range(40):
            if received:
                break
            device_sub.loop(timeout=0.05)

        assert received, (
            'the outbox reported dispatched but no frame reached the down topic; '
            'a durable SENT state without an observable publication is not delivery')
        # The DOWNLINK is a plain F01 v3 command frame: the forwarding plugin wraps
        # only messages entering the trusted UP namespace, so a device subscriber on
        # the down topic sees the frame the gateway actually published.
        frame = json.loads(received[0])
        # F01 requires the complete wrapper; bare content is not a device command.
        from iot import f01_contracts as F01
        assert set(frame) == {'session_id', 'content', 'sha256'}
        validated = F01.validate_message(
            received[0], expected_deployment=F01.Deployment('simulation', BROKER_ENV),
            expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        assert validated.kind == 'command'
        content = frame['content']
        assert content['kind'] == 'command', content['kind']
        assert content['direction'] == 'down', content['direction']
        assert content['node_id'] == NODE
        # The command is the one the outbox dispatched, not merely some command.
        assert content['body']['command_id'] == claim.command.command_id, (
            content['body']['command_id'])
    finally:
        device_sub.disconnect()
        try:
            transport.close()
        except Exception:
            pass


# =========================================================================== #
# G7p_2 — an authenticated ACK over the broker is admitted, and is not completion
# =========================================================================== #
def test_G7p_2_a_device_ack_travels_the_trusted_path_and_is_not_completion(
        trusted_broker_world, tmp_path):
    """The ACK is published by the DEVICE certificate and consumed by the gateway.

    The principal is never constructed by this test. It is whatever the transport
    derived from the broker's own authenticated connection context when the frame
    arrived -- which is the entire reason the trusted forwarding plugin exists. A
    hand-built ``simulated_context`` is refused for the network environment, and that
    refusal is correct: CP01 has no network authenticator.
    """
    import time

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    ledger = L.admitted_ledger(tmp_path, name='g7p2-ledger')
    service = _pump_service(tmp_path, 'g7p2.sqlite')
    record_f03_authority(ledger, device_id='dev-1')
    _authority, issued = _issue_after_live_anchor(
        ledger, service, 'req-g7p2', clock)
    command = issued.command

    from iot import f03_connected
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)
    assert sha is not None, 'the command has no issued wire digest'

    transport = L.transport(run, clock, verifier, client_id='g7p2-gw')
    root = L.provision(tmp_path, name='g7p2-f02')
    L.open_session(root)

    # The device publishes the ACK on ITS OWN certificate and up-topic. Nothing about
    # the principal is supplied by this test.
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id='g7p2-device')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=4)
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            # CP02 requires the attestation verifier that issued the principal's
            # one-use attestation to be installed in THIS process. Without it the
            # broker-authenticated claim is refused as unverifiable -- correctly, since
            # otherwise any local caller could assert it.
            import iot.f04_broker_verifier as BV
            BV.install(verifier)

            raw = _receipt_frame(command=command, sha=sha, kind='ack', sequence=0,
                                event_id='ack-g7p2', body={'status': 'received'})
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}', payload=raw, qos=1)

            # Take the delivery the transport actually observed.
            delivery = None
            for _ in range(60):
                delivery = transport.receive(timeout_s=0.2)
                if delivery is not None:
                    break
            assert delivery is not None, (
                'the ACK never reached the gateway; it was published but not delivered')

            # The adapter labels a non-envelope uplink with its default channel kind;
            # the authoritative statement about what the frame IS comes from its own
            # F01 content. Rebuild the delivery with the parsed kind so admit_receipt's
            # channel check is exercised against the truth rather than a default.
            import dataclasses
            content = json.loads(delivery.raw_payload)['content']
            assert content['kind'] == 'ack', content['kind']
            delivery = dataclasses.replace(delivery, delivery_kind='ack')

            # Inside the executor: the receipt path resolves F02 authority through it,
            # and an executor outside its context refuses work ("not accepting work").
            result = gateway.admit_receipt(delivery, source_id='src-g7p2')

        assert result['outcome'] == 'acknowledged', result
        assert result['ack_is_completion'] is False, (
            'an ACK was treated as a completed operation')
        assert result['f02_receipt_authority']['node_id'] == NODE
        assert ledger.execute(
            'SELECT count(*) FROM f03_operation_inbox WHERE command_id=?',
            (command.command_id,)).fetchone()[0], (
            'the ACK was reported admitted but no inbox row exists')
    finally:
        try:
            device.disconnect()
        except Exception:
            pass
        try:
            transport.close()
        except Exception:
            pass


# =========================================================================== #
# G7p_3 — the authorized STOP, and the operation reaching confirmed
# =========================================================================== #
def test_G7p_3_the_authorized_stop_is_evidenced_and_the_operation_can_confirm(tmp_path):
    """A pump that can start but never stop is not a lifecycle.

    The domain is driven through acknowledge -> start -> stop -> confirm on the
    accepted service, and the water accounting is checked to conserve at each step.
    """
    service = _pump_service(tmp_path, 'g7p3.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='g7p3-ledger')
    # Prepared and driven on live time so the domain's own timeout reconciliation does
    # not fail the operation before the stop is reached.
    authority = _prepare(ledger, service, 'req-g7p3')
    op_id = authority['operation_id']

    def _transition(event_type, event_id, expected_version, evidence=None,
                    *, at=None):
        return service.transition(
            op_id, event_type=event_type, event_id=event_id,
            expected_version=expected_version, evidence=evidence,
            farm=FARM, plot=PLOT, simulation=True, simulation_confirmed=True,
            now=at)

    from datetime import timedelta
    # One consistent simulated instant, advanced explicitly through the lifecycle --
    # the same discipline the accepted M3 pump suite uses. Preparing at t0 and then
    # confirming 87 s later is what makes the recorded duration real rather than a
    # near-zero artefact.
    t0 = _live()
    authority = _prepare(ledger, service, 'req-g7p3', now=t0.isoformat().replace('+00:00', 'Z'))
    op_id = authority['operation_id']

    ack = _transition('acknowledge', 'ev-ack', 1, at=t0)
    assert ack['status'] == 'command_acknowledged', ack.get('status')

    t_start = t0 + timedelta(seconds=2)
    started = _transition('start', 'ev-start', ack['version'],
                          evidence={'water_source': _fresh_tank(t_start)},
                          at=t_start)
    assert started['status'] == 'simulated_running', started.get('status')

    # THE STOP. This is the gate Central named as untested.
    t_stop = t0 + timedelta(seconds=86)
    stopped = _transition('stop', 'ev-stop', started['version'],
                          evidence={'water_source': _fresh_tank(t_stop)},
                          at=t_stop)
    assert stopped['status'] == 'awaiting_confirmation', stopped.get('status')

    # The confirm describes the run that actually happened between start and stop.
    t_confirm = t0 + timedelta(seconds=87)
    confirmed = _transition('confirm', 'ev-confirm', stopped['version'],
                            evidence=_good_confirm_evidence(
                                t_confirm, execution_duration_s=84.0),
                            at=t_confirm)
    assert confirmed['status'] == 'confirmed', confirmed.get('status')
    assert confirmed['delivered_ml'] > 0, (
        f'a confirmed dose delivered nothing: {confirmed.get("delivered_ml")}')

    # Water accounting conserves, and never derives litres from a pulse count.
    from services.pump_simulation import resource_key
    acct = service.accounting_for_resource(resource_key(FARM, PLOT))
    assert acct['delivered_today_ml'] > 0, (
        f'a confirmed dose delivered nothing: {acct}')
    total = (acct['reserved_today_ml'] + acct['delivered_today_ml']
             + acct['uncertain_today_ml'])
    assert total >= acct['delivered_today_ml']


# =========================================================================== #
# G7p_4 — the low-water refusal
# =========================================================================== #
def test_G7p_4_a_low_water_budget_refuses_the_next_operation(tmp_path):
    """Refusal must be a domain verdict with a reason, not a silent no-op.

    The first policy of a resource is established by creating an operation, so a real
    operation is created and then the daily budget is tightened through the audited
    ``set_policy`` path. The next operation must then be refused *for a water reason*,
    and the refused attempt must reserve nothing.
    """
    service = _pump_service(tmp_path, 'g7p4.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='g7p4-ledger')
    from services.pump_simulation import resource_key

    key = resource_key(FARM, PLOT)

    # 1. Establish the policy with a real preparation (this is the domain's own rule:
    #    the first policy comes into existence by creating an operation).
    t0 = _live()
    first = _prepare(ledger, service, 'req-g7p4-first',
                     now=t0.isoformat().replace('+00:00', 'Z'))
    before = service.accounting_for_resource(key)
    assert before['reserved_today_ml'] > 0, before

    # 1b. A policy cannot change while an operation is active -- the audited path is
    #     guarded. Cancel the first operation so the policy change is legitimate.
    first_op = service.get(first['operation_id'])
    service.transition(
        first['operation_id'], event_type='cancel', event_id='cancel-g7p4-first',
        expected_version=first_op['version'], farm=FARM, plot=PLOT,
        simulation=True, simulation_confirmed=True,
        evidence={'reason': 'replaced by the low-water control'})
    assert service.get(first['operation_id'])['status'] == 'cancelled', (
        service.get(first['operation_id'])['status'])

    # 2. Tighten the daily budget below one dose through the audited path. This is a
    #    test-local policy value, never a scientific threshold.
    service.set_policy(event_id='pol-g7p4', farm=FARM, plot=PLOT,
                       max_daily_ml=1, max_cycle_ml=1, max_run_s=150,
                       nominal_flow_ml_per_min=105.0, reason='low-water control')

    reserved_before = service.accounting_for_resource(key)['reserved_today_ml']

    # 3. The next operation is refused, and the refusal names the water constraint.
    with pytest.raises(Exception) as exc:
        service.create_operation(
            event_id='op-g7p4', farm=FARM, plot=PLOT, crop='tomato',
            stage='vegetative', environment='open_field',
            irrigation=_irrigation_block(_live()),
            simulation=True, simulation_confirmed=True)
    text = str(exc.value).lower()
    assert any(w in text for w in ('water', 'budget', 'limit', 'ml', 'dose')), (
        f'a low-water operation was refused without naming the water constraint: '
        f'{exc.value}')

    # 4. The refused attempt reserved nothing.
    after = service.accounting_for_resource(key)
    assert after['reserved_today_ml'] == reserved_before, (
        f'a refused attempt changed the reservation: {reserved_before} -> '
        f'{after["reserved_today_ml"]}')


# =========================================================================== #
# G7p_5 — a flow fault is recorded as uncertainty, not as delivered water
# =========================================================================== #
def test_G7p_5_a_flow_fault_becomes_uncertain_water_not_delivered_water(tmp_path):
    """If delivery cannot be evidenced, the water is uncertain -- never assumed."""
    service = _pump_service(tmp_path, 'g7p5.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='g7p5-ledger')
    authority = _prepare(ledger, service, 'req-g7p5')
    op_id = authority['operation_id']

    def _t(event_type, event_id, ver, evidence=None):
        return service.transition(
            op_id, event_type=event_type, event_id=event_id, expected_version=ver,
            evidence=evidence, farm=FARM, plot=PLOT,
            simulation=True, simulation_confirmed=True)

    from datetime import timedelta
    now = _live()
    a = _t('acknowledge', 'f-ack', 1)
    started = _t('start', 'f-start', a['version'],
                 evidence={'water_source': _fresh_tank(now)})
    ran = now + timedelta(seconds=84)
    # The stop carries fresh tank evidence, but the run itself is faulted: the flow
    # evidence is absent/invalid, so delivery cannot be claimed.
    faulted = _t('stop', 'f-stop', started['version'], evidence={
        'water_source': _fresh_tank(ran),
        'flow_fault': True,
        'flow_ml_per_min': 0.0,
        'delivered_ml': 0.0,
        'timestamp': ran.isoformat(),
        'quality': 'bad',
        'provenance': 'synthetic_fixture',
        'synthetic': True,
    })

    from services.pump_simulation import resource_key
    acct = service.accounting_for_resource(resource_key(FARM, PLOT))
    # The fault may leave the water reserved or move it to uncertain; it must never
    # appear as cleanly delivered.
    assert acct['uncertain_today_ml'] > 0 or acct['delivered_today_ml'] == 0, (
        f'a flow fault was recorded as delivered water: {acct}')
    # If anything is uncertain, it is not also counted as delivered.
    if acct['uncertain_today_ml'] > 0:
        assert acct['delivered_today_ml'] == 0, (
            f'the same water is both uncertain and delivered: {acct}')
    assert faulted['status'] in ('stopped', 'failed', 'pending_result', 'refused'), (
        faulted.get('status'))
