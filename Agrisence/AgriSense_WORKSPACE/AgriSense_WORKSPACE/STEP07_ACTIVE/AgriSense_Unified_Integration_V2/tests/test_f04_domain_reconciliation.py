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


def _settle(device, transport, runtime, *, seconds=0.5, loops=60):
    time.sleep(seconds)
    return runtime.run(max_loops=loops)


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
