"""F04 CP02 Stage C: TLS policy and scoped ACLs, against a REAL broker.

Every control here starts the real Mosquitto harness. The point Central made is
that a SUBACK is not proof of reachability: a broker acknowledges a subscription and
then drops messages the ACL forbids. Several of these controls therefore assert the
ABSENCE of a message at a real subscriber, which is the only honest form of that
proof.

Two things are checked that a unit test cannot check: that the TLS floor is real,
and that an unenrolled or unauthenticated client is refused by the broker itself
rather than by our client code.
"""
from __future__ import annotations

import pytest

from tests.f04_broker_support import (
    client_connect,
    connect_expect_refusal,
    journal_for,
    requires_broker,
)

from iot.f04_mqtt_principal import JournalEvidenceSource
from iot.f04_tls import (
    MINIMUM_TLS_VERSION,
    REFUSED_TLS_VERSIONS,
    TlsPolicyRefused,
    generate_deployment_material,
    verify_material,
)


# =========================================================================== #
# TLS material policy (generation side; no broker needed)
# =========================================================================== #
def test_generated_material_chains_to_its_own_pinned_ca(tmp_path):
    """Every leaf verifies against the generated CA, and only that CA."""
    materials = generate_deployment_material(
        directory=tmp_path / 'pki', devices=[('d1', 'device-one'), ('d2', 'device-two')])
    report = verify_material(materials)
    assert report['server']['verified_by_ca'] is True
    assert report['gateway']['verified_by_ca'] is True
    assert report['device:d1']['verified_by_ca'] is True
    assert report['device:d2']['verified_by_ca'] is True
    assert report['ca_is_ca'] is True
    assert report['server_is_not_ca'] is True
    assert report['server_has_san_localhost'] is True


def test_every_identity_has_its_own_private_key(tmp_path):
    """No shared identity: a key reused across roles would blur who is who."""
    materials = generate_deployment_material(
        directory=tmp_path / 'pki', devices=[('d1', 'device-one'), ('d2', 'device-two')])
    report = verify_material(materials)
    assert report['distinct_private_keys'] is True
    # CA + server + gateway + two devices.
    assert report['private_key_count'] == 5


def test_key_material_is_refused_inside_the_repository(tmp_path):
    """A private key inside the tree is a committed key waiting to happen."""
    from pathlib import Path
    repo = Path(__file__).resolve().parent.parent
    with pytest.raises(TlsPolicyRefused) as exc:
        generate_deployment_material(directory=repo / 'cp02-keys',
                                     devices=[('d', 'd')], repository_root=repo)
    assert 'must not be generated under the repository' in str(exc.value)


def test_a_deployment_with_no_device_identity_is_refused(tmp_path):
    """A bundle that cannot test mutual TLS proves nothing and is refused."""
    with pytest.raises(TlsPolicyRefused) as exc:
        generate_deployment_material(directory=tmp_path / 'pki', devices=[])
    assert 'mutual TLS' in str(exc.value)


def test_the_tls_floor_is_two_or_better_and_old_versions_are_refused():
    assert MINIMUM_TLS_VERSION in ('TLSv1.2', 'TLSv1.3')
    assert {'TLSv1.0', 'TLSv1.1', 'SSLv3'} <= REFUSED_TLS_VERSIONS


# =========================================================================== #
# Real broker: authentication and TLS
# =========================================================================== #
@requires_broker
def test_the_broker_refuses_a_client_with_no_certificate(broker_world):
    """require_certificate true: mutual TLS is not optional at the broker."""
    run = broker_world['run']
    result = connect_expect_refusal(run, device_cert=None, device_key=None,
                                    client_id='no-cert')
    assert result['connected'] is False, result
    assert result['error'], 'a refused connection must say how it was refused'


@requires_broker
def test_the_broker_refuses_a_certificate_signed_by_another_ca(broker_world, tmp_path):
    """An untrusted CA cannot mint a client identity the broker will accept."""
    run = broker_world['run']
    rogue = generate_deployment_material(
        directory=tmp_path / 'rogue', devices=[('rogue', 'device-one')])
    result = connect_expect_refusal(
        run, device_cert=rogue.devices['rogue'].cert_path,
        device_key=rogue.devices['rogue'].key_path, client_id='rogue-ca')
    assert result['connected'] is False, result


@requires_broker
def test_a_client_does_not_order_the_accept_a_public_ca_bundle(broker_world):
    """Validating against the system store instead of the pin must fail.

    The broker's certificate is signed by our own CA, which no public store trusts,
    so a client that uses the system bundle cannot complete the handshake.
    """
    import ssl

    import paho.mqtt.client as mqtt
    run = broker_world['run']
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_default_certs()                     # the SYSTEM store, not the pin
    context.load_cert_chain(certfile=run.device_certs['d1'],
                            keyfile=run.device_keys['d1'])
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='sysstore',
                         protocol=mqtt.MQTTv5)
    client.tls_set_context(context)
    with pytest.raises(Exception) as exc:
        client.connect(run.host, run.port, keepalive=10)
        client.loop_start()
    assert 'certificate' in str(exc.value).lower() or 'ssl' in str(exc.value).lower()


@requires_broker
def test_the_negotiated_protocol_is_never_below_tls_1_2(broker_world):
    """The connection actually in use reports a modern TLS version."""
    run = broker_world['run']
    client = client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'], client_id='tls-probe')
    try:
        import time
        time.sleep(0.4)
        sock = client.socket()
        assert sock is not None
        assert sock.version() in ('TLSv1.2', 'TLSv1.3'), sock.version()
        assert sock.getpeercert() is not None
    finally:
        client.disconnect(); client.loop_stop()


