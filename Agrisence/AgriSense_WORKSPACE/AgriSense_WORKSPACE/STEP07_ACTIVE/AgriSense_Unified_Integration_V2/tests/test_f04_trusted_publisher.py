"""CP02-R2: the trusted publisher boundary, proven against a real broker.

What CP02-R1 could not prove
----------------------------
A subscriber's TLS session identifies the SUBSCRIBER. It says nothing about who
published a message the subscriber received. CP02-R1 reconstructed the publisher by
reading the gateway's own TLS peer subject and calling it the publisher's identity.
That is only true when the gateway happens to be the publisher's peer, which is not
the general case, and Central was right to reject it.

What CP02-R2 does instead
-------------------------
The broker itself stamps the forwarded message with the publisher's authenticated
username, read from ``mosquitto_client_username()`` of the PUBLISHING connection
inside a MOSQ_EVT_MESSAGE callback. That value cannot be set by the publishing
device. The receiving boundary then maps that broker-named publisher through a
server-side enrollment, exactly as it would map any other authenticated subject.

These controls prove each link, and each refusal, against a real Mosquitto.

They do NOT establish production security qualification: the listener is loopback
only, the PKI is generated per test, and the plugin is an isolated feasibility
adapter.
"""
import base64
import json
import time

import pytest

from f04_broker_support import (
    client_connect,
    connect_expect_refusal,
    journal_for,
    requires_broker,
)
from iot.f04_broker_verifier import (
    BrokerVerifier,
    EnrollmentMapping,
    EvidenceRefused,
    TransportEvidence,
    install,
)
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport, MqttTransportRefused
from iot.f04_principal import derive_f02_principal
from iot.f04_transport import TransportRefused

BROKER_ENV = 'broker'
TRUSTED = 'f04/trusted/'


def _transport(run, clock, verifier, *, client_id='gw-r2'):
    return MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id=client_id, trusted_prefix=TRUSTED),
        verifier=verifier, clock=clock)


def _enrolling_verifier(run, clock):
    """A verifier whose map is server-owned and covers both device subjects."""
    return BrokerVerifier(enrollments=[
        EnrollmentMapping(tls_subject='device-one', principal_ref='principal',
                          credential_version=1, environment=BROKER_ENV,
                          node_id='n', device_id='d1'),
        EnrollmentMapping(tls_subject='device-two', principal_ref='impostor',
                          credential_version=1, environment=BROKER_ENV,
                          node_id='n2', device_id='d2'),
    ], clock=clock)


def _raw_subscriber(run, *, client_id, topic=TRUSTED + '#'):
    """A plain MQTT subscriber that sees exactly what the broker forwards."""
    client = client_connect(run, device_cert=run.gateway_cert,
                            device_key=run.gateway_key, client_id=client_id)
    seen = []

    def _on_message(_c, _u, msg):
        seen.append((msg.topic, bytes(msg.payload)))

    client.on_message = _on_message
    client.subscribe(topic, qos=1)
    time.sleep(0.4)
    return client, seen


def _publish(run, device_id, *, topic, payload, client_id=None):
    device = client_connect(run, device_cert=run.device_certs[device_id],
                            device_key=run.device_keys[device_id],
                            client_id=client_id or f'pub-{device_id}')
    info = device.publish(topic, payload=payload, qos=1)
    info.wait_for_publish(timeout=10)
    assert info.is_published(), 'the publish never left the client'
    device.disconnect(); device.loop_stop()


