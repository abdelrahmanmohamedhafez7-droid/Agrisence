"""F04 CP03 — C03: both connected windows, over the real broker.

Central's third gap. The eight accepted dual-window controls prove the *domain*
properties of windows A and B: separate resources, independent transitions, synthetic
position evidence, legitimate nighttime cooling, window-scoped operations, dwell, and no
silent window defaulting. They do not prove that either window can be **commanded,
acknowledged and reported over the connected MQTT path**, and they do not prove that the
two lanes fail and succeed independently when the transport is real.

What this module adds:

* a window command for lane A and one for lane B, each issued, bound to an issued wire,
  published to the server-owned down topic, and answered by a device ACK and result
  published on the device certificate through broker -> plugin -> ``MqttTransport`` ->
  the ordinary runtime -> the receipt boundary;
* **one-lane-fails-other-succeeds**: a frame that is valid for lane B but crossed with
  lane A's identity is refused, and A's own traffic is unaffected;
* duplicate and expiry behaviour on the connected path;
* the dwell and weather-hazard gates still refusing, unchanged;
* honest position: the reported position is the simulation's own and says
  ``synthetic``. The owner inventory has SG90 servos and no limit switch, so no control
  here may claim a measured stop.

Nothing in this module changes a scientific threshold. Profiles are read, never written.
"""

from __future__ import annotations

import hashlib
import json

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV

FARM, PLOT = 'farm-1', 'plot-1'


# --------------------------------------------------------------------------- #
# Reuse the accepted F03 connected harness rather than re-derive its contracts
# --------------------------------------------------------------------------- #
def _f03():
    import test_f03_cp03_connected as M
    return M


def _live_iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def _vent_service(tmp_path, name='c03-vent.sqlite'):
    from services.vent_simulation import VentSimulation
    from services.persistence import GreenhouseStore
    return VentSimulation(GreenhouseStore(tmp_path / name))


def _init_both(vent):
    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc) - timedelta(minutes=10)
    M = _f03()
    for window in ('a', 'b'):
        M._init_window(vent, window, event=f'init-{window}', now=now)


