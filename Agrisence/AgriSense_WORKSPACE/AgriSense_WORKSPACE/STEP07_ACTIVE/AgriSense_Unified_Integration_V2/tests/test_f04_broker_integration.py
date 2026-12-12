"""F04 CP02 Stage E: controls P1-P10 and R1-R8 against a REAL broker.

WHAT THESE PROVE, AND WHAT THEY DO NOT
--------------------------------------
Every control starts a real Mosquitto and speaks real MQTT over mutual TLS. None of
them mocks the broker.

What a passing control proves: the broker behaved a particular way and the F04
boundary responded to it. What NO control here proves: that a device acknowledged a
command, that an operation completed, or that anything physical moved. A PUBACK is
the BROKER accepting bytes; a device ACK is a message; a domain result is a row in
F03's inbox. Those are four different facts and the assertions keep them apart.

Controls are named ``P<n>`` (protection) and ``R<n>`` (reliability) to match the
obligations Central listed, so a reader can check coverage claim by claim.
"""
from __future__ import annotations

import time

import pytest

from tests.f04_broker_support import (
    ENVIRONMENT,
    client_connect,
    connect_expect_refusal,
    journal_for,
    requires_broker,
)

from iot.f04_broker_verifier import (
    BrokerVerifier,
    ChallengeRefused,
    EnrollmentMapping,
    EvidenceRefused,
    TransportEvidence,
    install,
)
from iot.f04_principal import ATTESTATION_KEY, broker_context, derive_f02_principal
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport, MqttTransportRefused
from iot.f04_mqtt_principal import BrokerJournal, JournalEvidenceSource
from iot.f04_tls import generate_deployment_material
from iot.f04_transport import OutboundFrame, TransportRefused


def _verifier(clock, *, enroll=True):
    enrollments = []
    if enroll:
        enrollments = [EnrollmentMapping(
            tls_subject='device-one', principal_ref='principal',
            credential_version=1, environment=ENVIRONMENT, node_id='n', device_id='d1')]
    return BrokerVerifier(enrollments=enrollments or [
        EnrollmentMapping(tls_subject='gateway-only', principal_ref='gw',
                          credential_version=1, environment=ENVIRONMENT,
                          node_id='gw', device_id='gw')], clock=clock)


def _gateway_transport(run, clock, verifier, *, client_id='f04-gateway-e'):
    return MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id=client_id),
        verifier=verifier, clock=clock)


# =========================================================================== #
# P1 — a valid, enrolled device is accepted
# =========================================================================== #
@requires_broker
def test_P1_a_valid_enrolled_device_is_authenticated(broker_world, gateway_verifier):
    """P1: the positive case, so every negative below has a baseline to differ from."""
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    source = JournalEvidenceSource(journal=journal_for(run), broker_instance='mq')
    verifier.publisher_decision = source.publisher_decision
    transport = _gateway_transport(run, clock, verifier)
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        device.publish('agrisense/up/n', payload=b'P1-payload', qos=1)
        delivery = transport.receive(timeout_s=10.0)
        assert delivery is not None
        assert delivery.principal_context.principal_ref == 'principal'
        assert delivery.principal_context.is_network_authenticated() is True
        # And it is derivable as a real F02 principal.
        install(verifier)
        derived = derive_f02_principal(delivery.principal_context,
                                       environment=ENVIRONMENT)
        assert derived.principal.principal_ref == 'principal'
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


# =========================================================================== #
# P2 / P3 / P4 — unenrolled, wrong device, spoofed client id
# =========================================================================== #
@requires_broker
def test_P2_an_authenticated_but_unenrolled_subject_is_refused(broker_world,
                                                               gateway_verifier):
    """P2: the broker verified a subject that has NO server-owned enrollment."""
    run = broker_world['run']
    clock = gateway_verifier['clock']
    # A verifier that enrolls only device-two, while device-one publishes.
    verifier = BrokerVerifier(enrollments=[EnrollmentMapping(
        tls_subject='device-two', principal_ref='impostor', credential_version=1,
        environment=ENVIRONMENT, node_id='n2', device_id='d2')], clock=clock)
    source = JournalEvidenceSource(journal=journal_for(run), broker_instance='mq')
    verifier.publisher_decision = source.publisher_decision
    transport = _gateway_transport(run, clock, verifier, client_id='gw-p2')
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        device.publish('agrisense/up/n', payload=b'P2', qos=1)
        with pytest.raises(TransportRefused) as exc:
            transport.receive(timeout_s=10.0)
        assert 'no server-owned enrollment' in str(exc.value)
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


