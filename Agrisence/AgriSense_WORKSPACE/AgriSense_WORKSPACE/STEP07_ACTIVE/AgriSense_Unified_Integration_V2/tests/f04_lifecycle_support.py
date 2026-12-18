"""Shared harness for the CP03 end-to-end lifecycle tests (G3-G6).

Extracted from ``test_f04_main_node.py`` when G4 needed the same real-broker setup.
The extraction is deliberate: three copies of "provision a 15-channel node, open a
session, build a trusted transport" is three chances for them to drift, and a drifted
harness makes two gates incomparable while both look green.

Nothing here asserts anything. It builds real objects; the controls do the claiming.
"""

from __future__ import annotations

import hashlib
import json
import time

from f04_broker_support import BrokerClock, client_connect, requires_broker  # noqa: F401
from f04_test_support import NODE, f02_root, f03_assignment, record_f03_authority  # noqa: F401
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, ChannelBinding, Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping, install  # noqa: F401
from iot.f03_schema import admit_owned
from iot.f04_gateway import Gateway
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_principal import BROKER_ENVIRONMENT as BROKER_ENV
from iot.f04_runtime import ContinuousRuntime

TRUSTED = 'f04/trusted/'

#: ``channel -> (hardware inventory ref, native unit, canonical unit)``. The refs are
#: the *real* ids from ``docs/M3/OWNER_HARDWARE_INVENTORY_V2.json`` -- the registry
#: verifies that file's sha256 and rejects invented refs, so a fabricated inventory
#: cannot be used to widen the grant. The seven soil channels share the one 7-in-1
#: ZTS-3002 (HW-615), and the two floats share the float-switch pair (HW-613).
INVENTORY = {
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


def binding(node=NODE, *, channels=None):
    """The exact binding ``provision`` activates, rebuilt on demand.

    GC-S16: a *renewal* must present the same binding again so that the registry advances
    its binding revision without silently widening or narrowing the grant. Rebuilding it
    here (rather than keeping a mutable object) means a renewal cannot carry a grant that
    was never provisioned.
    """
    granted = INVENTORY if channels is None else {k: INVENTORY[k] for k in channels}
    return Binding(
        channels=tuple(
            ChannelBinding(name, 'farm-1', 'plot-1',
                           hardware_inventory_ref=ref,
                           measurement_type=name, native_unit=unit,
                           canonical_unit=canonical, method='synthetic',
                           profile_id='profile', profile_version='1',
                           verification_status='synthetic', telemetry=True)
            for name, (ref, unit, canonical) in granted.items()),
        resources=(), heartbeat=True)


def provision(tmp_path, *, name='f04-g3', node=NODE, channels=None,
              environment=BROKER_ENV):
    """Provision a real F02 store whose binding grants every emitted channel.

    Binding a subset would make an admission control pass only by never exercising
    the grant for the channels it omitted.
    """
    root = f02_root(tmp_path, name=name)
    create_new(root, environment=environment)
    with ManagedSimulation(root, environment=environment) as lease:
        lease.install_registry_extension()
        lease.install_b23_boundary()
        registry = Registry(lease, administrator=SyntheticAdministrator())
        registry.create_tenant('t1')
        registry.register_plot('t1', 'farm-1', 'plot-1')
        registry.enroll_node('t1', node, 'main')
        registry.register_credential(node, 'principal')
        registry.transition_credential(node, 1, 'active')
        registry.activate_binding(node, binding(node, channels=channels))
        registry.transition_node(node, 'active')
    return root


def renew_binding(root, *, boot='b2', session='s2', node=NODE, channels=None,
                  principal='principal', version=1):
    """Advance F02 to a new binding revision and open a new boot/session, no SQL.

    GC-S16 §2. This is the *real* F02 lifecycle for a superseding binding: the registry
    activates the next binding revision (which invalidates every live session for the
    node, because a session is pinned to the revision it was opened under) and a new boot
    opens a session pinned to that revision. The supported way to obtain a delivery
    authority that is *at* a later revision -- as opposed to the S15 control, which
    advanced F03 and G01 while the F02 session stayed pinned at revision 1.
    """
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        registry = Registry(lease, administrator=SyntheticAdministrator())
        revision = registry.activate_binding(node, binding(node, channels=channels))
        Sessions(registry).start_boot(
            SyntheticPrincipal(BROKER_ENV, principal, version), boot, session,
            authorization=SyntheticAdministrator(), new_boot=True)
    return revision


def admitted_ledger(tmp_path, *, name='g4-ledger', environment=BROKER_ENV):
    """Open the durable F03 ledger as a live owned handle.

    ``f03_assignment`` alone yields an *unopened* assignment: a durable F03 row that
    is not yet a live handle. ``admit_owned`` is the connected-path entry that turns it
    into one. Passing the bare assignment to ``Gateway`` produces an
    ``AttributeError: 'LedgerAssignment' object has no attribute 'in_transaction'``
    from deep inside ``f03_ledger.transaction``, which looks like a gateway bug and is
    really a harness bug -- the ledger was never opened.
    """
    ledger = tmp_path / name
    ledger.mkdir(mode=0o700, parents=False, exist_ok=True)
    return admit_owned(f03_assignment(ledger, environment=environment))


def open_session(root, *, boot='b1', session='s1', node=NODE,
                 environment=BROKER_ENV):
    """Open the F02 session the node's frames will claim."""
    with ManagedSimulation(root, environment=environment) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(environment, 'principal', 1), boot, session,
            authorization=SyntheticAdministrator(), new_boot=False)


