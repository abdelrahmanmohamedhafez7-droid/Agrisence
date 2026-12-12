"""F04 CP03 — G3 main-node simulator controls.

The subject is the honesty of the simulation as much as its function. Four conversions
are explicitly out of bounds for this hardware, and each one has a control that proves
the code refuses it rather than merely documenting the intent.

Real-broker controls drive the node's actual bytes through the actual plugin into a real
F02 executor.
"""

from __future__ import annotations

import json
import time

import pytest

from f04_broker_support import client_connect, requires_broker
from f04_test_support import NODE, f02_root, f03_assignment, record_f03_authority
from iot import f01_contracts as F01
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, ChannelBinding, Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_schema import admit_owned
from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping, install
from iot.f04_gateway import Gateway
from iot.f04_main_node import (
    HardwareState, MainNodeSimulator, NOMINAL, NodeRefused, SUPPORTED_CHANNELS,
    states_from,
)
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_runtime import ContinuousRuntime

TRUSTED = 'f04/trusted/'


# --------------------------------------------------------------------------- #
# Honest hardware semantics — the four forbidden conversions
# --------------------------------------------------------------------------- #
def test_G3_a_mq135_raw_is_never_reported_as_co2_ppm():
    """The MQ-135 is a raw sensor. A ppm figure would need a calibration we lack."""
    with pytest.raises(NodeRefused) as exc:
        MainNodeSimulator.co2_ppm_from_raw(410)
    text = str(exc.value)
    assert 'calibration' in text and 'raw_adc' in text, text

    # And the emitted frame contains raw_adc with no ppm channel anywhere.
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1')
    frame = json.loads(node.telemetry(NOMINAL))
    channels = {r['channel_id'] for r in frame['content']['body']['readings']}
    assert 'raw_adc' in channels
    assert not any('co2' in c or 'ppm' in c for c in channels), (
        f'a CO2/ppm channel appeared in the node frame: {sorted(channels)}')


def test_G3_b_lux_is_never_reported_as_ppfd():
    with pytest.raises(NodeRefused) as exc:
        MainNodeSimulator.ppfd_from_lux(12000.0)
    assert 'spectrum' in str(exc.value) or 'PPFD' in str(exc.value)
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1')
    channels = {r['channel_id']
                for r in json.loads(node.telemetry(NOMINAL))['content']['body']['readings']}
    assert 'illuminance' in channels
    assert 'ppfd' not in channels


def test_G3_c_flow_pulses_are_never_reported_as_delivered_water():
    with pytest.raises(NodeRefused) as exc:
        MainNodeSimulator.litres_from_pulses(100)
    assert 'calibration' in str(exc.value)
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1')
    channels = {r['channel_id']
                for r in json.loads(node.telemetry(NOMINAL))['content']['body']['readings']}
    assert 'flow_pulses' in channels
    assert not any(c in channels for c in ('litres', 'delivered_water', 'volume'))


def test_G3_d_two_float_switches_are_never_a_tank_percentage():
    with pytest.raises(NodeRefused) as exc:
        MainNodeSimulator.tank_percentage(False, False)
    text = str(exc.value)
    assert 'discrete' in text or 'percentage' in text, text
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1')
    readings = {r['channel_id']: r
                for r in json.loads(node.telemetry(NOMINAL))['content']['body']['readings']}
    assert 'float_low' in readings and 'float_high' in readings
    assert 'float_low' not in readings or readings['float_low']['unit'] == 'bool'
    assert not any('tank' in c or 'level_pct' in c for c in readings)


# --------------------------------------------------------------------------- #
# Identity semantics
# --------------------------------------------------------------------------- #
def test_G3_e_a_new_session_continues_the_sequence_but_a_boot_replacement_resets_it():
    """The distinction G6 depends on: reconnect is not a reboot."""
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1')
    assert node.next_sequence('telemetry') == 0
    assert node.next_sequence('telemetry') == 1

    node.new_session(session_id='s2')          # reconnect
    assert node.next_sequence('telemetry') == 2, (
        'a session-preserving reconnect must NOT reset the stream sequence; resetting '
        'it would manufacture a gap and then let a control discover it')
    assert node.boot_id == 'b1'

    node.replace_boot(boot_id='b2', session_id='s3')   # reboot
    assert node.next_sequence('telemetry') == 0, (
        'a boot replacement restarts the device counter, so the sequence restarts')


