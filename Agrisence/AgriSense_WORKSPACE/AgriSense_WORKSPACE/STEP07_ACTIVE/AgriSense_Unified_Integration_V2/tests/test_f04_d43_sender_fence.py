"""Focused experimental assignment-bound MQTT sender controls."""
from dataclasses import replace
import pytest
from tests.f04_broker_support import BrokerClock
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_transport import OutboundFrame, TransportError, TransportUnavailable
from test_f04_mqtt_adapter import _verifier
from test_f04_normal_receiver_reconcile import _normal_run


def test_real_independent_transport_cannot_publish_command_or_disguised_downlink(broker_world):
    run=broker_world['run']; clock=BrokerClock()
    t=MqttTransport(config=BrokerConfig(host='127.0.0.1', port=run.port, ca_cert=run.ca_cert,
        certfile=run.gateway_cert, keyfile=run.gateway_key, client_id='d43-unbound'),
        verifier=_verifier(clock),clock=clock)
    try:
        t.connect()
        command=OutboundFrame.for_command(raw_payload=b'inert',topic='agrisense/down/n',
            expires_at_utc='2026-12-06T00:10:00Z',now_utc=clock.now_utc)
        spoof=OutboundFrame(raw_payload=b'inert',topic='agrisense/down/n',delivery_kind='telemetry')
        alias=OutboundFrame(raw_payload=b'inert',topic='custom/control/n',delivery_kind='telemetry')
        for frame in (command,spoof,alias):
            with pytest.raises(TransportError): t.dispatch(frame)
        assert t.sent == ()
    finally: t.close()


def test_real_gateway_sender_owner_close_and_second_transport_are_fenced(tmp_path,f04_plugin_path,monkeypatch):
    from iot import f04_sender_fence as fence
    from iot.f03_schema import OwnershipRecordError
    original=fence.authorize; observed=[]
    def check(transport,adapter,frame):
        holder=original(transport,adapter,frame)
        if not observed:
            observed.append(True)
            # An established effecting transport retains the owner's lifetime lease.
            with pytest.raises(OwnershipRecordError, match='close effecting transport'):
                holder.close()
            assert not holder._closed
            rival=MqttTransport(config=replace(transport._config,client_id='d43-rival'),
                verifier=transport._verifier,clock=transport._clock)
            try:
                rival.connect()
                with pytest.raises(TransportUnavailable):
                    rival.dispatch(frame,_sender_adapter=adapter)
                assert rival.sent == ()
            finally: rival.close()
        return holder
    monkeypatch.setattr(fence,'authorize',check)
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True)
    assert observed and not fence._bindings