# =========================================================================== #
# T1 — two real identities resolve from the broker-owned path
# =========================================================================== #
@requires_broker
def test_T1_each_device_resolves_from_the_broker_named_publisher(
        trusted_broker_world, gateway_verifier):
    run = trusted_broker_world['run']
    clock = gateway_verifier['clock']
    listener, seen = _raw_subscriber(run, client_id='witness-T1')
    try:
        _publish(run, 'd1', topic='agrisense/up/n', payload=b'from-one')
        _publish(run, 'd2', topic='agrisense/up/n2', payload=b'from-two')
        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline and len(seen) < 2:
            time.sleep(0.05)
    finally:
        listener.disconnect(); listener.loop_stop()

    assert len(seen) == 2, f'expected two forwarded envelopes, saw {seen}'
    by_source = {}
    for _topic, payload in seen:
        env = json.loads(payload)
        by_source[env['f04_source_topic']] = env
    assert by_source['agrisense/up/n']['f04_publisher'] == 'device-one'
    assert by_source['agrisense/up/n2']['f04_publisher'] == 'device-two'
    # And both map to DIFFERENT principals server-side, so identity is not shared.
    verifier = _enrolling_verifier(run, clock)
    resolved = {}
    for source, env in by_source.items():
        decision = verifier.publisher_decision_for(
            publisher=env['f04_publisher'], source_topic=source,
            retain=env['f04_retain'], received_at_utc='2026-12-06T00:00:00Z')
        resolved[source] = decision['mapping'].principal_ref
    assert resolved['agrisense/up/n'] == 'principal'
    assert resolved['agrisense/up/n2'] == 'impostor'
    assert resolved['agrisense/up/n'] != resolved['agrisense/up/n2']


# =========================================================================== #
# T2 — a device cannot become another by anything it controls
# =========================================================================== #
@requires_broker
def test_T2_no_device_controlled_field_changes_the_broker_named_publisher(
        trusted_broker_world, gateway_verifier):
    run = trusted_broker_world['run']
    listener, seen = _raw_subscriber(run, client_id='witness-T2')
    try:
        # d2 lies in every way a device can: a client id that echoes d1's subject,
        # a payload claiming to be device-one, and forged MQTT 5 user properties.
        attacker = client_connect(run, device_cert=run.device_certs['d2'],
                                  device_key=run.device_keys['d2'],
                                  client_id='device-one')
        try:
            from paho.mqtt.properties import Properties
            from paho.mqtt.packettypes import PacketTypes
            props = Properties(PacketTypes.PUBLISH)
            props.UserProperty = [('f04_publisher', 'device-one'),
                                  ('a7-authenticated-principal', 'device-one')]
        except Exception:                                    # noqa: BLE001
            props = None
        info = attacker.publish('agrisense/up/n2',
                                payload=b'{"f04_publisher":"device-one"}',
                                qos=1, properties=props)
        info.wait_for_publish(timeout=10)
        assert info.is_published()
        deadline = time.monotonic() + 6.0
        while time.monotonic() < deadline and not seen:
            time.sleep(0.05)
        attacker.disconnect(); attacker.loop_stop()
    finally:
        listener.disconnect(); listener.loop_stop()

    assert seen, 'the spoofing publish was never forwarded'
    env = json.loads(seen[0][1])
    # The broker named the certificate, not the lie.
    assert env['f04_publisher'] == 'device-two', (
        f'the broker named {env["f04_publisher"]!r} for a publisher whose certificate '
        f'is device-two; a device-controlled field changed the identity')
    assert env['f04_client_id_caller_selected'] == 'device-one', (
        'the client id should be forwarded as clearly-labelled caller-selected '
        'metadata, so a reader can see it is not identity')
    # And the payload's own claim survived only as bytes, never as identity.
    body = base64.b64decode(env['f04_payload_b64'])
    assert body == b'{"f04_publisher":"device-one"}'
    assert env['f04_publisher'] != 'device-one'


# =========================================================================== #
# T3 — no device can inject into the trusted namespace
# =========================================================================== #
@requires_broker
def test_T3_a_device_cannot_inject_into_the_trusted_namespace(trusted_broker_world):
    run = trusted_broker_world['run']
    listener, seen = _raw_subscriber(run, client_id='witness-T3')
    journal = journal_for(run)
    try:
        attacker = client_connect(run, device_cert=run.device_certs['d2'],
                                  device_key=run.device_keys['d2'],
                                  client_id='forge-T3')
        try:
            forged = json.dumps({'f04_envelope': '1', 'f04_authenticated': True,
                                 'f04_publisher': 'device-one',
                                 'f04_source_topic': 'agrisense/up/n',
                                 'f04_payload_b64': base64.b64encode(b'forged').decode(),
                                 'f04_payload_len': 6}).encode()
            info = attacker.publish(TRUSTED + 'agrisense/up/n', payload=forged, qos=1)
            info.wait_for_publish(timeout=10)
            time.sleep(1.0)
        finally:
            attacker.disconnect(); attacker.loop_stop()
    finally:
        listener.disconnect(); listener.loop_stop()

    assert not seen, (
        f'a device hand-wrote an envelope into the trusted namespace and it was '
        f'delivered: {seen}. The namespace is not server-owned.')
    journal.refresh()
    assert any(client == 'forge-T3' for client, _topic, _seq in journal.denied), (
        f'the broker did not record a denial; journal says {journal.denied}')


