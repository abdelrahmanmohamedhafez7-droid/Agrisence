"""Experimental D41 candidate connection lifecycle controls, not acceptance."""
from threading import Event, Thread
from types import SimpleNamespace
import pytest
from tests.f04_broker_support import BrokerClock
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport, MqttTransportUnavailable
from test_f04_mqtt_adapter import _verifier


def make(run=None):
    clock=BrokerClock()
    kw = dict(ca_cert='/unused') if run is None else dict(host='127.0.0.1', port=run.port,
        ca_cert=run.ca_cert, certfile=run.gateway_cert, keyfile=run.gateway_key,
        client_id='d42-double-connect-guard')
    return MqttTransport(config=BrokerConfig(**kw), verifier=_verifier(clock), clock=clock)


def test_real_broker_repeated_connect_refused_without_leaking_owner(broker_world):
    transport=make(broker_world['run'])
    try:
        transport.connect(); original=transport._network_owner
        with pytest.raises(MqttTransportUnavailable, match='already started'):
            transport.connect()
        assert transport._network_owner is original and original._thread.is_alive()
    finally:
        transport.close()
    assert not original._thread.is_alive()


def test_stale_client_publish_callback_cannot_complete_current_waiter():
    transport=make(); transport._connect_started=True
    current=object(); stale=object(); transport._client=current
    event=Event(); transport._ack_events[7]=event
    # A controlled callback input, not a broker PUBACK or wire claim.
    transport._on_publish(stale, None, 7, SimpleNamespace(value=0))
    assert not event.is_set() and 7 not in transport._ack_results
    transport._on_publish(current, None, 7, SimpleNamespace(value=0))
    assert event.is_set() and transport._ack_results[7].value == 0


def test_close_during_connect_fences_completion_without_second_owner(monkeypatch):
    transport=make(); in_connect=Event(); release=Event(); closing=Event(); errors=[]
    def connect_once(*, timeout_s):
        in_connect.set(); assert release.wait(3); return {'connected': True}
    def cancel_waiters(): closing.set()
    monkeypatch.setattr(transport, '_connect_once', connect_once)
    monkeypatch.setattr(transport, '_cancel_suback_waiters', cancel_waiters)
    def connect():
        try: transport.connect()
        except Exception as exc: errors.append(exc)
    caller=Thread(target=connect); caller.start(); assert in_connect.wait(2)
    closer=Thread(target=transport.close); closer.start(); assert closing.wait(2)
    assert closer.is_alive()
    release.set(); caller.join(3); closer.join(3)
    assert not caller.is_alive() and not closer.is_alive()
    assert len(errors)==1 and isinstance(errors[0], MqttTransportUnavailable)
    assert 'closed during connection' in str(errors[0])
    with pytest.raises(MqttTransportUnavailable, match='already started or closed'):
        transport.connect()
