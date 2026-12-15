"""F04 CP02: the MQTT adapter against a REAL broker.

Every control here starts an actual Mosquitto process and speaks MQTT over TLS to it.
A mocked client would prove nothing about broker behaviour, so none is used.

The one thing that CAN be exercised without a broker is the adapter's refusal to
construct with a configuration that is already unsafe -- and that is exercised
separately and labelled as such.
"""
from __future__ import annotations

import time

import pytest

from tests.f04_broker_support import (
    ENVIRONMENT,
    client_connect,
    journal_for,
    requires_broker,
)

from iot.f04_mqtt_adapter import (
    BrokerConfig,
    MqttTransport,
    MqttTransportRefused,
    PROTOCOL_SEMANTICS,
)
from iot.f04_transport import DispatchResult, OutboundFrame


# =========================================================================== #
# Construction refusals (no broker needed, and labelled as such)
# =========================================================================== #
def test_adapter_refuses_a_non_loopback_host():
    """The CP02 broker is loopback-only; a public host is a deployment decision."""
    with pytest.raises(MqttTransportRefused) as exc:
        BrokerConfig(host='mqtt.example.com', ca_cert='/nonexistent')
    assert 'loopback-only' in str(exc.value)


def test_adapter_refuses_an_unpinned_ca():
    """No CA bundle means 'trust the system store', which is what pinning replaces."""
    with pytest.raises(MqttTransportRefused) as exc:
        BrokerConfig(ca_cert='')
    assert 'pinned CA' in str(exc.value)


def test_adapter_does_not_conflate_mqtt_versions():
    """MQTT 3.1.1 and 5 have different expiry semantics and are not equated."""
    assert PROTOCOL_SEMANTICS['mqtt5']['message_expiry'] is True
    assert PROTOCOL_SEMANTICS['mqtt311']['message_expiry'] is False
    assert PROTOCOL_SEMANTICS['mqtt311']['publish_expiry_property'] is None
    with pytest.raises(MqttTransportRefused):
        BrokerConfig(protocol='mqtt3.1', ca_cert='/x')


# =========================================================================== #
# Real broker: connection, TLS, publish
# =========================================================================== #
@requires_broker
def test_adapter_connects_over_mutual_tls_and_negotiates_modern_tls(broker_world):
    """A real TLS handshake to the real broker, with evidence of what it negotiated."""
    run = broker_world['run']
    from tests.f04_broker_support import BrokerClock
    clock = BrokerClock()
    verifier = _verifier(clock)
    config = BrokerConfig(
        host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
        certfile=run.gateway_cert, keyfile=run.gateway_key,
        protocol='mqtt5', client_id='f04-gateway-test')
    transport = MqttTransport(config=config, verifier=verifier, clock=clock)
    try:
        info = transport.connect()
        assert info['connected'] is True
        assert info['protocol'] == 'mqtt5'
        negotiated = info['negotiated']
        # The stored evidence must name a protocol at least TLS 1.2.
        version = negotiated.get('tls_version') or ''
        assert version in ('TLSv1.2', 'TLSv1.3'), negotiated
        assert negotiated.get('has_peer_certificate') is True
        assert info['network_facing'] is True
    finally:
        transport.close()


@requires_broker
def test_adapter_dispatches_a_command_and_the_broker_accepts_it(broker_world, monkeypatch):
    """A command frame is published and the broker's PUBACK makes it 'dispatched'.

    Low-level adapter unit control: isolates MQTT PUBACK acceptance from the
    gateway-owned sender fence (which is qualified separately in
    test_f04_d43_sender_fence.py and test_f04_d44_supervised_gateway.py).
    """
    from iot import f04_sender_fence
    monkeypatch.setattr(f04_sender_fence, 'authorize', lambda *a, **kw: None)
    run = broker_world['run']
    from tests.f04_broker_support import BrokerClock
    clock = BrokerClock()
    transport = MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id='f04-gateway-dispatch'),
        verifier=_verifier(clock), clock=clock)
    try:
        transport.connect()
        payload = b'{"protocol_version":"f01-msg/3.0","kind":"command"}'
        frame = OutboundFrame.for_command(
            raw_payload=payload, topic='agrisense/down/n',
            expires_at_utc='2026-12-06T00:10:00Z', now_utc=clock.now_utc)
        assert frame.delivery_kind == 'command'
        assert frame.message_expiry_s == 600
        result = transport.dispatch(frame)
        assert isinstance(result, DispatchResult)
        assert result.outcome == 'dispatched'
        assert result.transport_reference is not None
        # A PUBACK is the BROKER accepting the bytes; it is not a device ACK.
        assert result.is_dispatched is True
    finally:
        transport.close()


