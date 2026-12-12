"""F04 CP03 — G2 continuous runtime controls.

Every network claim here is a real publish against a real plugin-enabled mosquitto. No
mock broker, no synthetic delivery injection on the integrated path.

The runtime is the thing under test. Its job is to be *bounded, observable and honest*:
bounded so it terminates, observable so "nothing happened" is distinguishable from
"everything worked", and honest so a worker failure stops it and surfaces.
"""

from __future__ import annotations

import time

import pytest

from f04_broker_support import client_connect, requires_broker
from f04_test_support import NODE, f02_root, f03_assignment, record_f03_authority, telemetry_frame
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding, ChannelBinding, Registry, SyntheticAdministrator,
)
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_schema import admit_owned
from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping, install
from iot.f04_gateway import Gateway
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_runtime import ContinuousRuntime, RuntimeRefused

TRUSTED = 'f04/trusted/'


def _provision(tmp_path):
    root = f02_root(tmp_path, name='f04-g2')
    create_new(root, environment=BROKER_ENV)
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        registry = Registry(lease, administrator=SyntheticAdministrator())
        registry.create_tenant('t1')
        registry.register_plot('t1', 'farm-1', 'plot-1')
        registry.enroll_node('t1', NODE, 'main')
        registry.register_credential(NODE, 'principal')
        registry.transition_credential(NODE, 1, 'active')
        registry.activate_binding(NODE, Binding(
            channels=(ChannelBinding(
                'temp', 'farm-1', 'plot-1', hardware_inventory_ref='HW-611',
                measurement_type='temperature', native_unit='°C',
                canonical_unit='celsius', method='synthetic', profile_id='profile',
                profile_version='1', verification_status='synthetic',
                telemetry=True),),
            resources=(), heartbeat=True))
        registry.transition_node(NODE, 'active')
    return root


def _session(root):
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(BROKER_ENV, 'principal', 1), 'b1', 's1',
            authorization=SyntheticAdministrator(), new_boot=False)


def _assignment(tmp_path):
    ledger = tmp_path / 'g2-ledger'
    ledger.mkdir(mode=0o700, parents=False, exist_ok=True)
    return admit_owned(f03_assignment(ledger, environment=BROKER_ENV))


def _clock():
    from f04_broker_support import BrokerClock
    return BrokerClock()


def _transport(run, clock, verifier, *, require=True):
    return MqttTransport(
        config=BrokerConfig(
            host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
            certfile=run.gateway_cert, keyfile=run.gateway_key,
            client_id='f04-g2-runtime',
            trusted_prefix=TRUSTED, require_trusted_forwarding=require),
        verifier=verifier, clock=clock)


def _verifier(run, clock):
    return BrokerVerifier(enrollments=[EnrollmentMapping(
        tls_subject='device-one', principal_ref='principal', credential_version=1,
        environment=BROKER_ENV, node_id=NODE, device_id='d1')], clock=clock)


# --------------------------------------------------------------------------- #
# Construction guards
# --------------------------------------------------------------------------- #
def test_G2_a_runtime_without_a_gateway_is_refused():
    """No gateway means no authority. The runtime must not invent one."""
    with pytest.raises(RuntimeRefused) as exc:
        ContinuousRuntime(gateway=None, transport=object(), clock=lambda: None)
    assert 'gateway' in str(exc.value)


def test_G2_b_a_runtime_without_an_application_clock_is_refused():
    """Wall time is not scenario time; a default would silently couple them."""
    with pytest.raises(RuntimeRefused) as exc:
        ContinuousRuntime(gateway=object(), transport=object(), clock=None)
    assert 'application clock' in str(exc.value)


@requires_broker
def test_G2_c_the_runtime_refuses_a_transport_without_broker_origin_identity(
        trusted_broker_world):
    """A2's invariant, enforced at runtime construction rather than trusted to callers."""
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _verifier(run, clock)
    # require_trusted_forwarding False: the transport is permitted to fall back.
    transport = _transport(run, clock, verifier, require=False)
    try:
        with pytest.raises(RuntimeRefused) as exc:
            ContinuousRuntime(gateway=object(), transport=transport, clock=clock)
        assert 'require_trusted_forwarding' in str(exc.value), str(exc.value)
    finally:
        transport.close()


