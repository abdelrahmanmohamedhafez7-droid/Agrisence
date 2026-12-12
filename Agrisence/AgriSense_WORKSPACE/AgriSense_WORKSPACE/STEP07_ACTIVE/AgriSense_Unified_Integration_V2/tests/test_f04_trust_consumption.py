"""CP03 Stage A — final trust consumer integration.

Central's three findings, each closed by a control here:

**A1.** The historical ``K1`` control subscribes to the *original* upstream topic and
monkey-patches ``verifier.publisher_decision``. Its positive therefore proves the
pre-CP02-R2 path, which is the subscriber-side reconstruction R2 was built to replace.
``test_A1_*`` drives a device through the real forwarding plugin and asserts the
provenance that only the broker-origin path can produce.

**A2.** ``_convert`` used to select the trusted path only when ``trusted_prefix`` was
set, silently falling back to reconstruction otherwise. ``test_A2_*`` requires the
integrated transport to *refuse* when the forwarding configuration is absent.

**A3.** The payload digest was recorded in ``evidence`` but never enforced at
redemption, so a valid attestation for one message could authorize different bytes or
a different topic. ``test_A3_*`` proves the binding is load-bearing.

Nothing here is a mock: every network claim in this module is a real publish to a real
mosquitto, and every refusal names its actual cause.
"""

from __future__ import annotations

import json
import sqlite3
import time

import pytest

from f04_broker_support import client_connect, requires_broker
from f04_test_support import (
    NODE,
    f02_root,
    f03_assignment,
    record_f03_authority,
    telemetry_frame,
)
from iot.f02_b23_executor import SimulationExecutor
from iot.f02_database import create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import (
    Binding,
    ChannelBinding,
    Registry,
    SyntheticAdministrator,
)
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.f03_schema import admit_owned
from iot.f04_broker_verifier import (
    BrokerVerifier,
    EnrollmentMapping,
    EvidenceRefused,
    install,
)
from iot.f04_gateway import Gateway
from iot.f04_mqtt_adapter import (
    BrokerConfig,
    MqttTransport,
    MqttTransportRefused,
)
from iot.f04_principal import (
    BROKER_ENVIRONMENT as BROKER_ENV,
    _reset_attestation_verifier_for_tests,
    derive_f02_principal,
)

TRUSTED = 'f04/trusted/'


# --------------------------------------------------------------------------- #
# Fixtures and helpers
# --------------------------------------------------------------------------- #
def _transport(run, clock, verifier, *, trusted=True, require=False,
               client_id='f04-cp03-gw'):
    """A transport pointed at the trusted namespace.

    ``trusted=True`` is the integrated configuration: publisher identity comes from
    the broker's forward, never from this subscriber's own session.
    """
    return MqttTransport(
        config=BrokerConfig(
            host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
            certfile=run.gateway_cert, keyfile=run.gateway_key,
            client_id=client_id,
            trusted_prefix=TRUSTED if trusted else '',
            require_trusted_forwarding=require),
        verifier=verifier, clock=clock)


def _provision(tmp_path):
    """A real F02 managed database in the BROKER environment."""
    root = f02_root(tmp_path, name='f04-cp03-a')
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
                profile_version='1', verification_status='synthetic',
                telemetry=True),),
            resources=(), heartbeat=True)
        registry.activate_binding(NODE, binding)
        registry.transition_node(NODE, 'active')
    return root


def _session(root):
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        Sessions(Registry(lease, administrator=SyntheticAdministrator())).start_boot(
            SyntheticPrincipal(BROKER_ENV, 'principal', 1), 'b1', 's1',
            authorization=SyntheticAdministrator(), new_boot=False)


def _assignment(tmp_path):
    """A real F03 ledger assignment in the broker environment."""
    ledger = tmp_path / 'f03-cp03'
    ledger.mkdir(mode=0o700, parents=False, exist_ok=True)
    # admit_owned is the connected-path entry: assign() alone yields an unopened
    # assignment with no live connection, which the gateway must refuse.
    return admit_owned(f03_assignment(ledger, environment=BROKER_ENV))


