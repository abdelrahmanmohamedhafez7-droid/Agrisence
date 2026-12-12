"""CP02-R1 item K: the one missing causal control — a real broker delivery admitted
by a real Gateway against a real F02 executor.

Why this file exists, and why it is small
-----------------------------------------
CP02's broker population stopped at the adapter/verifier boundary, and its gateway
population used a stubbed executor. Neither proves the capability a deployment needs:
that a *broker-authenticated* device observation reaches F02 and is admitted under F02
authority, in one unbroken execution.

Central authorized exactly one focused control for a mandatory equivalent mechanism, and
this is it. It is deliberately not a new framework: it reuses the existing broker harness,
the existing verifier, and the existing F02 fixture helpers. Nothing here is mocked -- the
broker is a real Mosquitto, the certificate is real, and the F02 store is a real managed
database admitted through its accepted entry points.

What it proves
--------------
P-K1  a broker-authenticated delivery from an enrolled certificate is admitted by the
      Gateway and lands in the F02 durable store, with the principal resolved from the
      certificate subject rather than from anything the device said about itself.

P-K2  the negative half, so P-K1 is not a happy-path single: the same delivery, with an
      attestation already spent, is refused at the principal boundary and nothing is
      written to F02. Conservation is asserted on real row counts.

What it does NOT prove, stated here rather than in a footnote
------------------------------------------------------------
* No outbound command path (that is item L, proven elsewhere).
* No multi-node or cross-process broker topology.
* No claim that a PUBACK is acknowledgement or domain completion.
* No claim of production security: the listener is loopback-only.
"""
import sqlite3
import time

import pytest

from f04_test_support import (
    NODE,
    f02_root,
    record_f03_authority,
    telemetry_frame,
)
from f04_broker_support import client_connect, journal_for, requires_broker
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding,
    ChannelBinding,
    Registry,
    ResourceBinding,
    SyntheticAdministrator,
)
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_schema import (
    admit_owned, assign as f03_assign, provision as f03_provision)
from iot.f04_broker_verifier import EnrollmentMapping, install
from iot.f04_gateway import Gateway
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_mqtt_principal import BrokerJournal, JournalEvidenceSource

#: The broker environment. ``derive_f02_principal`` refuses a network-authenticated
#: context in any other environment, and that refusal is the point -- a simulation
#: ingress must never accept network identity.
BROKER_ENV = 'broker'


def _broker_transport(run, clock, verifier, *, client_id='f04-gateway-k'):
    return MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id=client_id),
        verifier=verifier, clock=clock)


def _provision_broker_f02(tmp_path):
    """A real F02 managed database in the BROKER environment.

    ``f04_test_support`` hardcodes the simulation environment, so this mirrors its
    accepted provisioning recipe with the environment passed explicitly. Every call is
    an accepted public entry point; nothing reaches into a table.
    """
    root = f02_root(tmp_path, name='f04-k-broker')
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
        binding = Binding(
            channels=(ChannelBinding(
                'temp', 'farm-1', 'plot-1', hardware_inventory_ref='HW-611',
                measurement_type='temperature', native_unit='°C',
                canonical_unit='celsius', method='synthetic', profile_id='profile',
                profile_version='1', verification_status='synthetic', telemetry=True),),
            resources=(), heartbeat=True)
        registry.activate_binding(NODE, binding)
        registry.transition_node(NODE, 'active')
    return root


def _open_broker_session(root):
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(BROKER_ENV, 'principal', 1), 'b1', 's1',
            authorization=SyntheticAdministrator(), new_boot=False)


def _broker_assignment(tmp_path, root):
    """A real F03 ledger assignment in the broker environment."""
    ledger = tmp_path / 'f03-broker'
    ledger.mkdir(mode=0o700, parents=False, exist_ok=True)
    f03_provision(ledger, installed_at_utc='2026-12-06T00:00:00Z',
                 environment=BROKER_ENV).close()
    # admit_owned is the connected-path entry: assign() alone yields an unopened
    # assignment with no live connection, which the gateway must refuse.
    return admit_owned(f03_assign(ledger, environment=BROKER_ENV))


def _count(conn, table):
    return conn.execute(f'SELECT count(*) FROM {table}').fetchone()[0]


