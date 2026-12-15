"""TTL01: expiry is a pre-publish guarantee, proven with the real broker."""
import time
import threading

import pytest

from tests.f04_broker_support import BrokerClock, client_connect
from test_f04_mqtt_adapter import _verifier
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport, MqttPrePublishRefused
from iot.f04_transport import OutboundFrame, TransportRefused


@pytest.fixture
def ttl_world(broker_world):
    run = broker_world['run']
    clock = BrokerClock()
    transport = MqttTransport(config=BrokerConfig(
        host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
        certfile=run.gateway_cert, keyfile=run.gateway_key, client_id='ttl01-gw'),
        verifier=_verifier(clock), clock=clock)
    device = client_connect(run, device_cert=run.device_certs['d1'],
                            device_key=run.device_keys['d1'], client_id='ttl01-device')
    received = []
    device.on_message = lambda _c, _u, msg: received.append(msg)
    subscribed = threading.Event()
    device.on_subscribe = lambda *_args: subscribed.set()
    device.subscribe('agrisense/down/n', qos=1)
    assert subscribed.wait(5), 'device subscription not acknowledged'
    transport.connect()
    try:
        yield transport, device, clock, received
    finally:
        device.disconnect()
        transport.close()


def _frame(clock):
    return OutboundFrame.for_command(raw_payload=b'ttl01-command',
        topic='agrisense/down/n', expires_at_utc='2026-12-06T00:10:00Z',
        now_utc=clock.now_utc)


def _drain(device, received, seconds=1):
    end = time.monotonic() + seconds
    while not received and time.monotonic() < end:
        time.sleep(0.05)


def test_TTL_T01_broker_delivers_remaining_expiry(ttl_world, monkeypatch):
    # Isolated low-level TTL wire control; gateway sender fence is qualified separately.
    from iot import f04_sender_fence
    monkeypatch.setattr(f04_sender_fence, 'authorize', lambda *a, **kw: None)
    transport, device, clock, received = ttl_world
    frame = _frame(clock)
    assert frame.message_expiry_s == 600
    clock.advance(100)
    assert transport.dispatch(frame).outcome == 'dispatched'
    _drain(device, received)
    assert received, 'broker did not deliver the command'
    assert received[0].retain is False
    assert received[0].properties.MessageExpiryInterval in (499, 500)
    assert transport.sent[-1]['message_expiry_s'] == 500
    assert frame.expires_at_utc == '2026-12-06T00:10:00Z'


def test_TTL_T02_property_failure_never_calls_publish_or_reaches_broker(ttl_world, monkeypatch):
    transport, device, clock, received = ttl_world
    import paho.mqtt.properties as properties
    calls = []
    real_publish = transport._client.publish
    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real_publish(*args, **kwargs)
    monkeypatch.setattr(transport._client, 'publish', spy)
    def broken(*args, **kwargs):
        raise RuntimeError('injected property construction failure')
    monkeypatch.setattr(properties, 'Properties', broken)
    with pytest.raises(MqttPrePublishRefused, match='expiry property'):
        transport.dispatch(_frame(clock))
    _drain(device, received)
    assert not calls
    assert not received
    assert not transport.sent


def test_TTL_T03_missing_expired_and_unrepresentable_refused(ttl_world):
    transport, _, clock, _ = ttl_world
    with pytest.raises(MqttPrePublishRefused, match='requires relative and absolute'):
        transport.dispatch(OutboundFrame(raw_payload=b'x', topic='agrisense/down/n',
                                         delivery_kind='command'))
    frame = _frame(clock)
    clock.advance(600)
    with pytest.raises(MqttPrePublishRefused, match='expired'):
        transport.dispatch(frame)
    with pytest.raises(TransportRefused, match='expired'):
        _frame(clock)
    too_long = OutboundFrame.for_command(raw_payload=b'x', topic='agrisense/down/n',
        expires_at_utc='2200-01-01T00:00:00Z', now_utc=clock.now_utc)
    with pytest.raises(MqttPrePublishRefused, match='four-byte'):
        transport.dispatch(too_long)


def test_TTL_T04_mqtt311_refuses_expiry_before_publish(ttl_world, monkeypatch):
    from dataclasses import replace
    transport, _, clock, _ = ttl_world
    transport._config = replace(transport._config, protocol='mqtt311')
    calls = []
    monkeypatch.setattr(transport._client, 'publish', lambda *a, **k: calls.append(a))
    with pytest.raises(MqttPrePublishRefused, match='3.1.1'):
        transport.dispatch(_frame(clock))
    assert not calls


def test_TTL_non_command_can_be_published_without_expiry(tmp_path):
    import os
    import signal
    from pathlib import Path
    from scripts.f04_broker.broker_harness import BrokerHarness

    harness = BrokerHarness(
        directory=tmp_path / 'broker',
        devices=[('d1', 'device-one'), ('diag', 'f04-diagnostic')],
        node_for=lambda d: 'n' if d == 'd1' else 'diagnostic-only',
    )
    run = harness.start()
    watcher = None
    transport = None
    try:
        acl = Path(run.acl_path)
        text = acl.read_text()
        original = (
            'user f04-diagnostic\n'
            'topic write agrisense/up/diagnostic-only\n'
            'topic read agrisense/down/diagnostic-only\n'
        )
        assert original in text
        acl.write_text(
            text.replace(original, '')
            + '\nuser f04-diagnostic\ntopic readwrite f04/diagnostic/#\n'
            + 'topic deny write agrisense/down/#\n'
        )
        os.kill(harness._proc.pid, signal.SIGHUP)
        end = time.monotonic() + 8
        while 'Reloading config' not in Path(run.log_path).read_text() and time.monotonic() < end:
            time.sleep(0.02)
        assert 'Reloading config' in Path(run.log_path).read_text()
        clock = BrokerClock()
        transport = MqttTransport(config=BrokerConfig(
            host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
            certfile=run.device_certs['diag'], keyfile=run.device_keys['diag'],
            client_id='ttl01-diag-gw', diagnostic_only=True),
            verifier=_verifier(clock), clock=clock)
        watcher = client_connect(run, device_cert=run.device_certs['diag'],
                                 device_key=run.device_keys['diag'],
                                 client_id='ttl01-diag-watcher')
        received = []
        watcher.on_message = lambda _c, _u, msg: received.append(msg)
        subscribed = threading.Event()
        watcher.on_subscribe = lambda *_args: subscribed.set()
        watcher.subscribe('f04/diagnostic/ttl', qos=1)
        assert subscribed.wait(5), 'diagnostic subscription not acknowledged'
        transport.connect()
        frame = OutboundFrame(raw_payload=b'diagnostic', topic='f04/diagnostic/ttl',
                              delivery_kind='telemetry')
        assert transport.dispatch(frame).outcome == 'dispatched'
        _drain(watcher, received)
        assert received and received[0].payload == b'diagnostic'
        assert not hasattr(received[0].properties, 'MessageExpiryInterval')
    finally:
        if watcher is not None:
            watcher.disconnect()
            watcher.loop_stop()
        if transport is not None:
            transport.close()
        harness.stop()
