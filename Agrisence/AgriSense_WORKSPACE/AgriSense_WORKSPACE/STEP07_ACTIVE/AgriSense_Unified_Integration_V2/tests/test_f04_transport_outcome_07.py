"""Production handoff uncertainty controls; stop transport remains closed."""
from datetime import timedelta
from queue import Queue
from threading import Event

import pytest
import f04_lifecycle_support as L
from f04_test_support import NODE, record_f03_authority
from iot import f03_outbox
from test_f04_pump_lifecycle import _pump_service, _prepare, _submission, _iso
from test_f04_stop_final_admission import prepare, reserve, admit
from test_f04_owner_stop_admission import world
from services.pump_simulation import PumpSimulationError


def test_exact_persisted_intent_is_independent_of_valid_reservation(world):
    pump,ledger,stop,now,op,cmd,claim,gw,transport=prepare(world)
    reserve(ledger,claim,now)
    # Model inconsistent historical evidence without weakening the stored schema.
    # The attempt and the supplied token remain exactly correct.
    with pump.store._connect() as c:
        sql=c.execute("SELECT sql FROM sqlite_master WHERE name='pump_stop_publication_intents_no_update'").fetchone()[0]
        c.execute('DROP TRIGGER pump_stop_publication_intents_no_update')
        c.execute("UPDATE pump_stop_publication_intents SET owner_token_sha256=?",('0'*64,))
        c.execute(sql)
    row=ledger.execute('SELECT state,owner_token,reserved_by,reserved_at_utc FROM f03_command_outbox WHERE command_id=?',(cmd.command_id,)).fetchone()
    assert tuple(row[:3])==('CLAIMED','worker','worker') and row[3]
    with pytest.raises(PumpSimulationError):
        admit(pump,ledger,stop,now,cmd)
    with pump.store._connect() as c:
        assert c.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==0
    assert not transport.sent


@pytest.mark.parametrize('failure', ['after_broker_acceptance', 'sent_persistence'])
def test_actual_mqtt_handoff_interruption_is_uncertain(trusted_broker_world,tmp_path,monkeypatch,failure):
    run=trusted_broker_world['run']; clock=L.clock(); verifier=L.verifier_for(run,clock)
    ledger=L.admitted_ledger(tmp_path,name='outcome-ledger')
    pump=_pump_service(tmp_path,name='outcome-owner.sqlite')
    auth=_prepare(ledger,pump,'outcome-run',now=_iso(clock()))
    record_f03_authority(ledger,device_id='dev-1')
    transport=L.transport(run,clock,verifier,client_id='outcome-gateway')
    from f04_broker_support import client_connect
    received,subscribed=Queue(),Event()
    device=client_connect(run,device_cert=run.device_certs['d1'],device_key=run.device_keys['d1'],client_id='outcome-observer')
    device.on_message=lambda c,u,m: received.put(bytes(m.payload))
    device.on_subscribe=lambda c,u,mid,reasons,props: subscribed.set()
    device.subscribe('agrisense/down/'+NODE,qos=1)
    assert subscribed.wait(8)
    try:
        transport.connect(); transport.subscribe(L.TRUSTED+'#',qos=1)
        gw=L.integrated_gateway(executor=None,environment=L.BROKER_ENV,transport=transport,
            clock=clock,ledger_conn=ledger,enforce_preflight=False)
        command=gw.issue_command(submission=_submission(auth,request_id='outcome-command',
            expires_at=_iso(clock()+timedelta(hours=1)))).command
        claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=_iso(clock()))
        if failure=='after_broker_acceptance':
            # The supported gateway deliberately calls the class method to
            # prevent instance-level dispatch replacement. Inject at that real
            # handoff instead, retaining the actual broker/PUBACK observation.
            from iot.f04_mqtt_adapter import MqttTransport
            original=MqttTransport.dispatch
            def lost(instance,frame,**kwargs):
                result=original(instance,frame,**kwargs)
                assert result.outcome=='dispatched'
                raise RuntimeError('lost local response after PUBACK')
            monkeypatch.setattr(MqttTransport,'dispatch',lost)
        else:
            original=f03_outbox._record_decision
            def persistence(*args,**kw):
                if len(args)>4 and args[4]=='DISPATCH':
                    raise RuntimeError('local persistence interrupted after transport')
                return original(*args,**kw)
            monkeypatch.setattr(f03_outbox,'_record_decision',persistence)
        verdict=gw.dispatch_claimed(claim,owner_token='worker')
        assert verdict['outcome']=='possibly_sent' and verdict['wire']=='possibly_sent'
        assert verdict['retry_eligible'] is False and verdict['transport_entered'] is True
        assert verdict['transport_reported_dispatched'] is (failure=='sent_persistence')
        assert received.get(timeout=8)
        row=ledger.execute('SELECT state,reserved_at_utc FROM f03_command_outbox WHERE command_id=?',(command.command_id,)).fetchone()
        assert row[0]=='CLAIMED' and row[1]
        with pytest.raises(Exception):
            f03_outbox.retry_attempt(ledger,command.command_id,now_utc=_iso(clock()))
        result=gw.dispatch_claimed(claim,owner_token='worker')
        assert result['outcome']!='dispatched'
        assert received.empty()
    finally:
        device.disconnect();device.loop_stop();transport.close();ledger.close()


