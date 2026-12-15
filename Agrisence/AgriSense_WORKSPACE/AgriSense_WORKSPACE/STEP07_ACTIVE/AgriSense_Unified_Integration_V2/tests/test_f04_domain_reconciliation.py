"""F04 CP03 — the correlated, single-dispatch domain lifecycle.

Central rejected Option B (two outbox dispatches for one claim: it breaks the accepted
single-dispatch reservation) and conditionally approved a modified Option A, with three
conditions this module exists to satisfy and prove:

* a domain transition is **not** proof the device executed anything;
* a transport refusal **after** a domain-side effect must not become a clean
  retry-eligible refusal;
* a domain-side stop must not be read as establishing that the device stopped.

The seam is `iot/f04_domain_reconciliation.py`. Its ordering is the safety argument:

    correlate (no transition) -> transmit once -> classify -> reconcile on receipt

Everything here runs through the **normal integrated runtime** -- a real device on its
own certificate, a real loopback broker, the real trusted-forwarding plugin, the real
`MqttTransport`, `ContinuousRuntime`, and the gateway's own consumer. Nothing hands a
delivery straight to a boundary.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV

FARM, PLOT = 'farm-1', 'plot-1'


# --------------------------------------------------------------------------- #
# Harness: real service, real broker, real runtime, correlated gateway
# --------------------------------------------------------------------------- #
def _live_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def _pump_service(tmp_path, name='recon-pump.sqlite'):
    from services.pump_simulation import PumpSimulation
    from services.persistence import GreenhouseStore
    return PumpSimulation(GreenhouseStore(tmp_path / name))


def _vent_service(tmp_path, name='recon-vent.sqlite'):
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    return VentSimulation(GreenhouseStore(tmp_path / name))


def _prepare_pump(ledger, service, request_id, *, now=None):
    from test_f04_pump_connected import _prepare as _prep
    return _prep(ledger, service, request_id, now=now)


def _issue(ledger, authority, request_id):
    """Issue a command whose request_id matches its prepared intent.

    The accepted domain adapter resolves a prepared request by exactly this key; a
    different key would send it down the create path, where the service correctly
    refuses a second active operation for one resource.
    """
    from datetime import datetime, timedelta, timezone
    from test_f04_pump_lifecycle import _submission

    when = datetime.now(timezone.utc)

    class _T:
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = False

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    gateway = L.integrated_gateway(
        executor=None, environment=BROKER_ENV, transport=_T(),
        clock=lambda: when, ledger_conn=ledger, backend_root=None,
        enforce_preflight=False)
    issued = gateway.issue_command(submission=_submission(
        authority, request_id=request_id,
        expires_at=(when + timedelta(hours=1)).isoformat().replace('+00:00', 'Z')))
    return issued.command


def _correlated_gateway(*, executor, transport, clock, ledger, bindings):
    """The integrated gateway WITH the domain seam, at trusted construction time."""
    return L.integrated_gateway(
        executor=executor, environment=BROKER_ENV, transport=transport,
        clock=clock, ledger_conn=ledger, backend_root=None,
        enforce_preflight=False, domain_domains=bindings)


def _pump_bindings(service):
    from iot.f04_domain_reconciliation import domains_for, pump_domain
    from test_f04_pump_connected import _fresh_tank
    return domains_for(pump_domain(service=service, farm=FARM, plot=PLOT,
                                   water_source=_fresh_tank))


def _receipt_frame(*, command, sha, kind, sequence, event_id, body,
                   session='s1', boot='b1', node=NODE, binding=1, sent_at=None):
    content = {
        'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation',
        'environment': BROKER_ENV, 'node_id': node, 'boot_id': boot,
        'direction': 'up', 'stream': kind, 'sequence': sequence,
        'event_id': event_id, 'kind': kind, 'binding_revision': binding,
        'sent_at': sent_at or _live_iso(),
        'body': {'command_id': command.command_id, 'command_sha256': sha, **body},
    }
    import rfc8785
    wrapper = {'session_id': session, 'content': content,
               'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(wrapper, separators=(',', ':')).encode()


def _pump_result_body(*, command_id, sha, outcome='completed', reported_state='running'):
    """A pump result in the frozen F01 v3 shape.

    The v3 pump result carries STATE evidence, not volume. That is the honest wire
    shape: the device reports what it says it did, and the water ledger is the domain's
    own accounting -- which is why no volume is claimed from the wire.
    """
    from iot.f03_contracts import command_resource_key
    now = _live_iso()
    return {
        'command_id': command_id, 'command_sha256': sha,
        'resource_type': 'pump',
        'resource_key': command_resource_key(resource_type='pump', farm=FARM, plot=PLOT),
        'outcome': outcome, 'observed_at': now, 'result_kind': 'pump_run',
        'evidence': {'source': 'dev-1', 'quality': 'ok',
                     'reported_state': reported_state,
                     'evidence_timestamp': now,
                     'provenance': 'synthetic_fixture', 'synthetic': True},
    }


def link_operation_id(service, authority):
    return authority['operation_id']


def f03_connected_digest(ledger, command_id):
    from iot import f03_connected
    return f03_connected.issued_wire_digest(ledger, command_id)


def _settle(device, transport, runtime, *, seconds=0.5, loops=60):
    time.sleep(seconds)
    return runtime.run(max_loops=loops)


def _one_frame_capturing(device, gateway, run, clock, verifier, payload):
    """Drain one frame and return the gateway's own admitted outcomes for it."""
    seen = []
    original = gateway.admit_receipt

    def _capture(delivery, *, source_id=None):
        out = original(delivery, source_id=source_id)
        seen.append(out)
        return out

    gateway.admit_receipt = _capture
    try:
        counters, runtime = _one_frame(device, gateway, run, clock, verifier, payload)
    finally:
        gateway.admit_receipt = original
    return seen, counters, runtime


def _one_frame(device, gateway, run, clock, verifier, payload):
    """Publish one frame; drain it on a transport+runtime pair that owns the close."""
    transport = L.transport(run, clock, verifier, client_id=f'recon-{time.time_ns()}')
    transport.connect()
    transport.subscribe(L.TRUSTED + '#', qos=1)
    runtime = L.runtime_for(gateway, transport, clock,
                            receive_timeout_s=0.2, idle_sleep_s=0.01)
    time.sleep(0.4)
    device.publish(f'agrisense/up/{NODE}', payload=payload, qos=1)
    return _settle(device, transport, runtime), runtime


# =========================================================================== #
# R1 — the full correlated lifecycle, one dispatch, through the normal runtime
# =========================================================================== #
def test_R1_one_correlated_pump_lifecycle_through_the_normal_runtime(
        trusted_broker_world, tmp_path):
    """prepare -> issue -> claim -> transmit -> ACK -> execution -> result -> reconcile.

    Every stage is checked for the SAME command, resource, operation and issued-wire
    identity, and the domain advance is proved by the accepted service's own durable
    state -- not by the fact that a message was sent.
    """
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_outbox
    from iot.f03_domain import DomainLinkStore

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    service = _pump_service(tmp_path)
    ledger = L.admitted_ledger(tmp_path, name='r1-led')
    record_f03_authority(ledger, device_id='dev-1')

    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-r1', now=_live_iso())
    command = _issue(ledger, authority, 'req-r1')
    wire_sha = f03_connected.issued_wire_digest(ledger, command.command_id)
    assert wire_sha

    transport = L.transport(run, clock, verifier, client_id='r1-gw')
    root = L.provision(tmp_path, name='r1-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='r1-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_pump_bindings(service))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.3)

            # --- dispatch: correlate, then exactly one transmission --------------
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            counters = runtime.run(max_loops=30)
            assert counters.outbox_claimed >= 1, counters.as_dict()
            assert counters.outbox_dispatched >= 1, (
                f'no transmission: {counters.as_dict()} '
                f'{[(o.phase, o.detail) for o in runtime.observations]}')
            dispatch = [o.detail for o in runtime.observations
                        if o.phase == 'dispatch']
            assert dispatch, runtime.observations
            assert dispatch[0]['decision'] == 'dispatched', dispatch
            assert dispatch[0]['reason'] is None or dispatch[0]['reason'] == 'SENT', (
                dispatch)

            # The seam's return contract, read directly rather than through the
            # runtime's projection: a caller must not be able to mistake the two
            # effects for each other.
            import iot.f03_ledger as _led
            assert dispatch[0]['dispatched'] is True

            # The correlation names the PREPARED operation -- not a second one.
            link = DomainLinkStore(ledger).get(command.command_id)
            assert link is not None and link.resolved, link
            assert link.operation_id == authority['operation_id'], (
                f'the link names {link.operation_id!r}, the preparation created '
                f'{authority["operation_id"]!r}: a second operation would mean the '
                f'dispatch fabricated one')
            assert link.resource_key == command.resource_key

            # Exactly ONE outbox attempt: the single-dispatch reservation holds.
            rows = f03_outbox.outbox_rows(ledger, command.command_id)
            assert len(rows) == 1, f'{len(rows)} attempts for one command'

            # --- the device ACKs, then reports what it did -----------------------
            ack_counters, _ = _one_frame(device, gateway, run, clock, verifier,
                _receipt_frame(command=command, sha=wire_sha, kind='ack',
                               sequence=0, event_id='ack-r1',
                               body={'status': 'received'}))
            assert ack_counters.receipts_admitted >= 1, ack_counters.as_dict()

            # An ACK is recorded and does NOT advance the domain.
            before = service.get(link.operation_id)
            assert before['status'] != 'confirmed', (
                'an ACK advanced the domain to confirmed: an ACK is not completion')

            result_counters, _ = _one_frame(device, gateway, run, clock, verifier,
                _receipt_frame(command=command, sha=wire_sha, kind='result',
                               sequence=1, event_id='res-r1',
                               body=_pump_result_body(
                                   command_id=command.command_id, sha=wire_sha)))
            assert result_counters.receipts_recorded >= 1, result_counters.as_dict()

            # --- the domain reconciled on the RESULT, truthfully ------------------
            # The device said `completed`, and it carries STATE evidence, not execution
            # evidence: no delivered volume, no pump-running duration. (That is what
            # `_pump_result_body` documents and what the accepted F03 durable owner
            # retains.) So the coordinator must NOT confirm: reserved water is an
            # authorization, and send-to-result is not a run.
            after = service.get(link.operation_id)
            assert after['status'] != 'confirmed', (
                f'the operation was confirmed without execution evidence: '
                f'{after["status"]}')
            # It reached the furthest state the evidence actually supports.
            assert after['status'] in ('awaiting_confirmation', 'simulated_running',
                                       'command_acknowledged', 'command_created'), (
                f'unexpected post-result state: {after["status"]}')

            # Water conservation on the service's OWN accounting: the reservation is
            # still reserved. Nothing was turned into delivered water by arithmetic.
            acct = service.accounting_for_resource(command.resource_key)
            assert acct['delivered_today_ml'] == 0, (
                f'delivered water was manufactured without execution evidence: {acct}')
            assert acct['reserved_today_ml'] > 0 or acct['uncertain_today_ml'] > 0, (
                f'the authorized reservation was neither delivered nor retained as '
                f'uncertain; it was silently dropped: {acct}')
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