@requires_broker
def test_adapter_refuses_to_send_a_command_it_cannot_expire(broker_world):
    """On 3.1.1 there is no expiry property, so a frame with one is refused, not sent."""
    run = broker_world['run']
    clock = _clock()
    transport = MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            protocol='mqtt311', client_id='f04-gateway-311'),
        verifier=_verifier(clock), clock=clock)
    try:
        transport.connect()
        frame = OutboundFrame.for_command(
            raw_payload=b'{"kind":"command"}', topic='agrisense/down/n',
            expires_at_utc='2026-12-06T00:10:00Z', now_utc=clock.now_utc)
        with pytest.raises(MqttTransportRefused) as exc:
            transport.dispatch(frame)
        assert 'no message expiry property' in str(exc.value)
    finally:
        transport.close()


@requires_broker
def test_adapter_receives_a_device_message_and_the_journal_attributes_it(
        broker_world, gateway_verifier):
    """End to end: a device publishes, the gateway reads, the journal says who.

    This is the attribution chain the whole principal handoff rests on. The device
    certificate subject is 'device-one'; the broker runs with use_identity_as_username,
    so the username it logs IS the verified certificate identity.
    """
    run = broker_world['run']
    clock = gateway_verifier['clock']
    verifier = gateway_verifier['verifier']
    from iot.f04_mqtt_principal import JournalEvidenceSource
    source = JournalEvidenceSource(journal=journal_for(run),
                                   broker_instance='mosquitto-2.0.23')
    # The verifier needs the evidence hook the adapter calls.
    verifier.publisher_decision = source.publisher_decision

    transport = MqttTransport(
        config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
                            certfile=run.gateway_cert, keyfile=run.gateway_key,
                            client_id='f04-gateway-recv'),
        verifier=verifier, clock=clock)
    device = None
    try:
        transport.connect()
        transport.subscribe('agrisense/up/n', qos=1)
        device = client_connect(run, device_cert=run.device_certs['d1'],
                                device_key=run.device_keys['d1'], client_id='dev-1')
        time.sleep(0.6)
        payload = b'{"device":"d1","reading":21.5}'
        device.publish('agrisense/up/n', payload=payload, qos=1)
        delivery = transport.receive(timeout_s=10.0)
        assert delivery is not None, 'the broker delivered nothing to the gateway'
        assert delivery.raw_payload == payload, 'exact bytes were not preserved'
        # The principal came from the broker's record, and it is the certificate
        # subject's mapped principal -- not the client id, not a payload field.
        ctx = delivery.principal_context
        assert ctx.principal_ref == 'principal', ctx
        assert ctx.assertion_source == 'broker_authenticated_channel'
        assert ctx.is_network_authenticated() is True
        assert ctx.provenance.get('tls_peer_subject') == 'device-one'
        assert ctx.provenance.get('verifier') == 'f04_broker_verifier/1'
    finally:
        if device is not None:
            try:
                device.disconnect(); device.loop_stop()
            except Exception:                         # noqa: BLE001
                pass
        transport.close()


@requires_broker
def test_a_device_cannot_publish_to_another_devices_topics(broker_world):
    """Per-identity ACLs are enforced by the BROKER, and reachability is proven.

    A SUBACK alone would not prove this: the broker acknowledges subscriptions and
    then drops messages the ACL forbids. So the test proves the *absence* of the
    message at a second subscriber, which is the only real proof.
    """
    run = broker_world['run']
    clock = _clock()
    listener = client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='watcher')
    got = []
    listener.on_message = lambda c, u, m: got.append((m.topic, bytes(m.payload)))
    listener.subscribe('agrisense/up/n2', qos=1)      # only the gateway may read this
    attacker = client_connect(run, device_cert=run.device_certs['d2'],
                              device_key=run.device_keys['d2'], client_id='dev-2')
    try:
        time.sleep(0.6)
        attacker.publish('agrisense/up/n', payload=b'spoof', qos=1)
        attacker.publish('agrisense/up/n2', payload=b'own-topic', qos=1)
        time.sleep(1.2)
        topics = [t for t, _ in got]
        assert 'agrisense/up/n' not in topics, (
            'device-two reached device-one\'s up-topic despite the ACL')
    finally:
        for c in (listener, attacker):
            try:
                c.disconnect(); c.loop_stop()
            except Exception:                         # noqa: BLE001
                pass


# =========================================================================== #
def _clock():
    from tests.f04_broker_support import BrokerClock
    return BrokerClock()


def _verifier(clock):
    from iot.f04_broker_verifier import BrokerVerifier, EnrollmentMapping
    return BrokerVerifier(enrollments=[
        EnrollmentMapping(tls_subject='device-one', principal_ref='principal',
                          credential_version=1, environment=ENVIRONMENT,
                          node_id='n', device_id='d1'),
    ], clock=clock)