# =========================================================================== #
# Real broker: scoped ACLs, proven by absence
# =========================================================================== #
@requires_broker
def test_a_device_cannot_subscribe_to_another_devices_down_topic(broker_world):
    """Scope is per identity: d1 may not read d2's down-channel, and no message arrives."""
    run = broker_world['run']
    clock = _clock()
    gateway = client_connect(run, device_cert=run.gateway_cert,
                             keyfile=None) if False else None
    listener = client_connect(run, device_cert=run.device_certs['d1'],
                              device_key=run.device_keys['d1'], client_id='legit-d1')
    watched = []
    listener.on_message = lambda c, u, m: watched.append(m.topic)
    try:
        listener.subscribe('agrisense/down/n2', qos=1)
        import time
        time.sleep(0.5)
        # The gateway publishes to d2's down-topic, and d2 (the RIGHTFUL reader)
        # reads it. This positive control is what makes the negative assertion
        # mean anything: without it "d1 got nothing" is also what an unpublished
        # or unsent command looks like.
        rightful = client_connect(run, device_cert=run.device_certs['d2'],
                                  device_key=run.device_keys['d2'], client_id='d2-reader')
        d2_got = []
        rightful.on_message = lambda c, u, m: d2_got.append(m.topic)
        rightful.subscribe('agrisense/down/n2', qos=1)
        time.sleep(0.4)
        gw = client_connect(run, device_cert=run.gateway_cert,
                            device_key=run.gateway_key, client_id='gw')
        info = gw.publish('agrisense/down/n2', payload=b'command-for-d2', qos=1)
        # QoS 1 must actually leave the client before we disconnect it, otherwise
        # the "absence" below would be a dropped publish rather than a denial.
        info.wait_for_publish(timeout=10)
        assert info.is_published(), 'the gateway publish never left the client'
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and not d2_got:
            time.sleep(0.05)
        gw.disconnect(); gw.loop_stop()
        rightful.disconnect(); rightful.loop_stop()
        assert d2_got == ['agrisense/down/n2'], (
            'the command never reached its rightful reader, so absence at d1 '
            f'would prove nothing; d2 saw {d2_got}')
        assert 'agrisense/down/n2' not in watched, (
            'device-one received a command addressed to device-two')
    finally:
        listener.disconnect(); listener.loop_stop()


@requires_broker
def test_the_gateway_can_read_every_devices_up_topic(broker_world):
    """The positive half: the gateway's own identity is scoped to read the fleet."""
    run = broker_world['run']
    gw = client_connect(run, device_cert=run.gateway_cert,
                        device_key=run.gateway_key, client_id='gw-reader')
    got = []
    gw.on_message = lambda c, u, m: got.append((m.topic, bytes(m.payload)))
    try:
        gw.subscribe('agrisense/up/+', qos=1)
        import time
        time.sleep(0.5)
        for device_id, node, payload in (('d1', 'n', b'from-one'),
                                         ('d2', 'n2', b'from-two')):
            publisher = client_connect(run, device_cert=run.device_certs[device_id],
                                       device_key=run.device_keys[device_id],
                                       client_id=f'pub-{device_id}')
            info = publisher.publish(f'agrisense/up/{node}', payload=payload, qos=1)
            # Disconnecting before the QoS 1 publish is acknowledged raced the
            # send and produced a flaky empty delivery; wait for it to leave.
            info.wait_for_publish(timeout=10)
            assert info.is_published(), f'the {device_id} publish never left the client'
            publisher.disconnect(); publisher.loop_stop()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and len({t for t, _ in got}) < 2:
            time.sleep(0.05)
        topics = {t for t, _ in got}
        assert 'agrisense/up/n' in topics and 'agrisense/up/n2' in topics, got
        by_topic = dict(got)
        assert by_topic['agrisense/up/n'] == b'from-one'
        assert by_topic['agrisense/up/n2'] == b'from-two'
    finally:
        gw.disconnect(); gw.loop_stop()


@requires_broker
def test_an_acl_denial_is_recorded_by_the_broker(broker_world):
    """A denied publish is a BROKER fact, and it is in the journal, not inferred."""
    run = broker_world['run']
    attacker = client_connect(run, device_cert=run.device_certs['d2'],
                              device_key=run.device_keys['d2'], client_id='denied')
    journal = journal_for(run)
    try:
        import time
        time.sleep(0.4)
        attacker.publish('agrisense/up/n', payload=b'spoof', qos=1)
        time.sleep(1.0)
        journal.refresh()
        denied = journal.denied
        assert any(client == 'denied' for client, _topic, _seq in denied), \
            f'the broker did not record a denial; journal says {denied}'
    finally:
        attacker.disconnect(); attacker.loop_stop()


@requires_broker
def test_anonymous_access_is_disabled(broker_world):
    """allow_anonymous is false: a client with no identity is not a client."""
    run = broker_world['run']
    config = open(run.config_path).read()
    assert 'allow_anonymous false' in config
    assert 'require_certificate true' in config
    assert 'use_identity_as_username true' in config
    # And the listener is loopback only.
    assert '127.0.0.1' in config


def _clock():
    from tests.f04_broker_support import BrokerClock
    return BrokerClock()