def test_stop_cannot_be_retried_even_after_definite_transport_refusal(world):
    pump,ledger,stop,now,path,op=world
    from test_f04_owner_gateway_submission import gateway
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    stamp=now.isoformat().replace('+00:00','Z')
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=stamp)
    # Model a historical definite refusal after reservation, without sending.
    assert f03_outbox._reserve_for_send(ledger,claim,stamp).refusal is None
    ledger.execute("UPDATE f03_command_outbox SET state='ABANDONED', failure_reason='TRANSPORT_REFUSED' WHERE command_id=?",(command.command_id,))
    assert not transport.sent
    from iot.f03_ledger import F03StateError
    with pytest.raises(F03StateError,match='pump stop retry is not authorized'):
        f03_outbox.retry_attempt(ledger,command.command_id,now_utc=stamp)
    assert ledger.execute('SELECT count(*) FROM f03_command_outbox WHERE command_id=?',(command.command_id,)).fetchone()[0]==1


def test_broker_denial_is_not_reported_as_acceptance(trusted_broker_world):
    """A real negative MQTT5 PUBACK must never become broker acceptance."""
    from f04_broker_support import journal_for
    from iot.f04_transport import OutboundFrame
    run=trusted_broker_world['run']; clock=L.clock(); verifier=L.verifier_for(run,clock)
    from iot.f04_mqtt_adapter import BrokerConfig, MqttTransport
    transport=MqttTransport(config=BrokerConfig(host=run.host,port=run.port,ca_cert=run.ca_cert,
        certfile=run.gateway_cert,keyfile=run.gateway_key,client_id='outcome-acl-denial',
        trusted_prefix=L.TRUSTED,require_trusted_forwarding=True,diagnostic_only=True),
        verifier=verifier,clock=clock)
    try:
        transport.connect()
        frame=OutboundFrame(raw_payload=b'harmless-denied-probe',topic='f04/diagnostic/forbidden',delivery_kind='telemetry')
        from iot.f04_mqtt_adapter import MqttTransportUnavailable
        with pytest.raises(MqttTransportUnavailable,match='PUBACK'):
            transport.dispatch(frame,timeout_s=8)
        journal=journal_for(run); journal.refresh()
        assert any(client=='outcome-acl-denial' for client,topic,seq in journal.denied)
        assert not transport.sent
    finally:
        transport.close()


def test_direct_outbox_refuses_untrusted_effecting_adapter(world):
    """The broker stop outbox refuses arbitrary adapters before they are called."""
    pump,ledger,stop,now,path,op=world
    from test_f04_owner_gateway_submission import gateway
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    stamp=now.isoformat().replace('+00:00','Z')
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=stamp)
    class UntrustedAdapter:
        def __init__(self): self.calls=0
        def send(self,**kw): self.calls+=1
    adapter=UntrustedAdapter()
    with pytest.raises(f03_outbox.DispatchInterrupted,match='not an authorized consumer'):
        f03_outbox.dispatch(ledger,claim,adapter,now_utc=stamp)
    assert adapter.calls==0
    row=ledger.execute('SELECT state,reserved_at_utc FROM f03_command_outbox WHERE command_id=?',(command.command_id,)).fetchone()
    assert row[0]=='CLAIMED' and row[1]
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_intents').fetchone()[0]==0
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==0
    assert not transport.sent  # adapter is only an inert counter, never an MQTT send


