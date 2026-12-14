"""F04 CP03 — C01: real runtime message routing.

Central's finding: ``MqttTransport._convert_trusted`` labelled every forwarded uplink
``'telemetry'``, and ``ContinuousRuntime._pump_ingress`` called ``receive()`` without a
kind. The runtime's routing was correct; the kind it routed on was not. G7p_2 proved
the *component* (delivery -> ``admit_receipt``) but not the *normal runtime path*.

These controls prove the normal path. A real device publishes on its own certificate;
the frame travels broker -> trusted forwarding plugin -> ``MqttTransport`` ->
``ContinuousRuntime`` -> the gateway's own consumer -> durable state. Nothing here
replaces a delivery kind by hand, calls a boundary directly, or patches a classifier.

The four kinds are exercised separately because they land in two different durable
owners: ``telemetry``/``heartbeat`` through F02 ingest, ``ack``/``result`` through the
F03 connected receipt boundary. A single misclassification would move a frame across
that line, which is the defect this gate closes.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot.f01_contracts import PROTOCOL_VERSION_V3
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_managed_database import ManagedSimulation
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_main_node import MainNodeSimulator, NOMINAL

import hashlib


# --------------------------------------------------------------------------- #
# Environment
# --------------------------------------------------------------------------- #
def _issue_after_authority(ledger, service, request_id, clock):
    """Issue through the accepted F03 boundary, after moving the broker clock forward.

    ``clock_at_live`` truncates to the second, but the pump domain stamps its
    authority with the real (sub-second) instant. The F03 ledger keeps a durable
    trusted-time high-water mark and refuses to move backwards, so claiming before the
    clock catches up is REFUSED -- correctly. Advancing a few seconds here is not a
    fabrication: the durable record really was written by the time the claim happens.
    """
    from test_f04_pump_connected import _issue
    clock.advance(5)
    return _issue(ledger, service, request_id)


def _settle(device, transport, runtime, *, seconds=0.45, loops=60):
    """Publish (already done by the caller), then drain the real broker path.

    ``run`` is bounded and a runtime closes when it finishes, so callers pump once per
    published frame rather than re-entering a closed runtime.
    """
    time.sleep(seconds)
    return runtime.run(max_loops=loops)


def _v3_result_frame(*, command_id, command_sha256, sequence, event, now):
    """A structurally valid F01 v3 pump result frame.

    The v3 result body is not ``{command_id, sha, state}``: it carries the resource,
    an outcome, an observation instant, a ``result_kind``, and -- for a completed pump
    run -- pump STATE evidence rather than volume. Hand-writing the shape is how the
    first attempt produced ``result body: missing or unknown fields``; this mirrors the
    accepted shape used by the F03 connected suite.
    """
    import rfc8785
    from iot.f03_contracts import command_resource_key
    from iot.f01_contracts import PROTOCOL_VERSION_V3
    key = command_resource_key(resource_type='pump', farm='farm-1', plot='plot-1')
    content = {
        'protocol_version': PROTOCOL_VERSION_V3, 'mode': 'simulation',
        'environment': BROKER_ENV, 'node_id': NODE, 'boot_id': 'b1',
        'direction': 'up', 'stream': 'result', 'sequence': sequence,
        'event_id': event, 'kind': 'result', 'binding_revision': 1,
        'sent_at': now,
        'body': {
            'command_id': command_id, 'command_sha256': command_sha256,
            'resource_type': 'pump', 'resource_key': key,
            'outcome': 'completed', 'observed_at': now,
            'result_kind': 'pump_run',
            'evidence': {'source': 'dev-1', 'quality': 'ok',
                         'reported_state': 'running',
                         'evidence_timestamp': now,
                         'provenance': 'synthetic_fixture', 'synthetic': True},
        },
    }
    wrapper = {'session_id': 's1', 'content': content,
               'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(wrapper, separators=(',', ':')).encode('utf-8')


def _one_frame(run, clock, verifier, gateway, device, payload):
    """Publish one frame and drain it on a transport+runtime pair that owns the close."""
    transport = L.transport(run, clock, verifier, client_id=f'c01-{time.time_ns()}')
    transport.connect()
    transport.subscribe(L.TRUSTED + '#', qos=1)
    runtime = L.runtime_for(gateway, transport, clock,
                            receive_timeout_s=0.2, idle_sleep_s=0.01)
    time.sleep(0.4)
    device.publish(f'agrisense/up/{NODE}', payload=payload, qos=1)
    return _settle(device, transport, runtime)


def _device(run, client_id, which='d1'):
    certs = {'d1': ('device-one', 'd1'), 'd2': ('device-two', 'd2')}
    subject, key = certs[which]
    return L.client_connect(run, device_cert=run.device_certs[key],
                            device_key=run.device_keys[key], client_id=client_id)


# =========================================================================== #
# C01_1 — the classifier itself: kind comes from the validated message
# =========================================================================== #
def test_C01_1_the_transport_classifies_a_forwarded_frame_from_its_validated_kind(
        trusted_broker_world, tmp_path):
    """A heartbeat is delivered as a heartbeat, not as the old 'telemetry' default.

    This is the defect in one assertion: before the fix every forwarded uplink arrived
    with ``delivery_kind == 'telemetry'``.
    """
    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='c01-1')
    L.open_session(root)

    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    transport = L.transport(run, clock, verifier, client_id='c01-1-gw')
    import iot.f04_broker_verifier as BV
    BV.install(verifier)
    device = _device(run, 'c01-1-dev')
    try:
        transport.connect()
        transport.subscribe(L.TRUSTED + '#', qos=1)
        time.sleep(0.4)
        device.publish(f'agrisense/up/{NODE}', payload=node.heartbeat(), qos=1)

        delivery = None
        for _ in range(60):
            delivery = transport.receive(timeout_s=0.2)
            if delivery is not None:
                break
        assert delivery is not None, 'the heartbeat never reached the transport'
        assert delivery.delivery_kind == 'heartbeat', (
            f'the transport classified a heartbeat as {delivery.delivery_kind!r}; this '
            f'is the default-labelling defect C01 closes')
    finally:
        device.disconnect()
        try:
            transport.close()
        except Exception:
            pass


# =========================================================================== #
# C01_2 — telemetry and heartbeat reach durable F02 through the normal runtime
# =========================================================================== #
def test_C01_2_telemetry_and_heartbeat_are_ingested_by_the_unmodified_runtime(
        trusted_broker_world, tmp_path):
    """Both ingest kinds route to F02 with no manual delivery-kind intervention."""
    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='c01-2')
    L.open_session(root)

    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
    transport = L.transport(run, clock, verifier, client_id='c01-2-gw')
    import iot.f04_broker_verifier as BV
    BV.install(verifier)
    device = _device(run, 'c01-2-dev')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=L.admitted_ledger(tmp_path, name='c01-2-led'),
                backend_root=None, enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)

            # A bounded run OWNS and closes the transport it drains. So each frame
            # gets its own transport + runtime over the SAME gateway and durable
            # store. That also proves the routing is not instance-local state.
            c1 = _one_frame(run, clock, verifier, gateway, device,
                            node.heartbeat())
            c2 = _one_frame(run, clock, verifier, gateway, device,
                            node.telemetry(NOMINAL))
            assert c1.ingress_delivered >= 1, c1.as_dict()

        # Each bounded run owns its own counters, so the two are summed rather than
        # read off the second one. (Reading only c2 was my first error here.)
        delivered = c1.ingress_delivered + c2.ingress_delivered
        admitted = c1.ingress_admitted + c2.ingress_admitted
        refused = c1.ingress_refused + c2.ingress_refused
        assert delivered >= 2, (c1.as_dict(), c2.as_dict())
        assert admitted >= 2, (
            f'frames were delivered but not admitted; the runtime misrouted them: '
            f'{c1.as_dict()} / {c2.as_dict()}')
        assert refused == 0, (
            f'the unmodified runtime refused a legitimate frame: '
            f'{c1.as_dict()} / {c2.as_dict()}')
    finally:
        device.disconnect()
        try:
            transport.close()
        except Exception:
            pass

    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        streams = {r[0] for r in lease._conn.execute(
            'SELECT stream FROM iot_event').fetchall()}
    assert {'telemetry', 'heartbeat'} <= streams, (
        f'durable F02 does not show both ingest streams: {streams}')


# =========================================================================== #
# C01_3 — an ACK is routed to the receipt boundary, not to ingest
# =========================================================================== #
def test_C01_3_an_ack_reaches_the_receipt_boundary_through_the_normal_runtime(
        trusted_broker_world, tmp_path):
    """The load-bearing control: a real ACK, consumed by ``ContinuousRuntime``.

    Nothing here calls ``admit_receipt``. The runtime decides, from the transport's
    corrected classification, that this frame belongs to the receipt boundary.
    """
    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='c01-3')
    L.open_session(root)

    ledger = L.admitted_ledger(tmp_path, name='c01-3-led')
    from test_f04_pump_connected import _pump_service
    service = _pump_service(tmp_path, 'c01-3.sqlite')
    record_f03_authority(ledger, device_id='dev-1')
    _authority, issued = _issue_after_authority(ledger, service, 'req-c01-3', clock)
    command = issued.command

    from iot import f03_connected
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)
    assert sha is not None

    transport = L.transport(run, clock, verifier, client_id='c01-3-gw')
    import iot.f04_broker_verifier as BV
    BV.install(verifier)
    device = _device(run, 'c01-3-dev')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)

            raw = L.receipt_frame(kind='ack', command_id=command.command_id,
                                  command_sha256=sha, status='received',
                                  sequence=0, event='ack-c01-3')
            device.publish(f'agrisense/up/{NODE}', payload=raw, qos=1)
            counters = _settle(device, transport, runtime)

        assert counters.ingress_delivered >= 1, counters.as_dict()
        # It must have been handled as a receipt, not counted as an ingest of
        # 'telemetry' -- which is exactly what the old default produced.
        assert counters.receipts_admitted >= 1, (
            f'an ACK was not routed to the receipt boundary; counters: '
            f'{counters.as_dict()}')
        assert counters.ingress_admitted == 0, (
            f'the ACK was ingested as telemetry instead of routed as a receipt: '
            f'{counters.as_dict()}')
    finally:
        device.disconnect()
        try:
            transport.close()
        except Exception:
            pass

    assert ledger.execute(
        'SELECT count(*) FROM f03_operation_inbox WHERE command_id=?',
        (command.command_id,)).fetchone()[0], (
        'the runtime reported handling the ACK but no inbox row exists')


# =========================================================================== #
# C01_4 — a result is routed to the receipt boundary too
# =========================================================================== #
def test_C01_4_a_result_reaches_the_receipt_boundary_through_the_normal_runtime(
        trusted_broker_world, tmp_path):
    """A result is a different kind and must route the same way, not as telemetry."""
    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='c01-4')
    L.open_session(root)

    ledger = L.admitted_ledger(tmp_path, name='c01-4-led')
    from test_f04_pump_connected import _pump_service
    service = _pump_service(tmp_path, 'c01-4.sqlite')
    record_f03_authority(ledger, device_id='dev-1')
    _authority, issued = _issue_after_authority(ledger, service, 'req-c01-4', clock)
    command = issued.command
    from iot import f03_connected
    sha = f03_connected.issued_wire_digest(ledger, command.command_id)

    transport = L.transport(run, clock, verifier, client_id='c01-4-gw')
    import iot.f04_broker_verifier as BV
    BV.install(verifier)
    device = _device(run, 'c01-4-dev')
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)

            raw = _v3_result_frame(command_id=command.command_id,
                                   command_sha256=sha, sequence=1,
                                   event='res-c01-4', now=clock.now_utc)
            device.publish(f'agrisense/up/{NODE}', payload=raw, qos=1)
            counters = _settle(device, transport, runtime)

        assert counters.ingress_delivered >= 1, counters.as_dict()
        assert counters.receipts_admitted >= 1, (
            f'a result was not routed to the receipt boundary: {counters.as_dict()}')
        assert counters.ingress_admitted == 0, (
            f'the result was ingested as telemetry: {counters.as_dict()}')
    finally:
        device.disconnect()
        try:
            transport.close()
        except Exception:
            pass


# =========================================================================== #
# C01_5 — a mislabelled or unvalidatable frame is refused, never defaulted
# =========================================================================== #
def test_C01_5_an_unclassifiable_forwarded_frame_is_refused_not_defaulted(
        trusted_broker_world, tmp_path):
    """Absence of a valid classification must not become 'telemetry'.

    A structurally invalid payload has no application kind. The transport must refuse
    it rather than letting the old default silently call it telemetry.
    """
    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    transport = L.transport(run, clock, verifier, client_id='c01-5-gw')
    import iot.f04_broker_verifier as BV
    BV.install(verifier)
    device = _device(run, 'c01-5-dev')
    try:
        transport.connect()
        transport.subscribe(L.TRUSTED + '#', qos=1)
        time.sleep(0.4)
        # Structurally valid JSON, but not an F01 v3 message.
        device.publish(f'agrisense/up/{NODE}',
                       payload=json.dumps({'not': 'a frame'}).encode(), qos=1)
        refused = False
        for _ in range(40):
            try:
                delivery = transport.receive(timeout_s=0.2)
            except Exception:
                refused = True
                break
            if delivery is not None:
                # If it was delivered at all it must not carry the telemetry default.
                assert delivery.delivery_kind != 'telemetry', (
                    'an unclassifiable payload was defaulted to telemetry')
        assert refused, (
            'an unclassifiable forwarded payload was accepted without a refusal')
    finally:
        device.disconnect()
        try:
            transport.close()
        except Exception:
            pass


# =========================================================================== #
# C01_6 — a frame claiming another node is refused
# =========================================================================== #
def test_C01_6_a_frame_claiming_another_node_is_refused_by_the_gateway_not_admitted(
        trusted_broker_world, tmp_path):
    """device-one's certificate must not be able to speak for node 'n2'.

    The frame says ``node_id='n2'``; the broker named device-one, whose enrollment is
    for node 'n'. A device that could name any node would make the binding meaningless.

    WHERE this is refused matters, and an earlier version of this control got it wrong
    twice. First it asked the *transport* to raise -- but a raising transport kills the
    ingress worker and stops the runtime, so one impostor would deny service to every
    honest node. Then it degenerated into ``assert refused or True``, which cannot fail
    and proved nothing.

    The accepted design is that identity is the gateway's rule: it returns a recorded
    refusal with a stage, and the durable ingress stays untouched. This control asserts
    exactly that, so it fails if the frame is admitted, and it fails if the runtime
    dies instead of refusing.
    """
    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    root = L.provision(tmp_path, name='c01-6')
    L.open_session(root)
    ledger = L.admitted_ledger(tmp_path, name='c01-6-led')
    record_f03_authority(ledger, device_id='dev-1')

    transport = L.transport(run, clock, verifier, client_id='c01-6-gw')
    import iot.f04_broker_verifier as BV
    BV.install(verifier)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=None,
                enforce_preflight=False)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            device = _device(run, 'c01-6-dev')
            time.sleep(0.4)

            # A frame that claims node 'n2' while the broker named device-one ('n').
            impostor = MainNodeSimulator(node_id='n2', boot_id='b1', session_id='s1',
                                         environment=BROKER_ENV)
            device.publish(f'agrisense/up/{NODE}', payload=impostor.heartbeat(), qos=1)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            counters = _settle(device, transport, runtime)

            # The runtime must survive: it refused a frame, it did not fail a worker.
            assert counters.ingress_admitted == 0, (
                f'a frame speaking for another node was admitted: {counters.as_dict()} '
                f'{[o.detail for o in runtime.observations]}')
            refusals = [o.detail for o in runtime.observations
                        if o.phase in ('ingest', 'route') and not o.detail.get('admitted')]
            assert refusals, (
                'the frame was neither admitted nor recorded as refused: '
                f'{[(o.phase, o.detail) for o in runtime.observations]}')
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                 # noqa: BLE001
                pass


# --------------------------------------------------------------------------- #
# C01_7 — the mandated startup preflight runs on the SAME path as the routing
# --------------------------------------------------------------------------- #
def test_C01_7_the_normal_path_runs_the_mandated_startup_preflight(
        trusted_broker_world, tmp_path, monkeypatch):
    """C01 acceptance names the preflight as mandatory, not as an optional seam.

    C01_2..C01_6 pass ``enforce_preflight=False`` to keep their fixtures small. That
    seam is a *development* affordance and must not be how the integrated path is
    actually started. This control starts the same runtime from the canonical backend
    root with preflight ON and then proves routing still works end to end, so the
    preflight is exercised by the code that routes rather than asserted beside it.

    The negative half proves the gate is live: a preflight that cannot resolve the
    root refuses startup instead of quietly degrading into an opt-out.
    """
    import iot.f04_broker_verifier as BV
    from iot.f04_gateway import StartupRefused

    root = Path(__file__).resolve().parents[1]
    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)

    # Preflight requires the process cwd to BE the backend root, because profile
    # names resolve against cwd.
    monkeypatch.chdir(root)

    # Negative: a root that is not the canonical backend must refuse startup. The
    # preflight checks the root's own contents, so an empty directory is refused
    # before a single message is handled.
    transport = L.transport(run, clock, verifier, client_id='c01-7-neg')
    try:
        missing = tmp_path / 'not-a-backend-root'
        missing.mkdir(exist_ok=True)
        raised = False
        try:
            L.integrated_gateway(executor=None, environment=BROKER_ENV,
                                 transport=transport, clock=clock,
                                 ledger_conn=None, backend_root=missing,
                                 enforce_preflight=True)
        except StartupRefused as exc:
            raised = True
            assert 'backend_root' in str(exc), (
                f'refused for the wrong reason: {exc}')
        assert raised, 'the startup preflight did not run on the integrated path'
    finally:
        try:
            transport.close()
        except Exception:                     # noqa: BLE001
            pass

    # Positive: full preflight, then real device -> broker -> plugin -> transport
    # -> runtime -> gateway -> durable, with no seam and no manual kind.
    device_root = L.provision(tmp_path, name='c01-7')
    L.open_session(device_root)
    ledger = L.admitted_ledger(tmp_path, name='c01-7-led')
    record_f03_authority(ledger, device_id='dev-1')
    transport = L.transport(run, clock, verifier, client_id='c01-7-gw')
    executor = SimulationExecutor(device_root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = L.integrated_gateway(
                executor=executor, environment=BROKER_ENV, transport=transport,
                clock=clock, ledger_conn=ledger, backend_root=root,
                enforce_preflight=True)
            transport.connect()
            transport.subscribe(L.TRUSTED + '#', qos=1)
            BV.install(verifier)
            device = _device(run, 'c01-7-dev')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=_node().telemetry(NOMINAL), qos=1)
            runtime = L.runtime_for(gateway, transport, clock,
                                    receive_timeout_s=0.2, idle_sleep_s=0.01)
            counters = _settle(device, transport, runtime)
            assert counters.ingress_admitted >= 1, (
                f'a preflighted runtime did not admit a legitimate frame: '
                f'{counters.as_dict()}')
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                 # noqa: BLE001
                pass


def _node():
    return MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)


def test_sc05_real_trusted_uplink_rejects_valid_down_command(trusted_broker_world, tmp_path):
    """An authenticated device cannot send an F01-valid down command as uplink."""
    import rfc8785
    from iot import f01_contracts as F01
    from iot.f04_mqtt_adapter import MqttTransportRefused
    from test_f04_pump_connected import _issue, _pump_service
    import iot.f04_broker_verifier as BV

    run = trusted_broker_world['run']
    clock = L.clock_at_live()
    verifier = L.verifier_for(run, clock)
    BV.install(verifier)
    ledger = L.admitted_ledger(tmp_path, name='sc05-direction-ledger')
    record_f03_authority(ledger, device_id='dev-1')
    service = _pump_service(tmp_path, 'sc05-direction.sqlite')
    clock.advance(5)
    _, issued = _issue(ledger, service, 'sc05-direction')
    row = ledger.execute('SELECT wire_payload, wire_sha256, wire_session_id '
                         'FROM f03_command_ledger WHERE command_id=?',
                         (issued.command.command_id,)).fetchone()
    raw = rfc8785.dumps({'content': json.loads(bytes(row[0])),
                         'sha256': row[1], 'session_id': row[2]})
    message = F01.validate_message(raw, expected_deployment=F01.Deployment('simulation', BROKER_ENV),
                                   expected_protocol_version=PROTOCOL_VERSION_V3)
    assert message.kind == 'command' and message.direction == 'down'
    transport = L.transport(run, clock, verifier, client_id='sc05-direction-gw')
    device = _device(run, 'sc05-direction-device')
    try:
        transport.connect()
        transport.subscribe(L.TRUSTED + '#', qos=1)
        time.sleep(0.4)
        result = device.publish(f'agrisense/up/{NODE}', payload=raw, qos=1)
        result.wait_for_publish(timeout=5)
        assert result.is_published()
        refused = None
        for _ in range(40):
            try:
                delivery = transport.receive(timeout_s=0.2)
            except MqttTransportRefused as exc:
                refused = exc
                break
            assert delivery is None, f'wrong-direction frame was delivered: {delivery}'
        assert refused is not None, 'no forwarded message was observed/refused'
        assert "direction 'down'" in str(refused), str(refused)
    finally:
        device.disconnect()
        transport.close()
