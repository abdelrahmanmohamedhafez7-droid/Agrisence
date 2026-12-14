"""Owner-backed normal gateway submission; publication remains explicitly closed."""
from dataclasses import replace

import pytest
import f04_lifecycle_support as L
from iot import f03_ledger, f03_outbox
from iot.f04_gateway import GatewayRefused
from test_f04_owner_stop_admission import world


class Transport:
    class _config:
        trusted_prefix=L.TRUSTED
        require_trusted_forwarding=True
    def __init__(self): self.sent=[]
    def receive(self,timeout_s): return None
    def dispatch(self,frame): self.sent.append(frame)
    def close(self): pass


def gateway(ledger,pump,now):
    transport=Transport()
    instance=L.integrated_gateway(executor=None,environment=L.BROKER_ENV,transport=transport,
        clock=lambda:now,ledger_conn=ledger,enforce_preflight=False,
        domain_domains={'pump':{'service':pump,'farm':'farm-1','plot':'plot-1'}})
    return instance,transport


def test_normal_gateway_admits_issues_binds_and_still_refuses_dispatch(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    issued=gw.issue_command(submission=stop)
    assert issued.outcome=='recorded'
    with pump.store._connect() as c:
        row=c.execute('SELECT state FROM pump_stop_authorizations').fetchone()
        binding=c.execute('SELECT command_id,wire_sha256 FROM pump_stop_command_bindings').fetchone()
        assert row[0]=='queued' and binding[0]==issued.command.command_id
        assert binding[1]==ledger.execute('SELECT wire_sha256 FROM f03_command_ledger WHERE command_id=?',(issued.command.command_id,)).fetchone()[0]
    repeat=gw.issue_command(submission=stop)
    assert repeat.outcome=='idempotent_replay' and repeat.command.command_id==issued.command.command_id
    claim=f03_outbox.claim_specific(ledger,issued.command.command_id,1,owner_token='owner',
        now_utc=now.isoformat().replace('+00:00','Z'))
    verdict=gw.dispatch_claimed(claim,owner_token='owner')
    assert verdict['wire']=='not_attempted' and not transport.sent


def test_invalid_lineage_refused_before_f03_submission(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    changed=replace(stop,parameters={**stop.parameters,'stop_run_command_id':'wrong'})
    before=ledger.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0]
    with pytest.raises(GatewayRefused,match='stop_owner_admission_refused'):
        gw.issue_command(submission=changed)
    assert ledger.execute('SELECT count(*) FROM f03_command_ledger').fetchone()[0]==before
    assert not transport.sent


def test_owner_changed_after_admission_before_submission_is_not_binding_authority(world,monkeypatch):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    original=f03_ledger.submit
    def changing_owner(conn,submission,**kw):
        pump.transition(op['operation_id'],event_type='fail',event_id='safety-before-submit',
            expected_version=op['version'],farm=op['farm'],plot=op['plot'],now=now,
            simulation=True,simulation_confirmed=True,evidence={'reason':'protective fault'})
        return original(conn,submission,**kw)
    monkeypatch.setattr(f03_ledger,'submit',changing_owner)
    with pytest.raises(GatewayRefused,match='stop_owner_binding_refused'):
        gw.issue_command(submission=stop)
    row=ledger.execute("SELECT command_id FROM f03_command_ledger WHERE request_id=?",(stop.request_id,)).fetchone()
    assert row is not None
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_command_bindings').fetchone()[0]==0
    claim=f03_outbox.claim_specific(ledger,row[0],1,owner_token='owner',now_utc=now.isoformat().replace('+00:00','Z'))
    assert gw.dispatch_claimed(claim,owner_token='owner')['wire']=='not_attempted'
    assert not transport.sent


def test_interruption_after_admission_before_f03_can_resume_exact_request(world,monkeypatch):
    pump,ledger,stop,now,path,op=world
    gw,_=gateway(ledger,pump,now)
    original=f03_ledger.submit
    def interrupt(*args,**kwargs): raise RuntimeError('injected before F03 commit')
    monkeypatch.setattr(f03_ledger,'submit',interrupt)
    with pytest.raises(GatewayRefused,match='submit_refused'):
        gw.issue_command(submission=stop)
    assert f03_ledger.find_by_request(ledger,stop.scope,stop.request_id) is None
    with pump.store._connect() as c:
        assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='authorized'
    monkeypatch.setattr(f03_ledger,'submit',original)
    result=gw.issue_command(submission=stop)
    assert result.outcome=='recorded'
    with pump.store._connect() as c:
        assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='queued'


def test_interruption_after_wire_before_owner_binding_recovers_same_command(world,monkeypatch):
    pump,ledger,stop,now,path,op=world
    gw,_=gateway(ledger,pump,now)
    original=pump.bind_stop_command
    def interrupt(**kwargs): raise RuntimeError('injected before owner binding')
    monkeypatch.setattr(pump,'bind_stop_command',interrupt)
    with pytest.raises(GatewayRefused,match='stop_owner_binding_refused'):
        gw.issue_command(submission=stop)
    prior=f03_ledger.find_by_request(ledger,stop.scope,stop.request_id)
    assert prior is not None
    monkeypatch.setattr(pump,'bind_stop_command',original)
    replay=gw.issue_command(submission=stop)
    assert replay.outcome=='idempotent_replay' and replay.command.command_id==prior.command_id
    with pump.store._connect() as c:
        assert c.execute('SELECT command_id FROM pump_stop_command_bindings').fetchone()[0]==prior.command_id


def test_uncertain_owner_intent_cannot_be_reissued_via_gateway(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    issued=gw.issue_command(submission=stop)
    claim=f03_outbox.claim_specific(ledger,issued.command.command_id,1,owner_token='owner',
        now_utc=now.isoformat().replace('+00:00','Z'))
    pump.record_stop_publication_intent(ledger=ledger,submission=stop,command_id=issued.command.command_id,
        attempt_no=claim.attempt_no,owner_token='owner',now=now)
    with pytest.raises(GatewayRefused,match='stop_owner_admission_refused'):
        gw.issue_command(submission=stop)
    assert gw.dispatch_claimed(claim,owner_token='owner')['wire']=='not_attempted'
    assert not transport.sent
    with pump.store._connect() as c:
        assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
        assert c.execute('SELECT count(*) FROM pump_stop_publication_intents').fetchone()[0]==1


def test_dispatch_consumes_exact_owner_claim_without_creating_intent(world,monkeypatch):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='owner',
                                     now_utc=now.isoformat().replace('+00:00','Z'))
    calls=[]; original=pump.validate_queued_stop_claim
    def checked(**kwargs):
        calls.append(kwargs)
        return original(**kwargs)
    monkeypatch.setattr(pump,'validate_queued_stop_claim',checked)
    verdict=gw.dispatch_claimed(claim,owner_token='owner')
    assert verdict['reason']=='stop_original_run_gate_unavailable' and len(calls)==1
    assert calls[0]['command_id']==command.command_id and calls[0]['owner_token']=='owner'
    row=ledger.execute('SELECT reserved_at_utc FROM f03_command_outbox WHERE command_id=?',(command.command_id,)).fetchone()
    assert row[0] is None and not transport.sent
    with pump.store._connect() as c:
        assert c.execute('SELECT count(*) FROM pump_stop_publication_intents').fetchone()[0]==0
        assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='queued'


def test_dispatch_claim_check_detects_owner_protective_fail(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    cmd=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,cmd.command_id,1,owner_token='owner',now_utc=now.isoformat().replace('+00:00','Z'))
    pump.transition(op['operation_id'],event_type='fail',event_id='claim-fail',expected_version=op['version'],
        farm=op['farm'],plot=op['plot'],now=now,simulation=True,simulation_confirmed=True,evidence={'reason':'safety'})
    verdict=gw.dispatch_claimed(claim,owner_token='owner')
    assert verdict['reason']=='stop_owner_claim_refused' and verdict['wire']=='not_attempted'
    assert 'terminal' in verdict['detail'] and not transport.sent


def test_dispatch_claim_check_detects_authority_replacement(world):
    from f04_test_support import record_f03_authority
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    cmd=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,cmd.command_id,1,owner_token='owner',now_utc=now.isoformat().replace('+00:00','Z'))
    record_f03_authority(ledger,device_id='dev-1',session_id='new-session',authority_revision=2)
    verdict=gw.dispatch_claimed(claim,owner_token='owner')
    assert verdict['reason']=='stop_owner_claim_refused' and verdict['wire']=='not_attempted'
    assert 'authority' in verdict['detail'] and not transport.sent