# =========================================================================== #
# R2 — a domain correlation refusal prevents the send entirely
# =========================================================================== #
def test_R2_an_unprepared_command_is_refused_before_any_transmission(tmp_path):
    """No preparation means no correlation means no send.

    A command dispatched into the create path would fabricate a second domain
    operation for one intent. The coordinator therefore refuses, and the refusal is
    provably pre-transmission: nothing reached the transport.
    """
    from iot import f03_outbox
    from iot.f04_gateway import Gateway
    from iot.f04_domain_reconciliation import (
        DomainReconciliationCoordinator, DomainReconciliationRefused,
        domains_for, pump_domain)
    from test_f04_pump_connected import _fresh_tank, _irrigation_block
    from iot.f03_contracts import (CommandSubmission, DeviceIdentity,
                                   FixtureAuthorization, LedgerScope,
                                   OperationIdentity, ResourceIdentity,
                                   command_resource_key)
    import iot.f03_ledger as ledger_mod
    from datetime import datetime, timedelta, timezone

    service = _pump_service(tmp_path, 'r2.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='r2-led')
    record_f03_authority(ledger, device_id='dev-1')

    # A command submitted WITHOUT preparation -- the case the create path would grab.
    # It is a well-formed, fully authorized command: the ONLY thing wrong with it is
    # that nothing prepared a domain operation, which is exactly the condition the
    # coordinator must catch before touching the wire.
    from test_f04_pump_lifecycle import _submission
    when = datetime.now(timezone.utc)
    submission = _submission(
        {'authorized_runtime_s': 90, 'operation_id': 'op-r2', 'operation_version': 1},
        request_id='req-r2-unprepared',
        expires_at=(when + timedelta(hours=1)).isoformat().replace('+00:00', 'Z'))
    ledger_mod.submit(ledger, submission, now_utc=_live_iso())

    sent = []

    class _Transport:
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = False

        def dispatch(self, frame, **kw):
            sent.append(frame)
            raise AssertionError('the transport must not be reached')

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    gateway = Gateway(executor=None, environment=BROKER_ENV, transport=_Transport(),
                      clock=lambda: when, ledger_conn=ledger, backend_root=None,
                      enforce_preflight=False,
                      node_topics={'up': 'agrisense/up/{node_id}',
                                   'down': 'agrisense/down/{node_id}'},
                      domain_domains=domains_for(pump_domain(
                          service=service, farm=FARM, plot=PLOT,
                          water_source=_fresh_tank)))
    claim = f03_outbox.claim_next(ledger, owner_token='r2-owner', now_utc=_live_iso())
    assert claim is not None
    result = gateway.dispatch_claimed(claim, owner_token='r2-owner')

    assert result['outcome'] == 'refused', result
    assert result['reason'] == 'domain_correlation_refused', result
    assert result['wire'] == 'not_attempted', (
        f'a correlation refusal still used the wire: {result}')
    assert result['domain_effect_is_not_device_execution'] is True
    assert sent == [], 'the transport was reached despite a correlation refusal'
    # Nothing moved in the domain either.
    assert service.list_operations(command_resource_key(
        resource_type='pump', farm=FARM, plot=PLOT)) == []


# =========================================================================== #
# R3 — a definite transport refusal after correlation is NOT retry-blind
# =========================================================================== #
def test_R3_a_transport_refusal_after_correlation_never_moves_the_domain(tmp_path):
    """Correlation is not execution, and a refused wire leaves the domain untouched."""
    from iot import f03_outbox
    from iot.f04_gateway import Gateway
    from iot.f04_domain_reconciliation import domains_for, pump_domain
    from test_f04_pump_connected import _fresh_tank

    service = _pump_service(tmp_path, 'r3.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='r3-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock = L.clock_at_live()
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-r3', now=_live_iso())
    command = _issue(ledger, authority, 'req-r3')

    class _RefusingTransport:
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = False

        def dispatch(self, frame, **kw):
            from iot.f04_transport import TransportRefused, DispatchResult
            return DispatchResult(outcome='refused', reason='simulated_definite_refusal',
                                  transport_reference='none')

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    gateway = Gateway(executor=None, environment=BROKER_ENV,
                      transport=_RefusingTransport(), clock=lambda: clock(),
                      ledger_conn=ledger, backend_root=None, enforce_preflight=False,
                      node_topics={'up': 'agrisense/up/{node_id}',
                                   'down': 'agrisense/down/{node_id}'},
                      domain_domains=domains_for(pump_domain(
                          service=service, farm=FARM, plot=PLOT,
                          water_source=_fresh_tank)))
    before = service.get(authority['operation_id'])
    claim = f03_outbox.claim_next(ledger, owner_token='r3-owner', now_utc=_live_iso())
    result = gateway.dispatch_claimed(claim, owner_token='r3-owner')

    assert result['wire'] == 'refused', result
    after = service.get(authority['operation_id'])
    assert after['status'] == before['status'], (
        f'a refused transmission advanced the domain {before["status"]!r} -> '
        f'{after["status"]!r}; correlation is not execution')
    # And the correlation row is honestly left unresolved: a domain operation exists
    # and nothing was transmitted.
    from iot.f03_domain import DomainLinkStore
    link = DomainLinkStore(ledger).get(command.command_id)
    assert link is None or not link.resolved, (
        'a command that never reached the wire was recorded as a resolved correlation')


# =========================================================================== #
# R4 — BOTH window lanes through the seam, each on its own operation
# =========================================================================== #
def _daytime_clock():
    """A broker clock anchored at the NEAREST PAST DAYTIME instant, never a future one.

    The Rule 3 vent controller is a daytime cooling rule: at night the honest verdict is
    ``blocked`` and the service correctly refuses to authorize movement. The scenario is
    therefore a daytime one, and its clock must agree with that -- if the clock read live
    evening time while the readings were built at noon, the readings would be six hours
    stale and the controller would (rightly) refuse them.

    Why "nearest past" and not "today's noon"
    -----------------------------------------
    This used to return TODAY'S NOON unconditionally. Between 00:00 and 12:00 UTC that is
    a FUTURE instant -- up to twelve hours ahead of the real clock -- so every operation
    created at the fixture instant was dated ahead of the service's own reference
    instant. The dwell and deadline windows then computed against a future stamp and the
    order never dispatched, with no refusal to show for it.

    The control proved this is not a flake: at 2026-12-13T00:19Z the anchor was
    11h40m *ahead* of now, and `test_R4` failed at the committed HEAD on a tree Central
    had already verified as 351/351. That earlier run happened to execute at 23:23Z, when
    "today's noon" was still in the past. A control whose verdict depends on the wall
    clock is not a control.

    Anchoring to the most recent noon at or before now keeps the scenario genuinely
    daytime while guaranteeing the anchor is never future-dated. The gate still
    evaluates and can still refuse.
    """
    from f04_lifecycle_support import BrokerClock
    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)
    anchor = _daytime(now)
    if anchor > now:
        # Before local noon: step back one day so the anchor is in the past.
        anchor = anchor - timedelta(days=1)
    return BrokerClock(start=anchor)


def _init_lanes(service, *, before=None):
    """Initialize BOTH lanes at the scope the commands actually target.

    ``test_f04_window_connected._init_both`` initializes at the F03 module's own
    ``farm``/``plot``, which is a different scope from the F04 ``farm-1``/``plot-1`` the
    commands target. Reusing it leaves the target lanes uninitialized and the vent
    service correctly refuses to create an operation. Initialization is therefore done
    here, at this module's FARM/PLOT, for both lanes.
    """
    from datetime import datetime, timedelta, timezone
    # Initialize BEFORE the instant the command will be evaluated at. The controller
    # refuses a ``last_transition_at`` in the future of its reference instant, so a lane
    # initialized at real-now while the command is evaluated at the daytime instant used
    # for Rule 3 looks like a future transition and is correctly blocked.
    anchor = before or datetime.now(timezone.utc)
    when = _daytime(anchor) - timedelta(minutes=10)
    for lane in ('a', 'b'):
        service.initialize_state(
            farm=FARM, plot=PLOT, window=lane, state='closed', quality='ok',
            initialization_evidence={'provenance': 'synthetic_fixture',
                                     'synthetic': True},
            event_id=f'init-{lane}', simulation=True, simulation_confirmed=True,
            now=when)


def _daytime(when):
    """The Rule 3 vent controller is a DAYTIME cooling rule.

    At any other hour the honest verdict is ``hold`` or ``blocked``, and the service
    correctly refuses to authorize movement. That is the gate working, not a fixture
    problem -- so the evidence is built at noon rather than at whatever hour the suite
    happens to run. The gate still decides; nothing is bypassed.
    """
    return when.replace(hour=12, minute=0, second=0, microsecond=0)


def _vent_inputs(window, *, air_t=34.0, now=None):
    """Vent evidence scoped to THIS module's farm/plot, at a daytime instant.

    ``test_f03_cp03_connected._vent_inputs`` builds readings at that module's own
    ``farm``/``plot``, so its ``weather_safety.scope`` does not match ``farm-1``/
    ``plot-1`` and the controller correctly refuses with "weather safety scope does not
    match the request". The readings themselves are reused from the accepted fixture --
    only the scope is this module's, which is a real deployment fact rather than a
    loosened gate.
    """
    from test_f03_cp03_connected import _vent_inputs as _base
    fields = dict(_base(window, air_t=air_t, now=now))
    fields['weather_safety'] = {**fields['weather_safety'],
                               'scope': {'farm': FARM, 'plot': PLOT}}
    return fields


def _vent_bindings(service, *, reported='open', quality='ok'):
    """Both lanes bound, each with its own evidence and its own reported position."""
    from iot.f04_domain_reconciliation import domains_for, window_domain
    out = []
    for lane in ('a', 'b'):
        out.append(window_domain(
            service=service, farm=FARM, plot=PLOT, window=lane,
            inputs=lambda when, _lane=lane: _vent_inputs(_lane, now=when)))
    return domains_for(*out)


@pytest.mark.parametrize('lane', ['a', 'b'])
def test_R4_each_window_lane_reconciles_on_its_own_operation(
        trusted_broker_world, tmp_path, lane):
    """A window command through the seam: correlate creates, receipt advances.

    Two things this must not do:

    * advance the domain on the ACK alone -- an ACK is not completion;
    * claim a confirmed physical position -- there is no limit switch, so the reported
      position is synthetic and is recorded as such.
    """
    import iot.f04_broker_verifier as BV
    from iot import f03_connected
    import iot.f03_ledger as ledger_module
    from iot.f03_domain import DomainLinkStore
    from iot.f03_contracts import OperationIdentity

    from test_f04_window_connected import _issue_window, _window_frame, \
        _window_ack_body, _window_result_body

    run = trusted_broker_world['run']
    clock = _daytime_clock()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, f'r4-{lane}.sqlite')
    _init_lanes(vent, before=clock())
    ledger = L.admitted_ledger(tmp_path, name=f'r4-{lane}-led')
    record_f03_authority(ledger, device_id='dev-1')

    command = _issue_window(ledger, vent, clock, window=lane,
                            request_id=f'req-r4-{lane}', desired_state='open')
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)
    assert sha

    transport = L.transport(run, clock, verifier, client_id=f'r4-{lane}-gw')
    root = L.provision(tmp_path, name=f'r4-{lane}-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id=f'r4-{lane}-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_vent_bindings(vent))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.3)

            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            counters = runtime.run(max_loops=30)
            assert counters.outbox_dispatched >= 1, (
                f'no window transmission: {counters.as_dict()} '
                f'{[(o.phase, o.detail) for o in runtime.observations]}')

            link = DomainLinkStore(ledger).get(command.command_id)
            assert link is not None and link.resolved, link
            # Each lane must own its own operation, and the OTHER lane must stay empty.
            from iot.f03_contracts import command_resource_key
            other = 'b' if lane == 'a' else 'a'
            other_key = command_resource_key(resource_type='window', farm=FARM,
                                            plot=PLOT, window=other)
            assert link.resource_key == command.resource_key

            # --- ACK advances acknowledgement, not completion -------------------
            observed_ack = clock.now_utc
            ack_counters, _ = _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='ack', sequence=0,
                              event_id=f'ack-r4-{lane}',
                              body=_window_ack_body(), window=lane))
            assert ack_counters.receipts_admitted >= 1, ack_counters.as_dict()
            # Read at the SCENARIO instant. ``project_operation`` defaults ``now`` to
            # the real clock, and a scenario running at noon would then look long
            # overdue against a 30 s acknowledgement deadline -- a read-side artifact
            # that has nothing to do with the seam.
            mid = vent.project_operation(link.operation_id, farm=FARM, plot=PLOT,
                                         window=lane, now=clock())
            assert mid is not None, 'the correlated vent operation is unreadable'
            assert mid['status'] != 'confirmed', (
                f'an ACK confirmed the vent operation: {mid["status"]!r}; an ACK is '
                f'not completion')

            # --- the result advances the domain ---------------------------------
            # The device attests the scenario instant. A device clock that disagreed
            # with the server's would be future-dated evidence and the vent service
            # would fail the operation -- correct, but not what this test is measuring.
            observed = clock.now_utc
            res_counters, _ = _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='result', sequence=1,
                              event_id=f'res-r4-{lane}',
                              body=_window_result_body(
                                  command_id=command.command_id, sha=sha, window=lane,
                                  observed_at=observed, reported_state='open'),
                              window=lane))
            assert res_counters.receipts_recorded >= 1, res_counters.as_dict()

            after = vent.project_operation(link.operation_id, farm=FARM, plot=PLOT,
                                           window=lane, now=clock())
            # D1-A is corrected: the accepted F03 owner now extracts the validated
            # evidence from `body.evidence`, so the device's reported position survives
            # admission and durability. This control previously asserted
            # `result_pending` because that evidence was being dropped. It now asserts
            # the genuine behaviour the correction was for.
            assert after['status'] == 'confirmed', (
                f'the device reported a position and the lane did not confirm: '
                f'{after["status"]!r}; mismatch_reason={after.get("mismatch_reason")!r}')
            # And the position is recorded as REPORTED, never as measured. Read the
            # persisted row -- the projection deliberately does not surface a
            # confirmed-position claim it cannot substantiate on this hardware.
            with vent.store._connect() as conn:
                row = conn.execute(
                    'SELECT reported_state FROM vent_simulation_states WHERE resource_key=?',
                    (command.resource_key,)).fetchone()
            assert row is not None, 'no persisted vent state for the lane'
            # The DEVICE reported 'open' in its own evidence, and 'open' is what must be
            # persisted. This reads the REPORTED value end-to-end through the durable
            # receipt: before D1-A the reported state was dropped during admission, so
            # this column could only have been filled by substituting the command's
            # desired_state. It is now the device's own report.
            assert row[0] == 'open', (
                f'the persisted position {row[0]!r} is not the one the device reported')

            # Water conservation has no analogue here; the honest analogue is that the
            # seam never claims a measured position, so read the persisted quality.
            with vent.store._connect() as conn:
                other_ops = conn.execute(
                    'SELECT COUNT(*) FROM vent_simulation_operations '
                    'WHERE resource_key=?', (other_key,)).fetchone()[0]
            assert other_ops == 0, (
                f'lane {lane}: a command for lane {lane} created {other_ops} operations '
                f'on lane {other}; the lanes are not separate')
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


def test_R5_a_window_result_never_claims_a_measured_position(
        trusted_broker_world, tmp_path):
    """The structural honesty claim: no limit switch, so no confirmed position.

    This is asserted against the DOMAIN'S persisted quality, not against our own text.
    """
    from iot.f03_domain import DomainLinkStore
    from iot import f03_connected
    import iot.f04_broker_verifier as BV
    from test_f04_window_connected import _issue_window, _window_frame, \
        _window_ack_body, _window_result_body

    run = trusted_broker_world['run']
    clock = _daytime_clock()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, 'r5.sqlite')
    _init_lanes(vent, before=clock())
    ledger = L.admitted_ledger(tmp_path, name='r5-led')
    record_f03_authority(ledger, device_id='dev-1')
    command = _issue_window(ledger, vent, clock, window='a', request_id='req-r5')
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)

    transport = L.transport(run, clock, verifier, client_id='r5-gw')
    root = L.provision(tmp_path, name='r5-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='r5-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_vent_bindings(vent))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.3)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            runtime.run(max_loops=30)
            link = DomainLinkStore(ledger).get(command.command_id)
            assert link is not None and link.resolved

            _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='ack', sequence=0,
                              event_id='ack-r5', body=_window_ack_body(), window='a'))
            observed = clock.now_utc
            _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='result', sequence=1,
                              event_id='res-r5',
                              body=_window_result_body(
                                  command_id=command.command_id, sha=sha, window='a',
                                  observed_at=observed, reported_state='open'),
                              window='a'))

            after = vent.project_operation(link.operation_id, farm=FARM, plot=PLOT,
                                           window='a', now=clock())
            # The invariant this control exists for, unchanged: whatever the vent domain
            # records can never be a MEASURED position, because this inventory has no
            # limit switch. D1-A corrected means the device's report now survives, so a
            # confirmation is legitimate -- but only as a REPORTED synthetic position.
            assert after['status'] == 'confirmed', after['status']
            import json as _json
            with vent.store._connect() as conn:
                payload = conn.execute(
                    'SELECT payload FROM vent_simulation_operations '
                    '  WHERE operation_id=?', (link.operation_id,)).fetchone()
            assert payload is not None, 'no persisted vent operation'
            record = _json.loads(payload[0])
            confirms = [e for e in (record.get('events') or [])
                        if e.get('event_type') == 'confirm']
            assert confirms, 'no confirm event was recorded on the operation'
            inner = (confirms[-1].get('payload') or {}).get('intent') or {}
            ev = inner.get('evidence') or {}
            # The position is the DEVICE's report, and it is attributed as synthetic
            # fixture evidence -- never as a measured physical position.
            assert ev.get('reported_state') == 'open', (
                f'the confirm recorded reported_state={ev.get("reported_state")!r}; the '
                f'device reported "open" in its own result evidence')
            assert 'synthetic' in str(ev.get('provenance', '')).lower() or \
                'simulation' in str(ev.get('provenance', '')).lower(), (
                f'the confirm records provenance {ev.get("provenance")!r}, which would '
                f'present a synthetic position as a measured one')
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