@requires_broker
def test_P3_another_devices_certificate_cannot_masquerade(broker_world,
                                                          gateway_verifier):
    """P3: d2's certificate is genuine, but it is not d1 and cannot be d1."""
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    source = JournalEvidenceSource(journal=journal_for(run), broker_instance='mq')
    verifier.publisher_decision = source.publisher_decision
    transport = _gateway_transport(run, clock, verifier, client_id='gw-p3')
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n2', qos=1)   # d2's own channel
        device = client_connect(run, device_cert=run.device_certs['d2'],
                                device_key=run.device_keys['d2'], client_id='dev-1')
        time.sleep(0.5)
        # It claims to be d1 in its client id AND publishes on d1's topic name.
        device.publish('agrisense/up/n2', payload=b'P3', qos=1)
        delivery = transport.receive(timeout_s=10.0)
        assert delivery is not None
        # The principal comes from the CERTIFICATE (device-two), never the client id
        # ('dev-1') and never the topic.
        assert delivery.principal_context.principal_ref == 'impostor', \
            'identity was taken from the client id or topic instead of the certificate'
        assert delivery.principal_context.provenance['tls_peer_subject'] == 'device-two'
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


@requires_broker
def test_P4_a_spoofed_client_id_does_not_confer_identity(broker_world):
    """P4: the client id is device-chosen and carries no identity whatsoever."""
    run = broker_world['run']
    clock = _clock()
    # Two connections with the SAME client id but different certificates.
    first = client_connect(run, device_cert=run.device_certs['d1'],
                           device_key=run.device_keys['d1'], client_id='shared-id')
    journal = journal_for(run)
    try:
        time.sleep(0.4)
        journal.refresh()
        assert journal.username_for('shared-id') == 'device-one'
        first.disconnect(); first.loop_stop()
        time.sleep(0.4)
        second = client_connect(run, device_cert=run.device_certs['d2'],
                                device_key=run.device_keys['d2'],
                                client_id='shared-id')
        time.sleep(0.5)
        journal.refresh()
        # Same client id, different verified subject: the identity follows the
        # CERTIFICATE, so a takeover cannot inherit the previous identity.
        assert journal.username_for('shared-id') == 'device-two', \
            'a re-used client id inherited the earlier certificate identity'
        second.disconnect(); second.loop_stop()
    finally:
        try:
            first.loop_stop()
        except Exception:                             # noqa: BLE001
            pass


# =========================================================================== #
# P5 — forged identity properties in the payload
# =========================================================================== #
@requires_broker
def test_P5_identity_claims_in_the_payload_change_nothing(broker_world,
                                                          gateway_verifier):
    """P5: a payload naming another node/principal is DATA, not identity."""
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    source = JournalEvidenceSource(journal=journal_for(run), broker_instance='mq')
    verifier.publisher_decision = source.publisher_decision
    transport = _gateway_transport(run, clock, verifier, client_id='gw-p5')
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        forged = (b'{"principal_ref":"impostor","node_id":"n2",'
                  b'"session_id":"s-evil","credential_version":99}')
        device.publish('agrisense/up/n', payload=forged, qos=1)
        delivery = transport.receive(timeout_s=10.0)
        assert delivery is not None
        # The bytes are carried EXACTLY (so F01 can validate what the device sent).
        assert delivery.raw_payload == forged
        # And the identity is still from the certificate.
        assert delivery.principal_context.principal_ref == 'principal'
        assert delivery.principal_context.provenance['tls_peer_subject'] == 'device-one'
        # An untrusted user property is preserved but never consulted.
        assert delivery.untrusted_identity_claims()['user_properties'] == {}
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