def test_dispatch_claim_check_rejects_prior_reservation(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    cmd=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,cmd.command_id,1,owner_token='owner',now_utc=now.isoformat().replace('+00:00','Z'))
    f03_outbox._reserve_for_send(ledger,claim,now.isoformat().replace('+00:00','Z'))
    verdict=gw.dispatch_claimed(claim,owner_token='owner')
    assert verdict['reason']=='stop_owner_claim_refused' and verdict['wire']=='not_attempted'
    assert 'unreserved' in verdict['detail'] and not transport.sent


def test_missing_issued_wire_remains_unbound_without_replacement_and_original_lineage_survives(world,monkeypatch):
    from iot import f03_connected
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    run_id=stop.parameters['stop_run_command_id']
    original=f03_connected.bind_issued_wire
    def interrupt(*args,**kwargs): raise RuntimeError('injected issued-wire binding failure')
    monkeypatch.setattr(f03_connected,'bind_issued_wire',interrupt)
    with pytest.raises(GatewayRefused,match='issued_wire_binding_refused'):
        gw.issue_command(submission=stop)
    prior=f03_ledger.find_by_request(ledger,stop.scope,stop.request_id)
    assert prior is not None
    assert ledger.execute('SELECT wire_payload FROM f03_command_ledger WHERE command_id=?',(prior.command_id,)).fetchone()[0] is None
    run=f03_ledger.get_command(ledger,run_id)
    assert run is not None and run.disposition=='SUPERSEDED'
    assert ledger.execute('SELECT resolved FROM f03_domain_link WHERE command_id=?',(run_id,)).fetchone()[0]
    monkeypatch.setattr(f03_connected,'bind_issued_wire',original)
    with pytest.raises(GatewayRefused,match='stop_owner_binding_refused'):
        gw.issue_command(submission=stop)
    assert f03_ledger.find_by_request(ledger,stop.scope,stop.request_id).command_id==prior.command_id
    assert len(f03_ledger.commands_for_operation(ledger,op['operation_id'],scoped_to=stop.scope))==2
    assert pump.get(op['operation_id'],now=now)['status']=='simulated_running'
    assert not transport.sent