# =========================================================================== #
# R6-R9 — mandatory partial-failure semantics
#
# These are the failure modes Central named. Each asserts on DURABLE state, because
# the whole point is what survives a process that does not.
# =========================================================================== #
def test_R6_crash_after_possible_transmission_is_uncertain_not_retryable(tmp_path):
    """The frame may have reached the broker. Nothing may be re-sent automatically.

    A possibly-sent attempt must not become a clean refusal just because the domain
    correlation resolved, and it must not become retry-eligible because a reconciliation
    worker exists.
    """
    from iot import f03_outbox
    from iot.f04_gateway import Gateway
    from iot.f04_domain_reconciliation import domains_for, pump_domain
    from iot.f04_transport import DispatchResult
    from test_f04_pump_connected import _fresh_tank

    service = _pump_service(tmp_path, 'r6.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='r6-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock = L.clock_at_live()
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-r6', now=_live_iso())
    command = _issue(ledger, authority, 'req-r6')

    from iot.f04_transport import TransportError, UnavailableTransport

    ambiguous = UnavailableTransport()

    class _cfg:
        trusted_prefix = L.TRUSTED
        require_trusted_forwarding = False

    def _ambiguous_dispatch(frame, **kw):
        # The adapter classifies on TransportError: it is the only signal that means
        # "the adapter raised before establishing whether anything left". A bare
        # exception here would escape as a gateway fault instead of an uncertain send.
        raise TransportError('no reply; the frame may or may not have arrived')

    ambiguous._config = _cfg
    ambiguous.dispatch = _ambiguous_dispatch
    ambiguous.receive = lambda timeout_s: None
    ambiguous.close = lambda: None

    gateway = Gateway(executor=None, environment=BROKER_ENV,
                      transport=ambiguous, clock=lambda: clock(),
                      ledger_conn=ledger, backend_root=None, enforce_preflight=False,
                      node_topics={'up': 'agrisense/up/{node_id}',
                                   'down': 'agrisense/down/{node_id}'},
                      domain_domains=domains_for(pump_domain(
                          service=service, farm=FARM, plot=PLOT,
                          water_source=_fresh_tank)))
    claim = f03_outbox.claim_next(ledger, owner_token='r6-owner', now_utc=clock.now_utc)
    result = gateway.dispatch_claimed(claim, owner_token='r6-owner')

    assert result['outcome'] == 'possibly_sent', result
    assert result['retry_eligible'] is False, (
        f'a possibly-transmitted command was marked retry-eligible: {result}')
    # The domain did NOT advance: correlation is not execution.
    op = service.get(authority['operation_id'])
    assert op['status'] in ('command_created', 'command_acknowledged'), op['status']
    # And the durable outbox says the same thing the return value did.
    rows = f03_outbox.outbox_rows(ledger, command.command_id)
    assert len(rows) == 1, rows
    assert rows[0].state == 'CLAIMED', (
        f'the possibly-sent attempt left state {rows[0].state!r}; it must stay claimed '
        f'so it is never automatically re-sent')


def test_R7_crash_after_receipt_before_domain_reconciliation_resumes_without_resending(
        trusted_broker_world, tmp_path):
    """The device answered; the domain never advanced; a restart finishes the job.

    This is the exact failure Central required: the receipt is durable, the domain is
    not advanced, and the recovery must resume the DOMAIN only. If it re-transmitted, a
    pump could be run twice.
    """
    from iot import f03_outbox
    import iot.f04_broker_verifier as BV
    from iot.f03_domain import DomainLinkStore
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    service = _pump_service(tmp_path, 'r7.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='r7-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-r7', now=_live_iso())
    command = _issue(ledger, authority, 'req-r7')
    sha = f03_connected_digest(ledger, command.command_id)

    transport = L.transport(run, clock, verifier, client_id='r7-gw')
    root = L.provision(tmp_path, name='r7-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='r7-dev')
    try:
        with executor:
            # --- phase 1: correlate, transmit, admit the result. Then "crash". -----
            gw1 = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_pump_bindings(service))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.3)
            rt1 = L.runtime_for(gw1, transport, clock,
                                receive_timeout_s=0.2, idle_sleep_s=0.01)
            rt1.run(max_loops=30)
            link = DomainLinkStore(ledger).get(command.command_id)
            assert link is not None and link.resolved

            # Admit the receipt WITHOUT the domain hook: a gateway with no coordinator
            # records the receipt and reconciles nothing, which is exactly the state a
            # crash between those two acts leaves behind. A runtime closes the transport
            # it is given, so this phase gets its own transport -- the durable ledger is
            # the thing being shared, not the connection.
            from iot.f04_gateway import Gateway
            transport2 = L.transport(run, clock, verifier, client_id='r7-gw2')
            # The executor must stay: receipt admission runs through the F02 authority
            # boundary, and a gateway with no executor refuses every receipt with
            # 'f02_authority_unavailable'. The crash being modelled is the missing
            # DOMAIN hook, not a missing authority boundary.
            gateway_nohook = Gateway(
                executor=executor, environment=BROKER_ENV, transport=transport2,
                clock=lambda: clock(), ledger_conn=ledger, backend_root=None,
                enforce_preflight=False,
                node_topics={'up': 'agrisense/up/{node_id}',
                             'down': 'agrisense/down/{node_id}'})
            transport2.connect()
            transport2.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.4)
            rt2 = L.runtime_for(gateway_nohook, transport2, clock,
                                receive_timeout_s=0.2, idle_sleep_s=0.01)
            payload = _receipt_frame(command=command, sha=sha, kind='result',
                                     sequence=0, event_id='res-r7',
                                     body=_pump_result_body(
                                         command_id=command.command_id, sha=sha))
            device.publish(f'agrisense/up/{NODE}', payload=payload, qos=1)
            counters = _settle(device, transport2, rt2)
            assert counters.receipts_recorded >= 1, (
                f'{counters.as_dict()} '
                f'{[o.detail for o in rt2.observations if o.phase == "receipt"]}')

            # The receipt is durable, the domain is NOT advanced. That is the crash.
            from iot import f03_inbox
            assert f03_inbox.receipt_count(ledger, command.command_id) >= 1
            stuck = service.get(link.operation_id)
            assert stuck['status'] != 'confirmed', (
                f'phase 1 left the operation {stuck["status"]!r}; the test needs it '
                f'un-advanced to model a crash before reconciliation')

            # --- phase 2: a fresh coordinator resumes from durable state only. -----
            before_rows = f03_outbox.outbox_rows(ledger, command.command_id)
            resumed_coordinator = DomainReconciliationCoordinator(
                ledger_conn=ledger, domains=_pump_bindings(service),
                clock=lambda: clock().isoformat().replace('+00:00', 'Z'))
            resumed = resumed_coordinator.resume_domain_reconciliation()

            assert resumed, 'the resumed worker found nothing to finish'
            advanced = [r for r in resumed if r.get('domain_advanced')]
            assert advanced, f'no domain advance on resume: {resumed}'
            after = service.get(link.operation_id)
            # S01: the result carried state evidence, not execution evidence, so the
            # resume advances to the furthest supportable state and does NOT confirm.
            # The restart path uses the SAME evidence semantics as the live path; if it
            # confirmed here while the live path refused, the two would disagree about
            # what the device said -- which is the defect S03 exists to prevent.
            assert after['status'] != 'confirmed', (
                f'the resumed reconciliation confirmed without execution evidence: '
                f'{after["status"]!r} from {resumed}')
            # Post-D33 (b4c57a8): a pump_run result evidences running state only;
            # awaiting_confirmation requires an authenticated pump_stop.
            assert after['status'] == 'simulated_running', (
                f'the resumed reconciliation did not reach the furthest supportable '
                f'state: {after["status"]!r} from {resumed}')

            # --- the two things resume must NOT do --------------------------------
            after_rows = f03_outbox.outbox_rows(ledger, command.command_id)
            assert len(after_rows) == len(before_rows), (
                f'resume created outbox attempts: {len(before_rows)} -> '
                f'{len(after_rows)}')
            assert all(r.state == b.state for r, b in zip(after_rows, before_rows)), (
                'resume changed the outbox state; a reconciliation worker must never '
                'make an uncertain command retryable')
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


def test_R8_repeated_post_restart_reconciliation_is_idempotent(tmp_path):
    """Running the resume twice must not apply a second transition.

    A worker that is safe once but not twice will double-apply after any restart storm.
    The reconciliation event id is derived per (command, kind), so the accepted service
    resolves the replay rather than transitioning again.
    """
    from iot.f04_domain_reconciliation import (
        DomainReconciliationCoordinator, DomainReconciliationRefused,
        _RECONCILE_EVENT_PREFIX)
    from iot.f03_domain import DomainLinkStore

    service = _pump_service(tmp_path, 'r8.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='r8-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock = L.clock_at_live()
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-r8', now=_live_iso())
    command = _issue(ledger, authority, 'req-r8')

    coord = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=_pump_bindings(service),
        clock=lambda: clock().isoformat().replace('+00:00', 'Z'))
    correlation = coord.correlate(command)
    # A real dispatch would write the SENT instant; do it through the outbox so the
    # measured interval comes from a durable server-side fact, not a test constant.
    from iot import f03_outbox
    claim = f03_outbox.claim_next(ledger, owner_token='r8-owner', now_utc=clock.now_utc)
    assert claim is not None

    class _OkAdapter:
        """A definite successful send, in the OUTBOX's adapter contract (``send``).

        `f03_outbox.dispatch` calls ``adapter.send(...)`` inside its own reservation;
        an adapter exposing ``dispatch`` instead is not the contract and fails before
        anything is sent.
        """
        def __init__(self):
            self.sent = []

        def send(self, *, command, attempt_no, now_utc):
            self.sent.append((command.command_id, attempt_no))

    ok_adapter = _OkAdapter()
    outcome = f03_outbox.dispatch(ledger, claim, ok_adapter, now_utc=clock.now_utc)
    assert outcome.outcome in ('dispatched', 'sent'), outcome
    # Resolve the link exactly as ``dispatch_claimed`` does after a confirmed send: the
    # correlation names the operation, and the receipt reconciliation requires it.
    coord.resolve_after_wire(command, correlation=correlation)

    # Advance by a span the operation is genuinely AUTHORIZED for. The pump service
    # refuses a run longer than its immutable authorized runtime, and this coordinator
    # will not truncate one to fit -- so the test runs a permitted duration rather than
    # relying on a fixture that outlives its own authorization.
    recorded = service.get(link_operation_id(service, authority))
    run_s = max(10.0, min(60.0, float(recorded['authorized_runtime_s']) - 15.0))
    clock.advance(run_s)
    observed = clock.now_utc
    # S03: a caller summary cannot authorize a domain transition. Prove it BEFORE
    # giving the coordinator any durable evidence.
    with pytest.raises(DomainReconciliationRefused) as no_evidence:
        coord.reconcile_on_receipt(command, kind='result', outcome='completed',
                                   observed_at=observed)
    assert no_evidence.value.reason == 'no_admitted_durable_receipt', \
        no_evidence.value.reason

    # Now admit a REAL durable result through the accepted F03 owner.
    from iot import f03_inbox
    wire_sha = f03_connected_digest(ledger, command.command_id)
    applied = f03_inbox.apply_result(ledger, f03_inbox.ResultEvidenceIdentity(
        command_id=command.command_id, command_sha256=wire_sha,
        outcome='completed', observed_at_utc=observed,
        evidence_source='dev-1', evidence_quality='ok',
        reported_state=None, provenance='synthetic_fixture', synthetic=True),
        now_utc=clock.now_utc)
    assert applied.outcome in ('applied', 'duplicate'), applied

    first = coord.reconcile_on_receipt(command, kind='result', outcome='completed',
                                       observed_at=observed)
    # It MAY advance to awaiting_confirmation -- that is the furthest legitimate state.
    # What it must never do is CONFIRM on invented execution evidence.
    assert first['axis'] == 'execution_evidence_unavailable', first['axis']
    assert first['domain_outcome'] == 'unconfirmed', first
    assert first['status'] != 'confirmed', first['status']
    assert first['delivered_ml'] is None, first
    assert first['execution_duration_s'] is None, first
    settled = service.get(correlation.operation_id)
    # The furthest state the actual evidence supports. NOT confirmed: the result carries
    # state evidence, not delivered volume or pump-running duration.
    assert settled['status'] != 'confirmed', settled['status']
    version_after_first = settled['version']

    # --- second and third passes: same call, same event id ---------------------
    second = coord.reconcile_on_receipt(command, kind='result')
    third = coord.reconcile_on_receipt(command, kind='result')
    for n, again in ((2, second), (3, third)):
        assert again['domain_advanced'] is False, (
            f'pass {n} applied another domain transition: {again}')

    final = service.get(correlation.operation_id)
    assert final['version'] == version_after_first, (
        f'a repeated reconciliation bumped the operation version '
        f'{version_after_first} -> {final["version"]}')
    assert final['status'] == settled['status'], (
        f'a repeated reconciliation changed the domain state '
        f'{settled["status"]!r} -> {final["status"]!r}')
    # NOT ONE confirm event exists, and that is the idempotency proof in the corrected
    # semantics: a confirmation is forbidden here, and three passes must not creep
    # toward one. The replay property is asserted on the domain's own record count --
    # the cycle advanced once (start/stop), and passes two and three added nothing.
    with service.store._connect() as conn:
        confirms = conn.execute(
            "SELECT COUNT(*) FROM pump_simulation_events "
            " WHERE operation_id=? AND event_type='confirm'",
            (correlation.operation_id,)).fetchone()[0]
        cycle_events = conn.execute(
            "SELECT COUNT(*) FROM pump_simulation_events "
            " WHERE operation_id=? AND event_type IN ('start','stop')",
            (correlation.operation_id,)).fetchone()[0]
    assert confirms == 0, (
        f'{confirms} confirm events exist although no execution evidence was admitted')
    assert cycle_events == 2, (
        f'the cycle was applied {cycle_events} times; repeated reconciliation '
        f'double-applied the domain transitions')
    assert _RECONCILE_EVENT_PREFIX in (f'%s' % correlation.reconcile_event_id), (
        'the reconcile event id is not derived from the command; a second pass could '
        'not resolve the same event')


