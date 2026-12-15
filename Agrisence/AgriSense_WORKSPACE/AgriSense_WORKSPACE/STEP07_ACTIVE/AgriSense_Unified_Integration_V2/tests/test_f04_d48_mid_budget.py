"""D48 shared Paho packet-ID lifetime budget; no Paho internals modified."""
from types import SimpleNamespace

import pytest
from iot.f04_mqtt_adapter import MqttPrePublishRefused, MqttTransportRefused, MqttTransportUnavailable
from iot.f04_transport import OutboundFrame
from test_f04_d41_owner_rendezvous import make_transport, spawn


def test_public_pinned_paho_packet_ids_wrap_after_65535_even_on_queue_failure():
    import paho.mqtt.client as mqtt
    from pathlib import Path
    import hashlib
    assert hashlib.sha256(Path(mqtt.__file__).read_bytes()).hexdigest() == '5a3f0f73b344541828586a90f79a6beecb8e4396d8b81064bc2920c1a853618a'
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='d48-offline-id-test', protocol=mqtt.MQTTv5)
    # Public API: limit memory; failed queueing still allocates a packet id.
    c.max_queued_messages_set(1)
    mids = [c.publish('f04/diagnostic/probe', b'x', qos=1).mid for _ in range(65536)]
    assert mids == list(range(1, 65536)) + [1]


def test_shared_budget_counts_a_subscribe_before_refusing_publish():
    t, client, owner = make_transport([65535])
    t._mid_issuances = 65534  # adapter-owned synthetic boundary, not Paho state
    thread, outcome = spawn(lambda: t.subscribe('f04/diagnostic/probe', timeout_s=3))
    calls = []
    client.publish = lambda *a, **kw: calls.append((a,kw))
    try:
        assert client.submits.get(timeout=2) == ('f04/diagnostic/probe', 65535)
        owner.call(lambda: t._on_subscribe(client, None, 65535, [1]))
        thread.join(3)
        assert outcome.get(timeout=1)[0] == 'ok'
        frame = OutboundFrame(raw_payload=b'inert', topic='f04/diagnostic/probe', delivery_kind='telemetry')
        with pytest.raises(MqttPrePublishRefused, match='shared MID issuance budget exhausted'):
            t.dispatch(frame, timeout_s=.1)
        assert calls == []
    finally:
        thread.join(3); t.close()


def test_failure_still_consumes_budget_and_cannot_be_reset_by_reconnect():
    t, client, owner = make_transport([])
    calls = []
    def refused(*args, **kwargs):
        calls.append('attempt')
        return SimpleNamespace(rc=4, mid=42)
    client.publish = refused
    t._mid_issuances = 65534
    frame = OutboundFrame(raw_payload=b'inert', topic='f04/diagnostic/probe', delivery_kind='telemetry')
    try:
        with pytest.raises(MqttTransportUnavailable, match='transmission may be indeterminate'):
            t.dispatch(frame, timeout_s=.1)
        assert owner.call(client.reconnect) == 0
        with pytest.raises(MqttPrePublishRefused, match='shared MID issuance budget exhausted'):
            t.dispatch(frame, timeout_s=.1)
        assert calls == ['attempt']
        assert t._mid_issuances == 65535
    finally:
        t.close()


def test_failed_subscribe_still_charges_shared_budget():
    t, client, _ = make_transport([])
    calls=[]
    def subscribe(*args, **kwargs):
        calls.append('attempt')
        return 4, None
    client.subscribe = subscribe
    t._mid_issuances = 65534
    try:
        with pytest.raises(MqttTransportRefused, match='subscribe failed'):
            t.subscribe('f04/diagnostic/probe')
        with pytest.raises(MqttTransportUnavailable, match='shared MID issuance budget exhausted'):
            t.subscribe('f04/diagnostic/probe')
        assert calls == ['attempt']
    finally:
        t.close()


def test_real_paho_public_calls_share_ids_across_reconnect(broker_world):
    from threading import Event
    from tests.f04_broker_support import client_connect
    run = broker_world['run']
    client = client_connect(run, device_cert=run.gateway_cert, device_key=run.gateway_key,
                            client_id='d48-public-mid-lifecycle')
    try:
        r1, mid1 = client.subscribe('agrisense/up/d48-a', qos=1)
        assert r1 == 0
        publication = client.publish('f04/diagnostic/d48-inert', b'inert', qos=1)
        assert publication.rc == 0
        r2, mid2 = client.subscribe('agrisense/up/d48-b', qos=1)
        assert r2 == 0 and (mid1, publication.mid, mid2) == (1, 2, 3)
        publication.wait_for_publish(timeout=8)
        assert publication.is_published()
        client.disconnect(); client.loop_stop()
        connected = Event()
        client.on_connect = lambda c, u, flags, reason, props: connected.set() if reason.value == 0 else None
        assert client.reconnect() == 0
        client.loop_start()
        assert connected.wait(8)
        r3, mid3 = client.subscribe('agrisense/up/d48-c', qos=1)
        assert r3 == 0 and mid3 == 4
    finally:
        client.disconnect(); client.loop_stop()


def test_wrong_paho_source_refused_before_network(monkeypatch):
    import iot.f04_mqtt_adapter as adapter
    from tests.f04_broker_support import BrokerClock
    from test_f04_mqtt_adapter import _verifier
    clock = BrokerClock()
    transport = adapter.MqttTransport(config=adapter.BrokerConfig(ca_cert='/unused'),
                                      verifier=_verifier(clock), clock=clock)
    monkeypatch.setattr(adapter, '_sha256', lambda _data: '0'*64)
    try:
        with pytest.raises(adapter.MqttTransportRefused, match='unsupported Paho MID lifecycle'):
            transport.connect()
        assert transport._client is None
    finally:
        transport.close()