# --------------------------------------------------------------------------- #
# The real loop
# --------------------------------------------------------------------------- #
@requires_broker
def test_G2_d_a_real_telemetry_delivery_is_routed_to_f02_by_the_runtime(
        trusted_broker_world, tmp_path):
    """The runtime pumps a real forwarded delivery into a real F02 executor."""
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _verifier(run, clock)
    root = _provision(tmp_path)
    _session(root)
    assignment = _assignment(tmp_path)

    transport = _transport(run, clock, verifier)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = Gateway(executor=executor, environment=BROKER_ENV,
                              transport=transport, clock=clock,
                              ledger_conn=assignment, backend_root=None,
                              enforce_preflight=False)
            record_f03_authority(assignment, device_id='dev-1')
            transport.connect()
            transport.subscribe(TRUSTED + '#', qos=1)
            install(verifier)

            runtime = ContinuousRuntime(gateway=gateway, transport=transport,
                                        clock=clock, receive_timeout_s=0.2,
                                        idle_sleep_s=0.01)
            device = client_connect(run, device_cert=run.device_certs['d1'],
                                    device_key=run.device_keys['d1'],
                                    client_id='g2-dev')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=telemetry_frame(sequence=0, environment=BROKER_ENV),
                           qos=1)

            counters = runtime.run(max_loops=40)

            assert counters.ingress_delivered >= 1, (
                f'the runtime never received the forwarded delivery: '
                f'{counters.as_dict()}')
            assert counters.ingress_admitted >= 1, (
                f'the delivery reached the runtime but was not admitted: '
                f'{counters.as_dict()}; observations={[o.detail for o in runtime.observations]}')
            assert counters.loops <= 40, 'the loop exceeded its bound'
            # Bounded, and it actually terminated.
            assert runtime.stopped is False or counters.loops > 0
            phases = [o.phase for o in runtime.observations]
            assert 'ingest' in phases, f'no ingest was recorded: {phases}'
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                        # noqa: BLE001
                pass

    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        attempts = lease._conn.execute(
            'SELECT count(*) FROM iot_ingest_attempt').fetchone()[0]
    assert attempts >= 1, (
        'the runtime reported an admission but F02 recorded no ingest attempt')


@requires_broker
def test_G2_e_the_runtime_shuts_down_and_releases_the_broker(trusted_broker_world,
                                                             tmp_path):
    """A closed runtime must leave no live connection behind."""
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _verifier(run, clock)
    root = _provision(tmp_path)
    _session(root)
    assignment = _assignment(tmp_path)
    transport = _transport(run, clock, verifier)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    with executor:
        gateway = Gateway(executor=executor, environment=BROKER_ENV,
                          transport=transport, clock=clock,
                          ledger_conn=assignment, backend_root=None,
                          enforce_preflight=False)
        record_f03_authority(assignment, device_id='dev-1')
        transport.connect()
        transport.subscribe(TRUSTED + '#', qos=1)
        runtime = ContinuousRuntime(gateway=gateway, transport=transport,
                                    clock=clock, receive_timeout_s=0.05,
                                    idle_sleep_s=0.0)
        counters = runtime.run(max_loops=5)
        assert counters.loops == 5, f'the loop did not run its bound: {counters.as_dict()}'
        assert counters.ingress_delivered == 0, 'nothing was published; none expected'
        assert counters.idle_polls >= 5, (
            f'an idle runtime must count its idle polls, otherwise "did nothing" and '
            f'"worked" look identical: {counters.as_dict()}')
        runtime.close()
        runtime.close()          # idempotent
        assert runtime._closed is True


@requires_broker
def test_G2_f_a_worker_failure_stops_the_runtime_and_propagates(
        trusted_broker_world, tmp_path):
    """An unexpected gateway exception must stop the loop, not be logged and ignored."""
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _verifier(run, clock)
    root = _provision(tmp_path)
    _session(root)
    assignment = _assignment(tmp_path)
    transport = _transport(run, clock, verifier)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = Gateway(executor=executor, environment=BROKER_ENV,
                              transport=transport, clock=clock,
                              ledger_conn=assignment, backend_root=None,
                              enforce_preflight=False)
            record_f03_authority(assignment, device_id='dev-1')
            transport.connect()
            transport.subscribe(TRUSTED + '#', qos=1)
            install(verifier)

            def _explode(delivery):
                raise RuntimeError('simulated gateway defect')

            gateway.ingest = _explode           # the worker under test is the loop
            runtime = ContinuousRuntime(gateway=gateway, transport=transport,
                                        clock=clock, receive_timeout_s=0.2,
                                        idle_sleep_s=0.01)
            device = client_connect(run, device_cert=run.device_certs['d1'],
                                    device_key=run.device_keys['d1'],
                                    client_id='g2f-dev')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=telemetry_frame(sequence=0, environment=BROKER_ENV),
                           qos=1)

            from iot.f04_runtime import RuntimeFailed
            with pytest.raises(RuntimeFailed) as exc:
                runtime.run(max_loops=40)
            assert 'simulated gateway defect' in str(exc.value), str(exc.value)
            # The failure was recorded as evidence, not lost.
            failed = [o for o in runtime.observations if o.phase == 'worker_failed']
            assert failed, 'a worker failure must be recorded'
            assert 'RuntimeError' in failed[0].detail['error']
            # And the transport was released by the failure path.
            assert runtime._closed is True
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                        # noqa: BLE001
                pass