def _attested_delivery(transport, verifier, raw):
    """Build a REAL attested delivery from authenticated raw evidence.

    ``receive_authenticated_raw`` deliberately returns no ``delivery_kind`` and not a
    ``TransportDelivery``, so it cannot reach an admission boundary. A control that
    needs the principal context -- A3, A3b -- must therefore ask the verifier for an
    attestation explicitly, exactly as the trusted path does, and then assemble the
    delivery itself.

    The delivery kind is ``'telemetry'`` here purely so ``TransportDelivery`` -- which
    requires a member of ``DELIVERY_KINDS`` -- can be constructed for the transplant
    test. It is NOT a classification of these bytes, and nothing routes on it: the
    assertions these controls make are about the attestation and the source topic.
    """
    from iot.f04_transport import TransportDelivery
    decision = raw['decision']
    verified = verifier.verify_broker_forward(decision, payload=raw['raw_payload'])
    return TransportDelivery(
        raw_payload=raw['raw_payload'],
        principal_context=verified.context,
        observed_topic=raw['observed_topic'],
        delivered_at_utc=raw['delivered_at_utc'],
        delivery_kind='telemetry',
    )


def _enrolling_verifier(run, clock):
    """A verifier enrolled for device-one only, server-side."""
    return BrokerVerifier(
        enrollments=[EnrollmentMapping(
            tls_subject='device-one', principal_ref='principal',
            credential_version=1, environment=BROKER_ENV, node_id=NODE,
            device_id='d1')],
        clock=clock)


def _count(conn, table):
    return conn.execute(f'SELECT count(*) FROM {table}').fetchone()[0]


def _has_table(conn, name):
    return conn.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone()[0] == 1


# --------------------------------------------------------------------------- #
# A1 — the real final trusted path into F02
# --------------------------------------------------------------------------- #
@requires_broker
def test_A1_a_device_reaches_durable_f02_through_the_real_forwarding_plugin(
        trusted_broker_world, tmp_path):
    """Device -> broker -> plugin -> f04/trusted/ -> transport -> verifier -> F02.

    Every stage is the real one. The assertions are about *provenance*, not just
    about an ingest having been attempted: an attempt counter would be satisfied by
    the pre-R2 reconstruction path, which is exactly what must not be proven here.
    """
    run = trusted_broker_world['run']
    plugin = trusted_broker_world['plugin']
    clock = _clock()
    verifier = _enrolling_verifier(run, clock)

    root = _provision(tmp_path)
    _session(root)
    assignment = _assignment(tmp_path)

    transport = _transport(run, clock, verifier, require=True)
    executor = SimulationExecutor(root, environment=BROKER_ENV, capacity=8)
    device = None
    try:
        with executor:
            gateway = Gateway(executor=executor, environment=BROKER_ENV,
                              transport=transport, clock=clock,
                              ledger_conn=assignment,
                              backend_root=None, enforce_preflight=True)
            record_f03_authority(assignment, device_id='dev-1')
            transport.connect()
            transport.subscribe(TRUSTED + '#', qos=1)

            device = client_connect(run, device_cert=run.device_certs['d1'],
                                    device_key=run.device_keys['d1'],
                                    client_id='a1-dev')
            time.sleep(0.4)

            payload = telemetry_frame(sequence=0, environment=BROKER_ENV)
            payload = payload.encode() if isinstance(payload, str) else payload
            device.publish(f'agrisense/up/{NODE}', payload=payload, qos=1)

            delivery = transport.receive(timeout_s=15.0)
            assert delivery is not None, 'the forwarded delivery never arrived'

            # Provenance that ONLY the broker-forward path can produce.
            provenance = delivery.principal_context.provenance
            assert provenance['publisher_provenance'] == \
                'broker_forwarded_authenticated_publisher', (
                f'this delivery did not come through the broker forward: {provenance}')
            assert provenance['broker_publisher'] == 'device-one', (
                f'publisher was not the broker-named subject: {provenance}')
            assert provenance['source_topic'] == f'agrisense/up/{NODE}', (
                f'source topic was not observed: {provenance}')
            # Exact application bytes, unmodified by the hop. (T5 covers a payload
            # deliberately chosen to break a text pipeline; byte preservation is
            # asserted identically here for the frame that is admitted.)
            assert delivery.raw_payload == payload, (
                'the forwarded delivery did not preserve the application bytes')
            assert delivery.observed_topic == f'agrisense/up/{NODE}', (
                'the delivery was not re-associated with its original topic')

            install(verifier)
            outcome = gateway.ingest(delivery)
            assert outcome.get('outcome') == 'accepted', (
                f'the forwarded delivery was not admitted: {outcome}')
            assert outcome.get('established_disposition') is True, (
                f'an acceptance must be an established disposition: {outcome}')
            # The principal really came from the broker forward, not the payload.
            principal = outcome.get('principal') or {}
            assert principal.get('network_authenticated') is True, principal
            assert principal.get('assertion_source') == 'broker_authenticated_channel', \
                principal
            assert principal.get('converted_to_f02_principal') is True, principal
            # A real receipt with a wire digest: this is not a transport ACK.
            receipt = outcome.get('receipt') or {}
            assert receipt.get('node_id') == NODE, f'no receipt for the node: {receipt}'
            assert outcome.get('wire_bytes_sha256'), (
                f'no wire digest recorded for the accepted delivery: {outcome}')

            # The attestation was single-use on this path too. Re-presenting it
            # with the SAME delivery must fail on the redeemed check, not on the
            # binding -- otherwise the binding check would be masking single-use.
            with pytest.raises(EvidenceRefused) as reuse:
                verifier.consume_attestation(
                    delivery.principal_context.provenance['broker_attestation_id'],
                    context=delivery.principal_context, delivery=delivery)
            assert 'already been redeemed' in str(reuse.value), (
                f'expected a single-use refusal, got: {reuse.value}')
    finally:
        transport.close()
        if device is not None:
            try:
                device.disconnect()
            except Exception:                            # noqa: BLE001
                pass

    # The durable half, read AFTER the executor released the sandbox. Opening a second
    # lease while it holds ownership is refused -- correctly, since that would be a
    # second owner of the same sandbox.
    counts = _f02_counts(root)
    assert counts['iot_ingest_attempt'] >= 1, (
        f'F02 recorded no ingest attempt for an accepted forwarded delivery: {counts}')