# =========================================================================== #
# T4 — a fabricated context cannot reach admission
# =========================================================================== #
def test_T4_a_fabricated_context_without_broker_provenance_is_refused():
    # Nothing here touches a broker: this is the negative that must hold even when
    # an attacker is inside the process. A context claiming the broker channel but
    # carrying no attestation this verifier issued is refused, not trusted.
    from iot.f04_principal import _reset_attestation_verifier_for_tests, broker_context
    _reset_attestation_verifier_for_tests()
    fabricated = broker_context(
        principal_ref='principal', credential_version=1, environment=BROKER_ENV,
        provenance={'publisher_provenance': 'broker_forwarded_authenticated_publisher',
                    'broker_publisher': 'device-one'})
    with pytest.raises(Exception) as exc:
        derive_f02_principal(fabricated, environment=BROKER_ENV)
    text = str(exc.value)
    assert 'verifier' in text or 'attestation' in text, (
        f'a fabricated broker context was not refused for provenance: {text}')


@requires_broker
def test_T4b_an_unenrolled_broker_publisher_is_refused_at_the_boundary(
        trusted_broker_world, gateway_verifier):
    """The broker CAN authenticate a subject this server never enrolled. Refuse it."""
    run = trusted_broker_world['run']
    clock = gateway_verifier['clock']
    # A verifier that enrolls only device-one. d2 is a real, authenticated subject
    # that this server-side map does not know -- exactly the stranger case.
    verifier = BrokerVerifier(enrollments=[
        EnrollmentMapping(tls_subject='device-one', principal_ref='principal',
                          credential_version=1, environment=BROKER_ENV,
                          node_id='n', device_id='d1')], clock=clock)
    transport = _transport(run, clock, verifier)
    try:
        transport.connect()
        transport.subscribe(TRUSTED + 'agrisense/up/n2', qos=1)
        time.sleep(0.4)
        _publish(run, 'd2', topic='agrisense/up/n2', payload=b'stranger')
        with pytest.raises((MqttTransportRefused, TransportRefused)) as exc:
            transport.receive(timeout_s=8.0)
        assert 'enrollment' in str(exc.value) or 'stranger' in str(exc.value)
    finally:
        transport.close()


# =========================================================================== #
# T5 — bytes, source topic and publisher stay associated
# =========================================================================== #
@requires_broker
def test_T5_exact_bytes_source_topic_and_publisher_arrive_together(
        trusted_broker_world, gateway_verifier):
    run = trusted_broker_world['run']
    clock = gateway_verifier['clock']
    verifier = _enrolling_verifier(run, clock)
    transport = _transport(run, clock, verifier)
    # Bytes that a text pipeline would mangle: NUL, high bytes, CRLF.
    exact = b'\x00\x01\xfe\xff\r\n{"not":"json"}\x7f'
    try:
        transport.connect()
        transport.subscribe(TRUSTED + 'agrisense/up/n', qos=1)
        time.sleep(0.4)
        _publish(run, 'd1', topic='agrisense/up/n', payload=exact)
        install(verifier)
        # ------------------------------------------------------------------ #
        # TRANSPORT-LAYER EVIDENCE BOUND.
        #
        # This control is about the CARRIER: exact bytes and exact source topic must
        # survive the broker forwarding hop unmangled. ``exact`` contains NUL, high
        # bytes and CRLF precisely so a text pipeline would be caught -- which also
        # means it is not an F01 message, and the C01 application classifier correctly
        # declines to name its kind. Asking ``receive()`` for it would measure
        # classification instead of transport preservation.
        #
        # The binary payload is NOT replaced with JSON: that would discard the coverage
        # this control exists for.
        # ------------------------------------------------------------------ #
        raw = transport.receive_authenticated_raw(timeout_s=10.0)
        assert raw is not None, 'no authenticated evidence arrived'
        assert raw['raw_payload'] == exact, (
            f'bytes altered: {raw["raw_payload"]!r} != {exact!r}')
        assert raw['observed_topic'] == 'agrisense/up/n', (
            f'the source topic was not restored: {raw["observed_topic"]!r}')
        assert raw['broker_authenticated'] is True
        assert raw['publisher'] == 'device-one', raw['publisher']

        # The PUBLISHER-PROVENANCE half is a distinct property and is exercised on a
        # real attested delivery built from the SAME authenticated evidence, so the
        # principal context is genuine rather than stubbed.
        from test_f04_trust_consumption import _attested_delivery
        delivery = _attested_delivery(transport, verifier, raw)
        assert delivery.raw_payload == exact, (
            'the attested delivery altered the bytes the transport observed')
        assert delivery.principal_context.principal_ref == 'principal'
        provenance = delivery.principal_context.provenance
        assert provenance.get('publisher_provenance') == \
            'broker_forwarded_authenticated_publisher', provenance
        assert provenance.get('broker_publisher') == 'device-one', provenance
    finally:
        transport.close()


