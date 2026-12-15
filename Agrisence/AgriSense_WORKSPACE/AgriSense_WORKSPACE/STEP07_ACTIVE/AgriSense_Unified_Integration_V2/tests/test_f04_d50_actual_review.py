"""Actual interrupted gateway: conservative read-only D50 review and signature."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time
import pytest
pytest.importorskip("iot.f04_gateway_supervision", reason="experimental sender overlay required")
pytest.importorskip("f04_d44_connected_support", reason="experimental test fixture overlay required")

from f04_test_support import NODE, record_f03_authority
import f04_lifecycle_support as L
from iot.f02_b23_executor import SimulationExecutor
from iot.f03_schema import admit_owned, OwnershipRecordError
import sqlite3
from iot.f04_device_mqtt import DeviceMqttReceiver
from iot.f04_domain_reconciliation import domains_for, pump_domain
from iot.f04_gateway_supervision import start_gateway
from iot.f02_b1_preflight import SnapshotRejected
from iot.f04_main_node import MainNodeSimulator, DurablePumpReceiver
from scripts.f04_broker.broker_harness import BrokerHarness
from test_f04_pump_connected import _fresh_tank
from test_f04_pump_lifecycle import _pump_service, _prepare, _submission, _iso


def test_d50_actual_populated_readonly_review_and_external_signature(tmp_path, f04_plugin_path):
    stall = True
    assert f04_plugin_path is not None
    h = BrokerHarness(directory=tmp_path/'broker', devices=[('d1','device-one')],
        node_for=lambda device: NODE, plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+','agrisense/down/+'),device_trusted_downlinks=True)
    run=h.start(); process=None; device=None; protection=None
    clock=lambda:datetime.now(timezone.utc)
    try:
        ledger=L.admitted_ledger(tmp_path,name='ledger')
        record_f03_authority(ledger,device_id='dev-1')
        pump=_pump_service(tmp_path,name='owner.sqlite')
        auth=_prepare(ledger,pump,'d44-run',now=_iso(clock()))
        root=L.provision(tmp_path,name='f02'); L.open_session(root)
        verifier=L.verifier_for(run,clock,device_id='dev-1',credential_id='cred-1')
        preparation_transport=L.transport(run,clock,verifier,client_id='d44-preparation')
        domains=domains_for(pump_domain(service=pump,farm='farm-1',plot='plot-1',water_source=_fresh_tank))
        with SimulationExecutor(root,environment=L.BROKER_ENV,capacity=8) as executor:
            gateway=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,
                transport=preparation_transport,clock=clock,ledger_conn=ledger,
                enforce_preflight=False,domain_domains=domains)
            command=gateway.issue_command(submission=_submission(auth,request_id='d44-run',
                expires_at=_iso(clock()+timedelta(hours=1)))).command
        preparation_transport.close()
        assignment=ledger.assignment; ledger.close()
        node=MainNodeSimulator(NODE,'b1','s1',binding_revision=1)
        receiver=DurablePumpReceiver(path=tmp_path/'device.sqlite',node=node,
                                     resource_key=auth['resource_key'],create=True)
        from iot.f04_device_protection import SimulationProtectionLoop
        protection=SimulationProtectionLoop(receiver=receiver,node=node,clock=clock).start()
        device=DeviceMqttReceiver(node=node,receiver=receiver,host=run.host,port=run.port,supervisor=protection,
            ca_cert=run.ca_cert,certfile=run.device_certs['d1'],keyfile=run.device_keys['d1'],
            gateway_principal='f04-gateway',clock=clock)
        device.start()
        config={'f02_root':str(root),'backend_root':str(Path.cwd()),
          'broker':{'host':run.host,'port':run.port,'ca_cert':run.ca_cert,'certfile':run.gateway_cert,
                    'keyfile':run.gateway_key,'client_id':'d44-supervised',
                    'trusted_prefix':L.TRUSTED,'require_trusted_forwarding':True},
          'subscriptions':[L.TRUSTED+'agrisense/up/#'],
          'enrollments':[{'tls_subject':'device-one','principal_ref':'principal','credential_version':1,
                          'environment':'broker','node_id':NODE,'device_id':'dev-1','credential_id':'cred-1'}],
          'node_topics':{'up':'agrisense/up/{node_id}','down':'agrisense/down/{node_id}'},
          'domain_factory':'f04_d44_connected_support:domains',
          'domain_config':{'owner_db':str(tmp_path/'owner.sqlite'),
                           'stall_marker':str(tmp_path/'published') if stall else None},
          'max_loops':1000,'receive_timeout_s':0.1}
        # Independent ephemeral signer lives only in this test process.
        import subprocess
        private_key=subprocess.run(['openssl','genpkey','-algorithm','ED25519'],check=True,capture_output=True).stdout
        public_key=subprocess.run(['openssl','pkey','-pubout'],input=private_key,check=True,capture_output=True).stdout
        from iot.f03_owned_recovery import SupervisedRecoveryBinding
        binding=SupervisedRecoveryBinding(assignment=assignment,gateway_config=config,review_public_key=public_key)
        process=binding.start()
        assert process.wait_for('BROKER_SUBSCRIPTIONS_READY',20), process.observations
        from iot.f03_owned_recovery import RecoveryRefused
        with pytest.raises(RecoveryRefused, match='not confirmed terminated'):
            binding.exclusion()
        assert process.observations == ('CONTAINMENT_ESTABLISHED','F03_ADMITTED',
                                        'GATEWAY_INITIALIZED','BROKER_SUBSCRIPTIONS_READY')
        with pytest.raises(SnapshotRejected, match='ownership already held'):
            admit_owned(assignment)
        tasks=list((Path('/proc')/str(process.process.pid)/'task').iterdir())
        assert len(tasks) >= 3  # main, F02 owner, MQTT network owner
        for task in tasks:
            status=(task/'status').read_text()
            assert 'Seccomp:\t2' in status
        if stall:
            marker=tmp_path/'published'; until=time.monotonic()+12
            while not marker.exists() and process.process.poll() is None and time.monotonic()<until:
                time.sleep(.01)
            assert marker.read_text() == 'actual publish returned'
            assert device.process_one(timeout=12)
            process.request_stop()
            assert process.wait_death(.25) is None and not process.death_confirmed
            rival=start_gateway(assignment=assignment,config=config)
            try:
                assert not rival.wait_admitted(10)
                assert rival.wait_death(10) != 0
            finally:
                if not rival.death_confirmed: rival.kill_and_wait(5)
                rival.close()
            assert process.kill_and_wait(5) < 0 and process.death_confirmed
            with pytest.raises(OwnershipRecordError, match='ACTIVE|active|previous holder'):
                admit_owned(assignment)
            # F02 is owned by a separate durable managed lease in the same
            # gateway process; confirmed death does not clean its marker.
            from iot.f02_database import ProvisioningError
            from iot.f02_managed_database import ManagedSimulation
            with pytest.raises(ProvisioningError, match='runtime ownership interrupted or malformed'):
                with ManagedSimulation(root,environment=L.BROKER_ENV): pass
            conn=sqlite3.connect((assignment.root/'f03_ledger.sqlite3').as_uri()+'?mode=ro',uri=True)
            try:
                row=conn.execute('SELECT state,reserved_at_utc,sent_at_utc FROM f03_command_outbox WHERE command_id=?',
                                 (command.command_id,)).fetchone()
            finally: conn.close()
            assert row[0]=='CLAIMED' and row[1] and row[2] is None
            import base64, hashlib, json
            from iot.f03_owned_recovery import (RecoveryRefused, verify_coupled_review_signature,
                                                 _AUTH_DOMAIN, _REVIEW_ACTION, _REVIEW_POLICY, _canonical)
            from tests.f04_d42_test_authorization import _openssl
            from iot.f02_b1_preflight import sandbox_startup_lock
            from iot.f03_schema import ownership_lock
            from dataclasses import replace
            from iot.f03_owned_recovery import RecoveryExclusion, _review_database
            wrong_store=replace(binding._stores, f02_identity='0:0')
            with pytest.raises(RecoveryRefused, match='identity mismatch'):
                with RecoveryExclusion(wrong_store): pass
            wrong_assignment=replace(binding._stores.assignment,identity='0:0')
            with pytest.raises(RecoveryRefused, match='identity mismatch'):
                with RecoveryExclusion(replace(binding._stores,assignment=wrong_assignment)): pass
            with binding.exclusion() as excluded:
                assert excluded.f02.in_transaction and excluded.f03.in_transaction and excluded.owner.in_transaction
                before=[_review_database(c) for c in (excluded.f02,excluded.f03,excluded.owner)]
                packet=excluded.review_coupled(binding)
                assert before==[_review_database(c) for c in (excluded.f02,excluded.f03,excluded.owner)]
                data=json.loads(packet)
                assert data['unresolved_possible_publications'] == [[command.command_id,1,'CLAIMED',row[1],None]]
                assert data['disposition']=='CONTRADICTORY_OR_UNREVIEWABLE_STATE'
                assert data['eligible_for_authorization'] is False
                assert data['databases']['f02'] and data['databases']['f03'] and data['databases']['owner']
                assert len(data['validated_pump_observations']) == 1
                observed=data['validated_pump_observations'][0]
                assert observed['command_id']==command.command_id and observed['issued_wire_revalidated']
                assert observed['accounting_field']=='reservation_ml' and observed['stored_accounting_value']>0
            # Both actual locks are free before the independent signer is called.
            with ownership_lock(assignment.root):
                with sandbox_startup_lock(root,blocking=False): pass
            now=int(time.time())
            payload={'domain':_AUTH_DOMAIN,'review_sha256':hashlib.sha256(packet).hexdigest(),
                     'authority_sha256':hashlib.sha256(public_key).hexdigest(),
                     'action':_REVIEW_ACTION,'policy':_REVIEW_POLICY,'authorization_id':'a'*64,
                     'issued':now-1,'expires':now+120}
            signature=_openssl(key=private_key,message=_canonical(payload))
            token={'payload':payload,'signature_base64':base64.b64encode(signature).decode('ascii')}
            with binding.exclusion() as excluded:
                assert excluded.review_coupled(binding)==packet
                result=verify_coupled_review_signature(excluded,binding,token)
                assert result['signature_verified'] and not result['recovery_permitted']
                assert not result['eligible_for_authorization'] and not result['authorization_consumed']
                with pytest.raises(RecoveryRefused,match='missing or malformed'):
                    verify_coupled_review_signature(excluded,binding,None)
                expired=dict(token,payload=dict(payload,issued=now-60,expires=now-1))
                with pytest.raises(RecoveryRefused,match='expired'):
                    verify_coupled_review_signature(excluded,binding,expired)
                forged=dict(token,signature_base64=base64.b64encode(b'x'*64).decode('ascii'))
                with pytest.raises(RecoveryRefused,match='signature refused'):
                    verify_coupled_review_signature(excluded,binding,forged)
                wrong_authority=dict(token,payload=dict(payload,authority_sha256='0'*64))
                with pytest.raises(RecoveryRefused,match='fresh review or authority'):
                    verify_coupled_review_signature(excluded,binding,wrong_authority)
                other_key=subprocess.run(['openssl','genpkey','-algorithm','ED25519'],
                                         check=True,capture_output=True).stdout
                other_signature=_openssl(key=other_key,message=_canonical(payload))
                wrong_signer=dict(token,signature_base64=base64.b64encode(other_signature).decode('ascii'))
                with pytest.raises(RecoveryRefused,match='signature refused'):
                    verify_coupled_review_signature(excluded,binding,wrong_signer)
            # Corrupt a disposable relational owner scalar and require a real
            # owner/payload contradiction to be refused; restore it afterward.
            conn=sqlite3.connect(tmp_path/'owner.sqlite')
            try:
                original=conn.execute('SELECT reservation_ml FROM pump_simulation_operations WHERE operation_id=?',
                                      (auth['operation_id'],)).fetchone()[0]
                conn.execute('UPDATE pump_simulation_operations SET reservation_ml=? WHERE operation_id=?',
                             (original+1,auth['operation_id']))
                conn.commit()
            finally: conn.close()
            try:
                with binding.exclusion() as excluded:
                    with pytest.raises(RecoveryRefused,match='semantic validation failed'):
                        excluded.review_coupled(binding)
            finally:
                conn=sqlite3.connect(tmp_path/'owner.sqlite')
                try:
                    conn.execute('UPDATE pump_simulation_operations SET reservation_ml=? WHERE operation_id=?',
                                 (original,auth['operation_id']))
                    conn.commit()
                finally: conn.close()
            # A malformed interrupted F02 lease remains a refusal.
            from iot.f02_database import _record_read, _record_write, RECORD
            with sandbox_startup_lock(root,blocking=False):
                saved=_record_read(root/RECORD)
                damaged=dict(saved,managed_runtime=dict(saved['managed_runtime'],generation=0))
                _record_write(root,RECORD,damaged)
            try:
                with binding.exclusion() as excluded:
                    with pytest.raises(RecoveryRefused,match='F02 interrupted managed ownership'):
                        excluded.review_coupled(binding)
            finally:
                with sandbox_startup_lock(root,blocking=False): _record_write(root,RECORD,saved)
            # A legitimate independent owner write after signing must invalidate
            # the entire signature, not just change an in-memory display.
            assert pump.store.add_light_samples('lux',[{'timestamp':clock().isoformat(),'value':123,'unit':'lux'}]) == 1
            with binding.exclusion() as excluded:
                assert excluded.review_coupled(binding) != packet
                with pytest.raises(RecoveryRefused,match='fresh review or authority'):
                    verify_coupled_review_signature(excluded,binding,token)
            with pytest.raises(OwnershipRecordError, match='ACTIVE|active|previous holder'):
                admit_owned(assignment)
            with pytest.raises(ProvisioningError, match='runtime ownership interrupted or malformed'):
                with ManagedSimulation(root,environment=L.BROKER_ENV): pass
        else:
            assert device.process_one(timeout=12)
            assert receiver.snapshot(node,now=clock())['state']=='running'
            process.request_stop()
            assert process.wait_death(15)==0
            assert process.death_confirmed
            with admit_owned(assignment) as reopened:
                row=reopened.execute('SELECT state,reserved_at_utc,sent_at_utc FROM f03_command_outbox WHERE command_id=?',
                                     (command.command_id,)).fetchone()
                assert row[0]=='SENT' and row[1] and row[2]
        log=Path(run.log_path).read_text()
        assert 'd44-supervised' in log and 'Sending CONNACK' in log and 'Sending SUBACK' in log
        assert 'Received PUBLISH from d44-supervised' in log
    finally:
        if process is not None:
            if not process.death_confirmed: process.kill_and_wait(10)
            process.close()
        if device is not None: device.close()
        if protection is not None: protection.close()
        h.stop()