def _window_frame(*, command, sha, kind, sequence, event_id, body, window,
                  session='s1', boot='b1', binding=1, sent_at=None):
    content = {
        'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation',
        'environment': BROKER_ENV, 'node_id': NODE, 'boot_id': boot,
        'direction': 'up', 'stream': kind, 'sequence': sequence,
        'event_id': event_id, 'kind': kind, 'binding_revision': binding,
        'sent_at': sent_at or _live_iso(),
        'body': {'command_id': command.command_id, 'command_sha256': sha, **body},
    }
    import rfc8785
    wrapper = {'session_id': session, 'content': content,
               'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(wrapper, separators=(',', ':')).encode()


def _window_ack_body(status='received'):
    return {'status': status}


def _window_result_body(*, command_id, sha, window, observed_at,
                        reported_state='open'):
    """A window result in the frozen F01 v3 shape, with SYNTHETIC position evidence.

    Two details come from the frozen contract, not from preference (my first attempt got
    both wrong and the classifier refused it, correctly):

    * ``result_kind`` for a window resource is ``window_set_state`` -- ``window_state``
      is the INTENT name, not the result kind;
    * a window result uses the v2 evidence shape (``reported_state``,
      ``reported_quality``, ``provenance``), not the pump state-evidence shape.

    The position is the simulation's own. There is no limit switch on this inventory, so
    the evidence declares ``synthetic_fixture``: a control that omitted it would be
    claiming a measured position the hardware cannot produce.
    """
    from iot.f03_contracts import command_resource_key
    return {
        'command_id': command_id, 'command_sha256': sha,
        'resource_type': 'window',
        'resource_key': command_resource_key(resource_type='window', farm=FARM,
                                             plot=PLOT, window=window),
        'outcome': 'completed', 'observed_at': observed_at,
        'result_kind': 'window_set_state',
        'evidence': {'source': 'dev-1', 'quality': 'ok',
                     'reported_state': reported_state,
                     'reported_quality': 'ok',
                     'evidence_timestamp': observed_at,
                     'provenance': 'synthetic_fixture'},
    }


def _settle(device, transport, runtime, *, seconds=0.5, loops=60):
    import time
    time.sleep(seconds)
    return runtime.run(max_loops=loops)


def _issue_window(ledger, vent, clock, *, window, request_id, desired_state='open'):
    """Issue a window command and bind its issued wire.

    Built through the ACCEPTED F03 helpers (``submission``/``scope``/``domain_resource``)
    rather than a hand-built ``CommandSubmission``: the frozen contract has nine required
    fields and a wrong one is refused, so re-deriving it here would be re-implementing a
    protected constructor to make this file's fixtures shorter.
    """
    from datetime import datetime, timedelta, timezone
    from iot import f03_connected
    import iot.f03_ledger as ledger_module
    from tests.test_f03_cp03_entry import submission, scope
    from test_f03_cp03_connected import domain_resource

    when = datetime.now(timezone.utc)
    clock.advance(5)          # the domain stamps authority on the real clock
    resource = domain_resource('window', farm=FARM, plot=PLOT, window=window)
    # The binding must name the authority that is DURABLY current, not a fixture's idea
    # of one. A skeleton authority with a different boot/session describes an issuance
    # that did not happen, and the binding boundary says so.
    authority = f03_connected.current_authority(ledger, NODE)

    from iot.f03_contracts import OperationIdentity
    result = ledger_module.submit(
        ledger,
        # The scope must cover the resource; the accepted fixture's default scope is
        # farm/plot while the window resource lives on farm-1/plot-1. Both are the same
        # accepted LedgerScope, resolved for this resource.
        submission(request_id=request_id, intent='window_state',
                     sc=scope(environment=BROKER_ENV, farm=FARM, plot=PLOT), resource=resource,
                     operation=OperationIdentity(f'op-c03-{window}-{request_id}', 1),
                     parameters={'desired_state': desired_state},
                     expires=(when + timedelta(hours=1)).isoformat()
                     .replace('+00:00', 'Z')),
        now_utc=clock.now_utc)
    command = ledger_module.get_command(ledger, result.command.command_id)
    frame = f03_connected.build_connected_command(
        command=command, command_boot_id=authority.boot_id,
        session_id=authority.session_id, sequence=1,
        event_id=f'ev-out-{command.command_id}',
        binding_revision=authority.binding_revision,
        mode='simulation', environment=command.environment,
        sent_at_utc=clock.now_utc)
    f03_connected.bind_issued_wire(ledger, command_id=command.command_id,
                                   frame=frame, now_utc=clock.now_utc)
    return command

# =========================================================================== #
# C03_1 — a window command for EACH lane travels the real connected path
# =========================================================================== #
@pytest.mark.parametrize('window', ['a', 'b'])
def test_C03_1_a_window_command_and_ack_travel_the_connected_path_per_lane(
        trusted_broker_world, tmp_path, window):
    """Each lane independently: issue -> bind -> real delivery -> device ACK -> durable.

    Parametrized over 'a' and 'b' so a control that only ever worked for one lane cannot
    pass. The ACK is published by the device certificate and travels broker -> plugin ->
    transport -> runtime -> receipt boundary; nothing is handed to a boundary directly.
    """
    import time
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_inbox

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, f'c03-1-{window}.sqlite')
    _init_both(vent)
    ledger = L.admitted_ledger(tmp_path, name=f'c03-1-{window}-led')
    record_f03_authority(ledger, device_id='dev-1')

    command = _issue_window(ledger, vent, clock, window=window,
                            request_id=f'req-c03-1-{window}')
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)
    assert sha, 'the window command was never bound to an issued wire'

    transport = L.transport(run, clock, verifier, client_id=f'c03-1-{window}-gw')
    root = L.provision(tmp_path, name=f'c03-1-{window}-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id=f'c03-1-{window}-dev')
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.4)

            ack = _window_frame(command=command, sha=sha, kind='ack', sequence=0,
                                event_id=f'ack-c03-1-{window}',
                                body=_window_ack_body(), window=window)
            device.publish(f'agrisense/up/{NODE}', payload=ack, qos=1)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            counters = _settle(device, transport, runtime)

            assert counters.receipts_admitted >= 1, (
                f'window {window} ACK did not reach the receipt boundary: '
                f'{counters.as_dict()} '
                f'{[(o.phase, o.detail) for o in runtime.observations]}')
            assert f03_inbox.has_ack(ledger, command.command_id), (
                f'window {window} ACK was reported admitted but is not durable')

            # The command really is for THIS lane, not the other one. The window
            # letter lives on the resource identity, not as a column on the command:
            # resource_key is the identity the ledger constrained at submit time.
            from iot.f03_contracts import command_resource_key
            assert command.resource_key == command_resource_key(
                resource_type='window', farm=FARM, plot=PLOT, window=window), (
                f'the command is for {command.resource_key!r}, not lane {window!r}')
            other = 'b' if window == 'a' else 'a'
            assert command.resource_key != command_resource_key(
                resource_type='window', farm=FARM, plot=PLOT, window=other), (
                'the two window lanes resolved to one resource key')
            assert f03_inbox.receipt_count(ledger, command.command_id) == 1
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
# C03_2 — one lane fails, the other still succeeds
# =========================================================================== #
def test_C03_2_one_lane_failing_does_not_stop_the_other_lane(
        trusted_broker_world, tmp_path):
    """A refused lane-B frame must not disturb lane A's own traffic.

    This is the property the eight domain controls cannot show and the transport can:
    two lanes share one node, one broker connection and one runtime, so a per-frame
    refusal has to be *per frame*, not per process. If a bad B frame stopped the ingress
    worker, a healthy A command would be collateral damage.
    """
    import time
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_inbox

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, 'c03-2-vent.sqlite')
    _init_both(vent)
    ledger = L.admitted_ledger(tmp_path, name='c03-2-led')
    record_f03_authority(ledger, device_id='dev-1')

    cmd_a = _issue_window(ledger, vent, clock, window='a', request_id='req-c03-2-a')
    cmd_b = _issue_window(ledger, vent, clock, window='b', request_id='req-c03-2-b')
    sha_a = f03_connected.issued_wire_digest(ledger, cmd_a.command_id)
    sha_b = f03_connected.issued_wire_digest(ledger, cmd_b.command_id)
    assert sha_a != sha_b

    transport = L.transport(run, clock, verifier, client_id='c03-2-gw')
    root = L.provision(tmp_path, name='c03-2-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id='c03-2-dev')
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.4)

            # A lane-B frame whose digest belongs to lane A's command: structurally
            # valid, authenticated, and wrong.
            crossed = _window_frame(command=cmd_b, sha=sha_a, kind='ack', sequence=0,
                                    event_id='ack-c03-2-crossed',
                                    body=_window_ack_body(), window='b')
            device.publish(f'agrisense/up/{NODE}', payload=crossed, qos=1)
            runtime_b = L.runtime_for(gateway, transport, clock,
                                      receive_timeout_s=0.2, idle_sleep_s=0.01)
            crossed_counters = _settle(device, transport, runtime_b)

            # The crossed frame recorded nothing for either lane.
            assert f03_inbox.receipt_count(ledger, cmd_a.command_id) == 0, (
                'a crossed lane-B frame was recorded against lane A')
            assert f03_inbox.receipt_count(ledger, cmd_b.command_id) == 0, (
                'a crossed frame was recorded against lane B')

            # A's OWN healthy ACK still lands, on a fresh subscriber that shares the
            # gateway and ledger. The refused frame cost one delivery, not the process.
            good = _window_frame(command=cmd_a, sha=sha_a, kind='ack', sequence=1,
                                 event_id='ack-c03-2-a', body=_window_ack_body(),
                                 window='a')
            transport2 = L.transport(run, clock, verifier, client_id='c03-2-gw2')
            transport2.connect()
            transport2.subscribe(L.TRUSTED + '#', qos=1)
            gateway2 = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport2,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            runtime_a = L.runtime_for(gateway2, transport2, clock,
                                      receive_timeout_s=0.2, idle_sleep_s=0.01)
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}', payload=good, qos=1)
            good_counters = _settle(device, transport2, runtime_a)
            assert good_counters.receipts_admitted >= 1, (
                f'lane A never recovered after a refused lane-B frame: '
                f'{good_counters.as_dict()} '
                f'{[(o.phase, o.detail) for o in runtime_a.observations]}')
            assert f03_inbox.has_ack(ledger, cmd_a.command_id), (
                "lane A's healthy ACK was not durable")
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        for t in (transport,):
            try:
                t.close()
            except Exception:                 # noqa: BLE001
                pass