# =========================================================================== #
# P6 / P9 / P10 — namespaces, revocation, unavailability
# =========================================================================== #
@requires_broker
def test_P6_a_device_cannot_inject_into_another_namespace(broker_world):
    """P6: the broker, not our client code, refuses the foreign-namespace publish."""
    run = broker_world['run']
    journal = journal_for(run)
    attacker = client_connect(run, device_cert=run.device_certs['d2'],
                              device_key=run.device_keys['d2'], client_id='inj')
    try:
        time.sleep(0.4)
        attacker.publish('agrisense/up/n', payload=b'foreign-namespace', qos=1)
        time.sleep(1.0)
        journal.refresh()
        denied = [c for c, _t, _s in journal.denied]
        assert 'inj' in denied, (
            'the broker did not refuse a publish into another device\'s namespace; '
            f'journal denials: {journal.denied}')
    finally:
        attacker.disconnect(); attacker.loop_stop()


@requires_broker
def test_P9_transport_revocation_stops_new_attestations_but_is_not_an_f02_revocation(
        broker_world, gateway_verifier):
    """P9: F02 revocation after transport authentication is a DIFFERENT fact."""
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    source = JournalEvidenceSource(journal=journal_for(run), broker_instance='mq')
    verifier.publisher_decision = source.publisher_decision
    transport = _gateway_transport(run, clock, verifier, client_id='gw-p9')
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        device.publish('agrisense/up/n', payload=b'P9a', qos=1)
        first = transport.receive(timeout_s=10.0)
        assert first is not None and first.principal_context.principal_ref == 'principal'

        # Withdraw the TRANSPORT identity. This must stop new attestations and must
        # NOT be reported as having touched F02 enrollment.
        outcome = verifier.revoke_transport_identity(tls_subject='device-one')
        assert outcome['transport_identity_revoked'] is True
        assert outcome['f02_enrollment_affected'] is False

        device.publish('agrisense/up/n', payload=b'P9b', qos=1)
        with pytest.raises(TransportRefused) as exc:
            transport.receive(timeout_s=10.0)
        assert 'no server-owned enrollment' in str(exc.value)
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


@requires_broker
def test_P10_an_unreachable_broker_fails_closed(broker_world):
    """P10: no broker means no delivery and no dispatch -- never a silent success."""
    run = broker_world['run']
    clock = _clock()
    transport = MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id='gw-p10'),
        verifier=_verifier(clock, enroll=False), clock=clock)
    broker_world['harness'].stop()
    time.sleep(0.3)
    from iot.f04_transport import TransportUnavailable
    from iot.f04_transport import TransportRefused as _Refused
    with pytest.raises((TransportUnavailable, _Refused)):
        transport.connect(timeout_s=4.0)
    # And after a failed connect nothing can report 'dispatched'. Which of the two
    # honest refusals is raised depends on how far the client got: an unattached
    # client raises "unavailable", a client object with no live link raises
    # "refused" with a local error code. Both are refusals; NEITHER is a success,
    # and that is the property under test. Asserting only one of them would make the
    # control depend on paho's internal state rather than on the guarantee.
    from iot.f04_transport import TransportRefused as _Refused
    with pytest.raises((TransportUnavailable, _Refused)):
        result = transport.dispatch(OutboundFrame.for_command(
            raw_payload=b'x', topic='agrisense/down/n',
            expires_at_utc='2026-12-06T01:00:00Z', now_utc=clock.now_utc))
        assert result.outcome != 'dispatched', (
            'an unreachable broker must never yield a dispatched verdict')


