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


def _normal_run(tmp_path, f04_plugin_path, *, qualified, revoke=False, replay_check=False, stale=False, regress=False, expire=False, owner_fail=False, ordering_probe=False, inflight_probe=False, late_owner_probe=False):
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
        verifier=L.verifier_for(run,clock, device_id='dev-1',
            credential_id='cred-1' if qualified else None)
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
        if revoke:
            from iot.f02_sessions import SyntheticPrincipal
            principal=SyntheticPrincipal(L.BROKER_ENV, 'principal', 1)
            gw._coordinator.revoke_under_lease(node_id=NODE, mutation=lambda:
                executor.revoke_session(principal, 's1', claimed_node=NODE).result(timeout=30))
        replay_attempts=[]
        if replay_check:
            import pytest, sqlite3
            original_consume=pump.consume_reserved_stop_publication
            def twice(**kwargs):
                result=original_consume(**kwargs)
                with pytest.raises(sqlite3.IntegrityError, match='stop admission already consumed'):
                    original_consume(**kwargs)
                replay_attempts.append(True)
                return result
            pump.consume_reserved_stop_publication=twice
        if expire:
            original_admit=pump.admit_reserved_stop_publication
            def expire_clock(**kwargs):
                result=original_admit(**kwargs)
                gw._clock=lambda: clock()+timedelta(minutes=2)
                return result
            pump.admit_reserved_stop_publication=expire_clock
        if owner_fail:
            original_admit=pump.admit_reserved_stop_publication
            def fail_owner(**kwargs):
                result=original_admit(**kwargs)
                pump.transition(status['operation_id'], event_type='fail', event_id='protection-after-admission',
                    expected_version=status['version'], farm='farm-1', plot='plot-1', now=clock(),
                    simulation=True, simulation_confirmed=True, evidence={'reason':'protective fault'})
                return result
            pump.admit_reserved_stop_publication=fail_owner
        if regress:
            original_admit=pump.admit_reserved_stop_publication
            def regress_clock(**kwargs):
                result=original_admit(**kwargs)
                gw._clock=lambda: clock()-timedelta(days=1)
                return result
            pump.admit_reserved_stop_publication=regress_clock
        if stale:
            original_admit=pump.admit_reserved_stop_publication
            def supersede(**kwargs):
                result=original_admit(**kwargs)
                record_f03_authority(ledger, device_id='dev-1', session_id='new-session', authority_revision=2)
                return result
            pump.admit_reserved_stop_publication=supersede
        if ordering_probe:
            from unittest.mock import patch
            from iot.f04_transport import OutboundFrame
            from iot.f02_sessions import SyntheticPrincipal
            from iot import f03_connected
            from threading import Event
            import pytest
            called=Event(); revoked=Event(); published=[]
            original_frame=OutboundFrame.for_command
            original_publish=transport._client.publish
            def record_publish(*args, **kwargs):
                published.append((args,kwargs))
                return original_publish(*args,**kwargs)
            def revoke_between(**kwargs):
                if not called.is_set():
                    called.set()
                    assert NODE not in gw._coordinator.leases._owners
                    with pump.store._connect() as c:
                        assert c.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0]==1
                    row=ledger.execute('SELECT state,reserved_at_utc,sent_at_utc FROM f03_command_outbox WHERE command_id=?',(issued.command_id,)).fetchone()
                    assert row[0]=='CLAIMED' and row[1] and row[2] is None
                    assert f03_connected.current_authority(ledger,NODE).session_id=='s1'
                    principal=SyntheticPrincipal(L.BROKER_ENV,'principal',1)
                    gw._coordinator.revoke_under_lease(node_id=NODE,mutation=lambda:
                        executor.revoke_session(principal,'s1',claimed_node=NODE).result(timeout=30))
                    with pytest.raises(Exception):
                        executor.authorize_session(principal,'s1',claimed_node=NODE).result(timeout=30)
                    assert not published
                    revoked.set()
                return original_frame(**kwargs)
            with patch.object(OutboundFrame,'for_command',side_effect=revoke_between), \
                 patch.object(transport._client,'publish',side_effect=record_publish):
                stop_verdict=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            assert called.is_set() and revoked.is_set()
            assert stop_verdict['wire']=='not_attempted' and stop_verdict['retry_eligible'] is False
            assert published==[] and device.process_one(timeout=.3) is None
            with receiver._connect() as c:
                assert c.execute("SELECT count(*) FROM device_commands WHERE intent='stop'").fetchone()[0]==0
                assert c.execute('SELECT state FROM device_pump').fetchone()[0]=='running'
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0]==1
            return
        if late_owner_probe:
            from unittest.mock import patch
            from iot.f04_transport import OutboundFrame
            original_frame=OutboundFrame.for_command
            original_publish=transport._client.publish
            invoked=[]; failed=[]
            def fail_before_publish(**kwargs):
                if not failed:
                    with pump.store._connect() as c:
                        assert c.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0]==1
                    result=pump.transition(status['operation_id'],event_type='fail',event_id='failure-after-consumption',
                        expected_version=status['version'], farm='farm-1', plot='plot-1', now=clock(),
                        simulation=True, simulation_confirmed=True, evidence={'reason':'protective fault'})
                    assert result['status']=='failed'
                    failed.append(True)
                return original_frame(**kwargs)
            def record_publish(*args, **kwargs):
                invoked.append(True)
                return original_publish(*args, **kwargs)
            with patch.object(OutboundFrame,'for_command',side_effect=fail_before_publish), \
                 patch.object(transport._client,'publish',side_effect=record_publish):
                stop_verdict=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            assert failed and stop_verdict['wire']=='not_attempted' and not invoked
            assert device.process_one(timeout=.3) is None
            with receiver._connect() as c:
                assert c.execute("SELECT count(*) FROM device_commands WHERE intent='stop'").fetchone()[0]==0
                assert c.execute('SELECT state FROM device_pump').fetchone()[0]=='running'
            return
        if inflight_probe:
            from unittest.mock import patch
            from threading import Event, Thread
            from iot.f02_sessions import SyntheticPrincipal
            completed=Event(); errors=[]; worker=[]
            original_publish=transport._client.publish
            original_callback=transport._client.on_publish
            def revoke_after_publish():
                try:
                    principal=SyntheticPrincipal(L.BROKER_ENV,'principal',1)
                    gw._coordinator.revoke_under_lease(node_id=NODE,mutation=lambda:
                        executor.revoke_session(principal,'s1',claimed_node=NODE).result(timeout=30))
                except Exception as exc:
                    errors.append(exc)
                finally:
                    completed.set()
            def publish_and_revoke(*args, **kwargs):
                result=original_publish(*args,**kwargs)
                thread=Thread(target=revoke_after_publish)
                worker.append(thread); thread.start()
                return result
            def hold_puback(*args):
                assert completed.wait(8), 'authority lease remained held while waiting for PUBACK'
                original_callback(*args)
            transport._client.on_publish=hold_puback
            try:
                with patch.object(transport._client,'publish',side_effect=publish_and_revoke):
                    stop_verdict=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            finally:
                transport._client.on_publish=original_callback
            assert completed.is_set() and not errors and len(worker)==1
            worker[0].join(3)
            assert stop_verdict['wire']=='transmitted'
            assert device.process_one(timeout=8)
            with receiver._connect() as c:
                assert c.execute('SELECT state FROM device_pump').fetchone()[0]=='stopped'
            return
        stop_verdict=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
        if not qualified or revoke or stale or regress or expire or owner_fail:
            assert stop_verdict['wire']=='not_attempted' and stop_verdict['retry_eligible'] is False
            assert receiver.snapshot(node,now=clock())['state']=='running'
            assert device.process_one(timeout=.3) is None
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0]==0
            return
        assert stop_verdict['wire']=='transmitted', stop_verdict
        if replay_check:
            assert replay_attempts == [True]
        execution=device.process_one(timeout=8)
        assert execution and receiver.snapshot(node,now=clock())['state']=='stopped'
        receipts=[]
        for _ in range(2):
            delivery=transport.receive(timeout_s=8)
            assert delivery is not None
            receipts.append(gw.admit_receipt(delivery,source_id='normal-stop'))
        assert [item['outcome'] for item in receipts]==['acknowledged','recorded'], receipts
        assert all(item['applied']['command_id']==issued.command_id for item in receipts)
        assert receipts[0]['domain_reconciliation']=='stop_correlated_ack'
        assert receipts[1]['domain_reconciliation']=='stop_observation_unqualified'
        assert receipts[1]['applied']['reason']=='REPORTED_UNKNOWN'
        stop_link=DomainLinkStore(ledger).get(issued.command_id)
        assert stop_link is not None and stop_link.resolved and stop_link.operation_id==status['operation_id']
        assert DomainLinkStore(ledger).get(cmd.command_id)==link
        # Reconstruction uses persisted evidence, does not resend or advance owner.
        recovered=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,transport=transport,
             clock=clock,ledger_conn=ledger,enforce_preflight=False,domain_domains=domains)
        result=recovered._domain_coordinator.reconcile_on_receipt(issued,kind='result')
        assert result['axis']=='stop_observation_unqualified' and result['domain_advanced'] is False
        # The inbox does not durably preserve the authenticated transport principal
        # or F02 session verdict; it cannot alone authorize owner observation.
        from iot import f03_inbox
        from iot.f04_domain_reconciliation import DomainReconciliationRefused
        import pytest
        result_rows=[json.loads(r[3]) for r in f03_inbox.receipts_for(ledger,issued.command_id) if r[1]=='result']
        assert len(result_rows)==1 and result_rows[0]['reported_state']=='stopped'
        assert all(k not in result_rows[0] for k in ('principal_ref','credential_version','session_id','boot_id','binding_revision'))
        with pytest.raises(DomainReconciliationRefused,match='summary_contradicts_durable_receipt'):
            recovered._domain_coordinator.reconcile_on_receipt(issued,kind='result',outcome='failed')
        assert DomainLinkStore(ledger).get(issued.command_id)==stop_link
        assert pump.get(status['operation_id'],now=clock())['status']=='simulated_running'
        if replay_check:
            again=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            assert again['wire']=='not_attempted' and device.process_one(timeout=.3) is None
            with receiver._connect() as c:
                assert c.execute("SELECT count(*) FROM device_commands WHERE intent='stop'").fetchone()[0]==1
            assert ledger.execute('SELECT count(*) FROM f03_command_outbox WHERE command_id=?',
                                  (issued.command_id,)).fetchone()[0]==1
        with pump.store._connect() as c:
            assert c.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==1
            assert c.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0]==1
        assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
    finally:
        if device:device.close()
        if protection:protection.close()
        if transport:transport.close()
        if executor:executor.__exit__(None,None,None)
        if ledger:ledger.close()
        harness.stop()


def test_normal_run_receiver_result_reconciles_original_owner(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True)


def test_normal_run_stop_without_credential_correspondence_remains_closed(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=False)


def test_normal_stop_revoked_f02_session_cannot_publish(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, revoke=True)


def test_normal_stop_admission_cannot_be_consumed_twice(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, replay_check=True)


def test_normal_stop_superseded_f03_authority_after_admission_cannot_publish(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, stale=True)


def test_normal_stop_clock_regression_after_admission_cannot_publish(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, regress=True)


def test_normal_stop_expired_at_handoff_cannot_publish(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, expire=True)


def test_normal_stop_owner_failure_after_admission_cannot_publish(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, owner_fail=True)


def test_revocation_between_consumption_and_handoff(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, ordering_probe=True)


def test_handoff_releases_authority_lease_before_puback(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, inflight_probe=True)


def test_owner_failure_after_consumption_before_handoff_refuses(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, late_owner_probe=True)
