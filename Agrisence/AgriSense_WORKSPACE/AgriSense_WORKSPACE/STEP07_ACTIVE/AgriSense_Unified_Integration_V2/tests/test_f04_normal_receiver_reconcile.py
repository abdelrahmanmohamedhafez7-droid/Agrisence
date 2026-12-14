"""Real broker/device run prefix of the normal lifecycle; no manual transitions."""
from datetime import datetime,timedelta,timezone
from iot.f04_main_node import MainNodeSimulator,DurablePumpReceiver
from iot.f04_device_mqtt import DeviceMqttReceiver
from iot.f04_domain_reconciliation import pump_domain,domains_for
from iot import f03_outbox
from scripts.f04_broker.broker_harness import BrokerHarness
from f04_test_support import NODE,record_f03_authority
from test_f04_pump_lifecycle import _pump_service,_prepare,_submission,_iso
from test_f04_pump_connected import _fresh_tank
import f04_lifecycle_support as L


def test_normal_run_receiver_result_reconciles_original_owner(tmp_path,f04_plugin_path):
    assert f04_plugin_path is not None
    harness=BrokerHarness(directory=tmp_path/'broker',devices=[('d1','device-one')],
        node_for=lambda d:NODE,plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+','agrisense/down/+'),device_trusted_downlinks=True)
    run=harness.start();ledger=None;transport=None;device=None;executor=None;protection=None
    try:
        clock=lambda:datetime.now(timezone.utc)
        ledger=L.admitted_ledger(tmp_path,name='normal-run-ledger')
        record_f03_authority(ledger,device_id='dev-1')
        pump=_pump_service(tmp_path,name='normal-run-owner.sqlite')
        auth=_prepare(ledger,pump,'normal-run',now=_iso(clock()))
        node=MainNodeSimulator(NODE,'b1','s1',binding_revision=1)
        receiver=DurablePumpReceiver(path=tmp_path/'normal-device.sqlite',node=node,
            resource_key=auth['resource_key'],create=True)
        from iot.f04_device_protection import SimulationProtectionLoop
        protection=SimulationProtectionLoop(receiver=receiver,node=node,clock=clock).start()
        device=DeviceMqttReceiver(node=node,receiver=receiver,host=run.host,port=run.port,supervisor=protection,
            ca_cert=run.ca_cert,certfile=run.device_certs['d1'],keyfile=run.device_keys['d1'],
            gateway_principal='f04-gateway',clock=clock)
        device.start()
        verifier=L.verifier_for(run,clock)
        transport=L.transport(run,clock,verifier,client_id='normal-run-gateway')
        transport.connect();transport.subscribe(L.TRUSTED+'agrisense/up/#',qos=1)
        import iot.f04_broker_verifier as BV
        BV.install(verifier)
        domains=domains_for(pump_domain(service=pump,farm='farm-1',plot='plot-1',water_source=_fresh_tank))
        from iot.f02_b23_executor import SimulationExecutor
        root=L.provision(tmp_path,name='normal-run-f02');L.open_session(root)
        executor=SimulationExecutor(root,environment=L.BROKER_ENV,capacity=8);executor.__enter__()
        gw=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,transport=transport,
             clock=clock,ledger_conn=ledger,enforce_preflight=False,domain_domains=domains)
        cmd=gw.issue_command(submission=_submission(auth,request_id='normal-run',
             expires_at=_iso(clock()+timedelta(hours=1)))).command
        claim=f03_outbox.claim_specific(ledger,cmd.command_id,1,owner_token='worker',now_utc=_iso(clock()))
        verdict=gw.dispatch_claimed(claim,owner_token='worker')
        assert verdict['wire']=='transmitted',verdict
        execution=device.process_one(timeout=8)
        assert execution and receiver.snapshot(node,now=clock())['state']=='running'
        receipts=[]
        for _ in range(2):
            delivery=transport.receive(timeout_s=8)
            assert delivery is not None
            receipts.append(gw.admit_receipt(delivery,source_id='normal-run'))
        status=pump.get(auth['operation_id'],now=clock())
        assert [item['outcome'] for item in receipts]==['acknowledged','recorded']
        assert receipts[0]['domain_reconciled'] is False
        assert receipts[1]['domain_reconciliation']=='result_running'
        assert status['status']=='simulated_running'
        account=pump.accounting_for_resource(auth['resource_key'],now=clock())
        assert account['delivered_today_ml']==0
        # Reconstruct the normal gateway; no owner state is manually advanced.
        from dataclasses import replace
        from iot.f03_contracts import OperationIdentity
        from iot.f03_domain import DomainLinkStore
        link=DomainLinkStore(ledger).get(cmd.command_id)
        assert link is not None and link.resolved
        stop=replace(_submission(auth,request_id='normal-stop',
            expires_at=_iso(clock()+timedelta(seconds=60))), intent='pump_stop',
            operation=OperationIdentity(status['operation_id'],status['version']),
            parameters={'stop_operation_id':status['operation_id'],
                        'stop_operation_version':status['version'],
                        'stop_run_command_id':cmd.command_id,
                        'stop_target_event_id':link.event_id})
        gw=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,transport=transport,
             clock=clock,ledger_conn=ledger,enforce_preflight=False,domain_domains=domains)
        issued=gw.issue_command(submission=stop).command
        assert issued.command_id != cmd.command_id
        import json
        run_content=json.loads(bytes(ledger.execute('SELECT wire_payload FROM f03_command_ledger WHERE command_id=?',(cmd.command_id,)).fetchone()[0]))
        stop_content=json.loads(bytes(ledger.execute('SELECT wire_payload FROM f03_command_ledger WHERE command_id=?',(issued.command_id,)).fetchone()[0]))
        assert stop_content['sequence']>run_content['sequence'] and stop_content['body']['parameters']=={}
        stop_claim=f03_outbox.claim_specific(ledger,issued.command_id,1,owner_token='stop-worker',now_utc=_iso(clock()))
        stop_verdict=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
        assert stop_verdict['wire']=='not_attempted' and stop_verdict['retry_eligible'] is False
        assert receiver.snapshot(node,now=clock())['state']=='running'
        with pump.store._connect() as c:
            assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
            assert c.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==1
        assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
    finally:
        if device:device.close()
        if protection:protection.close()
        if transport:transport.close()
        if executor:executor.__exit__(None,None,None)
        if ledger:ledger.close()
        harness.stop()