# =========================================================================== #
# T6 — replayed / expired / mismatched trust evidence is refused
# =========================================================================== #
@requires_broker
def test_T6_a_mismatched_envelope_is_refused_by_the_receiving_guard(
        trusted_broker_world, gateway_verifier):
    """A forwarded topic that does not correspond to its claimed source is forged.

    This cannot be produced through the broker: T3 proves a device cannot write the
    namespace, and the plugin always builds the forwarded topic FROM the source
    topic. So the guard is exercised directly on a real forwarded message, with the
    envelope's source topic rewritten -- which is exactly what an attacker who had
    somehow injected an envelope would do.
    """
    run = trusted_broker_world['run']
    clock = gateway_verifier['clock']
    verifier = _enrolling_verifier(run, clock)
    transport = _transport(run, clock, verifier)
    try:
        transport.connect()
        transport.subscribe(TRUSTED + '#', qos=1)
        time.sleep(0.4)
        _publish(run, 'd1', topic='agrisense/up/n', payload=b'real')
        # Capture the genuine forwarded message, then tamper with its source topic.
        with transport._lock:
            deadline = time.monotonic() + 8.0
            while time.monotonic() < deadline and not transport._queue:
                time.sleep(0.02)
            message, evidence, connection_id = transport._queue.pop(0)
        env = json.loads(message.payload)
        assert env['f04_source_topic'] == 'agrisense/up/n'
        env['f04_source_topic'] = 'agrisense/up/OTHER'
        tampered = message.__class__(
            topic=message.topic, payload=json.dumps(env).encode(),
            qos=message.qos, retain=message.retain,
            received_at_utc=message.received_at_utc)
        with pytest.raises(MqttTransportRefused) as exc:
            transport._read_trusted_envelope(tampered)
        text = str(exc.value)
        assert 'correspond' in text or 'forged' in text, text
    finally:
        transport.close()


def _envelope_reader():
    """A minimal object exposing only the envelope reader and its config.

    The adapter validates its BrokerConfig eagerly (a pinned CA is mandatory), which
    a pure envelope-parsing control has no business satisfying. Binding the one
    method under test to a stub config keeps the control focused on the parsing
    guard instead of on transport construction.
    """
    from types import SimpleNamespace
    from iot.f04_mqtt_adapter import MqttTransport
    reader = MqttTransport.__new__(MqttTransport)
    reader._config = SimpleNamespace(trusted_prefix=TRUSTED)
    return reader


def _message(payload, topic=TRUSTED + 'agrisense/up/n'):
    from iot.f04_mqtt_adapter import ReceivedMessage
    return ReceivedMessage(topic=topic, payload=payload, qos=1, retain=False,
                           received_at_utc='2026-12-06T00:00:00Z')


