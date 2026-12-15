"""Controlled D41 rendezvous and SUBACK-isolation tests; no physical device."""
import queue
import sqlite3
import threading

import pytest
from tests.f04_broker_support import BrokerClock
from test_f04_mqtt_adapter import _verifier
from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport, MqttTransportRefused, MqttTransportUnavailable
from iot.f04_mqtt_lifecycle import LifecycleStopped, MqttNetworkOwner


class FakeClient:
    def __init__(self, mids=()):
        self.mids = queue.Queue()
        for mid in mids: self.mids.put(mid)
        self.submits = queue.Queue()
        self.wake = threading.Event()
    def loop(self, timeout):
        self.wake.wait(min(timeout, .01)); self.wake.clear(); return 0
    def subscribe(self, topic, qos):
        mid = self.mids.get_nowait(); self.submits.put((topic, mid)); return 0, mid
    def disconnect(self): return 0
    def reconnect(self): return 0


def make_transport(mids):
    client = FakeClient(mids); owner = MqttNetworkOwner(client)
    clock = BrokerClock()
    t = MqttTransport(config=BrokerConfig(ca_cert='/unused', diagnostic_only=True), verifier=_verifier(clock), clock=clock)
    t._client = client; t._network_owner = owner; owner.start()
    return t, client, owner


def spawn(target):
    result = queue.Queue()
    def run():
        try: result.put(('ok', target()))
        except Exception as exc: result.put(('error', exc))
    thread = threading.Thread(target=run); thread.start()
    return thread, result


def test_reservation_waits_before_caller_authority_and_excludes_other_network_jobs():
    client = FakeClient(); owner = MqttNetworkOwner(client); owner.start()
    blocked = threading.Event(); release = threading.Event(); acquired = threading.Event()
    first, r1 = spawn(lambda: owner.call(lambda: (blocked.set(), release.wait(3))))
    assert blocked.wait(2)
    order = []
    def caller():
        with owner.reserve_publication() as slot:
            acquired.set(); order.append(('authority', threading.get_ident()))
            return slot.call(lambda: order.append(('publish', threading.get_ident())))
    second, r2 = spawn(caller)
    assert not acquired.is_set()
    release.set(); first.join(3); second.join(3)
    try:
        assert not second.is_alive() and r2.get()[0] == 'ok'
        assert [x[0] for x in order] == ['authority', 'publish']
        assert order[0][1] == order[1][1]
    finally: owner.close()


def test_reservation_refusal_never_invokes_publish_and_sqlite_stays_caller_owned():
    client = FakeClient(); owner = MqttNetworkOwner(client); owner.start()
    connection = sqlite3.connect(':memory:'); connection.execute('create table authority (valid integer)')
    connection.execute('insert into authority values (0)')
    calls = []
    try:
        with pytest.raises(ValueError, match='revoked'):
            with owner.reserve_publication() as slot:
                if not connection.execute('select valid from authority').fetchone()[0]:
                    raise ValueError('revoked')
                slot.call(lambda: calls.append('publish'))
        assert not calls
        assert owner.call(lambda: 'alive') == 'alive'
    finally: connection.close(); owner.close()


def test_close_cancels_ready_reservation_before_start():
    client = FakeClient(); owner = MqttNetworkOwner(client); owner.start(); calls = []
    with owner.reserve_publication() as slot:
        owner.close()
        with pytest.raises(LifecycleStopped, match='cancelled'):
            slot.call(lambda: calls.append('publish'))
    assert calls == []


def test_distinct_concurrent_subacks_keep_success_and_refusal_correlated():
    t, client, owner = make_transport([11, 12])
    a, ra = spawn(lambda: t.subscribe('topic/a', timeout_s=3))
    b, rb = spawn(lambda: t.subscribe('topic/b', timeout_s=3))
    try:
        sent = dict(client.submits.get(timeout=2) for _ in range(2))
        owner.call(lambda: t._on_subscribe(client, None, sent['topic/b'], [0x87]))
        owner.call(lambda: t._on_subscribe(client, None, sent['topic/a'], [1]))
        a.join(3); b.join(3)
        av, bv = ra.get(timeout=1), rb.get(timeout=1)
        assert av[0] == 'ok' and av[1]['topic'] == 'topic/a' and av[1]['granted_qos'] == 1
        assert bv[0] == 'error' and isinstance(bv[1], MqttTransportRefused)
        assert not t._suback_waiters
    finally: t.close(); a.join(3); b.join(3)


