"""Bounded authenticated broker receiver tests, not production gateway authorization."""
from datetime import datetime, timezone
from queue import Queue, Empty
from threading import Event
import time

import pytest

from f04_broker_support import client_connect, requires_broker
from iot import f01_contracts as F01
from iot.f04_device_mqtt import DeviceMqttReceiver, DeviceMqttRefused
from iot.f04_main_node import DurablePumpReceiver, MainNodeSimulator
from scripts.f04_broker.broker_harness import BrokerHarness
from services.pump_simulation import resource_key
from test_f04_device_pump_receiver import command


@pytest.fixture
def connected(tmp_path, f04_plugin_path):
    harness = BrokerHarness(directory=tmp_path/'broker',devices=[('d1','device-one'),('d2','device-two')],
        node_for=lambda d: {'d1':'node-1','d2':'node-2'}[d], plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+','agrisense/down/+'),device_trusted_downlinks=True)
    run=harness.start()
    node=MainNodeSimulator('node-1','boot-1','session-1',binding_revision=2)
    key=resource_key('farm-1','plot-1')
    receiver=DurablePumpReceiver(path=tmp_path/'device.sqlite',node=node,resource_key=key,create=True)
    from iot.f04_device_protection import SimulationProtectionLoop
    protection=SimulationProtectionLoop(receiver=receiver,node=node).start()
    adapter=DeviceMqttReceiver(node=node,receiver=receiver,host=run.host,port=run.port,supervisor=protection,
        ca_cert=run.ca_cert,certfile=run.device_certs['d1'],keyfile=run.device_keys['d1'],gateway_principal='f04-gateway')
    adapter.start()
    gateway=client_connect(run,device_cert=run.gateway_cert,device_key=run.gateway_key,client_id='qual-gateway')
    received=Queue(); subscribed=Event()
    gateway.on_message=lambda c,u,m:received.put((m.topic,bytes(m.payload)))
    gateway.on_subscribe=lambda c,u,mid,reasons,props:subscribed.set()
    gateway.subscribe('f04/trusted/agrisense/up/node-1',qos=1)
    assert subscribed.wait(8)
    attacker=client_connect(run,device_cert=run.device_certs['d2'],device_key=run.device_keys['d2'],client_id='attacker')
    try:
        yield run,node,receiver,adapter,gateway,attacker,received,key
    finally:
        attacker.disconnect();attacker.loop_stop();gateway.disconnect();gateway.loop_stop();adapter.close();protection.close();harness.stop()


def send(client,topic,raw,retain=False):
    info=client.publish(topic,raw,qos=1,retain=retain)
    info.wait_for_publish(timeout=8)
    assert info.is_published()


@requires_broker
def test_broker_run_stop_and_receiver_generated_evidence(connected):
    run,node,r,adapter,gateway,attacker,received,key=connected
    now=datetime.now(timezone.utc)
    run_raw=command(now,key)
    send(gateway,adapter.down,run_raw)
    result=adapter.process_one(timeout=8)
    assert result and not result['duplicate']
    assert r.snapshot(node,now=datetime.now(timezone.utc))['state']=='running'
    first=[received.get(timeout=8) for _ in range(2)]
    # Gateway receives broker-forwarded uplink bytes, not test-created results.
    from iot.f04_mqtt_adapter import MqttTransport, ReceivedMessage
    for (topic,payload),kind in zip(first,('ack','result')):
        env=MqttTransport._read_trusted_envelope(adapter._decoder,ReceivedMessage(topic,payload,1,False))
        assert env['publisher']=='device-one' and env['source_topic']==adapter.up
        assert env['payload']==result[kind]
        incoming=F01.validate_message(run_raw,expected_deployment=F01.Deployment('simulation','broker'),expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        out=F01.validate_message(env['payload'],expected_deployment=F01.Deployment('simulation','broker'),expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        F01.correlate_command_claims(incoming,out)
    stop=command(now,key,version=2,intent='pump_stop',command_id='stop',sequence=2)
    send(gateway,adapter.down,stop)
    completed=adapter.process_one(timeout=8)
    assert completed and r.snapshot(node,now=datetime.now(timezone.utc))['state']=='stopped'
    assert received.get(timeout=8) and received.get(timeout=8)


@requires_broker
def test_unauthorized_publisher_and_wrong_topic_have_no_effect(connected):
    run,node,r,adapter,gateway,attacker,received,key=connected
    now=datetime.now(timezone.utc); raw=command(now,key)
    # ACLs deny both device-origin downlink and forged trusted namespace.
    send(attacker,adapter.down,raw)
    send(attacker,adapter.trusted_topic,b'{"f04_authenticated":true}')
    send(gateway,'agrisense/down/node-2',raw)
    assert adapter.process_one(timeout=1) is None
    assert r.snapshot(node,now=datetime.now(timezone.utc))['state']=='idle'
    # A broker-origin envelope from another authenticated principal is refused too.
    # This simulates an ACL misconfiguration locally, not a forged TLS identity.
    import base64,json
    payload=json.dumps({'f04_authenticated':True,'f04_publisher':'device-two',
        'f04_source_topic':adapter.down,'f04_payload_b64':base64.b64encode(raw).decode(),
        'f04_payload_len':len(raw),'f04_retain':False}).encode()
    adapter.queue.put((adapter._generation,adapter.trusted_topic,payload,False))
    with pytest.raises(DeviceMqttRefused,match='publisher'):
        adapter.process_one(timeout=1)
    assert r.snapshot(node,now=datetime.now(timezone.utc))['state']=='idle'


@requires_broker
def test_delayed_stop_a_cannot_stop_b_over_actual_broker(connected):
    run,node,r,adapter,gateway,attacker,received,key=connected
    now=datetime.now(timezone.utc)
    def execute(raw):
        send(gateway,adapter.down,raw)
        response=adapter.process_one(timeout=8)
        assert response
        received.get(timeout=8); received.get(timeout=8)
        return response
    execute(command(now,key))
    execute(command(now,key,version=2,intent='pump_stop',command_id='stop-a',sequence=2))
    execute(command(now,key,operation='op-b',command_id='run-b',sequence=3))
    send(gateway,adapter.down,command(now,key,version=3,intent='pump_stop',command_id='late-a',sequence=4))
    from iot.f04_main_node import PumpReceiverRefused
    with pytest.raises(PumpReceiverRefused,match='active original operation'):
        adapter.process_one(timeout=8)
    state=r.snapshot(node,now=datetime.now(timezone.utc))
    assert state['state']=='running' and state['operation_id']=='op-b'


@requires_broker
def test_broker_duplicate_replays_generated_evidence_and_expiry_refused(connected):
    from datetime import timedelta
    from iot.f04_main_node import PumpReceiverRefused
    run,node,r,adapter,gateway,attacker,received,key=connected
    now=datetime.now(timezone.utc); raw=command(now,key)
    send(gateway,adapter.down,raw); first=adapter.process_one(timeout=8)
    received.get(timeout=8);received.get(timeout=8)
    send(gateway,adapter.down,raw); second=adapter.process_one(timeout=8)
    assert second['duplicate'] and second['result']==first['result']
    received.get(timeout=8);received.get(timeout=8)
    expired=command(now,key,operation='other',command_id='expired',sequence=2,expires=now+timedelta(milliseconds=1))
    time.sleep(.01)
    send(gateway,adapter.down,expired)
    with pytest.raises(PumpReceiverRefused,match='expired'):
        adapter.process_one(timeout=8)
    assert r.snapshot(node,now=datetime.now(timezone.utc))['operation_id']=='op-a'


@requires_broker
def test_supervised_timeout_after_device_broker_disconnect(connected):
    from iot.f04_device_protection import SimulationProtectionLoop
    run,node,r,adapter,gateway,attacker,received,key=connected
    now=datetime.now(timezone.utc)
    send(gateway,adapter.down,command(now,key,duration=1))
    adapter.process_one(timeout=8)
    received.get(timeout=8);received.get(timeout=8)
    with SimulationProtectionLoop(receiver=r,node=node,interval_s=.02) as guard:
        adapter.close()  # no subsequent MQTT processing
        until=time.monotonic()+4
        while time.monotonic()<until:
            with r._connect() as conn:
                state=conn.execute('SELECT state FROM device_pump').fetchone()[0]
                ended=conn.execute('SELECT ended_at FROM device_operations').fetchone()[0]
            if state=='failed': break
            time.sleep(.02)
        assert state=='failed' and ended is not None and guard.failure is None


@requires_broker
def test_committed_effect_survives_lost_uplink_and_history_is_recoverable(connected, monkeypatch):
    run,node,r,adapter,gateway,attacker,received,key=connected
    now=datetime.now(timezone.utc)
    send(gateway,adapter.down,command(now,key))
    until=time.monotonic()+8
    while adapter.queue.empty() and time.monotonic()<until: time.sleep(.01)
    assert not adapter.queue.empty()
    # Drop the real MQTT connection only after the receiver has committed, at
    # the first evidence publication. This preserves the lost-uplink obligation
    # without asking the receiver to effect a known-disconnected queued command.
    original_publish=adapter.client.publish
    def drop_after_commit(*args,**kwargs):
        adapter.close()
        return original_publish(*args,**kwargs)
    monkeypatch.setattr(adapter.client,'publish',drop_after_commit)
    with pytest.raises(DeviceMqttRefused,match='publication unavailable'):
        adapter.process_one(timeout=1)
    saved=r.historical_evidence(node,command_id='cmd-a')
    assert saved['historical']
    with r._connect() as conn:
        assert conn.execute('SELECT state FROM device_pump').fetchone()[0]=='running'
        assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0]==1
    assert received.empty()


@requires_broker
def test_reconnect_requires_new_subscription_and_rejects_old_queued_command(connected):
    """Real broker and reconnect: old queued downlink cannot become an effect."""
    run,node,r,adapter,gateway,attacker,received,key=connected
    raw=command(datetime.now(timezone.utc),key)
    send(gateway,adapter.down,raw)
    until=time.monotonic()+8
    while adapter.queue.empty() and time.monotonic()<until: time.sleep(.01)
    assert not adapter.queue.empty()
    old_generation=adapter._generation
    adapter.client.disconnect()
    until=time.monotonic()+8
    while adapter._connected.is_set() and time.monotonic()<until: time.sleep(.01)
    assert not adapter._connected.is_set() and not adapter._subscribed.is_set()
    adapter.client.loop_stop()
    assert adapter.client.reconnect()==adapter._mqtt.MQTT_ERR_SUCCESS
    adapter.client.loop_start()
    assert adapter._connected.wait(8) and adapter._subscribed.wait(8)
    assert adapter._generation>old_generation
    with pytest.raises(DeviceMqttRefused,match='stale or unready'):
        adapter.process_one(timeout=1)
    assert r.snapshot(node,now=datetime.now(timezone.utc))['state']=='idle'
    send(gateway,adapter.down,raw)
    result=adapter.process_one(timeout=8)
    assert result and not result['duplicate']
    assert r.snapshot(node,now=datetime.now(timezone.utc))['state']=='running'
    assert received.get(timeout=8) and received.get(timeout=8)


@requires_broker
def test_duplicate_stop_delivery_reuses_device_history_without_second_effect(connected):
    run,node,r,adapter,gateway,attacker,received,key=connected
    now=datetime.now(timezone.utc)
    send(gateway,adapter.down,command(now,key))
    assert adapter.process_one(timeout=8)
    received.get(timeout=8);received.get(timeout=8)
    raw=command(now,key,version=2,intent='pump_stop',command_id='stop-repeat',sequence=2)
    send(gateway,adapter.down,raw);first=adapter.process_one(timeout=8)
    received.get(timeout=8);received.get(timeout=8)
    with r._connect() as conn:
        before=tuple(conn.execute('SELECT state,ended_at FROM device_operations WHERE operation_id=?',('op-a',)).fetchone())
    send(gateway,adapter.down,raw);second=adapter.process_one(timeout=8)
    received.get(timeout=8);received.get(timeout=8)
    with r._connect() as conn:
        after=tuple(conn.execute('SELECT state,ended_at FROM device_operations WHERE operation_id=?',('op-a',)).fetchone())
        assert conn.execute('SELECT count(*) FROM device_commands WHERE command_id=?',('stop-repeat',)).fetchone()[0]==1
    assert not first['duplicate'] and second['duplicate'] and first['result']==second['result']
    assert before==after and after[0]=='stopped'


@requires_broker
def test_known_disconnected_receiver_does_not_execute_queued_command(connected):
    run,node,r,adapter,gateway,attacker,received,key=connected
    send(gateway,adapter.down,command(datetime.now(timezone.utc),key))
    until=time.monotonic()+8
    while adapter.queue.empty() and time.monotonic()<until: time.sleep(.01)
    assert not adapter.queue.empty()
    adapter.close()
    with pytest.raises(DeviceMqttRefused,match='stale or unready'):
        adapter.process_one(timeout=1)
    assert r.snapshot(node,now=datetime.now(timezone.utc))['state']=='idle'
    with r._connect() as conn:
        assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0]==0
    assert received.empty()


@requires_broker
def test_failed_clock_supervision_refuses_broker_delivered_effect(connected):
    """A real authenticated downlink cannot execute after the supervisor fails."""
    from datetime import timedelta
    from iot.f04_main_node import PumpReceiverRefused
    run,node,r,adapter,gateway,attacker,received,key=connected
    adapter.supervisor.clock=lambda:datetime.now(timezone.utc)-timedelta(days=1)
    until=time.monotonic()+4
    while adapter.supervisor.failure is None and time.monotonic()<until: time.sleep(.01)
    assert isinstance(adapter.supervisor.failure,PumpReceiverRefused)
    send(gateway,adapter.down,command(datetime.now(timezone.utc),key))
    with pytest.raises(DeviceMqttRefused,match='supervision'):
        adapter.process_one(timeout=8)
    with r._connect() as conn:
        assert conn.execute('SELECT state FROM device_pump').fetchone()[0]=='idle'
        assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0]==0
    assert received.empty()


