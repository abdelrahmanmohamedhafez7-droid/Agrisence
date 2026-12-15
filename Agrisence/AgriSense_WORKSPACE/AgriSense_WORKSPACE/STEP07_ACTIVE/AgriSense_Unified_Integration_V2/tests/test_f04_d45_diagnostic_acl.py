"""Real mTLS/ACL controls; an isolated diagnostic identity, never production credentials."""
import os
import queue
import signal
import threading
import time
from pathlib import Path

from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
from iot.f04_transport import OutboundFrame, TransportError
from scripts.f04_broker.broker_harness import BrokerHarness
from tests.f04_broker_support import BrokerClock, client_connect
from test_f04_mqtt_adapter import _verifier
import pytest


def _subscribe(client, topic):
    event=threading.Event(); reason=[]
    def subscribed(c,u,mid,codes,props):
        reason.extend(code.value for code in codes);event.set()
    client.on_subscribe=subscribed
    rc,_=client.subscribe(topic,qos=1)
    assert rc==0 and event.wait(8) and reason and all(x<128 for x in reason)


def _publish(client, topic, payload):
    event=threading.Event(); results=[]
    def acknowledged(c,u,mid,reason,props):
        results.append((mid,reason.value));event.set()
    client.on_publish=acknowledged
    info=client.publish(topic,payload=payload,qos=1)
    assert info.rc==0 and event.wait(8)
    assert results[0][0]==info.mid
    return results[0][1]


def test_diagnostic_identity_isolated_by_actual_broker_acl(tmp_path):
    harness=BrokerHarness(directory=tmp_path/'broker',devices=[('d1','device-one'),('diag','f04-diagnostic')],
                          node_for=lambda d: 'n' if d=='d1' else 'diagnostic-only')
    run=harness.start(); clients=[]; transport=None
    try:
        # Replace the diagnostic device's initial fixture ACL with an explicitly
        # separate diagnostic scope. Preserve all normal gateway/device ACLs.
        acl=Path(run.acl_path); text=acl.read_text()
        original='user f04-diagnostic\ntopic write agrisense/up/diagnostic-only\ntopic read agrisense/down/diagnostic-only\n'
        assert original in text
        acl.write_text(text.replace(original, '') + '\nuser f04-diagnostic\ntopic readwrite f04/diagnostic/#\ntopic deny write agrisense/down/#\n')
        os.kill(harness._proc.pid,signal.SIGHUP)
        end=time.monotonic()+8
        while 'Reloading config' not in Path(run.log_path).read_text() and time.monotonic()<end:
            time.sleep(.02)
        assert 'Reloading config' in Path(run.log_path).read_text()
        diag=client_connect(run,device_cert=run.device_certs['diag'],device_key=run.device_keys['diag'],client_id='d45-diagnostic')
        watch=client_connect(run,device_cert=run.device_certs['d1'],device_key=run.device_keys['d1'],client_id='d45-device')
        gateway=client_connect(run,device_cert=run.gateway_cert,device_key=run.gateway_key,client_id='d45-gateway')
        clients.extend([diag,watch,gateway])
        dq=queue.Queue(); wq=queue.Queue()
        diag.on_message=lambda c,u,m:dq.put((m.topic,bytes(m.payload)))
        watch.on_message=lambda c,u,m:wq.put((m.topic,bytes(m.payload)))
        _subscribe(diag,'f04/diagnostic/#'); _subscribe(watch,'agrisense/down/n')
        assert _publish(diag,'f04/diagnostic/check',b'diagnostic-allowed')<128
        assert dq.get(timeout=8)==('f04/diagnostic/check',b'diagnostic-allowed')
        assert _publish(diag,'agrisense/down/n',b'diagnostic-denied')>=128
        assert _publish(gateway,'agrisense/down/n',b'gateway-positive')<128
        assert wq.get(timeout=8)==('agrisense/down/n',b'gateway-positive')
        with pytest.raises(queue.Empty): wq.get(timeout=.3)
        clock=BrokerClock()
        transport=MqttTransport(config=BrokerConfig(host=run.host,port=run.port,ca_cert=run.ca_cert,
             certfile=run.device_certs['diag'],keyfile=run.device_keys['diag'],client_id='d45-diag-adapter',
             diagnostic_only=True),verifier=_verifier(clock),clock=clock)
        transport.connect()
        for kind in ('command','telemetry'):
            frame=OutboundFrame(raw_payload=b'inert',topic='agrisense/down/n',delivery_kind=kind)
            with pytest.raises(TransportError): transport.dispatch(frame)
        assert transport.sent == ()
    finally:
        if transport is not None: transport.close()
        for client in clients:
            client.disconnect();client.loop_stop()
        harness.stop()