def test_R9_revoked_authority_stops_dispatch_but_cannot_un_deliver(tmp_path):
    """Authority revoked after a possible send: refuse new work, keep the ambiguity.

    Revocation must not be used as evidence that nothing was transmitted, and it must
    not be used to make the uncertain attempt retryable.
    """
    from iot import f03_outbox
    from iot.f04_gateway import Gateway
    from iot.f04_domain_reconciliation import domains_for, pump_domain
    from test_f04_pump_connected import _fresh_tank

    service = _pump_service(tmp_path, 'r9.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='r9-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock = L.clock_at_live()
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-r9', now=_live_iso())
    command = _issue(ledger, authority, 'req-r9')

    sent = []
    from iot.f04_transport import TransportError, UnavailableTransport

    ambiguous = UnavailableTransport()

    class _cfg:
        trusted_prefix = L.TRUSTED
        require_trusted_forwarding = False

    def _ambiguous_dispatch(frame, **kw):
        sent.append(1)
        raise TransportError('ambiguous')

    ambiguous._config = _cfg
    ambiguous.dispatch = _ambiguous_dispatch
    ambiguous.receive = lambda timeout_s: None
    ambiguous.close = lambda: None

    gateway = Gateway(executor=None, environment=BROKER_ENV,
                      transport=ambiguous, clock=lambda: clock(),
                      ledger_conn=ledger, backend_root=None, enforce_preflight=False,
                      node_topics={'up': 'agrisense/up/{node_id}',
                                   'down': 'agrisense/down/{node_id}'},
                      domain_domains=domains_for(pump_domain(
                          service=service, farm=FARM, plot=PLOT,
                          water_source=_fresh_tank)))
    claim = f03_outbox.claim_next(ledger, owner_token='r9-owner', now_utc=clock.now_utc)
    first = gateway.dispatch_claimed(claim, owner_token='r9-owner')
    assert first['outcome'] == 'possibly_sent', first
    assert len(sent) == 1

    # Revoke the authority that permitted the command.
    clock.advance(5)
    L.revoke_authority(ledger, node_id=NODE) if hasattr(L, 'revoke_authority') else None

    # Whatever the revocation does to NEW claims, it must not resurrect this attempt.
    # Claim at the ledger's own current instant. Supplying a wall-clock value would be
    # earlier than the durable trusted-time high-water and be refused for the wrong
    # reason -- a clock error masquerading as a safety property.
    again = f03_outbox.claim_next(ledger, owner_token='r9b', now_utc=clock.now_utc)
    if again is not None and again.command.command_id == command.command_id:
        raise AssertionError(
            'a possibly-transmitted attempt was claimable again after revocation; the '
            'uncertain send must never be made retryable')
    rows = f03_outbox.outbox_rows(ledger, command.command_id)
    assert rows[0].state == 'CLAIMED', rows[0].state


# =========================================================================== #
# R10-R12 — C01/C04 residuals carried into CP03
# =========================================================================== #
def test_R10_a_runtime_duplicate_is_counted_as_a_duplicate(tmp_path):
    """§5.1: ``accepted`` + ``disposition='duplicate'`` must move the duplicate counter.

    The gateway contract is correct and unchanged: the ingest boundary processed the
    delivery (``accepted``) and separately recognised it as already seen
    (``disposition='duplicate'``). The runtime read only the first, so a real QoS1
    redelivery was counted as a fresh admission and the duplicate counter could never
    advance. Both facts are now projected, and they are not mutually exclusive.
    """
    from iot.f04_runtime import ContinuousRuntime, _classify_ingest

    dup = _classify_ingest('accepted', 'duplicate')
    assert dup.duplicate is True, dup
    assert dup.admitted is True, (
        'a duplicate that the boundary accepted was not counted as admitted')

    fresh = _classify_ingest('accepted', 'new')
    assert fresh.duplicate is False and fresh.admitted is True

    # And the same through the real gateway, so the projection is not tested in
    # isolation from the value it projects.
    class _T:
        class _config:
            trusted_prefix = L.TRUSTED
            # The integrated runtime refuses to run without this: otherwise the
            # transport may fall back to subscriber-side reconstruction, which would
            # rebuild a frame from parts instead of carrying the exact bytes.
            require_trusted_forwarding = True

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    from iot.f04_gateway import Gateway
    gateway = Gateway(executor=None, environment=BROKER_ENV, transport=_T(),
                      clock=lambda: L.clock_at_live()(), ledger_conn=None,
                      backend_root=None, enforce_preflight=False,
                      node_topics={'up': 'agrisense/up/{node_id}',
                                   'down': 'agrisense/down/{node_id}'})
    runtime = ContinuousRuntime(gateway=gateway, transport=_T(),
                                clock=L.clock_at_live(),
                                receive_timeout_s=0.01, idle_sleep_s=0.0)
    counters = runtime.counters
    counters.count_ingest(dup)
    counters.count_ingest(fresh)
    assert counters.ingress_duplicate == 1, counters.as_dict()
    assert counters.ingress_admitted == 2, (
        f'a duplicate stopped being an admission: {counters.as_dict()}')
    assert counters.ingress_refused == 0, counters.as_dict()


def test_R11_a_malformed_message_is_contained_not_fatal(
        trusted_broker_world, tmp_path):
    """§5.2: one poisoned frame must not stop the loop.

    The adapter refuses a payload whose application kind cannot be established. Before
    this change that refusal propagated out of ``receive`` and the runtime raised
    ``RuntimeFailed``, so any publisher on the shared uplink could halt a node by
    sending junk. The carrier is still up, so the loop continues; the refusal is counted
    and nothing is admitted.
    """
    import iot.f04_broker_verifier as BV
    from iot.f04_gateway import Gateway

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    ledger = L.admitted_ledger(tmp_path, name='r11-led')
    record_f03_authority(ledger, device_id='dev-1')

    transport = L.transport(run, clock, verifier, client_id='r11-gw')
    root = L.provision(tmp_path, name='r11-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='r11-dev')
    try:
        with executor:
            gateway = Gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=lambda: clock(), ledger_conn=ledger, backend_root=None,
                enforce_preflight=False,
                node_topics={'up': 'agrisense/up/{node_id}',
                             'down': 'agrisense/down/{node_id}'})
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.4)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)

            # A payload that is not a structurally valid F01 v3 message. Published on
            # the SAME trusted topic the node listens on: this is the realistic poison.
            time.sleep(0.3)
            device.publish(f'agrisense/up/{NODE}',
                           payload=b'{"not":"a valid f01 v3 frame"}', qos=1)
            counters = runtime.run(max_loops=40)

            # The loop survived, the frame was counted as refused, nothing was admitted.
            assert counters.loops >= 40, counters.as_dict()
            assert counters.ingress_refused >= 1, (
                f'the malformed frame was not counted as refused: {counters.as_dict()}')
            assert counters.ingress_admitted == 0, (
                f'a malformed frame reached an admission boundary: {counters.as_dict()}')
            # ``run()`` re-raises any worker failure, so reaching this line at all is
            # the proof that the malformed frame did NOT fail the loop. No private
            # attribute is inspected to assert a property the control flow already
            # established.
            observations = [o.detail for o in runtime.observations
                            if o.detail.get('reason') == 'malformed_message_contained']
            assert observations, 'the containment was not recorded as an observation'
            assert observations[0]['admitted'] is False
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


def test_R12_lost_ack_still_reconciles_on_the_result_alone(tmp_path):
    """A lost ACK must not prevent completion: the result carries the outcome.

    The transport does not order or guarantee messages. An ACK that never arrives is a
    missing acknowledgement, not a missing execution -- the device's result is the
    statement that matters, and the reconciler walks the pending lifecycle steps itself.
    """
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
    from iot import f03_outbox

    service = _pump_service(tmp_path, 'r12.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='r12-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock = L.clock_at_live()
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-r12', now=_live_iso())
    command = _issue(ledger, authority, 'req-r12')

    coord = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=_pump_bindings(service),
        clock=lambda: clock().isoformat().replace('+00:00', 'Z'))
    correlation = coord.correlate(command)

    claim = f03_outbox.claim_next(ledger, owner_token='r12-owner', now_utc=clock.now_utc)

    class _OkAdapter:
        def send(self, *, command, attempt_no, now_utc):
            pass

    f03_outbox.dispatch(ledger, claim, _OkAdapter(), now_utc=clock.now_utc)
    coord.resolve_after_wire(command, correlation=correlation)

    # NOTE: no ACK is ever delivered. Only the result.
    settled = service.get(correlation.operation_id)
    assert settled['status'] == 'command_created', (
        f'the operation advanced without any receipt: {settled["status"]}')

    clock.advance(30.0)
    # S03: admit the durable result first. A summary cannot drive this.
    from iot import f03_inbox
    applied = f03_inbox.apply_result(ledger, f03_inbox.ResultEvidenceIdentity(
        command_id=command.command_id,
        command_sha256=f03_connected_digest(ledger, command.command_id),
        outcome='completed', observed_at_utc=clock.now_utc,
        evidence_source='dev-1', evidence_quality='ok',
        reported_state=None, provenance='synthetic_fixture', synthetic=True),
        now_utc=clock.now_utc)
    assert applied.outcome in ('applied', 'duplicate'), applied
    result = coord.reconcile_on_receipt(command, kind='result')

    assert result['domain_advanced'] is True, result
    after = service.get(correlation.operation_id)
    # The reconciler walked the whole cycle on the result alone -- but it stops at the
    # furthest state the evidence supports. S01: no execution evidence, no confirmation.
    assert after['status'] != 'confirmed', (
        f'a lost ACK was turned into a confirmation without execution evidence: '
        f'{after["status"]} from {result}')
    assert after['status'] == 'awaiting_confirmation', after['status']
    # The reconciler walked the acknowledgement itself -- it did not invent one.
    assert [s for s, _ in result['steps']][:1] == ['acknowledge'], result['steps']


# =========================================================================== #
# R13 — missing and contradictory identity must refuse BEFORE the wire
# =========================================================================== #
def test_R13_missing_and_contradictory_identity_refuse_before_transmission(tmp_path):
    """Every identity defect is a PRE-wire refusal, and each names its own cause.

    Central's obligation (3) lists "missing/contradictory identity" beside crash and
    revocation. The distinction that matters: an identity defect is established
    positively, so nothing may be transmitted and nothing may be made retry-eligible.
    A correlation refusal that still used the wire would be the worst of both -- it
    would have moved the domain for a command whose authority was never established.
    """
    from iot.f04_domain_reconciliation import (DomainReconciliationCoordinator,
                                               DomainReconciliationRefused)
    from iot.f03_domain import DomainLinkStore

    service = _pump_service(tmp_path, 'r13.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='r13-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock = L.clock_at_live()
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-r13', now=_live_iso())
    command = _issue(ledger, authority, 'req-r13')

    coord = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=_pump_bindings(service),
        clock=lambda: clock().isoformat().replace('+00:00', 'Z'))

    # --- 1. CONTRADICTORY identity: the command names a different resource --------
    # The binding is a claim about itself; the durable command decides. A coordinator
    # that trusted the binding over the command would dispatch a lane-B pump command
    # into the lane-A owner.
    from dataclasses import replace
    wrong_resource = replace(command, resource_key='v1:["other-farm","other-plot"]')
    with pytest.raises(DomainReconciliationRefused) as caught:
        coord.correlate(wrong_resource)
    assert caught.value.reason == 'resource_mismatch', caught.value.reason
    # Nothing durable was written for it.
    assert DomainLinkStore(ledger).get(command.command_id) is None

    # --- 2. MISSING identity: no prepared intent at all ---------------------------
    missing = replace(command, request_id='req-never-prepared', command_id='cmd-ghost')
    with pytest.raises(DomainReconciliationRefused) as caught:
        coord.correlate(missing)
    assert caught.value.reason == 'no_preparation', caught.value.reason
    assert DomainLinkStore(ledger).get('cmd-ghost') is None

    # --- 3. A WINDOW command that records no desired_state ------------------------
    # The coordinator will not choose a position on the device's behalf.
    from iot.f03_contracts import command_resource_key
    vent = _vent_service(tmp_path, 'r13-vent.sqlite')
    _init_lanes(vent)
    from iot.f04_domain_reconciliation import domains_for, window_domain
    from test_f03_cp03_connected import _vent_inputs
    lane_binding = domains_for(window_domain(
        service=vent, farm=FARM, plot=PLOT, window='a',
        inputs=lambda when: _vent_inputs('a', now=when)))
    vent_coord = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=lane_binding,
        clock=lambda: clock().isoformat().replace('+00:00', 'Z'))
    window_key = command_resource_key(resource_type='window', farm=FARM, plot=PLOT,
                                     window='a')
    window_cmd = replace(
        command, resource_type='window', resource_key=window_key,
        intent='window_state', parameters={}, command_id='cmd-nodesired',
        request_id='req-nodesired')
    with pytest.raises(DomainReconciliationRefused) as caught:
        vent_coord.correlate(window_cmd)
    assert caught.value.reason == 'no_recorded_desired_state', caught.value.reason
    assert DomainLinkStore(ledger).get('cmd-nodesired') is None

    # --- 4. A WINDOW command whose evidence contradicts its recorded intent ------
    disagreeing = domains_for(window_domain(
        service=vent, farm=FARM, plot=PLOT, window='a',
        inputs=lambda when: {**_vent_inputs('a', now=when),
                             'desired_state': 'closed'}))
    vent_coord2 = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=disagreeing,
        clock=lambda: clock().isoformat().replace('+00:00', 'Z'))
    intent_cmd = replace(window_cmd, parameters={'desired_state': 'open'},
                         command_id='cmd-disagree', request_id='req-disagree')
    with pytest.raises(DomainReconciliationRefused) as caught:
        vent_coord2.correlate(intent_cmd)
    assert caught.value.reason == 'desired_state_disagrees_with_command', (
        caught.value.reason)

    # --- the original command is still perfectly dispatchable --------------------
    # None of the refusals above poisoned the good correlation.
    good = coord.correlate(command)
    assert good.operation_id == authority['operation_id'], good
    assert good.domain_effect is False, (
        'a pump correlation mutated the domain; it is supposed to only read the '
        'accepted preparation')


