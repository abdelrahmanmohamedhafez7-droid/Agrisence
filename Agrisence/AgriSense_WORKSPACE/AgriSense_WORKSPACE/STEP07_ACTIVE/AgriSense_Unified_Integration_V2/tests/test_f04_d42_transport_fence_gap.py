"""Real-broker regression control for the D42 low-level transport/assignment gap.

With the qualified assignment-bound sender fence active, unbound low-level
transports cannot publish to the effecting downlink namespace. A test-only
bypass mutation causally reproduces the original D42 gap, proving the fence is
what prevents dual-transport publication.
"""
import pytest
from tests.f04_broker_support import BrokerClock
import f04_lifecycle_support as L
from iot import f03_schema
from iot import f04_sender_fence
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_transport import OutboundFrame, TransportError
from test_f04_mqtt_adapter import _verifier


def test_two_real_transports_can_publish_without_assignment_capability(broker_world, tmp_path, monkeypatch):
    run = broker_world['run']; clock = BrokerClock()
    holder = L.admitted_ledger(tmp_path, name='d42-fence-assignment')
    def create(client_id):
        return MqttTransport(config=BrokerConfig(host='127.0.0.1', port=run.port,
            ca_cert=run.ca_cert, certfile=run.gateway_cert, keyfile=run.gateway_key,
            client_id=client_id), verifier=_verifier(clock), clock=clock)
    first = create('d42-fence-first'); second = create('d42-fence-second')
    try:
        f03_schema.require_live_owned_handle(holder, consumer='d42-fence-control')
        first.connect(); second.connect()
        f1 = OutboundFrame(raw_payload=b'd42-inert-telemetry-one', topic='agrisense/down/n', delivery_kind='telemetry')
        f2 = OutboundFrame(raw_payload=b'd42-inert-telemetry-two', topic='agrisense/down/n', delivery_kind='telemetry')
        # Qualified sender fence closes the D42 gap: neither unbound transport may publish.
        with pytest.raises(TransportError):
            first.dispatch(f1, timeout_s=8)
        with pytest.raises(TransportError):
            second.dispatch(f2, timeout_s=8)
        assert first.sent == () and second.sent == ()
        # Causal discriminator: bypassing f04_sender_fence restores the D42 gap.
        monkeypatch.setattr(f04_sender_fence, 'authorize', lambda *a, **kw: holder)
        assert first.dispatch(f1, timeout_s=8).outcome == 'dispatched'
        assert second.dispatch(f2, timeout_s=8).outcome == 'dispatched'
        assert first.sent[-1]['wire_sha256'] != second.sent[-1]['wire_sha256']
        f03_schema.require_live_owned_handle(holder, consumer='d42-fence-control')
    finally:
        first.close(); second.close(); holder.close()
