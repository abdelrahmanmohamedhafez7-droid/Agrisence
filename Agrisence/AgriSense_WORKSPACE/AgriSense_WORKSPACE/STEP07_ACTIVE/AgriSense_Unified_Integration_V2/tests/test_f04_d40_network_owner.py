"""Focused lifecycle ordering and causal mutation controls for D40."""
import threading
import pytest
from iot.f04_mqtt_lifecycle import LifecycleStopped, MqttNetworkOwner


class Client:
    def __init__(self):
        self.loop_entered = threading.Event()
        self.loop_release = threading.Event()
        self.loop_active = False
        self.disconnected_on = None
        self.published = threading.Event()
        self.overlap = False
        self.publish_thread = None

    def loop(self, timeout):
        self.loop_active = True
        self.loop_entered.set()
        assert self.loop_release.wait(5)
        self.loop_active = False
        return 0

    def publish(self):
        self.publish_thread = threading.current_thread().name
        self.overlap = self.loop_active
        self.published.set()
        return 'published'

    def reconnect(self):
        return 0

    def disconnect(self):
        self.disconnected_on = threading.current_thread().name
        return 0


def test_q11_owner_serializes_publish_against_network_loop():
    client = Client(); owner = MqttNetworkOwner(client)
    submitted = threading.Event(); original_put = owner._queue.put
    def put(job):
        original_put(job); submitted.set()
    owner._queue.put = put
    owner.start(); assert client.loop_entered.wait(2)
    result = []
    thread = threading.Thread(target=lambda: result.append(owner.call(client.publish)))
    thread.start(); assert submitted.wait(2)
    assert not client.published.is_set()
    client.loop_release.set(); thread.join(3)
    try:
        assert not thread.is_alive() and result == ['published']
        assert not client.overlap and client.publish_thread == 'f04-mqtt-network-owner'
    finally:
        owner.close()
    assert client.disconnected_on == 'f04-mqtt-network-owner'


def test_q12_bypassing_owner_causally_allows_publish_loop_overlap(monkeypatch):
    client = Client(); owner = MqttNetworkOwner(client)
    owner.start(); assert client.loop_entered.wait(2)
    # Deliberate test-only mutation bypasses the queue. It does not touch Paho
    # state or alter network packets; it targets the serialization mechanism.
    monkeypatch.setattr(owner, 'call', lambda fn, *args, **kwargs: fn(*args, **kwargs))
    try:
        assert owner.call(client.publish) == 'published'
        assert client.overlap and client.publish_thread != 'f04-mqtt-network-owner'
    finally:
        client.loop_release.set(); owner.close()


def test_close_refuses_hung_network_and_pending_call_never_runs():
    client = Client(); owner = MqttNetworkOwner(client)
    submitted = threading.Event(); original_put = owner._queue.put
    def put(job):
        original_put(job); submitted.set()
    owner._queue.put = put
    owner.start(); assert client.loop_entered.wait(2)
    result = []
    def invoke():
        try:
            owner.call(client.publish)
        except LifecycleStopped:
            result.append('refused')
    thread = threading.Thread(target=invoke); thread.start(); assert submitted.wait(2)
    with pytest.raises(LifecycleStopped, match='deadline'):
        owner.close(timeout=0.01)
    client.loop_release.set(); thread.join(3); owner.close()
    assert result == ['refused'] and not client.published.is_set()


def test_reentrant_owner_call_is_refused_without_deadlock():
    client = Client(); client.loop_release.set(); owner = MqttNetworkOwner(client); owner.start()
    def nested():
        with pytest.raises(LifecycleStopped, match='reentrant'):
            owner.call(client.publish)
        return 'done'
    try:
        assert owner.call(nested) == 'done'
    finally:
        owner.close()


def test_queued_command_must_not_publish_after_absolute_expiry(monkeypatch):
    """Isolated expiry/rendezvous control; sender authority is separately tested."""
    # This old unit test does not construct an admitted gateway and therefore
    # cannot satisfy the newer real-sender fence. Bypass only that fence in
    # this isolated test; the focused real gateway controls remain mandatory.
    import iot.f04_sender_fence as sender_fence
    monkeypatch.setattr(sender_fence, 'authorize', lambda *args: None)
    from types import SimpleNamespace
    from tests.f04_broker_support import BrokerClock
    from test_f04_mqtt_adapter import _verifier
    from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport, MqttPrePublishRefused
    from iot.f04_transport import OutboundFrame

    clock = BrokerClock(); client = Client(); owner = MqttNetworkOwner(client)
    published = []
    def publish(*args, **kwargs):
        published.append(kwargs['properties'].MessageExpiryInterval)
        return SimpleNamespace(rc=4, mid=1)
    client.publish = publish
    transport = MqttTransport(config=BrokerConfig(ca_cert='/unused'),
                              verifier=_verifier(clock), clock=clock)
    transport._client = client; transport._network_owner = owner
    submitted = threading.Event(); original_put = owner._queue.put
    def put(job):
        original_put(job); submitted.set()
    owner._queue.put = put
    frame = OutboundFrame.for_command(raw_payload=b'test', topic='agrisense/down/n',
        expires_at_utc='2026-12-06T00:00:02Z', now_utc=clock.now_utc)
    errors = []
    def dispatch():
        try:
            transport.dispatch(frame)
        except Exception as exc:
            errors.append(exc)
    owner.start(); assert client.loop_entered.wait(2)
    thread = threading.Thread(target=dispatch); thread.start()
    try:
        assert submitted.wait(2)
        clock.advance(3)
        client.loop_release.set(); thread.join(3)
        assert not thread.is_alive()
        assert not published, f'publish invoked after expiry with stale interval {published}'
        assert len(errors) == 1 and isinstance(errors[0], MqttPrePublishRefused)
    finally:
        client.loop_release.set(); thread.join(3); owner.close()