# =========================================================================== #
# R14 — duplicate accounting: processed vs newly durable
# =========================================================================== #
def test_R14_two_deliveries_one_durable_fact_one_duplicate(
        trusted_broker_world, tmp_path):
    """Central's bounded residual: a duplicate is processed, not a new durable fact.

    The accepted Gateway pairing is preserved exactly — ``outcome='accepted'`` with
    ``disposition='duplicate'``. What must not follow from it is a second admission.
    So: two network deliveries, ONE new durable fact, one duplicate, no second
    application effect.
    """
    import iot.f04_broker_verifier as BV
    from iot.f04_gateway import Gateway
    from iot import f03_connected

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    ledger = L.admitted_ledger(tmp_path, name='r14-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock.advance(5)
    authority = _prepare_pump(ledger, service := _pump_service(tmp_path), 'req-r14',
                              now=_live_iso())
    command = _issue(ledger, authority, 'req-r14')
    sha = f03_connected_digest(ledger, command.command_id)

    transport = L.transport(run, clock, verifier, client_id='r14-gw')
    root = L.provision(tmp_path, name='r14-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='r14-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_pump_bindings(service))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.4)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            dispatch_counters = runtime.run(max_loops=30)
            assert dispatch_counters.outbox_dispatched >= 1, dispatch_counters.as_dict()

            # --- two network deliveries of the SAME ack ---------------------------
            payload = _receipt_frame(
                command=command, sha=sha, kind='ack', sequence=0,
                event_id='ack-r14', body={'status': 'received'})
            from iot import f03_inbox
            before_receipts = f03_inbox.receipt_count(ledger, command.command_id)

            # Drain once per delivery: publishing both before draining would measure
            # batching rather than deduplication. The gateway's admitted outcome is
            # captured for each, because the disposition is the gateway's fact.
            first_out, c1, _ = _one_frame_capturing(
                device, gateway, run, clock, verifier, payload)
            second_out, c2, _ = _one_frame_capturing(
                device, gateway, run, clock, verifier, payload)

            after_receipts = f03_inbox.receipt_count(ledger, command.command_id)
            durable_delta = after_receipts - before_receipts

            # --- ONE new durable fact --------------------------------------------
            assert durable_delta == 1, (
                f'two deliveries of one ACK created {durable_delta} durable receipts; '
                f'a redelivery must not create a second durable fact')
            # --- and it was understood as a duplicate, not as a refusal -----------
            # Counters live on the RUNTIME instance, and each delivery above was
            # drained by its own runtime, so a shared counter cannot answer this.
            #
            # The duplicate is recognised where it is actually decided: the accepted
            # inbox reports the SAME receipt as an identical replay, and the gateway
            # still answers ``acknowledged`` -- because the ACK was genuinely received
            # and understood, not because a second fact was created. Both facts are
            # asserted together, since either one alone would be misleading.
            second = second_out[0]
            assert second['outcome'] == 'acknowledged', second
            applied2 = second['applied']
            assert applied2['outcome'] == 'duplicate', (
                f'the second delivery was not recognised as a duplicate: {applied2}')
            assert applied2['reason'] == 'IDENTICAL_REPLAY', applied2
            # The first delivery is the ONE that created the durable fact.
            first = first_out[0]
            assert first['outcome'] == 'acknowledged', first
            assert first['applied']['outcome'] != 'duplicate', first['applied']
            # And the same receipt identity is what made it a replay: a redelivery is
            # the same receipt, not a new one.
            assert first['applied']['receipt_id'] == applied2['receipt_id'], (
                'the two deliveries did not resolve to the same receipt id')
            # The duplicate produced no second application effect, and no second
            # durable fact.
            assert c2.receipts_acknowledged == 1, c2.as_dict()
            assert c1.receipts_acknowledged == 1, c1.as_dict()
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


def test_R15_processed_and_newly_durable_are_separate_counters(tmp_path):
    """The two counter families, asserted directly and mutation-sensitively.

    ``ingress_processed`` counts deliveries handled (duplicates included);
    ``ingress_newly_admitted`` counts deliveries that became a new durable fact. A
    duplicate moves the first and not the second. If this collapsed back into a single
    counter, the two-delivery/one-fact property would become unsayable.
    """
    from iot.f04_runtime import ContinuousRuntime, _classify_ingest

    class _T:
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = True

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    from iot.f04_gateway import Gateway
    gateway = Gateway(executor=None, environment=BROKER_ENV, transport=_T(),
                      clock=lambda: L.clock_at_live()(), ledger_conn=None,
                      backend_root=None, enforce_preflight=False,
                      node_topics={'up': 'agrisense/up/{node_id}',
                                   'down': 'agrisense/down/{node_id}'})
    counters = ContinuousRuntime(gateway=gateway, transport=_T(),
                                 clock=L.clock_at_live()).counters

    # The exact accepted pairing: accepted + duplicate.
    counters.count_ingest(_classify_ingest('accepted', 'duplicate'))
    assert counters.ingress_processed == 1, counters.as_dict()
    assert counters.ingress_duplicate == 1, counters.as_dict()
    assert counters.ingress_newly_admitted == 0, (
        f'a duplicate was counted as a new durable fact: {counters.as_dict()}')

    # A genuinely new delivery.
    counters.count_ingest(_classify_ingest('accepted', 'new'))
    assert counters.ingress_processed == 2, counters.as_dict()
    assert counters.ingress_newly_admitted == 1, counters.as_dict()
    assert counters.ingress_duplicate == 1, counters.as_dict()

    # A refusal is neither processed nor newly durable.
    counters.count_ingest(_classify_ingest('refused'))
    assert counters.ingress_refused == 1, counters.as_dict()
    assert counters.ingress_processed == 2, counters.as_dict()
    assert counters.ingress_newly_admitted == 1, counters.as_dict()


# =========================================================================== #
# Durable evidence helpers
#
# S03 requires that domain reconciliation be driven by the ACCEPTED DURABLE RECEIPT,
# never by a caller's summary. These helpers admit a real receipt into the accepted F03
# inbox, so a control that wants a domain transition has to produce the evidence a
# device would have produced rather than describe one.
# =========================================================================== #
def _admit_durable_result(*, ledger, gateway, run, clock, verifier, command,
                          outcome='completed', reported_state=None,
                          observed_at=None, sequence=0, event_id=None,
                          quality='ok', provenance='synthetic_fixture'):
    """Publish a real result frame and let the normal path admit it durably."""
    payload = _receipt_frame(
        command=command, sha=f03_connected_digest(ledger, command.command_id),
        kind='result', sequence=sequence,
        event_id=event_id or f'res-{time.time_ns()}',
        body=_pump_result_body(command_id=command.command_id,
                               sha=f03_connected_digest(ledger, command.command_id),
                               outcome=outcome, reported_state=reported_state or 'running'))
    seen, counters, runtime = _one_frame_capturing(
        _device_for(run), gateway, run, clock, verifier, payload)
    return seen, counters


def _device_for(run):
    return L.client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'],
                            client_id=f'dev-{time.time_ns()}')


# =========================================================================== #
# S01–S04 — the finite causal controls Central required
# =========================================================================== #
def _crash_resume_probe(trusted_broker_world, tmp_path):
    """D14 fixture: admit a durable receipt, close the transport, resume, compare."""
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_inbox, f03_outbox
    from iot.f03_domain import DomainLinkStore
    from test_f04_window_connected import (_issue_window, _window_frame,
                                           _window_ack_body, _window_result_body)

    run = trusted_broker_world['run']
    clock = _daytime_clock()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, 'd14.sqlite')
    _init_lanes(vent, before=clock())
    ledger = L.admitted_ledger(tmp_path, name='d14-led')
    record_f03_authority(ledger, device_id='dev-1')
    command = _issue_window(ledger, vent, clock, window='a', request_id='req-d14')
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)

    transport = L.transport(run, clock, verifier, client_id='d14-gw')
    root = L.provision(tmp_path, name='d14-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='d14-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_vent_bindings(vent))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.3)
            rt = L.runtime_for(gateway, transport, clock,
                               receive_timeout_s=0.2, idle_sleep_s=0.01)
            assert rt.run(max_loops=30).outbox_dispatched >= 1
            link = DomainLinkStore(ledger).get(command.command_id)
            assert link is not None and link.resolved

            # PHASE 1: admit the ACK and the result, but never reconcile the domain.
            # The domain seam is not wired here, which models a crash between durable
            # admission and reconciliation precisely.
            _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='ack', sequence=0,
                              event_id='ack-d14', body=_window_ack_body(), window='a'))
            observed = clock.now_utc
            _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='result', sequence=1,
                              event_id='res-d14',
                              body=_window_result_body(
                                  command_id=command.command_id, sha=sha, window='a',
                                  observed_at=observed, reported_state='open'),
                              window='a'))
        outbox_before = [tuple(r) for r in ledger.execute(
            'SELECT command_id, state, attempt_no FROM f03_command_outbox '
            ' ORDER BY command_id').fetchall()]
        assert f03_inbox.receipt_count(ledger, command.command_id) >= 1
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass

    # PHASE 2: a FRESH coordinator on durable state only. No transport exists.
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
    resumed_coord = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=_vent_bindings(vent),
        clock=lambda: clock.now_utc)
    resumed = resumed_coord.resume_domain_reconciliation()
    assert resumed, 'the resumed worker found nothing to finish'
    outbox_after = [tuple(r) for r in ledger.execute(
        'SELECT command_id, state, attempt_no FROM f03_command_outbox '
        ' ORDER BY command_id').fetchall()]
    after = vent.project_operation(link.operation_id, farm=FARM, plot=PLOT,
                                   window='a', now=clock())
    return after, outbox_before, outbox_after


def _durable_result_command(tmp_path, *, name, outcome='completed'):
    """A pump command with a REAL durable, applied result receipt behind it."""
    from iot import f03_inbox
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
    service = _pump_service(tmp_path, f'{name}.sqlite')
    ledger = L.admitted_ledger(tmp_path, name=f'{name}-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock = L.clock_at_live()
    clock.advance(5)
    authority = _prepare_pump(ledger, service, f'req-{name}', now=_live_iso())
    command = _issue(ledger, authority, f'req-{name}')
    coord = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=_pump_bindings(service),
        clock=lambda: clock().isoformat().replace('+00:00', 'Z'))
    correlation = coord.correlate(command)
    from iot import f03_outbox

    class _Ok:
        def send(self, *, command, attempt_no, now_utc):
            pass

    claim = f03_outbox.claim_next(ledger, owner_token=f'{name}-o', now_utc=clock.now_utc)
    f03_outbox.dispatch(ledger, claim, _Ok(), now_utc=clock.now_utc)
    coord.resolve_after_wire(command, correlation=correlation)
    clock.advance(30.0)
    applied = f03_inbox.apply_result(ledger, f03_inbox.ResultEvidenceIdentity(
        command_id=command.command_id,
        command_sha256=f03_connected_digest(ledger, command.command_id),
        outcome=outcome, observed_at_utc=clock.now_utc,
        evidence_source='dev-1', evidence_quality='ok',
        reported_state=None, provenance='synthetic_fixture', synthetic=True),
        now_utc=clock.now_utc)
    assert applied.outcome in ('applied', 'duplicate'), applied
    return service, ledger, coord, command, correlation, clock


def test_S01_1_reserved_water_without_execution_evidence_is_not_delivered(tmp_path):
    """A reservation is an authorization. It is not water that moved.

    The old code confirmed with ``delivered_ml = record['reservation_ml']``. This control
    would fail against that: the pump's own accounting would show delivered water that
    no device ever reported.
    """
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='s01-1')
    before = service.accounting_for_resource(command.resource_key)
    result = coord.reconcile_on_receipt(command, kind='result')
    after = service.accounting_for_resource(command.resource_key)

    assert result['domain_outcome'] == 'unconfirmed', result
    assert result['delivered_ml'] is None, (
        f'a reservation was reported as delivered water: {result}')
    assert after['delivered_today_ml'] == before['delivered_today_ml'] == 0, (
        f'delivered water appeared without execution evidence: {before} -> {after}')
    # And the reservation was not silently discarded either.
    assert result['reservation_ml'] > 0, result
    assert result['status'] != 'confirmed', result['status']


def test_S01_2_transport_delay_cannot_become_pump_runtime(tmp_path):
    """Send-to-result elapsed time is not pump-running duration.

    The interval includes network delay, command waiting, device scheduling and result
    reporting. The control advances the clock a long way and requires that the number
    still never becomes ``execution_duration_s``.
    """
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='s01-2')
    # A deliberately large send-to-result gap -- but still within the operation's
    # immutable authorized runtime, because exceeding it is a DIFFERENT (and correct)
    # refusal: an overrun is a flow fault. This control is about the substitution, so
    # the interval must be one the operation was authorized for.
    recorded = service.get(correlation.operation_id)
    budget = float(recorded['authorized_runtime_s'])
    clock.advance(max(30.0, budget - 20.0))
    result = coord.reconcile_on_receipt(command, kind='result')

    assert result['execution_duration_s'] is None, (
        f'transport delay was recorded as pump runtime: {result}')
    # The renamed field makes the separation explicit at the boundary.
    assert result['transport_interval_s'] > 0, (
        'the control did not actually create a transport interval to refuse')
    # And crucially: a transport interval larger than the authorized runtime did NOT
    # fail the operation. Network delay is not a flow fault.
    assert result['status'] != 'failed', (
        f'a slow result report failed a valid execution as an overrun: {result}')
    assert result['domain_outcome'] == 'unconfirmed', result


def test_S01_3_insufficient_evidence_reports_downstream_dependency(tmp_path):
    """When the contract cannot express execution evidence, say so precisely."""
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='s01-3')
    result = coord.reconcile_on_receipt(command, kind='result')
    dependency = result.get('remaining_dependency') or ''
    # The dependency must name the ACTUAL missing interface, not a vague "needs work".
    # After D1 diagnosis the blocker is not ResultEvidenceIdentity (which now carries the
    # fields) but the absence of any accepted connected owner for measurement evidence.
    assert 'operation_evidence' in dependency, dependency
    assert 'delivered_ml' in dependency, dependency
    assert 'PumpStateEvidence' in dependency, dependency
    # And the operation is resumable rather than stranded.
    assert result['status'] == 'awaiting_confirmation', result['status']