def test_G3_f_every_emitted_channel_has_a_fixed_unit():
    """A caller cannot relabel a channel to smuggle in a conversion."""
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1')
    frame = json.loads(node.telemetry(NOMINAL))
    seen = set()
    for reading in frame['content']['body']['readings']:
        expected = SUPPORTED_CHANNELS[reading['channel_id']]
        seen.add(reading['channel_id'])
        assert reading['unit'] == expected, (
            f"{reading['channel_id']} was emitted in {reading['unit']!r}, not "
            f"{expected!r}")
    assert seen == set(SUPPORTED_CHANNELS), (
        'the nominal frame must cover every supported channel; a channel omitted '
        'here is a channel whose unit lock is never exercised')

    # The reachable relabel surface is the scenario harness: a scenario supplies
    # readings, and only the *value* may come from the caller. A unit smuggled in
    # alongside the value must be discarded, not carried into the frame.
    smuggled = states_from([
        {'channel_id': name, 'value': 1.0, 'unit': 'ppm' if name == 'raw_adc' else 'PPFD'}
        for name in SUPPORTED_CHANNELS])
    relabelled = json.loads(node.telemetry(smuggled))
    for reading in relabelled['content']['body']['readings']:
        assert reading['unit'] == SUPPORTED_CHANNELS[reading['channel_id']], (
            f"a scenario-supplied unit reached the wire on {reading['channel_id']}: "
            f"{reading['unit']!r}")

    # An unknown channel is not representable: the harness drops it rather than
    # inventing a slot for it, so it can never reach the wire no matter what the
    # scenario asks for. This is a *drop*, not an error, and the assertion is the
    # property that matters -- it must not appear in the emitted frame.
    invented = json.loads(node.telemetry(
        states_from([{'channel_id': 'co2_ppm', 'value': 400.0}])))
    emitted = {r['channel_id'] for r in invented['content']['body']['readings']}
    assert 'co2_ppm' not in emitted, (
        'a scenario invented a channel that does not exist on this board')
    assert emitted <= set(SUPPORTED_CHANNELS)


def test_G3_g_the_emitted_frame_validates_against_the_frozen_f01_contract():
    """The node speaks the real wire format, not an approximate one."""
    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment='simulation')
    frame = node.telemetry(NOMINAL)
    message = F01.validate_message(
        frame, expected_deployment=F01.Deployment('simulation', 'simulation'),
        expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    assert message is not None


# --------------------------------------------------------------------------- #
# Real broker delivery
# --------------------------------------------------------------------------- #
#: ``channel -> (hardware inventory ref, native unit, canonical unit)``. The refs are
#: the *real* ids from ``docs/M3/OWNER_HARDWARE_INVENTORY_V2.json`` -- the registry
#: verifies that file's sha256 and rejects invented refs, so a fabricated inventory
#: cannot be used to widen the grant. The seven soil channels share the one 7-in-1
#: ZTS-3002 (HW-615), and the two floats share the float-switch pair (HW-613).
_INVENTORY = {
    'temperature': ('HW-611', '°C', 'celsius'),
    'humidity': ('HW-611', '%', 'percent'),
    'pressure': ('HW-611', 'hPa', 'hectopascal'),
    'soil_moisture': ('HW-615', '%VWC', 'percent_volumetric'),
    'soil_temperature': ('HW-615', '°C', 'celsius'),
    'soil_ph': ('HW-615', 'pH', 'ph'),
    'soil_ec': ('HW-615', 'mS/cm', 'millisiemens_per_centimetre'),
    'soil_nitrogen': ('HW-615', 'mg/kg', 'milligram_per_kilogram'),
    'soil_phosphorus': ('HW-615', 'mg/kg', 'milligram_per_kilogram'),
    'soil_potassium': ('HW-615', 'mg/kg', 'milligram_per_kilogram'),
    'illuminance': ('HW-616', 'lux', 'lux'),
    'raw_adc': ('HW-614', 'count', 'count'),
    'flow_pulses': ('HW-612', 'count', 'count'),
    'float_low': ('HW-613', 'bool', 'boolean'),
    'float_high': ('HW-613', 'bool', 'boolean'),
}


def _provision(tmp_path):
    root = f02_root(tmp_path, name='f04-g3')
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
        # The binding must grant every channel the node actually reports: ingest
        # refuses a reading whose channel is not currently granted, and that refusal
        # is the point of the grant. Binding one channel and emitting fifteen would
        # make the control pass only by never exercising the grant.
        registry.activate_binding(NODE, Binding(
            channels=tuple(
                ChannelBinding(name, 'farm-1', 'plot-1',
                               hardware_inventory_ref=ref,
                               measurement_type=name, native_unit=unit,
                               canonical_unit=canonical, method='synthetic',
                               profile_id='profile', profile_version='1',
                               verification_status='synthetic', telemetry=True)
                for name, (ref, unit, canonical) in _INVENTORY.items()),
            resources=(), heartbeat=True))
        registry.transition_node(NODE, 'active')
    return root


def _session(root):
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(BROKER_ENV, 'principal', 1), 'b1', 's1',
            authorization=SyntheticAdministrator(), new_boot=False)