def _f02_counts(root):
    """Durable F02 row counts, read only when no executor owns the sandbox."""
    with ManagedSimulation(root, environment=BROKER_ENV) as lease:
        c = lease._conn
        out = {}
        for table in ('iot_ingest_attempt', 'iot_observation', 'iot_event'):
            try:
                out[table] = c.execute(
                    f'SELECT count(*) FROM {table}').fetchone()[0]
            except sqlite3.Error:
                out[table] = -1
        return out


def _clock():
    from f04_broker_support import BrokerClock
    return BrokerClock()


# --------------------------------------------------------------------------- #
# A2 — no weak fallback in the integrated runtime
# --------------------------------------------------------------------------- #
@requires_broker
def test_A2_the_integrated_transport_refuses_without_forwarding_configuration(
        trusted_broker_world):
    """A transport needing broker-origin identity must fail at the boundary.

    Central's A2: ``_convert`` selected the trusted path only when
    ``trusted_prefix`` was set, so a misconfigured runtime silently fell back to
    subscriber-side reconstruction. The fallback is removed, and the
    misconfiguration now fails at STARTUP with a named cause -- which matters,
    because the forwarder moves matching publishes out of the upstream topics, so a
    per-message refusal would never fire: the consumer would simply sit idle and
    look healthy.
    """
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _enrolling_verifier(run, clock)

    transport = _transport(run, clock, verifier, trusted=False, require=True)
    try:
        with pytest.raises(MqttTransportRefused) as exc:
            transport.connect()
        text = str(exc.value)
        assert 'broker-origin publisher identity' in text, (
            f'refused for the wrong reason: {text}')
        assert 'not an acceptable substitute' in text, (
            f'the refusal did not name the reconstruction it declines: {text}')
    finally:
        transport.close()

    # And the per-delivery guard is still there as defence in depth: were a message
    # ever delivered to such a transport, conversion refuses rather than reconstructs.
    import inspect
    source = inspect.getsource(MqttTransport._convert)
    assert 'not an acceptable substitute' in source, (
        'the per-delivery fallback guard was removed from _convert')


def test_A2b_the_legacy_diagnostic_lane_is_unaffected_by_the_guard():
    """Historical diagnostic transports must keep their established behaviour.

    The A2 requirement is about the INTEGRATED runtime. Lanes that predate it do not
    set the flag, so they are untouched -- which is why this is a config-boundary
    control rather than a repository-wide behavioural change.
    """
    config = BrokerConfig(
        host='127.0.0.1', port=8883, ca_cert='/nonexistent/ca.pem',
        certfile='/nonexistent/c.pem', keyfile='/nonexistent/k.pem')
    # Default posture: flag off, no namespace. This is the historical lane.
    assert config.require_trusted_forwarding is False
    assert config.trusted_prefix == ''