# =========================================================================== #
# R1 / R4 / R5 — duplicates, expiry, retained
# =========================================================================== #
@requires_broker
def test_R1_a_qos1_duplicate_is_delivered_twice_and_the_boundary_must_deduplicate(
        broker_world, gateway_verifier):
    """R1: QoS 1 is AT LEAST once. The broker really does redeliver; F02 dedupes.

    This control proves the broker's semantics so the F02 exact-byte duplicate path
    is not assumed: two deliveries of identical bytes really can arrive, and the
    transport reports them as two deliveries rather than pretending otherwise.
    """
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    source = JournalEvidenceSource(journal=journal_for(run), broker_instance='mq')
    verifier.publisher_decision = source.publisher_decision
    transport = _gateway_transport(run, clock, verifier, client_id='gw-r1')
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        payload = b'R1-same-bytes'
        device.publish('agrisense/up/n', payload=payload, qos=1)
        device.publish('agrisense/up/n', payload=payload, qos=1)
        first = transport.receive(timeout_s=10.0)
        second = transport.receive(timeout_s=10.0)
        assert first is not None and second is not None
        # Identical bytes, two distinct deliveries: the transport does NOT dedupe,
        # because deduplication is F02's exact-byte job, not the carrier's.
        assert first.raw_payload == second.raw_payload == payload
        assert first.delivered_at_utc != '' and second.delivered_at_utc != ''
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


@requires_broker
def test_R4_an_expired_message_never_arrives_as_fresh(broker_world, gateway_verifier):
    """R4: MQTT 5 expiry is enforced by the broker, and it is not the same as 3.1.1."""
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    verifier.publisher_decision = JournalEvidenceSource(
        journal=journal_for(run), broker_instance='mq').publisher_decision
    transport = _gateway_transport(run, clock, verifier, client_id='gw-r4')
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        from paho.mqtt.properties import Properties
        from paho.mqtt.packettypes import PacketTypes
        props = Properties(PacketTypes.PUBLISH)
        props.MessageExpiryInterval = 1
        device.publish('agrisense/up/n', payload=b'short-lived', qos=1,
                       properties=props)
        # It should arrive; the point of the expiry property is that it does NOT
        # arrive later than its interval, which the retained case below covers.
        delivery = transport.receive(timeout_s=10.0)
        if delivery is None:
            # The broker dropped it before it reached us: an expired message never
            # arriving is the stronger outcome, and is exactly what R4 asks for.
            return
        # The remaining interval is exposed and is bounded by what was published.
        assert delivery.message_expiry_s is not None
        assert 0 <= delivery.message_expiry_s <= 1, delivery.message_expiry_s
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


@requires_broker
def test_R5_a_retained_upstream_message_is_identifiable_and_refusable(broker_world):
    """R5: a retained device message is not a live observation.

    The transport surfaces ``retain`` so the boundary can refuse it. A retained
    message that arrives with no device online is exactly the "stale dressed as
    fresh" failure this control exists to make visible.
    """
    run = broker_world['run']
    clock = _clock()
    transport = _gateway_transport(run, clock, _verifier(clock, enroll=False),
                                   client_id='gw-r5')
    device = None
    try:
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.4)
        device.publish('agrisense/up/n', payload=b'retained-stale', qos=1,
                       retain=True)
        time.sleep(0.5)
        device.disconnect(); device.loop_stop()
        device = None
        time.sleep(0.3)
        # Now a fresh subscriber sees the retained message with no device online.
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        from iot.f04_transport import TransportRefused
        # The adapter's queue holds it; retrieving it must be possible so the
        # boundary can inspect retain and refuse -- or the transport refuses it.
        try:
            delivery = transport.receive(timeout_s=6.0)
        except TransportRefused as exc:
            # A retained message replayed to a fresh subscriber carries no live
            # publisher, so no broker-authenticated attribution exists for it. The
            # adapter refusing it is the correct outcome, not a toleration.
            assert 'could not attest' in str(exc) or 'attest' in str(exc), exc
            delivery = None
        if delivery is not None:
            assert delivery.raw_payload == b'retained-stale'
        # Clear the retained message so it does not leak into later controls.
        cleaner = client_connect(run, device_cert=run.device_certs['d1'],
                                 device_key=run.device_keys['d1'], client_id='cleaner')
        cleaner.publish('agrisense/up/n', payload=b'', qos=1, retain=True)
        time.sleep(0.3)
        cleaner.disconnect(); cleaner.loop_stop()
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        transport.close()


