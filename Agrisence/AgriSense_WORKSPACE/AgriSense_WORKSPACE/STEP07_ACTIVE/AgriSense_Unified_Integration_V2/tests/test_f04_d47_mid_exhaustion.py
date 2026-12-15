"""Synthetic complete MID-space exhaustion controls; no Paho internals modified.

These exercise adapter state only. They do not stand in for real MQTT wire or
partial MID-reuse/lost-ACK qualification.
"""
import pytest
from iot.f04_mqtt_adapter import MqttTransportUnavailable, MqttPrePublishRefused
from iot.f04_transport import OutboundFrame
from test_f04_d41_owner_rendezvous import make_transport


def test_all_publication_mids_retired_refuses_before_publish():
    transport, client, _ = make_transport([])
    transport._ack_retired.update(range(1, 65536))
    calls = []
    client.publish = lambda *a, **kw: calls.append((a, kw))
    frame = OutboundFrame(raw_payload=b'inert', topic='f04/diagnostic/probe', delivery_kind='telemetry')
    try:
        with pytest.raises(MqttPrePublishRefused, match='MID space exhausted'):
            transport.dispatch(frame, timeout_s=.05)
        assert calls == []
    finally:
        transport.close()


def test_all_subscription_mids_retired_refuses_before_subscribe():
    transport, client, _ = make_transport([7])
    transport._suback_retired.update(range(1, 65536))
    try:
        with pytest.raises(MqttTransportUnavailable, match='MID space exhausted'):
            transport.subscribe('f04/diagnostic/probe', timeout_s=.05)
        assert client.submits.empty()
        assert client.mids.qsize() == 1
    finally:
        transport.close()


def test_last_unretired_publication_mid_still_completes():
    from types import SimpleNamespace
    from threading import Event
    from test_f04_d41_owner_rendezvous import spawn
    transport, client, owner = make_transport([])
    transport._ack_retired.update(range(1, 65535))
    invoked = Event()
    def publish(*args, **kwargs):
        invoked.set()
        return SimpleNamespace(rc=0, mid=65535)
    client.publish = publish
    frame = OutboundFrame(raw_payload=b'inert', topic='f04/diagnostic/probe', delivery_kind='telemetry')
    thread, outcome = spawn(lambda: transport.dispatch(frame, timeout_s=3))
    try:
        assert invoked.wait(2)
        owner.call(lambda: transport._on_publish(client, None, 65535, SimpleNamespace(value=0)))
        thread.join(3)
        result = outcome.get(timeout=1)
        assert result[0] == 'ok', result
        assert result[1].transport_reference == '65535'
    finally:
        thread.join(3)
        transport.close()


def test_last_unretired_subscription_mid_still_completes():
    from test_f04_d41_owner_rendezvous import spawn
    transport, client, owner = make_transport([65535])
    transport._suback_retired.update(range(1, 65535))
    thread, outcome = spawn(lambda: transport.subscribe('f04/diagnostic/probe', timeout_s=3))
    try:
        assert client.submits.get(timeout=2) == ('f04/diagnostic/probe', 65535)
        owner.call(lambda: transport._on_subscribe(client, None, 65535, [1]))
        thread.join(3)
        result = outcome.get(timeout=1)
        assert result[0] == 'ok', result
        assert result[1]['mid'] == 65535
    finally:
        thread.join(3)
        transport.close()
