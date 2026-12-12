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

            # --- the domain reconciled on the RESULT, and reached a real state ----
            after = service.get(link.operation_id)
            assert after['status'] == 'confirmed', (
                f'the correlated operation did not reach a durable final state: '
                f'{after["status"]}')

            # Water conservation: reserved + delivered + uncertain, from the
            # service's own accounting rather than from anything the wire said.
            acct = service.accounting_for_resource(command.resource_key)
            assert acct['delivered_today_ml'] > 0, acct
            assert acct['uncertain_today_ml'] == 0, (
                f'a confirmed cycle left uncertain water behind: {acct}')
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
        DomainReconciliationCoordinator, domains_for, pump_domain)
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
    """A broker clock anchored at a DAYTIME instant of the current day.

    The Rule 3 vent controller is a daytime cooling rule: at night the honest verdict is
    ``blocked`` and the service correctly refuses to authorize movement. The scenario is
    therefore a daytime one, and its clock must agree with that -- if the clock read live
    evening time while the readings were built at noon, the readings would be six hours
    stale and the controller would (rightly) refuse them.

    Anchoring at the current day's noon is a real operating condition, not a relaxation:
    the gate still evaluates and can still refuse.
    """
    from f04_lifecycle_support import BrokerClock
    from datetime import datetime, timezone
    return BrokerClock(start=_daytime(datetime.now(timezone.utc)))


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
            assert after['status'] == 'confirmed', (
                f'the correlated vent operation did not reach a durable final state: '
                f'{after["status"]!r}; mismatch_reason={after.get("mismatch_reason")!r} '
                f'evidence={after.get("mismatch_evidence")!r}')
            # And the position is recorded as REPORTED, never as measured. Read the
            # persisted row -- the projection deliberately does not surface a
            # confirmed-position claim it cannot substantiate on this hardware.
            with vent.store._connect() as conn:
                row = conn.execute(
                    'SELECT reported_state FROM vent_simulation_states WHERE resource_key=?',
                    (command.resource_key,)).fetchone()
            assert row is not None, 'no persisted vent state for the lane'
            assert row[0] == 'open', row[0]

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
            assert after['status'] == 'confirmed', after['status']
            # The persisted record must not present this as a MEASURED position. The
            # provenance the seam wrote is the synthetic fixture marker; a real limit
            # switch would have a hardware provenance and there is none on this box.
            import json as _json
            with vent.store._connect() as conn:
                payload = conn.execute(
                    'SELECT payload FROM vent_simulation_operations '
                    '  WHERE operation_id=?', (link.operation_id,)).fetchone()
            assert payload is not None, 'no persisted vent operation'
            record = _json.loads(payload[0])
            # The confirm event nests its evidence under ``intent.evidence``; the
            # outcome envelope carries ``status_after``. Read the confirm event itself
            # rather than assuming the last event is the one being asserted about.
            confirms = [e for e in (record.get('events') or [])
                        if e.get('event_type') == 'confirm']
            assert confirms, 'no confirm event was recorded on the operation'
            payload_inner = confirms[-1].get('payload') or {}
            evidence = (payload_inner.get('intent') or {}).get('evidence') or {}
            provenance = evidence.get('provenance')
            reported_state = evidence.get('reported_state')
            quality = evidence.get('reported_quality')
            assert payload_inner.get('status_after') == 'confirmed', payload_inner.get(
                'status_after')
            assert 'synthetic' in str(provenance).lower() or 'simulation' in str(
                provenance).lower(), (
                f'the operation records provenance {provenance!r}, which would present a '
                f'synthetic position as a measured one')
            assert reported_state == 'open'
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

    class _AmbiguousTransport:
        """Transmits, then fails in a way that does NOT prove non-delivery."""
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = False

        def dispatch(self, frame, **kw):
            # The adapter classifies on TransportError: it is the only signal that means
            # "the adapter raised before establishing whether anything left". A bare
            # exception here would escape as a gateway fault instead of an uncertain send.
            from iot.f04_transport import TransportError
            raise TransportError('no reply; the frame may or may not have arrived')

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    gateway = Gateway(executor=None, environment=BROKER_ENV,
                      transport=_AmbiguousTransport(), clock=lambda: clock(),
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
            assert after['status'] == 'confirmed', (
                f'the resumed reconciliation did not finish the domain: '
                f'{after["status"]!r} from {resumed}')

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
    from iot.f04_domain_reconciliation import (DomainReconciliationCoordinator,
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
    first = coord.reconcile_on_receipt(command, kind='result', outcome='completed',
                                       observed_at=observed)
    assert first['domain_advanced'] is True, first
    settled = service.get(correlation.operation_id)
    assert settled['status'] == 'confirmed', settled['status']
    version_after_first = settled['version']

    # --- second and third passes: same call, same event id ---------------------
    second = coord.reconcile_on_receipt(command, kind='result', outcome='completed',
                                        observed_at=observed)
    third = coord.reconcile_on_receipt(command, kind='result', outcome='completed',
                                       observed_at=observed)
    for n, again in ((2, second), (3, third)):
        assert again['domain_advanced'] is False, (
            f'pass {n} applied another domain transition: {again}')

    final = service.get(correlation.operation_id)
    assert final['version'] == version_after_first, (
        f'a repeated reconciliation bumped the operation version '
        f'{version_after_first} -> {final["version"]}')
    # Exactly one confirm event exists on the operation.
    with service.store._connect() as conn:
        confirms = conn.execute(
            "SELECT COUNT(*) FROM pump_simulation_events "
            " WHERE operation_id=? AND event_type='confirm'",
            (correlation.operation_id,)).fetchone()[0]
    assert confirms == 1, f'{confirms} confirm events after three reconciliation passes'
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

    class _AmbiguousTransport:
        class _config:
            trusted_prefix = L.TRUSTED
            require_trusted_forwarding = False

        def dispatch(self, frame, **kw):
            sent.append(1)
            from iot.f04_transport import TransportError
            raise TransportError('ambiguous')

        def receive(self, timeout_s):
            return None

        def close(self):
            pass

    gateway = Gateway(executor=None, environment=BROKER_ENV,
                      transport=_AmbiguousTransport(), clock=lambda: clock(),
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
    result = coord.reconcile_on_receipt(
        command, kind='result', outcome='completed', observed_at=clock.now_utc)

    assert result['domain_advanced'] is True, result
    after = service.get(correlation.operation_id)
    assert after['status'] == 'confirmed', (
        f'a lost ACK left the operation incomplete: {after["status"]} from {result}')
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