def test_T6b_a_truncated_envelope_is_refused():
    """A declared length that disagrees with the bytes is an altered message."""
    payload = json.dumps({'f04_envelope': '1', 'f04_authenticated': True,
                          'f04_publisher': 'device-one',
                          'f04_source_topic': 'agrisense/up/n',
                          'f04_payload_b64': base64.b64encode(b'abc').decode(),
                          'f04_payload_len': 99}).encode()
    with pytest.raises(MqttTransportRefused) as exc:
        _envelope_reader()._read_trusted_envelope(_message(payload))
    assert 'length mismatch' in str(exc.value) or 'declares' in str(exc.value)


def test_T6c_an_unauthenticated_envelope_is_refused():
    """No broker-named publisher means no observation -- never 'assume the sender'."""
    payload = json.dumps({'f04_envelope': '1', 'f04_authenticated': False,
                          'f04_publisher': None,
                          'f04_source_topic': 'agrisense/up/n',
                          'f04_payload_b64': base64.b64encode(b'abc').decode(),
                          'f04_payload_len': 3}).encode()
    with pytest.raises(MqttTransportRefused) as exc:
        _envelope_reader()._read_trusted_envelope(_message(payload))
    assert 'no broker-authenticated publisher' in str(exc.value)


def test_T6d_an_outside_namespace_message_is_refused():
    with pytest.raises(MqttTransportRefused) as exc:
        _envelope_reader()._read_trusted_envelope(_message(b'{}', topic='agrisense/up/n'))
    assert 'outside the trusted forwarding namespace' in str(exc.value)


def test_T6e_a_retained_forward_is_refused_at_the_verifier():
    """A retained replay has no live publishing connection, so it is not an observation."""
    from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping
    from tests.f04_broker_support import BrokerClock
    clock = BrokerClock()
    verifier = BrokerVerifier(enrollments=[EnrollmentMapping(
        tls_subject='device-one', principal_ref='principal', credential_version=1,
        environment=BROKER_ENV, node_id='n', device_id='d1')], clock=clock)
    with pytest.raises(EvidenceRefused) as exc:
        verifier.publisher_decision_for(publisher='device-one',
                                        source_topic='agrisense/up/n',
                                        retain=True,
                                        received_at_utc='2026-12-06T00:00:00Z')
    assert 'RETAINED' in str(exc.value) or 'retained' in str(exc.value)


def test_T6f_a_mismatched_forward_decision_is_refused():
    """A decision naming a publisher that is not the enrolled subject is refused."""
    from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping
    from tests.f04_broker_support import BrokerClock
    clock = BrokerClock()
    verifier = BrokerVerifier(enrollments=[EnrollmentMapping(
        tls_subject='device-one', principal_ref='principal', credential_version=1,
        environment=BROKER_ENV, node_id='n', device_id='d1')], clock=clock)
    decision = verifier.publisher_decision_for(
        publisher='device-one', source_topic='agrisense/up/n', retain=False,
        received_at_utc='2026-12-06T00:00:00Z')
    # Tamper: the decision now claims a different subject than the enrollment.
    decision['publisher'] = 'device-two'
    with pytest.raises(EvidenceRefused) as exc:
        verifier.verify_broker_forward(decision, payload=b'x')
    assert 'not the enrolled subject' in str(exc.value)


def test_T6g_a_broker_context_without_an_attestation_is_refused():
    """The label 'broker_authenticated_channel' alone never authenticates anything."""
    from iot.f04_principal import _reset_attestation_verifier_for_tests, broker_context
    from iot.f04_broker_verifier import install
    from tests.f04_broker_support import BrokerClock
    clock = BrokerClock()
    verifier = BrokerVerifier(enrollments=[EnrollmentMapping(
        tls_subject='device-one', principal_ref='principal', credential_version=1,
        environment=BROKER_ENV, node_id='n', device_id='d1')], clock=clock)
    _reset_attestation_verifier_for_tests()
    install(verifier)
    forged = broker_context(principal_ref='principal', credential_version=1,
                            environment=BROKER_ENV,
                            provenance={'publisher_provenance':
                                        'broker_forwarded_authenticated_publisher'})
    with pytest.raises(Exception) as exc:
        derive_f02_principal(forged, environment=BROKER_ENV)
    assert 'attestation' in str(exc.value), str(exc.value)