def test_timed_out_suback_and_reused_mid_are_never_attributed_to_new_call():
    t, client, owner = make_transport([17, 17])
    try:
        with pytest.raises(MqttTransportUnavailable, match='SUBACK'):
            t.subscribe('topic/old', timeout_s=.01)
        assert client.submits.get(timeout=1) == ('topic/old', 17)
        owner.call(lambda: t._on_subscribe(client, None, 17, [1]))
        with pytest.raises(MqttTransportUnavailable, match='reused'):
            t.subscribe('topic/new', timeout_s=1)
        assert client.submits.get(timeout=1) == ('topic/new', 17)
        assert not t._suback_waiters and 17 in t._suback_retired
    finally: t.close()


def test_disconnect_wakes_pending_subscription_without_claiming_ack():
    t, client, owner = make_transport([18])
    thread, result = spawn(lambda: t.subscribe('topic/pending', timeout_s=3))
    try:
        assert client.submits.get(timeout=2) == ('topic/pending', 18)
        owner.call(lambda: t._on_disconnect(client, None))
        thread.join(2); value = result.get(timeout=1)
        assert value[0] == 'error' and isinstance(value[1], MqttTransportUnavailable)
        assert 18 in t._suback_retired and not t._suback_waiters
    finally: t.close(); thread.join(3)


def test_timed_out_puback_mid_reuse_cannot_ack_a_new_publication():
    from types import SimpleNamespace
    from iot.f04_transport import OutboundFrame
    t, client, owner = make_transport([])
    calls = []
    def publish(*args, **kwargs):
        calls.append(args[0]); return SimpleNamespace(rc=0, mid=21)
    client.publish = publish
    frame = OutboundFrame(raw_payload=b'test', topic='f04/diagnostic/test', delivery_kind='telemetry')
    try:
        with pytest.raises(MqttTransportUnavailable, match='no PUBACK'):
            t.dispatch(frame, timeout_s=.01)
        owner.call(lambda: t._on_publish(client, None, 21, SimpleNamespace(value=0)))
        with pytest.raises(MqttTransportUnavailable, match='reused publication MID'):
            t.dispatch(frame, timeout_s=1)
        assert len(calls) == 2 and 21 in t._ack_retired and not t._ack_events
    finally: t.close()


def test_real_broker_concurrent_subscriptions_are_individually_acknowledged(broker_world):
    run = broker_world['run']; clock = BrokerClock()
    transport = MqttTransport(config=BrokerConfig(host='127.0.0.1', port=run.port,
        ca_cert=run.ca_cert, certfile=run.gateway_cert, keyfile=run.gateway_key,
        client_id='d41-concurrent-subscriptions'), verifier=_verifier(clock), clock=clock)
    try:
        transport.connect()
        a, ra = spawn(lambda: transport.subscribe('agrisense/up/a', timeout_s=8))
        b, rb = spawn(lambda: transport.subscribe('agrisense/up/b', timeout_s=8))
        a.join(10); b.join(10)
        assert not a.is_alive() and not b.is_alive()
        av, bv = ra.get(timeout=1), rb.get(timeout=1)
        assert av[0] == bv[0] == 'ok', (av, bv)
        assert av[1]['topic'] == 'agrisense/up/a' and bv[1]['topic'] == 'agrisense/up/b'
        assert av[1]['mid'] != bv[1]['mid'] and not transport._suback_waiters
    finally: transport.close()