def test_fast_puback_cannot_overtake_waiter_registration(trusted_broker_world):
    """Deterministic callback scheduling control, not a connected delivery claim."""
    from types import SimpleNamespace
    from threading import Thread
    from iot.f04_transport import OutboundFrame
    run=trusted_broker_world['run']; clock=L.clock(); verifier=L.verifier_for(run,clock)
    transport=L.transport(run,clock,verifier,client_id='fast-puback')
    started=Event(); threads=[]
    class Client:
        def publish(self,*args,**kw):
            def callback():
                started.set()
                transport._on_publish(None,None,19,SimpleNamespace(value=0),None)
            thread=Thread(target=callback);threads.append(thread);thread.start()
            assert started.wait(2)
            return SimpleNamespace(rc=0,mid=19)
    transport._client=Client()
    result=transport.dispatch(OutboundFrame(raw_payload=b'unit',topic='unit',delivery_kind='telemetry'),timeout_s=3)
    threads[0].join(2)
    assert result.outcome=='dispatched' and not threads[0].is_alive()
    assert not transport._ack_events and not transport._ack_results


def test_missing_mqtt5_puback_reason_is_not_acceptance(trusted_broker_world):
    from types import SimpleNamespace
    from threading import Thread
    from iot.f04_transport import OutboundFrame
    from iot.f04_mqtt_adapter import MqttTransportUnavailable
    run=trusted_broker_world['run']; clock=L.clock(); verifier=L.verifier_for(run,clock)
    transport=L.transport(run,clock,verifier,client_id='missing-puback-reason')
    started=Event(); threads=[]
    class Client:
        def publish(self,*args,**kw):
            def callback():
                started.set();transport._on_publish(None,None,21)
            thread=Thread(target=callback);threads.append(thread);thread.start()
            assert started.wait(2)
            return SimpleNamespace(rc=0,mid=21)
    transport._client=Client()
    with pytest.raises(MqttTransportUnavailable,match='PUBACK'):
        transport.dispatch(OutboundFrame(raw_payload=b'unit',topic='unit',delivery_kind='telemetry'),timeout_s=3)
    threads[0].join(2)
    assert not transport.sent and not transport._ack_events and not transport._ack_results


def test_admission_commit_followed_by_lost_response_does_not_claim_absence(world,monkeypatch):
    pump,ledger,stop,now,path,op=world
    from test_f04_owner_gateway_submission import gateway
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    stamp=now.isoformat().replace('+00:00','Z')
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=stamp)
    original=pump.admit_reserved_stop_publication
    def lost(**kw):
        original(**kw)
        raise RuntimeError('lost owner response after commit')
    monkeypatch.setattr(pump,'admit_reserved_stop_publication',lost)
    result=gw.dispatch_claimed(claim,owner_token='worker')
    assert result['wire']=='not_attempted' and result['retry_eligible'] is False
    assert result['admission_observed'] is False  # not evidence it did not commit
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==1
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
    assert not transport.sent


def test_direct_outbox_rejects_effectful_sink_storage(world):
    pump,ledger,stop,now,path,op=world
    from test_f04_owner_gateway_submission import gateway
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    stamp=now.isoformat().replace('+00:00','Z')
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=stamp)
    class Effect:
        calls=0
        def append(self, item): self.calls+=1
    sink=f03_outbox.SimulationDispatchAdapter(); effect=Effect(); sink.sent=effect
    with pytest.raises(f03_outbox.DispatchInterrupted,match='not inert'):
        f03_outbox.dispatch(ledger,claim,sink,now_utc=stamp)
    assert effect.calls==0 and not transport.sent
