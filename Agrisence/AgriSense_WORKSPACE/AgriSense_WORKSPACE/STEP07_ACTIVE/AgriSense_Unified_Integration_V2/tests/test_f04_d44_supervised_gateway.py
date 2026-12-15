"""Actual MQTT gateway under whole-process supervision; isolated simulation."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time

from f04_test_support import NODE, record_f03_authority
import f04_lifecycle_support as L
from iot.f02_b23_executor import SimulationExecutor
from iot.f03_schema import admit_owned, OwnershipRecordError
import sqlite3
from iot.f04_device_mqtt import DeviceMqttReceiver
from iot.f04_domain_reconciliation import domains_for, pump_domain
from iot.f04_gateway_supervision import start_gateway
from iot.f02_b1_preflight import SnapshotRejected
import pytest
from iot.f04_main_node import MainNodeSimulator, DurablePumpReceiver
from scripts.f04_broker.broker_harness import BrokerHarness
from test_f04_pump_connected import _fresh_tank
from test_f04_pump_lifecycle import _pump_service, _prepare, _submission, _iso


@pytest.mark.parametrize("stall", [False, True])
def test_actual_gateway_broker_start_and_command_under_containment(tmp_path, f04_plugin_path, stall):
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
        process=start_gateway(assignment=assignment,config=config)
        assert process.wait_for('BROKER_SUBSCRIPTIONS_READY',20), process.observations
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