def test_active_publication_close_reports_deadline_without_falsely_cancelling():
    import time
    client = FakeClient(); owner = MqttNetworkOwner(client); owner.start()
    active = threading.Event(); finish = threading.Event(); returned = threading.Event()
    def caller():
        with owner.reserve_publication() as slot:
            def active_publish():
                active.set()
                assert finish.wait(3)
                return 'operation-returned'
            result = slot.call(active_publish)
            returned.set()
            return result
    thread, result = spawn(caller)
    assert active.wait(2)
    start = time.monotonic()
    try:
        with pytest.raises(LifecycleStopped, match='deadline'):
            owner.close(timeout=.03)
        elapsed = time.monotonic() - start
        assert elapsed < 1 and not returned.is_set() and thread.is_alive()
        with pytest.raises(LifecycleStopped):
            with owner.reserve_publication(timeout=.1): pass
        print('D41_ACTIVE_CLOSE', {'elapsed_s': elapsed, 'state': 'STARTED',
              'caller_still_owns_outcome': True, 'termination_proven': False})
    finally:
        finish.set(); thread.join(3); owner.close()
    assert result.get(timeout=1) == ('ok', 'operation-returned')


def test_revocation_while_reservation_pending_is_seen_before_publication():
    from contextlib import contextmanager
    from iot.f04_transport import OutboundFrame
    t, client, owner = make_transport([])
    blocked = threading.Event(); release = threading.Event(); queued = threading.Event()
    publications = []; authority = {'valid': True}
    client.publish = lambda *a, **k: publications.append(a)
    blocker, _ = spawn(lambda: owner.call(lambda: (blocked.set(), release.wait(3))))
    assert blocked.wait(2)
    original_put = owner._queue.put
    def put(job): original_put(job); queued.set()
    owner._queue.put = put
    @contextmanager
    def handoff():
        if not authority['valid']: raise ValueError('authority revoked')
        yield
    frame = OutboundFrame(raw_payload=b'test', topic='f04/diagnostic/test', delivery_kind='telemetry')
    sender, result = spawn(lambda: t.dispatch(frame, handoff_context=handoff()))
    try:
        assert queued.wait(2)
        authority['valid'] = False
        release.set(); sender.join(3); blocker.join(3)
        value = result.get(timeout=1)
        assert value[0] == 'error' and str(value[1]) == 'authority revoked'
        assert not publications
    finally:
        release.set(); sender.join(3); blocker.join(3); t.close()


def test_mutation_shared_suback_waiter_misattributed_to_two_subscriptions(monkeypatch):
    """Test-only restoration of the old shared waiter demonstrates cross-talk."""
    t, client, owner = make_transport([31, 32]); proceed = threading.Event()
    def unsafe_subscribe(topic, *, timeout_s=3):
        t._suback_wait = threading.Event(); t._suback_result = None
        rc, mid = owner.call(client.subscribe, topic, qos=1)
        assert rc == 0 and proceed.wait(2)
        assert t._suback_wait.wait(timeout_s)
        return topic, mid, t._suback_result
    def unsafe_ack(_client, _userdata, mid, codes, properties=None):
        t._suback_result = codes[0]
        t._suback_wait.set()
    monkeypatch.setattr(t, 'subscribe', unsafe_subscribe)
    monkeypatch.setattr(t, '_on_subscribe', unsafe_ack)
    a, ra = spawn(lambda: t.subscribe('topic/a'))
    assert client.submits.get(timeout=2) == ('topic/a', 31)
    b, rb = spawn(lambda: t.subscribe('topic/b'))
    assert client.submits.get(timeout=2) == ('topic/b', 32)
    try:
        proceed.set()
        owner.call(lambda: t._on_subscribe(client, None, 32, [1]))
        a.join(3); b.join(3)
        av, bv = ra.get(timeout=1), rb.get(timeout=1)
        assert av == ('ok', ('topic/a', 31, 1))
        assert bv == ('ok', ('topic/b', 32, 1))
        # A single ACK for 32 produced an incorrect success for 31.
    finally: proceed.set(); a.join(3); b.join(3); t.close()