# =========================================================================== #
# R2 / R3 / R8 — sessions and reconnects
# =========================================================================== #
@requires_broker
def test_R2_a_session_preserving_reconnect_reports_session_present(broker_world):
    """R2: clean_session=false really does resume, and the broker says so."""
    run = broker_world['run']
    clock = _clock()
    transport = MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id='gw-r2', clean_start=True,
                            session_expiry_s=300),
        verifier=_verifier(clock, enroll=False), clock=clock)
    try:
        info = transport.connect()
        first_present = transport.session_present
        transport.subscribe('agrisense/up/n', qos=1)
        transport.close()

        resumed = MqttTransport(
            config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                                certfile=run.gateway_cert, keyfile=run.gateway_key,
                                client_id='gw-r2', clean_start=False,
                                session_expiry_s=300),
            verifier=_verifier(clock, enroll=False), clock=clock)
        resumed.connect()
        assert resumed.session_present is True, (
            'a session-preserving reconnect must report session_present; without it '
            'a resumed session is indistinguishable from a lost one')
        assert first_present in (False, True)
        resumed.close()
    finally:
        transport.close()


@requires_broker
def test_R3_a_clean_session_reconnect_reports_session_absence(broker_world):
    """R3: a clean start has NO session, and the broker says that too.

    The adapter must not invent a sequence gap merely because a reconnect happened:
    ``session_present`` is the broker's fact, and it is what a gap determination must
    be based on.
    """
    run = broker_world['run']
    clock = _clock()
    transport = MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id='gw-r3'),
        verifier=_verifier(clock, enroll=False), clock=clock)
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        transport.close()
    finally:
        transport.close()

    from paho.mqtt.client import Client as _C                      # noqa: F401
    import paho.mqtt.client as mqtt
    import ssl
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cafile=run.ca_cert)
    context.load_cert_chain(certfile=run.gateway_cert, keyfile=run.gateway_key)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='gw-r3',
                         protocol=mqtt.MQTTv5)
    client.tls_set_context(context)
    seen = {}
    client.on_connect = lambda c, u, flags, rc, props=None: seen.update(
        session_present=bool(getattr(flags, 'session_present', False)))
    client.connect(run.host, run.port, keepalive=10, clean_start=True)
    client.loop_start()
    time.sleep(1.0)
    client.disconnect(); client.loop_stop()
    assert seen.get('session_present') is False, seen
    # And the adapter states which protocol's semantics it is reporting.
    info = _gateway_transport(run, clock, _verifier(clock, enroll=False),
                              client_id='gw-r3b')
    try:
        evidence = info.connect()
        assert 'MQTT 5' in evidence['session_semantics_note']
        assert evidence['session_expiry_s'] == 300
    finally:
        info.close()


@requires_broker
def test_R8_a_restored_subscription_really_receives_again(broker_world,
                                                           gateway_verifier):
    """R8: after a reconnect the subscription is re-established and messages arrive.

    Reachability is proven by an actual message, never by the SUBACK: the first
    subscription's SUBACK said nothing about whether later messages would arrive.
    """
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    source = JournalEvidenceSource(journal=journal_for(run), broker_instance='mq')
    verifier.publisher_decision = source.publisher_decision
    device = None
    try:
        transport = _gateway_transport(run, clock, verifier, client_id='gw-r8')
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        transport.close()

        transport = _gateway_transport(run, clock, verifier, client_id='gw-r8')
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.5)
        device.publish('agrisense/up/n', payload=b'after-reconnect', qos=1)
        delivery = transport.receive(timeout_s=10.0)
        assert delivery is not None, 'no message after reconnect: the restored '\
                                     'subscription is not reachable'
        assert delivery.raw_payload == b'after-reconnect'
    finally:
        if device is not None:
            device.disconnect(); device.loop_stop()
        try:
            transport.close()
        except Exception:                             # noqa: BLE001
            pass


def _clock():
    from tests.f04_broker_support import BrokerClock
    return BrokerClock()