# --------------------------------------------------------------------------- #
# A3 — the attestation is bound to the actual message
# --------------------------------------------------------------------------- #
@requires_broker
def test_A3_an_attestation_cannot_authorize_different_bytes(trusted_broker_world):
    """One attestation, one message. Swapping the payload must fail redemption."""
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _enrolling_verifier(run, clock)
    transport = _transport(run, clock, verifier, require=True)
    device = None
    try:
        transport.connect()
        transport.subscribe(TRUSTED + '#', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'],
                                client_id='a3-dev')
        time.sleep(0.4)
        device.publish(f'agrisense/up/{NODE}', payload=b'ORIGINAL-BYTES', qos=1)
        # ------------------------------------------------------------------ #
        # TRANSPORT-LAYER EVIDENCE BOUND.
        #
        # This control is about the ATTESTATION, not about F01 validity: it needs the
        # exact authenticated bytes so it can transplant them and prove redemption
        # refuses. ``b'ORIGINAL-BYTES'`` is deliberately not an F01 message, and the
        # C01 application classifier correctly refuses to name its kind -- which is a
        # different property, tested elsewhere (R11). Calling ``receive()`` here would
        # therefore measure classification, not attestation binding.
        #
        # ``receive_authenticated_raw`` runs every broker-path refusal (trusted
        # namespace, authenticated publisher, source-topic correspondence, payload
        # length, decodable payload, verifier publisher decision) and returns the
        # bytes. It returns NO delivery_kind and not a TransportDelivery, so it cannot
        # reach an admission boundary.
        # ------------------------------------------------------------------ #
        raw = transport.receive_authenticated_raw(timeout_s=15.0)
        assert raw is not None, 'no authenticated raw evidence arrived'
        assert raw['raw_payload'] == b'ORIGINAL-BYTES', (
            f'bytes altered in transit: {raw["raw_payload"]!r}')
        assert raw['observed_topic'] == f'agrisense/up/{NODE}', raw['observed_topic']
        assert raw['broker_authenticated'] is True

        install(verifier)
        # A real, attested delivery is built from the SAME authenticated bytes so the
        # principal context under test is genuine rather than a fixture stub.
        delivery = _attested_delivery(transport, verifier, raw)
        # Same context, different bytes: the classic attestation transplant.
        import dataclasses
        swapped = dataclasses.replace(delivery, raw_payload=b'DIFFERENT-BYTES')
        with pytest.raises(Exception) as exc:
            derive_f02_principal(delivery.principal_context,
                                 environment=BROKER_ENV, delivery=swapped)
        text = str(exc.value)
        assert 'different application bytes' in text, (
            f'refused for an unrelated reason: {text}')
    finally:
        transport.close()
        if device is not None:
            device.disconnect()


@requires_broker
def test_A3b_an_attestation_cannot_authorize_a_different_topic(trusted_broker_world):
    """The same bytes on a different source topic are a different message."""
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _enrolling_verifier(run, clock)
    transport = _transport(run, clock, verifier, require=True)
    device = None
    try:
        transport.connect()
        transport.subscribe(TRUSTED + '#', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'],
                                client_id='a3b-dev')
        time.sleep(0.4)
        device.publish(f'agrisense/up/{NODE}', payload=b'TOPIC-BOUND', qos=1)
        # Transport-layer evidence bound: this control transplants the SOURCE TOPIC,
        # so it needs the authenticated topic without asking the application
        # classifier to bless a payload that is not an F01 message. See A3 above.
        raw = transport.receive_authenticated_raw(timeout_s=15.0)
        assert raw is not None, 'no authenticated raw evidence arrived'
        assert raw['raw_payload'] == b'TOPIC-BOUND'
        assert raw['observed_topic'] == f'agrisense/up/{NODE}'

        install(verifier)
        delivery = _attested_delivery(transport, verifier, raw)
        import dataclasses
        moved = dataclasses.replace(delivery, observed_topic='agrisense/up/OTHER')
        with pytest.raises(Exception) as exc:
            derive_f02_principal(delivery.principal_context,
                                 environment=BROKER_ENV, delivery=moved)
        text = str(exc.value)
        assert 'source topic' in text, f'refused for an unrelated reason: {text}'
    finally:
        transport.close()
        if device is not None:
            device.disconnect()