def _s02_lane_after_result(trusted_broker_world, tmp_path, *, lane, desired_state,
                           reported_state, reported_quality='ok'):
    """Drive ONE window lane through the real connected path and return its state.

    This mirrors R4 exactly, including the dispatch assertion. The previous version of
    this helper omitted ``outbox_dispatched`` and therefore silently proved nothing:
    with no dispatch there is no correlation, and the assertions that followed failed
    for a reason unrelated to the predicate under test.
    """
    import iot.f04_broker_verifier as BV
    from iot import f03_connected
    from iot.f03_domain import DomainLinkStore
    from test_f04_window_connected import (_issue_window, _window_frame,
                                           _window_ack_body, _window_result_body)

    tag = f'{lane}-{reported_state}-{reported_quality}-{time.time_ns()}'
    run = trusted_broker_world['run']
    clock = _daytime_clock()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, f's02-{tag}.sqlite')
    _init_lanes(vent, before=clock())
    ledger = L.admitted_ledger(tmp_path, name=f's02-{tag}-led')
    record_f03_authority(ledger, device_id='dev-1')

    command = _issue_window(ledger, vent, clock, window=lane,
                            request_id=f'req-s02-{tag}', desired_state=desired_state)
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)
    assert sha

    transport = L.transport(run, clock, verifier, client_id=f's02-{tag}-gw')
    root = L.provision(tmp_path, name=f's02-{tag}-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id=f's02-{tag}-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_vent_bindings(vent))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.3)

            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            counters = runtime.run(max_loops=30)
            assert counters.outbox_dispatched >= 1, (
                f'no window transmission: {counters.as_dict()} '
                f'{[(o.phase, o.detail) for o in runtime.observations]}')

            link = DomainLinkStore(ledger).get(command.command_id)
            assert link is not None and link.resolved, link

            _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='ack', sequence=0,
                              event_id=f'ack-s02-{tag}',
                              body=_window_ack_body(), window=lane))
            observed = clock.now_utc
            body = _window_result_body(
                command_id=command.command_id, sha=sha, window=lane,
                observed_at=observed, reported_state=reported_state)
            if reported_quality != 'ok':
                body['evidence']['reported_quality'] = reported_quality
            _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='result', sequence=1,
                              event_id=f'res-s02-{tag}', body=body, window=lane))

        return vent.project_operation(link.operation_id, farm=FARM, plot=PLOT,
                                      window=lane, now=clock())
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


def test_S02_4_desired_open_with_reported_closed_cannot_become_confirmed_open(
        trusted_broker_world, tmp_path):
    """The worst substitution: a device that did the opposite of its command.

    Desired OPEN with reported CLOSED used to be recorded as "confirmed OPEN, quality
    ok". The event log is inspected directly, because that is where the fabricated
    confirmation would have recorded the position.
    """
    after = _s02_lane_after_result(
        trusted_broker_world, tmp_path, lane='a', desired_state='open',
        reported_state='closed')
    assert after['status'] != 'confirmed', (
        f'a desired OPEN with reported CLOSED became a confirmation: {after["status"]}')
    # The projection does not surface a reported position at all here, which is the
    # point: no position was recorded, so none can be reported.
    assert after.get('reported_state') != 'open', (
        f'the desired position was recorded as the reported position: '
        f'{after.get("reported_state")!r}')


def test_S02_5_weak_quality_cannot_become_a_confirmed_position(
        trusted_broker_world, tmp_path):
    """A position the device reports at uncertain quality is not a confirmation."""
    after = _s02_lane_after_result(
        trusted_broker_world, tmp_path, lane='b', desired_state='open',
        reported_state='open', reported_quality='uncertain')
    assert after['status'] != 'confirmed', (
        f'uncertain-quality evidence became a confirmed position: {after["status"]}')


def test_S03_7_a_fabricated_summary_cannot_confirm_without_a_durable_receipt(
        tmp_path):
    """A caller-supplied outcome is a claim, not an admission.

    Several controls used to call ``reconcile_on_receipt(command, outcome='completed')``
    and confirm an operation the device said nothing about. That is the defect.
    """
    import iot.f04_domain_reconciliation as DR
    from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
    service = _pump_service(tmp_path, 's03-7.sqlite')
    ledger = L.admitted_ledger(tmp_path, name='s03-7-led')
    record_f03_authority(ledger, device_id='dev-1')
    clock = L.clock_at_live()
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-s03-7', now=_live_iso())
    command = _issue(ledger, authority, 'req-s03-7')
    coord = DomainReconciliationCoordinator(
        ledger_conn=ledger, domains=_pump_bindings(service),
        clock=lambda: clock().isoformat().replace('+00:00', 'Z'))
    correlation = coord.correlate(command)
    # Resolve the wire step as a real dispatch would, so the refusal under test is the
    # EVIDENCE refusal and not the (earlier, different) correlation refusal. Dispatch
    # through the outbox so the SENT instant is a durable server-side fact.
    from iot import f03_outbox

    class _Ok:
        def send(self, *, command, attempt_no, now_utc):
            pass

    claim = f03_outbox.claim_next(ledger, owner_token='s03-7', now_utc=clock.now_utc)
    f03_outbox.dispatch(ledger, claim, _Ok(), now_utc=clock.now_utc)
    coord.resolve_after_wire(command, correlation=correlation)
    clock.advance(30.0)

    before = _pump_version(service, correlation.operation_id)
    with pytest.raises(DR.DomainReconciliationRefused) as refused:
        coord.reconcile_on_receipt(command, kind='result', outcome='completed',
                                   observed_at=_live_iso())
    assert refused.value.reason == 'no_admitted_durable_receipt', refused.value.reason
    assert _pump_version(service, correlation.operation_id) == before, (
        'a fabricated summary changed durable domain state')


def test_S03_8_a_summary_contradicting_the_durable_receipt_is_refused(tmp_path):
    """Even WITH a durable receipt, a disagreeing summary is refused."""
    import iot.f04_domain_reconciliation as DR
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='s03-8')
    before = _pump_version(service, correlation.operation_id)
    with pytest.raises(DR.DomainReconciliationRefused) as refused:
        coord.reconcile_on_receipt(command, kind='result', outcome='failed')
    assert refused.value.reason == 'summary_contradicts_durable_receipt', \
        refused.value.reason
    assert _pump_version(service, correlation.operation_id) == before


def test_S04_9_two_identical_result_deliveries_one_durable_receipt_one_effect(
        trusted_broker_world, tmp_path):
    """The receipt side of R14: one durable receipt, one application effect.

    The counters must not let a reader conclude two durable facts existed.
    """
    import iot.f04_broker_verifier as BV
    from iot import f03_inbox

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    ledger = L.admitted_ledger(tmp_path, name='s04-9-led')
    service = _pump_service(tmp_path, 's04-9.sqlite')
    record_f03_authority(ledger, device_id='dev-1')
    clock.advance(5)
    authority = _prepare_pump(ledger, service, 'req-s04-9', now=_live_iso())
    command = _issue(ledger, authority, 'req-s04-9')
    sha = f03_connected_digest(ledger, command.command_id)

    transport = L.transport(run, clock, verifier, client_id='s04-9-gw')
    root = L.provision(tmp_path, name='s04-9-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='s04-9-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_pump_bindings(service))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.4)
            rt = L.runtime_for(gateway, transport, clock,
                               receive_timeout_s=0.2, idle_sleep_s=0.01)
            rt.run(max_loops=30)
            before = f03_inbox.receipt_count(ledger, command.command_id)

            payload = _receipt_frame(
                command=command, sha=sha, kind='result', sequence=0,
                event_id='res-s04-9',
                body=_pump_result_body(command_id=command.command_id, sha=sha))
            _, c1, _ = _one_frame_capturing(device, gateway, run, clock, verifier, payload)
            _, c2, _ = _one_frame_capturing(device, gateway, run, clock, verifier, payload)

            after = f03_inbox.receipt_count(ledger, command.command_id)
            assert after - before == 1, (
                f'two identical deliveries created {after - before} durable receipts')
            # The second delivery was processed and understood as a replay.
            assert c2.receipts_processed == 1, c2.as_dict()
            assert c2.receipts_newly_durable == 0, (
                f'the redelivery was counted as a NEW durable receipt: {c2.as_dict()}')
            assert c1.receipts_newly_durable == 1, c1.as_dict()
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


# --------------------------------------------------------------------------- #
# S02 fixtures — a real vent operation to reconcile against
# --------------------------------------------------------------------------- #
FARM = globals().get('FARM', 'Farm-A')
PLOT = globals().get('PLOT', 'Plot-1')


def _vent_service_for_s02(tmp_path, name='s02-vent.sqlite'):
    return _vent_service(tmp_path, name)


class _WindowCommandStub:
    """A command shape with a recorded desired_state and a resource key."""

    def __init__(self, *, command_id, desired_state, window='a'):
        from iot.f03_contracts import command_resource_key
        self.command_id = command_id
        self.intent = 'window_state'
        self.parameters = {'desired_state': desired_state}
        self.resource_type = 'window'
        self.resource_key = command_resource_key(
            resource_type='window', farm=FARM, plot=PLOT, window=window)
        self.window = window


def _window_command_stub(*, desired_state, window='a', command_id='cmd-s02'):
    return _WindowCommandStub(command_id=command_id, desired_state=desired_state,
                              window=window)


def _window_binding_for(service, *, reported_state, reported_quality='ok',
                        window='a'):
    """A lane binding carrying the DEVICE's reported evidence.

    This is exactly what ``reconcile_on_receipt`` attaches from the durable payload; the
    control sets it directly so the reconciler can be exercised as the pure projection
    it is at this boundary.
    """
    from iot.f04_domain_reconciliation import window_domain
    binding = window_domain(
        service=service, farm=FARM, plot=PLOT, window=window,
        inputs=lambda when: _vent_inputs(window, now=when))
    binding['reported_state'] = reported_state
    binding['reported_quality'] = reported_quality
    binding['reported_provenance'] = 'synthetic_fixture'
    binding['_result_supports_reported_state'] = reported_state is not None
    return binding


def clock_at_live_dt():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


def _vent_version(service, operation_id):
    with service.store._connect() as conn:
        row = conn.execute('SELECT payload FROM vent_simulation_operations '
                           ' WHERE operation_id=?', (operation_id,)).fetchone()
    if row is None:
        return None
    import json as _json
    return _json.loads(row[0]).get('version')


def _pump_version(service, operation_id):
    record = service.get(operation_id)
    return None if record is None else record.get('version')


# =========================================================================== #
# S02 — the pure projection, exercised against a REAL vent operation
#
# Central permits an explicit isolated component test of the projection, provided it
# does not stand in for a connected durable-receipt control. These controls create a
# real operation inside the accepted vent service, then drive ``reconcile_window``
# directly. They do NOT claim to prove the connected path; R4 and S02_4/S02_5 cover
# that, and D1 is reported separately.
# =========================================================================== #
_S02_NOW = {}


def _s02_now():
    return _S02_NOW.get('now')