def session_state(root):
    """Read the durable session state, for controls that must not trust the node.

    The registry extension is installed ONCE, at provisioning. Re-installing it on a
    reader lease raises ``SchemaError: extension already exists or is partial`` -- the
    extension is durable state, not per-connection setup.
    """
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        row = lease._conn.execute(
            'SELECT state, boot_id, session_id FROM iot_session '
            'WHERE mode=? AND environment=? AND node_id=?',
            ('simulation', BROKER_ENV, NODE)).fetchall()
        return [tuple(r) for r in row]


def durable_counts(root, *, tables=None):
    """Read durable F02 counts through a second lease, after the executor released.

    Reading while the owner still holds the store would be a different claim: the
    counts have to be visible to another process, not merely in the writer's memory.

    No extension is installed here. ``iot_ingest_attempt`` and friends are created by
    the provisioning lease and persist; calling ``install_registry_extension`` again
    from a reader raises ``SchemaError: extension already exists or is partial``.
    """
    wanted = tables or ('iot_ingest_attempt', 'iot_observation', 'iot_event')
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        return {t: lease._conn.execute(f'SELECT count(*) FROM {t}').fetchone()[0]
                for t in wanted}


def transport(run, clock, verifier, *, client_id='f04-gw'):
    """The real trusted MQTT transport, requiring broker-origin publisher identity."""
    return MqttTransport(
        config=BrokerConfig(
            host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
            certfile=run.gateway_cert, keyfile=run.gateway_key,
            client_id=client_id, trusted_prefix=TRUSTED,
            require_trusted_forwarding=True),
        verifier=verifier, clock=clock)


def clock():
    return BrokerClock()


def clock_at_live():
    """A movable broker clock anchored at the real current time.

    The pump domain timestamps operations on the real clock, while the F03 ledger keeps
    a durable trusted-time high-water mark and refuses to move backwards. A fixed past
    anchor is therefore earlier than the operations being claimed, and claims are
    refused. Anchoring at live time puts both sides on one clock without fabricating an
    instant.
    """
    from datetime import datetime, timezone
    return BrokerClock(start=datetime.now(timezone.utc).replace(microsecond=0))


def verifier_for(run, clock, *, node=NODE, principal='principal', version=1,
                 device_id='d1', tls_subject='device-one', credential_id=None):
    return BrokerVerifier(enrollments=[EnrollmentMapping(
        tls_subject=tls_subject, principal_ref=principal,
        credential_version=version, environment=BROKER_ENV, node_id=node,
        device_id=device_id, credential_id=credential_id)], clock=clock)


def integrated_gateway(*, executor, environment, transport, clock, ledger_conn,
                       enforce_preflight=True, backend_root=None, node_topics=None,
                       domain_domains=None):
    """The one construction path an integrated runtime is allowed to use.

    C3: ``enforce_preflight`` is a keyword with a *secure* default here. The G3 control
    passed ``enforce_preflight=False`` to get a positive quickly; that is a development
    seam, and the integrated path must not inherit it. A caller wanting the seam has to
    type the word, which makes it visible in a diff.
    """
    # Down-channel routing is server-owned state. Without it ``dispatch_claimed``
    # refuses with ``no_server_owned_destination`` -- correctly, because it will not
    # invent a topic. The default here is the real topic grammar, not a bypass.
    topics = node_topics if node_topics is not None else {
        'up': 'agrisense/up/{node_id}',
        'down': 'agrisense/down/{node_id}',
    }
    return Gateway(executor=executor, environment=environment, transport=transport,
                   clock=clock, ledger_conn=ledger_conn, node_topics=topics,
                   backend_root=backend_root, enforce_preflight=enforce_preflight,
                   domain_domains=domain_domains)


def runtime_for(gateway, transport, clock, **kwargs):
    return ContinuousRuntime(gateway=gateway, transport=transport, clock=clock, **kwargs)


# --------------------------------------------------------------------------- #
# Frame builders for the receipt side (ack / result)
# --------------------------------------------------------------------------- #
def receipt_frame(*, kind, command_id, command_sha256, node=NODE, session='s1',
                  boot='b1', binding=1, status=None, state=None, sequence=7,
                  event='ev-1', sent_at='2026-12-04T00:00:00.000Z'):
    """A genuine F01 ack or result frame, byte-exact and canonical-hashed."""
    from iot import f01_contracts as F01
    import rfc8785
    body = {'command_id': command_id, 'command_sha256': command_sha256}
    if kind == 'ack':
        body['status'] = status or 'received'
    else:
        body['state'] = state if state is not None else 'stopped'
        body['evidence'] = {'source': 'synthetic', 'quality': 'ok'}
    content = {
        'protocol_version': F01.PROTOCOL_VERSION_V3, 'mode': 'simulation',
        'environment': BROKER_ENV, 'node_id': node, 'boot_id': boot,
        'direction': 'up', 'stream': kind, 'sequence': sequence,
        'event_id': event, 'kind': kind, 'binding_revision': binding,
        'sent_at': sent_at, 'body': body,
    }
    wrapper = {'session_id': session, 'content': content,
               'sha256': hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    return json.dumps(wrapper, separators=(',', ':')).encode('utf-8')


def publish_and_pump(run, device, transport_obj, runtime, *, topic, payload,
                     settle=0.4, max_loops=40):
    """Publish one frame and let the runtime see it. Returns the counters.

    The settle delay is not a sleep-for-luck: MQTT delivery is asynchronous, and a
    runtime that pumps faster than the broker forwards would report zero deliveries
    and look like a routing failure.
    """
    time.sleep(settle)
    device.publish(topic, payload=payload, qos=1)
    return runtime.run(max_loops=max_loops)