def _transport(run, clock, verifier):
    return MqttTransport(
        config=BrokerConfig(
            host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
            certfile=run.gateway_cert, keyfile=run.gateway_key,
            client_id='f04-g3-gw', trusted_prefix=TRUSTED,
            require_trusted_forwarding=True),
        verifier=verifier, clock=clock)


def _clock():
    from f04_broker_support import BrokerClock
    return BrokerClock()


def _verifier(run, clock):
    return BrokerVerifier(enrollments=[EnrollmentMapping(
        tls_subject='device-one', principal_ref='principal', credential_version=1,
        environment=BROKER_ENV, node_id=NODE, device_id='d1')], clock=clock)


@requires_broker
def test_G3_h_a_nominal_node_observation_is_admitted_into_real_f02(
        trusted_broker_world, tmp_path):
    """The node's own bytes, through the real plugin, into a real executor."""
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _verifier(run, clock)
    root = _provision(tmp_path)
    _session(root)
    assignment = _assignment(tmp_path)

    node = MainNodeSimulator(node_id=NODE, boot_id='b1', session_id='s1',
                             environment=BROKER_ENV)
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
                                    client_id='g3-dev')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=node.telemetry(NOMINAL), qos=1)
            counters = runtime.run(max_loops=40)

            assert counters.ingress_delivered >= 1, counters.as_dict()
            assert counters.ingress_admitted >= 1, (
                f'the node observation was not admitted: {counters.as_dict()} '
                f'{[o.detail for o in runtime.observations]}')
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                        # noqa: BLE001
                pass
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        assert lease._conn.execute(
            'SELECT count(*) FROM iot_ingest_attempt').fetchone()[0] >= 1


def _assignment(tmp_path):
    ledger = tmp_path / 'g3-ledger'
    ledger.mkdir(mode=0o700, parents=False, exist_ok=True)
    return admit_owned(f03_assignment(ledger, environment=BROKER_ENV))


@requires_broker
def test_G3_i_a_node_claiming_another_nodes_identity_is_refused(
        trusted_broker_world, tmp_path):
    """device-one's certificate cannot speak for node 'n2'.

    The frame says node_id='n2'; the broker named device-one, whose enrollment is for
    node 'n'. A device that could name any node would make the binding meaningless.
    """
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _verifier(run, clock)
    root = _provision(tmp_path)
    _session(root)
    assignment = _assignment(tmp_path)

    impostor = MainNodeSimulator(node_id='n2', boot_id='b1', session_id='s1',
                                 environment=BROKER_ENV)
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
                                    client_id='g3i-dev')
            time.sleep(0.4)
            device.publish(f'agrisense/up/{NODE}',
                           payload=impostor.telemetry(NOMINAL), qos=1)
            counters = runtime.run(max_loops=40)
            # Delivered, but NOT admitted: the node identity in the frame does not match
            # the enrolled node for the broker-named publisher.
            assert counters.ingress_delivered >= 1, counters.as_dict()
            assert counters.ingress_admitted == 0, (
                f'a node identity claim was admitted: {counters.as_dict()} '
                f'{[o.detail for o in runtime.observations]}')
            refusal = [o.detail for o in runtime.observations
                       if o.phase == 'ingest' and not o.detail.get('admitted')]
            assert refusal, 'the refusal must be recorded with its stage'
    finally:
        if device is not None:
            try:
                device.disconnect()
            except Exception:                        # noqa: BLE001
                pass