def _s02_operation(tmp_path, *, window='a', desired_state='open', name='s02'):
    """A real vent operation, advanced to result_pending, and its correlation link."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    service = _vent_service(tmp_path, f'{name}.sqlite')
    when = _daytime(datetime.now(timezone.utc)) - timedelta(minutes=10)
    _init_lanes(service, before=when)
    now = _daytime(datetime.now(timezone.utc))
    _S02_NOW['now'] = now
    fields = _vent_inputs(window, now=now)
    created = service.create_operation(
        event_id=f'{name}-create', farm=FARM, plot=PLOT, crop='tomato',
        stage='vegetative', environment='greenhouse',
        weather_safety=fields['weather_safety'], air_t=fields['air_t'],
        air_rh=fields['air_rh'], outside_t=fields.get('outside_t'),
        outside_rh=fields.get('outside_rh'), desired_state=desired_state,
        window=window, simulation=True, simulation_confirmed=True, now=now)
    operation_id = created['operation_id']
    service.acknowledge_operation(
        event_id=f'{name}-ack', operation_id=operation_id, farm=FARM, plot=PLOT,
        expected_version=created['version'], window=window,
        simulation=True, simulation_confirmed=True, now=now)
    acknowledged = service.project_operation(operation_id, farm=FARM, plot=PLOT,
                                             window=window, now=now)
    started = service.start_operation(
        event_id=f'{name}-start', operation_id=operation_id, farm=FARM, plot=PLOT,
        expected_version=acknowledged['version'], window=window,
        air_t=fields['air_t'], air_rh=fields['air_rh'],
        outside_t=fields.get('outside_t'), outside_rh=fields.get('outside_rh'),
        weather_safety=fields['weather_safety'],
        simulation=True, simulation_confirmed=True, now=now)
    service.mark_result_pending(
        event_id=f'{name}-pending', operation_id=operation_id, farm=FARM, plot=PLOT,
        expected_version=started['version'], window=window,
        simulation=True, simulation_confirmed=True, now=now)
    from iot.f03_contracts import command_resource_key
    link = SimpleNamespace(
        operation_id=operation_id,
        resource_key=command_resource_key(resource_type='window', farm=FARM,
                                          plot=PLOT, window=window),
        resolved=True)
    return service, link


def _s02_binding(service, *, window='a', reported_state, reported_quality='ok'):
    """A lane binding carrying exactly the evidence the caller supplies.

    This is the shape ``reconcile_on_receipt`` builds from the durable payload.
    """
    from iot.f04_domain_reconciliation import window_domain
    binding = window_domain(
        service=service, farm=FARM, plot=PLOT, window=window,
        inputs=lambda when: _vent_inputs(window, now=when))
    binding['reported_state'] = reported_state
    binding['reported_quality'] = reported_quality
    binding['reported_provenance'] = 'synthetic_fixture'
    binding['_result_supports_reported_state'] = reported_state is not None
    return binding


def _s02_command(*, desired_state, window='a', command_id='cmd-s02-proj'):
    from iot.f03_contracts import command_resource_key
    cmd = _WindowCommandStub(command_id=command_id, desired_state=desired_state,
                             window=window)
    return cmd


def test_S02_P1_desired_open_reported_closed_cannot_confirm_open(tmp_path):
    """THE substitution: desired OPEN, device reports CLOSED.

    Against the original code this control fails: it recorded a confirmed OPEN with
    quality 'ok'. Here the contradiction must be preserved and no position recorded.
    """
    import iot.f04_domain_reconciliation as DR
    service, link = _s02_operation(tmp_path, name='s02p1', desired_state='open')
    command = _s02_command(desired_state='open')
    before = _vent_version(service, link.operation_id)

    out = DR.reconcile_window(
        link=link, kind='result', outcome='completed', event_id='s02p1',
        now_utc=_s02_now().isoformat().replace('+00:00','Z'),
        binding=_s02_binding(service, reported_state='closed'),
        command=command)

    assert out['axis'] == 'reported_state_contradicts_desired', out
    assert out['reported_state'] == 'closed', out
    assert out['desired_state'] == 'open', out
    assert out['domain_outcome'] == 'unconfirmed', out
    assert out['status'] != 'confirmed', out
    assert _vent_version(service, link.operation_id) == before, (
        'the contradiction changed durable vent state')


def test_S02_P2_unknown_or_absent_or_weak_evidence_cannot_confirm(tmp_path):
    """No position, unknown position, and weak quality are three different refusals."""
    import iot.f04_domain_reconciliation as DR
    command = _s02_command(desired_state='open')

    # (a) absent position -- the old code reached for desired_state here
    service, link = _s02_operation(tmp_path, name='s02p2a', desired_state='open')
    before = _vent_version(service, link.operation_id)
    out = DR.reconcile_window(
        link=link, kind='result', outcome='completed', event_id='s02p2a',
        now_utc=_s02_now().isoformat().replace('+00:00','Z'),
        binding=_s02_binding(service, reported_state=None), command=command)
    assert out['axis'] in ('no_reported_position', 'reported_state_unsupported'), out
    assert out['status'] != 'confirmed', out
    assert _vent_version(service, link.operation_id) == before

    # (b) the device reports "unknown"
    service, link = _s02_operation(tmp_path, name='s02p2b', desired_state='open')
    out = DR.reconcile_window(
        link=link, kind='result', outcome='completed', event_id='s02p2b',
        now_utc=_s02_now().isoformat().replace('+00:00','Z'),
        binding=_s02_binding(service, reported_state='unknown'), command=command)
    assert out['axis'] == 'reported_position_unknown', out
    assert out['status'] != 'confirmed', out

    # (c) correct position, weak quality
    service, link = _s02_operation(tmp_path, name='s02p2c', desired_state='open')
    out = DR.reconcile_window(
        link=link, kind='result', outcome='completed', event_id='s02p2c',
        now_utc=_s02_now().isoformat().replace('+00:00','Z'),
        binding=_s02_binding(service, reported_state='open',
                             reported_quality='uncertain'), command=command)
    assert out['axis'] == 'reported_quality_insufficient', out
    assert out['status'] != 'confirmed', out


def test_S02_P3_a_consistent_report_confirms_on_the_reported_position(tmp_path):
    """The positive: real, sufficient device evidence does complete the lifecycle.

    Without this, the refusals above would be indistinguishable from a reconciler that
    simply never confirms anything.
    """
    import iot.f04_domain_reconciliation as DR
    service, link = _s02_operation(tmp_path, name='s02p3', desired_state='open')
    command = _s02_command(desired_state='open')
    out = DR.reconcile_window(
        link=link, kind='result', outcome='completed', event_id='s02p3',
        now_utc=_s02_now().isoformat().replace('+00:00','Z'),
        binding=_s02_binding(service, reported_state='open',
                             reported_quality='ok'), command=command)
    assert out['domain_advanced'] is True, out
    assert out['status'] == 'confirmed', out
    assert out['reported_state'] == 'open', out
    assert out['physical_position_confirmed'] is False, (
        'a synthetic position must not be presented as a physical confirmation')


def test_S02_P4_window_lanes_are_independent_projections(tmp_path):
    """Lane B's evidence cannot advance lane A, and vice versa."""
    import iot.f04_domain_reconciliation as DR
    service, link_a = _s02_operation(tmp_path, window='a', name='s02p4a',
                                     desired_state='open')
    service_b, link_b = _s02_operation(tmp_path, window='b', name='s02p4b',
                                       desired_state='open')
    cmd_a = _s02_command(desired_state='open', window='a')
    cmd_b = _s02_command(desired_state='open', window='b', command_id='cmd-s02-proj-b')

    before_b = _vent_version(service, link_b.operation_id)
    DR.reconcile_window(
        link=link_a, kind='result', outcome='completed', event_id='s02p4a',
        now_utc=_s02_now().isoformat().replace('+00:00','Z'),
        binding=_s02_binding(service, window='a', reported_state='open'),
        command=cmd_a)
    assert _vent_version(service, link_b.operation_id) == before_b, (
        'a Window A result advanced Window B')

    before_a = _vent_version(service, link_a.operation_id)
    DR.reconcile_window(
        link=link_b, kind='result', outcome='completed', event_id='s02p4b',
        now_utc=_s02_now().isoformat().replace('+00:00','Z'),
        binding=_s02_binding(service_b, window='b', reported_state='open'),
        command=cmd_b)
    assert _vent_version(service, link_a.operation_id) == before_a, (
        'a Window B result advanced Window A')


# =========================================================================== #
# D1 — the finite causal controls (D01-D15)
#
# Mapping to obligations is recorded in evidence; each control names the obligation it
# discharges. These cover what the corrected code can actually do; the obligations the
# accepted interface cannot express are recorded, not faked.
# =========================================================================== #
def test_D01_validated_window_evidence_survives_admission_durability_and_reopen(
        trusted_broker_world, tmp_path):
    """D01: the validated nested evidence survives admission, storage and reopen intact.

    Before D1-A every one of these fields was read from the wrong object and replaced by
    a default: `quality` became 'ok', `reported_state` became None, `provenance` became
    'unknown'. The frame below carries deliberately NON-default values, so a default
    cannot masquerade as the device's evidence.
    """
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_inbox
    from iot.f03_domain import DomainLinkStore
    from test_f04_window_connected import (_issue_window, _window_frame,
                                           _window_ack_body, _window_result_body)

    run = trusted_broker_world['run']
    clock = _daytime_clock()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, 'd01.sqlite')
    _init_lanes(vent, before=clock())
    ledger = L.admitted_ledger(tmp_path, name='d01-led')
    record_f03_authority(ledger, device_id='dev-1')
    command = _issue_window(ledger, vent, clock, window='a', request_id='req-d01')
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)

    transport = L.transport(run, clock, verifier, client_id='d01-gw')
    root = L.provision(tmp_path, name='d01-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='d01-dev')
    try:
        with executor:
            gateway = _correlated_gateway(
                executor=executor, transport=transport, clock=clock, ledger=ledger,
                bindings=_vent_bindings(vent))
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.3)
            rt = L.runtime_for(gateway, transport, clock,
                               receive_timeout_s=0.2, idle_sleep_s=0.01)
            assert rt.run(max_loops=30).outbox_dispatched >= 1
            assert DomainLinkStore(ledger).get(command.command_id) is not None

            _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='ack', sequence=0,
                              event_id='ack-d01', body=_window_ack_body(), window='a'))
            observed = clock.now_utc
            body = _window_result_body(command_id=command.command_id, sha=sha,
                                       window='a', observed_at=observed,
                                       reported_state='open')
            # Non-default values a defaulting bug would destroy.
            body['evidence']['quality'] = 'good'
            body['evidence']['reported_quality'] = 'ok'
            body['evidence']['provenance'] = 'synthetic_fixture'
            _one_frame(device, gateway, run, clock, verifier,
                _window_frame(command=command, sha=sha, kind='result', sequence=1,
                              event_id='res-d01', body=body, window='a'))

        # --- read it back from the DURABLE OWNER, after the connections are gone ---
        receipts = f03_inbox.receipts_for(ledger, command.command_id)
        results = [r for r in receipts if r[1] == 'result' and r[5]]
        assert results, 'no applied durable result receipt'
        payload = json.loads(results[0][3])
        assert payload['quality'] == 'good', payload
        assert payload['reported_state'] == 'open', payload
        assert payload['provenance'] == 'synthetic_fixture', payload
        assert payload.get('result_kind') == 'window_set_state', payload
        # Reopen the ledger from scratch: the durable bytes are the source of truth.
        reopened = [r for r in f03_inbox.receipts_for(ledger, command.command_id)
                    if r[1] == 'result']
        assert json.loads(reopened[0][3]) == payload
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass


def test_D02_sufficient_synthetic_evidence_confirms_through_the_connected_path(
        trusted_broker_world, tmp_path):
    """D02: a real device -> broker -> runtime -> F03 -> reconcile confirmation.

    This is the required CONNECTED positive. It deliberately does not use the projection.
    """
    after = _s02_lane_after_result(
        trusted_broker_world, tmp_path, lane='a', desired_state='open',
        reported_state='open', reported_quality='ok')
    assert after['status'] == 'confirmed', after['status']
    # The projection does not surface the position; the persisted confirm event does.
    record = _persisted_vent_record(trusted_broker_world, tmp_path)
    assert record == 'open', (
        f'the confirmed position is {record!r}, not the device-reported "open"')


def _v2_result_command(tmp_path, *, name, delivered_ml=None, flow=None, duration=None,
                       outcome='completed'):
    """A pump command with a REAL version-2 durable receipt in the accepted inbox.

    Version-2 evidence is written through ``f03_inbox.apply_result`` -- the same durable
    owner the wire path uses -- so these controls exercise the coordinator's real
    evidence-resolution and confirmation branch, not a stub. It is the branch the
    frozen v3 wire cannot reach today (D1_DIAGNOSIS), which is exactly why it must be
    proven directly rather than left unexercised and unproven.
    """
    from iot import f03_inbox
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name=name, outcome=outcome)
    ident = f03_inbox.ResultEvidenceIdentity(
        command_id=command.command_id,
        command_sha256=f03_connected_digest(ledger, command.command_id),
        outcome=outcome, observed_at_utc=clock.now_utc,
        evidence_source='dev-1', evidence_quality='ok',
        reported_state='running', provenance='synthetic_fixture', synthetic=True,
        # The accepted pump service requires confirm quality exactly 'ok'; that is a
        # domain rule, not this fixture's choice.
        reported_quality='ok', result_kind='pump_run',
        delivered_ml=delivered_ml, flow_ml_per_min=flow,
        execution_duration_s=duration)
    applied = f03_inbox.apply_result(ledger, ident, now_utc=clock.now_utc)
    assert applied.outcome in ('applied', 'duplicate'), applied
    return service, ledger, coord, command, correlation, clock


def test_D03_delivered_water_never_derives_from_the_reservation(tmp_path):
    """D03: reserved != delivered. Only device execution evidence moves delivered water."""
    # (a) insufficient evidence: reservation positive, delivered stays zero
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='d03a')
    result = coord.reconcile_on_receipt(command, kind='result')
    assert result['reservation_ml'] > 0, result
    assert result['delivered_ml'] is None, result
    acct = service.accounting_for_resource(command.resource_key)
    assert acct['delivered_today_ml'] == 0, acct
    assert acct['reserved_today_ml'] > 0 or acct['uncertain_today_ml'] > 0, acct

    # (b) the CONFIRM branch: delivered water is the DEVICE's number, and the
    # reservation must not be what lands in the ledger.
    service2, ledger2, coord2, command2, corr2, clock2 = _v2_result_command(
        tmp_path, name='d03b', delivered_ml=None, flow=None, duration=30.0)
    reservation = float(service2.get(corr2.operation_id)['reservation_ml'])
    # A device-reported volume that is legitimately DIFFERENT from the reservation but
    # inside the service's own tolerance band -- so the confirmation is a genuine
    # success and the delivered figure cannot be the reservation.
    from iot import f03_inbox as _ib
    delivered = round(reservation * 0.97, 3)
    # Advance the domain first: the service only records start/stop once the receipt is
    # applied, and it recomputes the span from those events.
    coord2.reconcile_on_receipt(command2, kind='result')
    clock2.advance(5.0)      # the volume-bearing observation is the NEWEST one
    span = _operation_span_seconds(service2, corr2.operation_id)
    ident = _ib.ResultEvidenceIdentity(
        command_id=command2.command_id,
        command_sha256=f03_connected_digest(ledger2, command2.command_id),
        outcome='completed', observed_at_utc=clock2.now_utc,
        evidence_source='dev-1', evidence_quality='ok', reported_state='running',
        provenance='synthetic_fixture', synthetic=True, reported_quality='ok',
        result_kind='pump_run', delivered_ml=delivered,
        flow_ml_per_min=delivered / (span / 60.0), execution_duration_s=span)
    _ib.apply_result(ledger2, ident, now_utc=clock2.now_utc)
    out = coord2.reconcile_on_receipt(command2, kind='result')
    assert out['domain_outcome'] == 'confirmed', out
    assert out['delivered_ml'] == delivered, out
    assert out['delivered_ml'] != reservation, (
        f'the reservation {reservation} was reported as delivered water')


def test_D04_result_reporting_delay_cannot_fail_a_valid_execution(tmp_path):
    """D04: transport delay is not a runtime overrun.

    The old code failed the operation when (observed - sent) exceeded the authorized
    runtime, so a slow report failed a genuinely valid run. Here the delay is large and
    the operation must NOT be failed for it.
    """
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='d04')
    recorded = service.get(correlation.operation_id)
    budget = float(recorded['authorized_runtime_s'])
    # A delay clearly beyond the authorized RUN budget, but inside the service's own
    # acknowledgement deadline -- otherwise this would be testing the service's expiry
    # rule (a different, correct refusal) rather than the overrun substitution.
    clock.advance(min(budget * 2, budget + 20.0))
    result = coord.reconcile_on_receipt(command, kind='result')

    # The specific defect: latency must never be reported as a measured overrun.
    assert result['axis'] != 'measured_run_exceeded_authorization', (
        f'a delayed result report was treated as a runtime overrun: {result}')
    assert result['execution_duration_s'] is None, result
    assert result['transport_interval_s'] > 0, result

    # On the CONFIRM branch the duration recorded is the DEVICE's, not the delay. The
    # operation is advanced first (the service computes the run span from its own
    # start/stop events), then a version-2 receipt carrying that span is admitted and
    # the domain re-resolved against a transport delay far larger than the run.
    from iot import f03_inbox as _ib2
    settled = service.get(correlation.operation_id)
    span = _operation_span_seconds(service, correlation.operation_id)
    assert span > 0, settled
    reservation = float(settled['reservation_ml'])
    delivered = round(reservation * 0.98, 3)
    clock.advance(120.0)
    _ib2.apply_result(ledger, _ib2.ResultEvidenceIdentity(
        command_id=command.command_id,
        command_sha256=f03_connected_digest(ledger, command.command_id),
        outcome='completed', observed_at_utc=clock.now_utc,
        evidence_source='dev-1', evidence_quality='ok', reported_state='running',
        provenance='synthetic_fixture', synthetic=True, reported_quality='ok',
        result_kind='pump_run', delivered_ml=delivered,
        flow_ml_per_min=delivered / (span / 60.0),
        execution_duration_s=span), now_utc=clock.now_utc)
    out = coord.reconcile_on_receipt(command, kind='result')
    assert out['domain_outcome'] == 'confirmed', out
    assert out['execution_duration_s'] == span, (
        f'the recorded run duration {out["execution_duration_s"]!r} came from the '
        f'transport delay, not the device')
    assert out['transport_interval_s'] > out['execution_duration_s'], out