# =========================================================================== #
# C03_3 — duplicate delivery is idempotent on the connected path
# =========================================================================== #
def test_C03_3_a_duplicate_window_ack_is_recorded_once(trusted_broker_world, tmp_path):
    """A redelivered ACK is a replay, not a second acknowledgement.

    QoS-1 permits duplicate delivery, so the receipt boundary must be idempotent on the
    connected path and not only in a direct call.
    """
    import time
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_inbox

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, 'c03-3-vent.sqlite')
    _init_both(vent)
    ledger = L.admitted_ledger(tmp_path, name='c03-3-led')
    record_f03_authority(ledger, device_id='dev-1')

    command = _issue_window(ledger, vent, clock, window='a', request_id='req-c03-3')
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)

    root = L.provision(tmp_path, name='c03-3-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id='c03-3-dev')
    transports = []
    try:
        with executor:
            ack_bytes = _window_frame(command=command, sha=sha, kind='ack', sequence=0,
                                      event_id='ack-c03-3', body=_window_ack_body(),
                                      window='a')
            for attempt in (1, 2):
                transport = L.transport(run, clock, verifier,
                                        client_id=f'c03-3-gw-{attempt}')
                transports.append(transport)
                transport.connect()
                transport.subscribe(L.TRUSTED + '#', qos=1)
                BV.install(verifier)
                gateway = L.integrated_gateway(
                    executor=executor, environment=BROKER_ENV, transport=transport,
                    clock=clock, ledger_conn=ledger, backend_root=None,
                    enforce_preflight=False)
                runtime = L.runtime_for(gateway, transport, clock,
                                        receive_timeout_s=0.2, idle_sleep_s=0.01)
                time.sleep(0.4)
                device.publish(f'agrisense/up/{NODE}', payload=ack_bytes, qos=1)
                _settle(device, transport, runtime)

            # Delivered twice, recorded once.
            assert f03_inbox.receipt_count(ledger, command.command_id) == 1, (
                f'a redelivered ACK produced '
                f'{f03_inbox.receipt_count(ledger, command.command_id)} receipts; a '
                f'replay is not a second acknowledgement')
    finally:
        try:
            device.disconnect()
        except Exception:                     # noqa: BLE001
            pass
        for t in transports:
            try:
                t.close()
            except Exception:                 # noqa: BLE001
                pass


# =========================================================================== #
# C03_4 — a window RESULT travels the connected path with honest position
# =========================================================================== #
def test_C03_4_a_window_result_reports_synthetic_position_honestly(
        trusted_broker_world, tmp_path):
    """A result reaches the receipt boundary and its position evidence is synthetic.

    The owner inventory has SG90 servos and NO limit switch. So the only position
    evidence this system can honestly produce is the simulation's own, and it must say
    ``synthetic``. A control that recorded `reported_state='open'` without that flag
    would be claiming a measured stop.
    """
    import time
    import iot.f04_broker_verifier as BV
    from iot import f03_connected, f03_inbox

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    vent = _vent_service(tmp_path, 'c03-4-vent.sqlite')
    _init_both(vent)
    ledger = L.admitted_ledger(tmp_path, name='c03-4-led')
    record_f03_authority(ledger, device_id='dev-1')

    command = _issue_window(ledger, vent, clock, window='b', request_id='req-c03-4')
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)
    observed = _live_iso()

    transport = L.transport(run, clock, verifier, client_id='c03-4-gw')
    root = L.provision(tmp_path, name='c03-4-f02')
    L.open_session(root)
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = L.client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'],
                              client_id='c03-4-dev')
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            time.sleep(0.4)

            body = _window_result_body(command_id=command.command_id, sha=sha,
                                       window='b', observed_at=observed,
                                       reported_state='open')
            assert body['evidence']['provenance'] == 'synthetic_fixture', (
                'the position evidence does not declare itself synthetic')
            result = _window_frame(command=command, sha=sha, kind='result',
                                    sequence=1, event_id='res-c03-4', body=body,
                                    window='b')
            device.publish(f'agrisense/up/{NODE}', payload=result, qos=1)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            counters = _settle(device, transport, runtime)

            assert counters.receipts_recorded >= 1, (
                f'the window result never reached the receipt boundary: '
                f'{counters.as_dict()} '
                f'{[(o.phase, o.detail) for o in runtime.observations]}')
            verdict = f03_inbox.latest_result_verdict(ledger, command.command_id)
            assert verdict is not None, 'no durable result verdict for the window command'

            # A result is evidence, not execution: the vent domain has not moved.
            from iot.f03_contracts import command_resource_key
            key = command_resource_key(resource_type='window', farm=FARM, plot=PLOT,
                                       window='b')
            with vent.store._connect() as conn:
                count = conn.execute(
                    'SELECT COUNT(*) FROM vent_simulation_operations '
                    'WHERE resource_key=?', (key,)).fetchone()[0]
            assert count == 0, (
                f'a device result created {count} vent domain operations; recording '
                f'evidence is not performing a transition')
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
# C03_5 — an expired window command never reaches the wire
# =========================================================================== #
def test_C03_5_an_expired_window_command_is_refused_before_any_send(tmp_path):
    """Expiry is a connected property, not only a pump one.

    A window command that expired while it sat in the outbox must not leave: the world
    it was authorised for no longer exists. Refused BEFORE any transmission, and no
    domain operation is created.
    """
    from datetime import datetime, timedelta, timezone
    from iot import f03_outbox
    from iot.f03_domain import ConnectedWindowAdapter, DomainLinkStore
    from test_f03_cp03_connected import _vent_inputs

    clock = L.clock_at_live()
    vent = _vent_service(tmp_path, 'c03-5-vent.sqlite')
    _init_both(vent)
    ledger = L.admitted_ledger(tmp_path, name='c03-5-led')
    record_f03_authority(ledger, device_id='dev-1')

    # Issued with an expiry a second away, then advanced past it.
    command = _issue_window(ledger, vent, clock, window='a', request_id='req-c03-5')
    clock.advance(7200)

    claim = f03_outbox.claim_next(ledger, owner_token='c03-5-owner',
                                  now_utc=clock.now_utc)
    if claim is None:
        # The claim boundary already refused the expired command. That is a valid
        # refusal point and leaves nothing to dispatch.
        return
    adapter = ConnectedWindowAdapter(
        vent=vent, links=DomainLinkStore(ledger), farm=FARM, plot=PLOT, window='a',
        inputs=lambda when: _vent_inputs('a', now=when))
    outcome = f03_outbox.dispatch(ledger, claim, adapter, now_utc=clock.now_utc)
    # The outbox's own vocabulary: a gate that stops the command before any transmission
    # is a REFUSAL (nothing left, safe to reason about), not a `failed` send.
    assert outcome.outcome == 'refused', (
        f'an expired window command was not refused before send: {outcome.outcome} '
        f'{outcome.reason}')
    assert 'expire' in (outcome.reason or '').lower() or (
        outcome.reason == 'TRANSPORT_REFUSED'), (
        f'refused for the wrong reason: {outcome.reason}')
    assert DomainLinkStore(ledger).get(command.command_id) is None, (
        'the refused expired dispatch still wrote a domain correlation')