@requires_broker
def test_stopped_supervisor_refuses_broker_delivered_effect(connected):
    run,node,r,adapter,gateway,attacker,received,key=connected
    adapter.supervisor.close()
    send(gateway,adapter.down,command(datetime.now(timezone.utc),key))
    with pytest.raises(DeviceMqttRefused,match='supervision'):
        adapter.process_one(timeout=8)
    with r._connect() as conn:
        assert conn.execute('SELECT state FROM device_pump').fetchone()[0]=='idle'
        assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0]==0
    assert received.empty()


@requires_broker
def test_absent_supervisor_refuses_broker_delivered_effect(connected):
    run,node,r,adapter,gateway,attacker,received,key=connected
    supervisor=adapter.supervisor
    adapter.supervisor=None
    try:
        send(gateway,adapter.down,command(datetime.now(timezone.utc),key))
        with pytest.raises(DeviceMqttRefused,match='supervision'):
            adapter.process_one(timeout=8)
        with r._connect() as conn:
            assert conn.execute('SELECT state FROM device_pump').fetchone()[0]=='idle'
            assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0]==0
        assert received.empty()
    finally:
        adapter.supervisor=supervisor


@requires_broker
def test_foreign_supervisor_refuses_broker_delivered_effect(connected, tmp_path):
    from iot.f04_device_protection import SimulationProtectionLoop
    run,node,r,adapter,gateway,attacker,received,key=connected
    other=DurablePumpReceiver(path=tmp_path/'other.sqlite',node=node,resource_key=key,create=True)
    foreign=SimulationProtectionLoop(receiver=other,node=node).start()
    supervisor=adapter.supervisor
    adapter.supervisor=foreign
    try:
        send(gateway,adapter.down,command(datetime.now(timezone.utc),key))
        with pytest.raises(DeviceMqttRefused,match='supervision'):
            adapter.process_one(timeout=8)
        with r._connect() as conn:
            assert conn.execute('SELECT state FROM device_pump').fetchone()[0]=='idle'
            assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0]==0
        assert received.empty()
    finally:
        adapter.supervisor=supervisor
        foreign.close()