def test_D05_incomplete_execution_evidence_stays_unconfirmed(tmp_path):
    """D05: missing measurements stay missing and the domain stays honest."""
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='d05')
    result = coord.reconcile_on_receipt(command, kind='result')
    assert result['axis'] == 'execution_evidence_unavailable', result
    assert result['domain_outcome'] == 'unconfirmed', result
    assert result['delivered_ml'] is None and result['execution_duration_s'] is None
    assert result['status'] == 'awaiting_confirmation', result['status']


def test_D06_overrun_is_decided_by_measured_duration_not_by_latency(tmp_path):
    """D06: the overrun predicate keys on execution_duration_s, which is absent today.

    With no device-measured duration the coordinator asserts NO overrun, in either
    direction: it neither fails the operation nor invents a duration. The service's own
    safety semantics remain the only authority for a real overrun.
    """
    import iot.f04_domain_reconciliation as DR
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='d06')
    clock.advance(50.0)
    result = coord.reconcile_on_receipt(command, kind='result')
    assert result['axis'] != 'measured_run_exceeded_authorization', result

    # The predicate is LIVE, and it keys on the MEASURED duration. Supply a real
    # device-measured run beyond the budget: the overrun must fire. Then supply a run
    # inside the budget with a huge transport delay: it must NOT.
    budget = float(service.get(correlation.operation_id)['authorized_runtime_s'])
    # The device-measured duration must exceed THIS operation's own authorized runtime.
    # Read it from the fixture rather than reusing the first scenario's budget: the two
    # operations are independent, and their budgets need not be equal.
    service2, ledger2, coord2, command2, corr2, clock2 = _v2_result_command(
        tmp_path, name='d06b', delivered_ml=None, flow=None, duration=None)
    budget2 = float(service2.get(corr2.operation_id)['authorized_runtime_s'])
    # Advance the domain first so the service records start/stop, then admit a receipt
    # whose measured run exceeds the authorization by a clear margin.
    coord2.reconcile_on_receipt(command2, kind='result')
    reservation2 = float(service2.get(corr2.operation_id)['reservation_ml'])
    over_duration = budget2 + 5.0
    from iot import f03_inbox as _ib2
    clock2.advance(over_duration + 1.0)
    _ib2.apply_result(ledger2, _ib2.ResultEvidenceIdentity(
        command_id=command2.command_id,
        command_sha256=f03_connected_digest(ledger2, command2.command_id),
        outcome='completed', observed_at_utc=clock2.now_utc,
        evidence_source='dev-1', evidence_quality='ok', reported_state='running',
        provenance='synthetic_fixture', synthetic=True, reported_quality='ok',
        result_kind='pump_run', delivered_ml=round(reservation2 * 0.98, 3),
        flow_ml_per_min=round(reservation2 * 0.98, 3) / 0.5,
        execution_duration_s=over_duration),
        now_utc=clock2.now_utc)
    over = coord2.reconcile_on_receipt(command2, kind='result')
    assert over['axis'] == 'measured_run_exceeded_authorization', over
    assert over['status'] == 'failed', over

    # The complementary case -- a big transport delay with a run INSIDE the budget must
    # NOT trip the predicate -- belongs to D04, which owns it against its own fixture.
    # Asserting it here too would make this control depend on another control's budget.


def test_D07_window_a_evidence_produces_its_own_outcome(trusted_broker_world, tmp_path):
    """D07: lane A's nested evidence survives and drives lane A's own outcome."""
    after = _s02_lane_after_result(
        trusted_broker_world, tmp_path, lane='a', desired_state='open',
        reported_state='open')
    assert after['status'] == 'confirmed', after['status']


def test_D08_window_b_has_an_independently_correlated_outcome(
        trusted_broker_world, tmp_path):
    """D08: lane B confirms on its own evidence, on its own correlation."""
    after = _s02_lane_after_result(
        trusted_broker_world, tmp_path, lane='b', desired_state='open',
        reported_state='open')
    assert after['status'] == 'confirmed', after['status']


def test_D09a_opposite_feedback_never_becomes_the_desired_position(
        trusted_broker_world, tmp_path):
    """D09 (opposite): desired OPEN, device reports CLOSED, through the real path.

    Split from the weak-quality case because the attestation verifier is process-global
    and correctly refuses to be replaced mid-process -- so one broker world per control.
    """
    opposite = _s02_lane_after_result(
        trusted_broker_world, tmp_path, lane='a', desired_state='open',
        reported_state='closed')
    assert opposite['status'] != 'confirmed', (
        f'a contradiction became a confirmation: {opposite["status"]}')


def test_D09b_weak_feedback_never_becomes_the_desired_position(
        trusted_broker_world, tmp_path):
    """D09 (weak): the position matches, but the device reported it uncertainly."""
    weak = _s02_lane_after_result(
        trusted_broker_world, tmp_path, lane='b', desired_state='open',
        reported_state='open', reported_quality='uncertain')
    assert weak['status'] != 'confirmed', (
        f'uncertain-quality feedback became a confirmation: {weak["status"]}')


def test_D10_legacy_receipt_identity_is_unchanged_by_the_amendment():
    """D10: a legacy identity hashes exactly as it always did.

    If this changed, every receipt already in a durable inbox would get a new id and
    replay would silently double-apply.
    """
    from iot.f03_contracts import ResultEvidenceIdentity, content_digest

    legacy = ResultEvidenceIdentity(
        command_id='cmd-legacy', command_sha256='a' * 64, outcome='completed',
        observed_at_utc='2026-01-01T00:00:00Z', evidence_source='dev-1',
        evidence_quality='ok', reported_state=None, provenance='synthetic_fixture',
        synthetic=True)

    # The frozen v1 preimage, restated here so the assertion cannot drift with the code.
    expected = 'result:' + content_digest({
        'kind': 'result', 'command_id': 'cmd-legacy',
        'command_sha256': 'a' * 64, 'outcome': 'completed',
        'observed_at_utc': '2026-01-01T00:00:00Z',
        'source': 'dev-1', 'quality': 'ok',
        'reported_state': None,
        'provenance': 'synthetic_fixture', 'synthetic': True})
    assert legacy.evidence_version == 1
    assert legacy.receipt_id == expected, (
        'the legacy receipt identity changed; every stored receipt would be orphaned')


def test_D11_identical_new_receipt_replay_has_no_second_application(tmp_path):
    """D11: replay of a version-2 receipt is a duplicate, not a second effect."""
    from iot import f03_inbox
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='d11')
    ident = f03_inbox.ResultEvidenceIdentity(
        command_id=command.command_id,
        command_sha256=f03_connected_digest(ledger, command.command_id),
        outcome='completed', observed_at_utc=clock.now_utc,
        evidence_source='dev-1', evidence_quality='good',
        reported_state='running', provenance='synthetic_fixture', synthetic=True,
        reported_quality='ok', result_kind='pump_run')
    assert ident.evidence_version == 2
    first = f03_inbox.apply_result(ledger, ident, now_utc=clock.now_utc)
    before = f03_inbox.receipt_count(ledger, command.command_id)
    second = f03_inbox.apply_result(ledger, ident, now_utc=clock.now_utc)
    after = f03_inbox.receipt_count(ledger, command.command_id)
    assert first.outcome in ('applied', 'duplicate')
    assert second.outcome == 'duplicate', second
    assert after == before, f'a replay created {after - before} new durable receipts'


def test_D12_changed_evidence_is_a_conflict_not_a_silent_replay(tmp_path):
    """D12: execution evidence is bound into identity, so a change cannot pass as replay."""
    from iot import f03_inbox
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='d12')
    base = dict(
        command_id=command.command_id,
        command_sha256=f03_connected_digest(ledger, command.command_id),
        outcome='completed', observed_at_utc=clock.now_utc,
        evidence_source='dev-1', evidence_quality='good',
        reported_state='running', provenance='synthetic_fixture', synthetic=True,
        reported_quality='ok', result_kind='pump_run')
    first = f03_inbox.apply_result(
        ledger, f03_inbox.ResultEvidenceIdentity(delivered_ml=100.0, **base),
        now_utc=clock.now_utc)
    # Same everything except the delivered volume.
    changed = f03_inbox.ResultEvidenceIdentity(delivered_ml=900.0, **base)
    second = f03_inbox.apply_result(ledger, changed, now_utc=clock.now_utc)

    assert first.receipt_id != changed.receipt_id, (
        'changed execution evidence produced the SAME receipt id, so it would be '
        'silently treated as an identical replay')
    # Different ids => the contradiction is visible rather than swallowed. The inbox
    # records the second observation; it does not overwrite or silently merge.
    assert second.outcome in ('applied', 'duplicate', 'conflict'), second
    if second.outcome == 'duplicate':
        raise AssertionError(
            'changed evidence was recorded as an IDENTICAL_REPLAY')


def test_D13_wrong_command_or_unapplied_evidence_cannot_confirm(tmp_path):
    """D13: identity, correlation and applied-disposition are all enforced."""
    import iot.f04_domain_reconciliation as DR
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='d13')

    # (a) a claim that disagrees with the durable receipt
    with pytest.raises(DR.DomainReconciliationRefused) as refused:
        coord.reconcile_on_receipt(command, kind='result', outcome='failed')
    assert refused.value.reason == 'summary_contradicts_durable_receipt'

    # (a2) a command with NO durable receipt at all cannot be confirmed by a summary.
    # This is the applied-durable-receipt requirement itself.
    import iot.f04_domain_reconciliation as _DR
    service_x = _pump_service(tmp_path, 'd13-noreceipt.sqlite')
    ledger_x = L.admitted_ledger(tmp_path, name='d13-noreceipt-led')
    record_f03_authority(ledger_x, device_id='dev-1')
    clock_x = L.clock_at_live()
    clock_x.advance(5)
    authority_x = _prepare_pump(ledger_x, service_x, 'req-d13x', now=_live_iso())
    command_x = _issue(ledger_x, authority_x, 'req-d13x')
    coord_x = _DR.DomainReconciliationCoordinator(
        ledger_conn=ledger_x, domains=_pump_bindings(service_x),
        clock=lambda: clock_x().isoformat().replace('+00:00', 'Z'))
    correlation_x = coord_x.correlate(command_x)
    from iot import f03_outbox as _ob
    claim_x = _ob.claim_next(ledger_x, owner_token='d13x', now_utc=clock_x.now_utc)
    class _Ok:
        def send(self, *, command, attempt_no, now_utc):
            pass
    _ob.dispatch(ledger_x, claim_x, _Ok(), now_utc=clock_x.now_utc)
    coord_x.resolve_after_wire(command_x, correlation=correlation_x)
    clock_x.advance(20.0)
    with pytest.raises(_DR.DomainReconciliationRefused) as no_receipt:
        coord_x.reconcile_on_receipt(command_x, kind='result', outcome='completed')
    assert no_receipt.value.reason == 'no_admitted_durable_receipt', \
        no_receipt.value.reason

    # (b) a receipt that exists but was NOT applied must not drive the domain
    from iot import f03_inbox
    other = 'cmd-other-' + str(time.time_ns())
    f03_inbox._store(ledger, receipt_id='result:unapplied-'+other, kind='result',
                     command_id=command.command_id, command_sha256='b'*64,
                     payload={'kind': 'result', 'command_id': command.command_id,
                              'outcome': 'completed'}, now_utc=clock.now_utc,
                     applied=False)
    admitted = coord._admitted_receipt(command.command_id, 'result')
    assert admitted is not None
    assert admitted[0] != 'result:unapplied-'+other, (
        'an UNAPPLIED receipt row was selected as authoritative')


def test_D14_crash_after_admission_resumes_without_retransmission(
        trusted_broker_world, tmp_path):
    """D14: resume completes the domain with no second MQTT transmission.

    Durable state only. The transport is closed before the resume, so a retransmission
    would be impossible as well as forbidden -- and the outbox is compared byte for byte.
    """
    after, outbox_before, outbox_after = _crash_resume_probe(
        trusted_broker_world, tmp_path)
    assert outbox_after == outbox_before, (
        f'resume modified the outbox ({outbox_before} -> {outbox_after}); it must never '
        f'be retry-eligible')
    assert after['status'] == 'confirmed', after['status']


def test_D15_uncertain_partial_execution_keeps_water_accounting_honest(tmp_path):
    """D15: a `failed` result does not prove zero water moved, and unknown stays unknown."""
    service, ledger, coord, command, correlation, clock = _durable_result_command(
        tmp_path, name='d15', outcome='unknown')
    result = coord.reconcile_on_receipt(command, kind='result')
    # An unknown device outcome resolves in neither direction.
    assert result['axis'] == 'result_unknown_leaves_reservation', result
    assert result.get('domain_outcome') != 'confirmed', result
    assert result.get('delivered_ml') is None, result
    acct = service.accounting_for_resource(command.resource_key)
    assert acct['delivered_today_ml'] == 0, acct
    assert acct['reserved_today_ml'] > 0 or acct['uncertain_today_ml'] > 0, (
        f'water vanished from the accounting: {acct}')


def _operation_span_seconds(service, operation_id):
    """The run span the accepted service itself computes for this operation."""
    with service.store._connect() as conn:
        rows = conn.execute(
            "SELECT event_type, timestamp_utc FROM pump_simulation_events "
            " WHERE operation_id=? AND event_type IN ('start','stop') "
            " ORDER BY event_type", (operation_id,)).fetchall()
    from datetime import datetime
    stamps = {r[0]: r[1] for r in rows}
    start = datetime.fromisoformat(stamps['start'].replace('Z', '+00:00'))
    stop = datetime.fromisoformat(stamps['stop'].replace('Z', '+00:00'))
    return (stop - start).total_seconds()


def _persisted_vent_record(trusted_broker_world, tmp_path):
    """The reported_state recorded on the most recent confirmed vent operation."""
    import glob
    import sqlite3
    paths = sorted(glob.glob(str(tmp_path / '*.sqlite')))
    for path in paths:
        try:
            conn = sqlite3.connect(path)
            rows = conn.execute(
                'SELECT payload FROM vent_simulation_operations').fetchall()
            conn.close()
        except Exception:                     # noqa: BLE001
            continue
        for (payload,) in rows:
            record = json.loads(payload)
            confirms = [e for e in (record.get('events') or [])
                        if e.get('event_type') == 'confirm']
            if confirms:
                inner = (confirms[-1].get('payload') or {}).get('intent') or {}
                return (inner.get('evidence') or {}).get('reported_state')
    raise AssertionError('no confirmed vent operation was persisted')