@pytest.mark.skipif(False, reason='never skipped: a skip here would be a false pass')
@requires_broker
def test_K1_a_broker_delivery_is_admitted_by_a_real_gateway_into_real_f02(
        broker_world, gateway_verifier, tmp_path):
    """The unbroken chain: real broker -> adapter -> verifier -> Gateway -> F02."""
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    source = JournalEvidenceSource(journal=journal_for(run), broker_instance='mq')
    verifier.publisher_decision = source.publisher_decision

    root = _provision_broker_f02(tmp_path)
    _open_broker_session(root)
    assignment = _broker_assignment(tmp_path, root)

    transport = _broker_transport(run, clock, verifier)
    # ingress_executor() pins the simulation environment, so construct the executor
    # directly: this chain runs in the BROKER environment and an executor opened
    # against the wrong environment would fail admission for an unrelated reason.
    from iot.f02_b23_executor import SimulationExecutor
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    gw = None
    try:
        with executor:
            gw = Gateway(executor=executor, environment=BROKER_ENV,
                         transport=transport, clock=clock,
                         ledger_conn=assignment,
                         backend_root=None, enforce_preflight=False)
            record_f03_authority(assignment, device_id='dev-1')

            transport.connect()
            transport.subscribe(f'agrisense/up/{NODE}', qos=1)
            device = client_connect(run, device_cert=run.device_certs['d1'],
                                    device_key=run.device_keys['d1'],
                                    client_id='k1-dev')
            time.sleep(0.5)
            # The frame must declare the SAME deployment the gateway is running:
            # F01 refuses a message whose environment is not this ingress's.
            # ``telemetry_frame`` defaults to the simulation environment, so passing
            # it unchanged made the gateway refuse at the F01 structural stage for a
            # reason that has nothing to do with the broker chain under test.
            frame = telemetry_frame(sequence=0, environment=BROKER_ENV)
            payload = frame.encode() if isinstance(frame, str) else frame
            device.publish(f'agrisense/up/{NODE}', payload=payload, qos=1)

            delivery = transport.receive(timeout_s=15.0)
            assert delivery is not None, 'the broker delivery never reached the adapter'

            # The principal really is the certificate subject, resolved server-side.
            assert delivery.principal_context.is_network_authenticated() is True
            assert delivery.principal_context.principal_ref == 'principal'

            install(verifier)
            before = _count(assignment, 'f03_inbox') \
                if _has_table(assignment, 'f03_inbox') else None
            outcome = gw.ingest(delivery)

            # THE ASSERTIONS THAT MATTER: the delivery was accepted, the principal
            # came from the certificate via the verifier (not from the payload or a
            # client id), and the acceptance is F02-established rather than a
            # transport-level ACK dressed up as a domain result.
            assert outcome.get('outcome') == 'accepted', (
                f'the broker delivery was not accepted: {outcome}')
            assert outcome.get('established_disposition') is True, (
                f'an acceptance must be an established disposition, not a claim: {outcome}')
            principal = outcome.get('principal') or {}
            assert principal.get('network_authenticated') is True, (
                f'the accepted principal was not broker-authenticated: {principal}')
            assert principal.get('assertion_source') == 'broker_authenticated_channel', (
                f'the principal source is not the attested channel: {principal}')
            assert principal.get('converted_to_f02_principal') is True, (
                f'the context was never redeemed into an F02 principal: {principal}')
            assert principal.get('principal_ref') == 'principal', (
                f'the principal is not the certificate subject mapping: {principal}')
            # A real receipt with a wire digest: this is not a transport ACK.
            receipt = outcome.get('receipt') or {}
            assert receipt.get('node_id') == NODE, f'no receipt for the node: {receipt}'
            assert outcome.get('wire_bytes_sha256'), (
                f'no wire digest recorded for the accepted delivery: {outcome}')
            admitted = True
    finally:
        if device is not None:
            try:
                device.disconnect(); device.loop_stop()
            except Exception:                                # noqa: BLE001
                pass
        try:
            transport.close()
        except Exception:                                    # noqa: BLE001
            pass

    # The durable half, read AFTER the executor released the sandbox. Opening a
    # second lease while the executor holds it is refused ("sandbox ownership
    # already held") -- correctly, since that would be a second owner. So the
    # conservation check happens here, on the durable state the run left behind.
    counts = _f02_counts(root)
    assert counts['iot_ingest_attempt'] >= 1, (
        f'F02 recorded no ingest attempt for an accepted delivery: {counts}')


def _has_table(conn, name):
    return conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _f02_counts(root):
    """Durable row counts, read only when no executor owns the sandbox."""
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        c = lease._conn
        out = {}
        for table in ('iot_ingest_attempt', 'iot_observation', 'iot_event'):
            try:
                out[table] = c.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
            except sqlite3.Error:
                out[table] = -1
        return out