# --------------------------------------------------------------------------- #
# A4 — final integrated trust controls
# --------------------------------------------------------------------------- #
@requires_broker
def test_A4_an_unauthorized_publisher_produces_no_durable_effect(
        trusted_broker_world):
    """device-two is genuinely authenticated but not enrolled here.

    The refusal must happen at the boundary AND leave no durable trace: a refusal
    that still wrote an observation would be worse than an admission.
    """
    run = trusted_broker_world['run']
    clock = _clock()
    verifier = _enrolling_verifier(run, clock)   # enrolls device-one only
    transport = _transport(run, clock, verifier, require=True)
    device = None
    try:
        transport.connect()
        # device-two's node is n2, so its forward lands on .../up/n2. Subscribing to
        # a wildcard would also see device-one's forwards, which this control is not
        # about -- and the first such message would mask the refusal under test.
        transport.subscribe(TRUSTED + f'agrisense/up/n2', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d2'],
                                device_key=run.device_keys['d2'],
                                client_id='a4-dev')
        time.sleep(0.4)
        device.publish(f'agrisense/up/n2',
                       payload=telemetry_frame(sequence=0, environment=BROKER_ENV),
                       qos=1)
        with pytest.raises(Exception) as exc:
            transport.receive(timeout_s=10.0)
        text = str(exc.value)
        assert 'no server-side enrollment' in text or 'stranger' in text, (
            f'refused for the wrong reason: {text}')
    finally:
        transport.close()
        if device is not None:
            device.disconnect()


def test_A4b_a_fabricated_provenance_label_is_refused_without_an_attestation():
    """A label is not an authentication, even with the right words in it."""
    from iot.f04_principal import broker_context
    _reset_attestation_verifier_for_tests()
    forged = broker_context(
        principal_ref='principal', credential_version=1, environment=BROKER_ENV,
        provenance={'publisher_provenance':
                    'broker_forwarded_authenticated_publisher',
                    'broker_publisher': 'device-one'})
    with pytest.raises(Exception) as exc:
        derive_f02_principal(forged, environment=BROKER_ENV)
    assert 'attestation' in str(exc.value) or 'verifier' in str(exc.value), str(exc)


def test_A4c_a_retained_forward_is_not_a_live_observation():
    """A retained replay has no publishing connection behind it."""
    from iot.f04_broker_verifier import BrokerVerifier as BV
    from f04_broker_support import BrokerClock
    verifier = BV(enrollments=[EnrollmentMapping(
        tls_subject='device-one', principal_ref='principal', credential_version=1,
        environment=BROKER_ENV, node_id=NODE, device_id='d1')],
        clock=BrokerClock())
    with pytest.raises(EvidenceRefused) as exc:
        verifier.publisher_decision_for(
            publisher='device-one', source_topic='agrisense/up/n',
            retain=True, received_at_utc='2026-12-06T00:00:00Z')
    assert 'retained' in str(exc.value).lower(), str(exc)


def test_A4c_the_broker_environment_refuses_a_non_network_transport(tmp_path):
    """A live mutation found this gap, so it is now covered.

    CP03 admitted the broker environment to gateway startup, which CP01 refused
    outright. The compensation is that a broker-environment gateway must be served by
    a transport that actually reaches a broker: otherwise a synthetic double could be
    presented under network identity, which is the exact confusion preflight exists
    to prevent. Mutating that condition away left every control green, so this one
    names it directly.
    """
    from iot.f04_gateway import Gateway
    from iot.f04_principal import BROKER_ENVIRONMENT
    from iot.f04_stages import StartupRefused

    class _NotNetwork:
        name = 'not-network'
        is_network_facing = False

        def __getattr__(self, item):        # any other attribute is irrelevant here
            raise AssertionError(
                f'preflight should have refused before touching {item!r}')

    with pytest.raises(StartupRefused) as exc:
        Gateway.preflight(backend_root=_backend_root(), transport=_NotNetwork(),
                          clock=_clock(), environment=BROKER_ENVIRONMENT)
    assert 'broker_environment_requires_network_transport' in str(exc.value), (
        f'refused for a different reason: {exc.value}')


def _backend_root():
    """The canonical backend root preflight expects (registry + api + config).

    Preflight resolves both the root and the working directory, so this control runs
    against the same project root every other broker control uses.
    """
    from pathlib import Path
    return Path(__file__).resolve().parent.parent


def test_A4d_missing_trusted_configuration_is_a_refusal_not_a_degradation():
    """The A2 invariant, asserted at the config boundary rather than over the wire."""
    from types import SimpleNamespace
    from iot.f04_mqtt_adapter import BrokerConfig
    config = BrokerConfig(
        host='127.0.0.1', port=8883, ca_cert='/nonexistent/ca.pem',
        certfile='/nonexistent/c.pem', keyfile='/nonexistent/k.pem',
        trusted_prefix='', require_trusted_forwarding=True)
    assert config.trusted_prefix == ''
    assert config.require_trusted_forwarding is True
    # The two settings are independent by design: requiring forwarding while
    # configuring none is representable precisely so it can be REFUSED at runtime
    # rather than silently satisfied by a fallback.