def test_authority_change_between_issuance_and_binding_leaves_no_owner_binding(world,monkeypatch):
    from iot import f03_connected
    from f04_test_support import record_f03_authority
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    original=f03_connected.bind_issued_wire
    def replacement(*args,**kwargs):
        result=original(*args,**kwargs)
        record_f03_authority(ledger,device_id='dev-1',session_id='new-session',authority_revision=2)
        return result
    monkeypatch.setattr(f03_connected,'bind_issued_wire',replacement)
    with pytest.raises(GatewayRefused,match='stop_owner_binding_refused'):
        gw.issue_command(submission=stop)
    prior=f03_ledger.find_by_request(ledger,stop.scope,stop.request_id)
    assert prior is not None
    with pump.store._connect() as c:
        assert c.execute('SELECT count(*) FROM pump_stop_command_bindings').fetchone()[0]==0
    assert pump.get(op['operation_id'],now=now)['status']=='simulated_running' and not transport.sent


def test_gateway_restart_reuses_down_sequence_and_device_refuses_stop(world,tmp_path):
    """Actual issued wires expose the non-durable gateway sequence boundary.

    No MQTT or owner lifecycle completion is claimed by this control.
    """
    import hashlib
    import json
    import rfc8785
    from iot import f01_contracts as F01
    from iot.f04_main_node import DurablePumpReceiver, MainNodeSimulator, PumpReceiverRefused
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)  # a new Gateway after the fixture issued its run
    stop_cmd=gw.issue_command(submission=stop).command
    def wire(command_id):
        row=ledger.execute('SELECT wire_payload,wire_session_id,wire_sha256 FROM f03_command_ledger WHERE command_id=?',(command_id,)).fetchone()
        content=json.loads(bytes(row[0]))
        assert hashlib.sha256(rfc8785.dumps(content)).hexdigest()==row[2]
        return rfc8785.dumps({'content':content,'session_id':row[1],'sha256':row[2]})
    raw_run=wire(stop.parameters['stop_run_command_id'])
    raw_stop=wire(stop_cmd.command_id)
    deploy=F01.Deployment('simulation',L.BROKER_ENV)
    run_msg=F01.validate_message(raw_run,expected_deployment=deploy,expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    stop_msg=F01.validate_message(raw_stop,expected_deployment=deploy,expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    assert run_msg.sequence==stop_msg.sequence==1
    node=MainNodeSimulator(run_msg.node_id,run_msg.boot_id,run_msg.session_id,
        environment=L.BROKER_ENV,binding_revision=run_msg.binding_revision)
    receiver=DurablePumpReceiver(path=tmp_path/'sequence.sqlite',node=node,resource_key=run_msg.body.resource.resource_key,create=True)
    node.receive_pump_command(receiver,raw_run,now=now)
    with pytest.raises(PumpReceiverRefused,match='sequence is stale'):
        node.receive_pump_command(receiver,raw_stop,now=now)
    assert receiver.snapshot(node,now=now)['state']=='running'
    assert not transport.sent  # production stop gates stayed closed
