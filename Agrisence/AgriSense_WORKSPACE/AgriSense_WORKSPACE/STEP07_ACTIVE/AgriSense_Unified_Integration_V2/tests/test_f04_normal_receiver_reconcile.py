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


def _normal_run(tmp_path, f04_plugin_path, *, qualified, revoke=False, replay_check=False, stale=False, regress=False, expire=False, owner_fail=False, ordering_probe=False, inflight_probe=False, late_owner_probe=False, provenance_fault=False, credential_mismatch=False, transition_fault=False, late_failure=False, enrollment_bypass=False, version_mismatch=False, tamper_proof=False, correlation_fault=False, measurement=False, measurement_incomplete=False, confirm_fault=None, measurement_credential_fault=False, measurement_source_fault=False, measurement_short=False, measurement_excess=False, measurement_forged=False, measurement_no_source=False, measurement_late_failure=False, measurement_badversion=False, measurement_credential_bypass=False, measurement_missing_duration=False, uncertain_stop=False, lost_puback_stop=False, recovery_hook=None, exhaust_first_recovery=False, expect_budget_violation=False, expect_stop_conflict=False, qos_before_reconnect=None, expect_selection_mutation=False, qos_fault_mode="natural", qos_defer_failure=False):
    assert f04_plugin_path is not None
    harness=BrokerHarness(directory=tmp_path/'broker',devices=[('d1','device-one')],
        node_for=lambda d:NODE,plugin=f04_plugin_path,
        source_patterns=('agrisense/up/+','agrisense/down/+'),device_trusted_downlinks=True)
    run=harness.start();ledger=None;transport=None;device=None;executor=None;protection=None;fault_patches=None;qos_trace=None;qos_failure=None
    try:
        from f04_broker_support import BrokerClock
        clock=BrokerClock(start=datetime.now(timezone.utc).replace(microsecond=123456)) if measurement and not measurement_incomplete else lambda:datetime.now(timezone.utc)
        ledger=L.admitted_ledger(tmp_path,name='normal-run-ledger')
        record_f03_authority(ledger,device_id='dev-1')
        pump=_pump_service(tmp_path,name='normal-run-owner.sqlite')
        auth=_prepare(ledger,pump,'normal-run',now=_iso(clock()))
        reservation=pump.get(auth['operation_id'],now=clock())['reservation_ml']
        node=MainNodeSimulator(NODE,'b1','s1',binding_revision=1)
        receiver=DurablePumpReceiver(path=tmp_path/'normal-device.sqlite',node=node,
            resource_key=auth['resource_key'],create=True,synthetic_flow_ml_per_min=(2000.0 if measurement_excess else 1200.0) if measurement else None)
        from iot.f04_device_protection import SimulationProtectionLoop
        protection=SimulationProtectionLoop(receiver=receiver,node=node,clock=clock).start()
        device=DeviceMqttReceiver(node=node,receiver=receiver,host=run.host,port=run.port,supervisor=protection,
            ca_cert=run.ca_cert,certfile=run.device_certs['d1'],keyfile=run.device_keys['d1'],
            gateway_principal='f04-gateway',clock=clock)
        device.start()
        verifier=L.verifier_for(run,clock, device_id='dev-1',
            credential_id='cred-1' if qualified else None)
        if measurement and not measurement_no_source:
            from dataclasses import replace as replace_mapping
            from iot.f04_main_node import SyntheticMeasurementSource
            verifier._mappings['device-one']=replace_mapping(verifier._mappings['device-one'],
                synthetic_measurement_source=SyntheticMeasurementSource(receiver=receiver,node=node))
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
        if measurement and not measurement_incomplete:
            clock.advance(1)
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
        if measurement and not measurement_incomplete:
            clock.advance(1 if measurement_short else 7)  # advance trusted clock before actual STOP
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
        if lost_puback_stop:
            # Fault at the decrypted socket read boundary: discard the PUBACK
            # fixed-header byte before Paho's MQTT parser sees it, then force
            # connection loss. No exception is injected after a successful ACK.
            from unittest.mock import patch
            from threading import Event
            from contextlib import ExitStack
            import inspect, hashlib, threading, time, sys
            client=transport._client
            qos_trace=[]
            generation=[0]
            streams={0:bytearray(),1:bytearray()}
            def trace(event, **fields):
                qos_trace.append({'event':event, 'generation':generation[0],
                    'thread':threading.current_thread().name, 'monotonic_ns':time.monotonic_ns(),
                    'client_id':client._client_id.decode('utf-8'), **fields})
            def message_states():
                return [{'mid':m.mid,'state':str(m.state),'dup':m.dup,'qos':m.qos}
                        for m in list(client._out_messages.values())]
            assert not client._out_messages  # no older QoS1 PUBACK can be mistaken for this one
            drops=Event(); disconnected=Event(); reconnected=Event(); publish_returned=Event()
            external_done=Event(); external_trigger=Event(); external_errors=[]; external_thread=None
            packets=[]; app_publishes=[]
            recv=client._sock_recv; send=client._send_publish; publish=client.publish
            socket_send=client._sock_send; reset_messages=client._messages_reconnect_reset_out
            on_disconnect=client.on_disconnect; on_connect=client.on_connect
            dispatch=transport.dispatch
            def interrupted_read(n):
                data=recv(n)
                if not drops.is_set() and n==1 and client._in_packet['command']==0 and data==b'\x40':
                    if qos_fault_mode=='d40_external_late':
                        assert publish_returned.is_set(), 'late fault arrived before publish returned'
                        trace('d40_late_fault_after_publish_return')
                    if qos_fault_mode=='after_return':
                        if not publish_returned.wait(8):
                            raise RuntimeError('publish did not return before delayed PUBACK fault')
                        trace('after_publish_return_barrier')
                    trace('drop_puback_header',messages=message_states())
                    drops.set()
                    raise OSError('injected loss of PUBACK before MQTT parser')
                return data
            def record_protocol(*args,**kwargs):
                bound=inspect.signature(send).bind(*args,**kwargs); bound.apply_defaults()
                v=bound.arguments
                packets.append((v['mid'],bytes(v['topic']),bytes(v['payload']),v['qos'],v['dup'],
                    getattr(v['properties'],'MessageExpiryInterval',None)))
                frame=sys._getframe(1)
                while frame is not None and frame.f_code.co_filename.endswith('/unittest/mock.py'):
                    frame=frame.f_back
                trace('send_publish_enter',mid=v['mid'],dup=v['dup'],qos=v['qos'],
                    payload_sha256=hashlib.sha256(bytes(v['payload'])).hexdigest(),
                    caller=frame.f_code.co_name if frame else None,messages=message_states())
                if qos_fault_mode=='before_return' and generation[0]==0 and frame.f_code.co_name=='publish':
                    # Test-only scheduling barrier inside the wakeup socket: let
                    # the network thread deliver the packet, drop the PUBACK and
                    # exit before Paho's _packet_queue resumes. No protocol state
                    # is altered by the test.
                    writer=client._sockpairW
                    network_thread=client._thread
                    class WakeupGate:
                        def send(self,data):
                            count=writer.send(data)
                            if not drops.wait(8):
                                raise RuntimeError('PUBACK fault did not arrive at before-return barrier')
                            network_thread.join(8)
                            if client._thread is not None:
                                raise RuntimeError('network thread did not exit at before-return barrier')
                            trace('before_publish_return_barrier_released',messages=message_states())
                            return count
                        def __getattr__(self,name):
                            return getattr(writer,name)
                    client._sockpairW=WakeupGate()
                    try:
                        rc=send(*args,**kwargs)
                    finally:
                        client._sockpairW=writer
                else:
                    rc=send(*args,**kwargs)
                trace('send_publish_return',mid=v['mid'],rc=int(rc),messages=message_states())
                return rc
            def record_socket_send(buf):
                data=bytes(buf)
                sent=socket_send(buf)
                streams[generation[0]].extend(data[:sent])
                trace('socket_send',length=len(data),sent=sent,header=(data[0] if data else None),
                    sha256=hashlib.sha256(data[:sent]).hexdigest(),socket_id=id(client.socket()))
                if qos_fault_mode=='d40_external_early' and generation[0]==0 and data and data[0]&0xf0==0x30:
                    external_trigger.set()
                    if not external_done.wait(8):
                        raise RuntimeError('external PUBACK fault did not complete while publish was in progress')
                    if external_errors:
                        raise RuntimeError(str(external_errors[0]))
                    assert not publish_returned.is_set(), 'early fault happened after publish completed'
                return sent
            def record_reset():
                trace('reset_before',messages=message_states())
                result=reset_messages()
                trace('reset_after',messages=message_states())
                return result
            def record_application(*args,**kwargs):
                app_publishes.append((args,kwargs))
                trace('application_publish_enter')
                result=publish(*args,**kwargs)
                trace('application_publish_return',mid=result.mid,rc=int(result.rc),messages=message_states())
                publish_returned.set()
                return result
            def disconnected_callback(*args):
                trace('disconnected_callback',messages=message_states())
                on_disconnect(*args); disconnected.set()
            def connected_callback(*args):
                trace('connected_callback',messages=message_states())
                on_connect(*args); reconnected.set()
            def short_wait(frame,**kwargs):
                return dispatch(frame,timeout_s=2,**kwargs)
            # Suspend the F04 owner's reconnect scheduling, not Paho's state.
            transport._network_owner.pause_reconnect()
            if qos_fault_mode=='d40_external_early':
                import select, socket
                def external_fault():
                    try:
                        assert external_trigger.wait(8), 'original PUBLISH was not sent'
                        sock=client.socket()
                        deadline=time.monotonic()+8
                        while True:
                            assert time.monotonic()<deadline, 'broker PUBACK did not arrive'
                            ready,_,_=select.select([sock],[],[],max(0,deadline-time.monotonic()))
                            assert ready, 'broker PUBACK did not arrive'
                            try:
                                byte=sock.recv(1)
                                break
                            except (BlockingIOError, socket.timeout):
                                continue
                        assert byte==b'\x40', ('expected actual PUBACK header',byte)
                        trace('external_puback_header_dropped',header=byte[0])
                        assert not publish_returned.is_set()
                        drops.set()
                        sock.shutdown(socket.SHUT_RDWR)
                        trace('external_socket_shutdown')
                    except BaseException as exc:
                        external_errors.append(exc)
                    finally:
                        external_done.set()
                external_thread=threading.Thread(target=external_fault,daemon=True)
                external_thread.start()
            fault_patches=ExitStack()
            fault_patches.enter_context(patch.object(client,'_sock_recv',side_effect=interrupted_read))
            fault_patches.enter_context(patch.object(client,'_send_publish',side_effect=record_protocol))
            fault_patches.enter_context(patch.object(client,'_sock_send',side_effect=record_socket_send))
            fault_patches.enter_context(patch.object(client,'_messages_reconnect_reset_out',side_effect=record_reset))
            fault_patches.enter_context(patch.object(client,'publish',side_effect=record_application))
            client.on_disconnect=disconnected_callback; client.on_connect=connected_callback
            fault_patches.callback(setattr,client,'on_disconnect',on_disconnect)
            fault_patches.callback(setattr,client,'on_connect',on_connect)
            fault_patches.enter_context(patch.object(transport,'dispatch',side_effect=short_wait))
            stop_verdict=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            assert drops.wait(5) and disconnected.wait(5)
            assert stop_verdict['wire']=='possibly_sent' and not stop_verdict['retry_eligible'],stop_verdict
            assert stop_verdict['transport_entered'] and not stop_verdict['transport_reported_dispatched']
            row=ledger.execute('SELECT state,reserved_at_utc,sent_at_utc FROM f03_command_outbox WHERE command_id=?',(issued.command_id,)).fetchone()
            assert row[0]=='CLAIMED' and row[1] and row[2] is None
            assert len(app_publishes)==1 and len(packets)==1 and packets[0][3:5]==(1,False)
            with pump.store._connect() as c:
                assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
            from services.persistence import GreenhouseStore
            from services.pump_simulation import PumpSimulation
            recovered_owner=PumpSimulation(GreenhouseStore(pump.store.db_path))
            recovery_domains=domains_for(pump_domain(service=recovered_owner,farm='farm-1',plot='plot-1',water_source=_fresh_tank))
            gw=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,transport=transport,
                clock=clock,ledger_conn=ledger,enforce_preflight=False,domain_domains=recovery_domains)
        elif uncertain_stop:
            from unittest.mock import patch
            original_record=f03_outbox._record_decision
            def interrupt_sent(*args,**kwargs):
                if args[1]==issued.command_id and args[4]=='DISPATCH':
                    raise RuntimeError('injected STOP SENT persistence interruption')
                return original_record(*args,**kwargs)
            sent_frames=[]
            publish=transport._client.publish
            def record_publish(*args,**kwargs):
                sent_frames.append(bytes(args[1] if len(args)>1 else kwargs['payload']))
                return publish(*args,**kwargs)
            with patch.object(f03_outbox,'_record_decision',side_effect=interrupt_sent), \
                 patch.object(transport._client,'publish',side_effect=record_publish):
                stop_verdict=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            assert len(sent_frames)==1
            assert stop_verdict['wire']=='possibly_sent' and not stop_verdict['retry_eligible'],stop_verdict
            assert stop_verdict['transport_entered'] and stop_verdict['transport_reported_dispatched'],stop_verdict
            row=ledger.execute('SELECT state,reserved_at_utc,sent_at_utc FROM f03_command_outbox WHERE command_id=?',(issued.command_id,)).fetchone()
            assert row[0]=='CLAIMED' and row[1] and row[2] is None
            with pump.store._connect() as c:
                assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
            from services.persistence import GreenhouseStore
            from services.pump_simulation import PumpSimulation
            recovered_owner=PumpSimulation(GreenhouseStore(pump.store.db_path))
            recovery_domains=domains_for(pump_domain(service=recovered_owner,farm='farm-1',plot='plot-1',water_source=_fresh_tank))
            gw=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,transport=transport,
                clock=clock,ledger_conn=ledger,enforce_preflight=False,domain_domains=recovery_domains)
            retry=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            assert retry['wire']=='not_attempted',retry
        else:
            stop_verdict=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
        if not qualified or revoke or stale or regress or expire or owner_fail:
            assert stop_verdict['wire']=='not_attempted' and stop_verdict['retry_eligible'] is False
            assert receiver.snapshot(node,now=clock())['state']=='running'
            assert device.process_one(timeout=.3) is None
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0]==0
            return
        if not uncertain_stop and not lost_puback_stop:
            assert stop_verdict['wire']=='transmitted', json.dumps(stop_verdict,indent=2,default=str)
        if replay_check:
            assert replay_attempts == [True]
        execution=device.process_one(timeout=8)
        assert execution and receiver.snapshot(node,now=clock())['state']=='stopped'
        if lost_puback_stop:
            # The device execution proves broker forwarding before reconnect. The
            # same Paho client, not the application, now resends its in-flight QoS1.
            if external_thread is not None:
                external_thread.join(8)
                assert not external_thread.is_alive() and not external_errors, external_errors
            trace('before_reconnect',messages=message_states())
            if qos_before_reconnect is not None:
                qos_before_reconnect(client)
                trace('test_only_mutation',messages=message_states())
            generation[0]=1
            transport._network_owner.resume_reconnect()
            assert reconnected.wait(8) and transport.session_present
            duplicate_execution=device.process_one(timeout=8)
            assert duplicate_execution and duplicate_execution['duplicate']
            assert duplicate_execution['ack']==execution['ack'] and duplicate_execution['result']==execution['result']
            assert len(app_publishes)==1 and len(packets)==2,packets
            def wire_publishes(data, generation_number):
                # Decode complete MQTT fixed headers and PUBLISH identity from
                # bytes actually accepted by the TLS socket, not hook arguments.
                data=bytes(data); offset=0; found=[]
                while offset < len(data):
                    start=offset; header=data[offset]; offset+=1; remaining=0; mult=1
                    while True:
                        assert offset<len(data), 'incomplete fixed header'
                        byte=data[offset]; offset+=1; remaining+=(byte&127)*mult; mult*=128
                        if not byte&128: break
                        assert mult<=128**4, 'invalid MQTT remaining length'
                    end=offset+remaining
                    assert end<=len(data), 'incomplete MQTT frame'
                    if header&0xf0==0x30:
                        size=int.from_bytes(data[offset:offset+2],'big')
                        topic=data[offset+2:offset+2+size]
                        mid=int.from_bytes(data[offset+2+size:offset+4+size],'big')
                        payload=packets[0][2]
                        found.append({'generation':generation_number,'header':header,'mid':mid,
                            'topic':topic.decode('utf-8'),'dup':bool(header&8),
                            'matches_application_payload':data[offset:end].endswith(payload),
                            'frame_sha256':hashlib.sha256(data[start:end]).hexdigest()})
                    offset=end
                return found
            captured=wire_publishes(streams[0],0)+wire_publishes(streams[1],1)
            print('D38_QOS_WIRE',json.dumps(captured,sort_keys=True))
            assert len(captured)==2 and all(p['mid']==packets[0][0] and
                   p['matches_application_payload'] for p in captured),captured
            def assert_exact_dup():
                assert packets[0][:4]==packets[1][:4] and packets[1][4] is True
                assert not captured[0]['dup'] and captured[1]['dup'] is True,captured
            if qos_defer_failure:
                try:
                    assert_exact_dup()
                except AssertionError as exc:
                    qos_failure=exc
            else:
                assert_exact_dup()
            assert packets[0][5] and packets[1][5] and packets[1][5]<=packets[0][5]
            refused=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            assert refused['wire']=='not_attempted' and len(app_publishes)==1,refused
            print('D34_QOS_EVIDENCE',json.dumps({'mid':packets[0][0], 'topic':packets[0][1].decode(),
                'original_dup':packets[0][4], 'retransmit_dup':packets[1][4],
                'initial_expiry_s':packets[0][5], 'retransmit_expiry_s':packets[1][5],
                'application_publishes':len(app_publishes), 'device_stop_effects':1,
                'broker_session_present':transport.session_present},sort_keys=True))
            with receiver._connect() as c:
                assert c.execute("SELECT count(*) FROM device_commands WHERE intent='stop'").fetchone()[0]==1
            fault_patches.close()
        if uncertain_stop:
            replay=receiver.receive(node,sent_frames[0],now=clock())
            assert replay['duplicate'] and replay['result']==execution['result'] and replay['ack']==execution['ack']
            assert device.process_one(timeout=.3) is None
            with receiver._connect() as c:
                assert c.execute("SELECT count(*) FROM device_commands WHERE intent='stop'").fetchone()[0]==1
            assert ledger.execute("SELECT count(*) FROM f03_command_ledger WHERE intent='pump_stop'").fetchone()[0]==1
        if credential_mismatch or version_mismatch:
            from dataclasses import replace as replace_mapping
            changes={'credential_id':'foreign-credential'} if credential_mismatch else {'credential_version':2}
            verifier._mappings['device-one']=replace_mapping(verifier._mappings['device-one'],**changes)
        receipts=[]
        for n in range(2):
            delivery=transport.receive(timeout_s=8)
            assert delivery is not None
            if late_failure and n==1:
                failed=pump.transition(status['operation_id'],event_type='fail',event_id='failure-before-stop-observation',
                    expected_version=status['version'], farm='farm-1',plot='plot-1',now=clock(),
                    simulation=True,simulation_confirmed=True,evidence={'reason':'protective fault'})
                assert failed['status']=='failed'
            if correlation_fault:
                from unittest.mock import patch
                with patch.object(gw._domain_coordinator,'_correlate_consumed_stop',side_effect=RuntimeError('injected pre-correlation interruption')):
                    receipts.append(gw.admit_receipt(delivery,source_id='normal-stop'))
            elif enrollment_bypass and n==1:
                from unittest.mock import patch
                with patch.object(gw,'_stop_receipt_enrollment',return_value=verifier._mappings['device-one']):
                    receipts.append(gw.admit_receipt(delivery,source_id='normal-stop'))
            elif provenance_fault and n==1:
                from unittest.mock import patch
                with patch.object(gw,'_persist_stop_receipt_provenance',side_effect=RuntimeError('injected interruption')):
                    receipts.append(gw.admit_receipt(delivery,source_id='normal-stop'))
            elif transition_fault and n==1:
                from unittest.mock import patch
                with patch.object(pump,'transition',side_effect=RuntimeError('injected owner interruption')):
                    receipts.append(gw.admit_receipt(delivery,source_id='normal-stop'))
            else:
                receipts.append(gw.admit_receipt(delivery,source_id='normal-stop'))
        if lost_puback_stop:
            # Repeated device evidence is delivered over MQTT and must remain
            # idempotent. No test publishes a replacement STOP.
            duplicates=[]
            for _ in range(2):
                repeat=transport.receive(timeout_s=8); assert repeat is not None
                duplicates.append(gw.admit_receipt(repeat,source_id='normal-stop'))
            assert all(item['applied']['outcome']=='duplicate' for item in duplicates),duplicates
            assert ledger.execute("SELECT count(*) FROM f03_command_ledger WHERE intent='pump_stop'").fetchone()[0]==1
        if correlation_fault:
            assert all(item['domain_reconciliation']=='unfinished' for item in receipts)
            assert DomainLinkStore(ledger).get(issued.command_id) is None
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_receipt_provenance').fetchone()[0]==1
            assert pump.get(status['operation_id'],now=clock())['status']=='simulated_running'
            from services.persistence import GreenhouseStore
            from services.pump_simulation import PumpSimulation
            reopened=PumpSimulation(GreenhouseStore(pump.store.db_path))
            resumed_domains=domains_for(pump_domain(service=reopened,farm='farm-1',plot='plot-1',water_source=_fresh_tank))
            # Every bounded pass reconstructs the worker: cursor progress must
            # survive restarts, even if the resolved RUN sorts before this STOP.
            result=[]
            for _ in range(12):
                recovered=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,transport=transport,
                    clock=clock,ledger_conn=ledger,enforce_preflight=False,domain_domains=resumed_domains)
                result.extend(recovered._domain_coordinator.resume_domain_reconciliation(limit=1))
                if any(r.get('command_id')==issued.command_id and r.get('outcome')=='stop_observed' for r in result):
                    break
            assert any(r.get('command_id')==issued.command_id and r.get('outcome')=='stop_observed' for r in result),result
            assert reopened.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
            assert DomainLinkStore(ledger).get(issued.command_id).resolved
            assert device.process_one(timeout=.3) is None
            with receiver._connect() as c:
                assert c.execute("SELECT count(*) FROM device_commands WHERE intent='stop'").fetchone()[0]==1
            return
        if version_mismatch:
            assert all(item['reason']=='f02_receipt_authority_refused' for item in receipts)
            assert pump.get(status['operation_id'],now=clock())['status']=='simulated_running'
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_receipt_provenance').fetchone()[0]==0
            return
        if enrollment_bypass:
            assert receipts[1]['outcome']=='recorded' and receipts[1]['domain_reconciliation']=='unfinished'
            assert pump.get(status['operation_id'],now=clock())['status']=='simulated_running'
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_receipt_provenance').fetchone()[0]==1
                assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
            return
        if provenance_fault or credential_mismatch:
            assert receipts[0]['outcome']=='acknowledged'
            assert pump.get(status['operation_id'],now=clock())['status']=='simulated_running'
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_receipt_provenance').fetchone()[0]==0
            assert receipts[1]['reason']==('stop_provenance_incomplete' if provenance_fault else 'stop_inbound_credential_refused')
            if provenance_fault:
                # The actual receiver bytes can be submitted directly to F03,
                # but its duplicate receipt alone cannot mint owner provenance.
                from iot import f01_contracts as F01, f03_connected
                raw_result=F01.validate_message(execution['result'],
                    expected_deployment=F01.Deployment('simulation',L.BROKER_ENV),
                    expected_protocol_version=F01.PROTOCOL_VERSION_V3)
                direct=f03_connected.admit_connected_receipt(ledger,raw_result,
                    now_utc=_iso(clock()),source_id='normal-stop')
                assert direct['outcome']=='duplicate'
                with pump.store._connect() as c:
                    assert c.execute('SELECT count(*) FROM pump_stop_receipt_provenance').fetchone()[0]==0
                recovered=gw._domain_coordinator.reconcile_on_receipt(issued,kind='result')
                assert recovered['axis']=='stop_observation_unqualified' and not recovered['domain_advanced']
                info=device.client.publish(device.up,execution['result'],qos=1,retain=False)
                info.wait_for_publish(timeout=8); assert info.is_published()
                duplicate=transport.receive(timeout_s=8); assert duplicate is not None
                retry=gw.admit_receipt(duplicate,source_id='normal-stop')
                assert retry['reason']=='stop_provenance_incomplete'
                assert pump.get(status['operation_id'],now=clock())['status']=='simulated_running'
            return
        if late_failure:
            assert receipts[1]['outcome']=='recorded' and receipts[1]['domain_reconciliation']=='unfinished'
            assert pump.get(status['operation_id'],now=clock())['status']=='failed'
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_receipt_provenance').fetchone()[0]==1
                assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
            assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
            return
        assert [item['outcome'] for item in receipts]==['acknowledged','recorded'], receipts
        assert all(item['applied']['command_id']==issued.command_id for item in receipts)
        assert receipts[0]['domain_reconciliation']=='stop_correlated_ack'
        if transition_fault:
            assert receipts[1]['domain_reconciliation']=='unfinished'
            assert pump.get(status['operation_id'],now=clock())['status']=='simulated_running'
            with pump.store._connect() as c:
                assert c.execute('SELECT count(*) FROM pump_stop_receipt_provenance').fetchone()[0]==1
        else:
            assert receipts[1]['domain_reconciliation']=='stop_observed'
            assert receipts[1]['domain_status']=='awaiting_confirmation'
        assert receipts[1]['applied']['reason']=='REPORTED_UNKNOWN'
        stop_link=DomainLinkStore(ledger).get(issued.command_id)
        assert stop_link is not None and stop_link.resolved and stop_link.operation_id==status['operation_id']
        assert DomainLinkStore(ledger).get(cmd.command_id)==link
        # Reconstruction uses persisted evidence, does not resend or advance owner.
        from services.persistence import GreenhouseStore
        from services.pump_simulation import PumpSimulation
        reopened=PumpSimulation(GreenhouseStore(pump.store.db_path))
        recovered_domains=domains_for(pump_domain(service=reopened,farm='farm-1',plot='plot-1',water_source=_fresh_tank))
        recovered=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,transport=transport,
             clock=clock,ledger_conn=ledger,enforce_preflight=False,domain_domains=recovered_domains)
        if tamper_proof:
            # Controlled corruption of isolated test storage; restore the original
            # guard and re-hash the altered data to test identity, not just the hash.
            import hashlib, pytest
            from iot.f04_domain_reconciliation import DomainReconciliationRefused
            with pump.store._connect() as c:
                trigger=c.execute("SELECT sql FROM sqlite_master WHERE name='pump_stop_receipt_provenance_no_update'").fetchone()[0]
                row=c.execute('SELECT evidence_json FROM pump_stop_receipt_provenance').fetchone()
                forged=json.loads(row[0]); forged['credential_id']='foreign-credential'
                encoded=json.dumps(forged,sort_keys=True,separators=(',',':'))
                c.execute('DROP TRIGGER pump_stop_receipt_provenance_no_update')
                c.execute('UPDATE pump_stop_receipt_provenance SET evidence_json=?,evidence_sha256=?',
                          (encoded,hashlib.sha256(encoded.encode()).hexdigest()))
                c.execute(trigger)
            with pytest.raises(DomainReconciliationRefused,match='stop_provenance_correspondence'):
                recovered._domain_coordinator.reconcile_on_receipt(issued,kind='result')
            assert pump.get(status['operation_id'],now=clock())['status']=='simulated_running'
            return
        result=recovered._domain_coordinator.reconcile_on_receipt(issued,kind='result')
        assert result['axis']=='stop_observed' and result['domain_advanced'] is transition_fault
        again=recovered._domain_coordinator.reconcile_on_receipt(issued,kind='result')
        assert again['axis']=='stop_observed' and again['domain_advanced'] is False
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
        assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
        if replay_check:
            again=gw.dispatch_claimed(stop_claim,owner_token='stop-worker')
            assert again['wire']=='not_attempted' and device.process_one(timeout=.3) is None
            with receiver._connect() as c:
                assert c.execute("SELECT count(*) FROM device_commands WHERE intent='stop'").fetchone()[0]==1
            assert ledger.execute('SELECT count(*) FROM f03_command_outbox WHERE command_id=?',
                                  (issued.command_id,)).fetchone()[0]==1
        with pump.store._connect() as c:
            import sqlite3
            assert c.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==1
            assert c.execute('SELECT count(*) FROM pump_stop_publication_consumptions').fetchone()[0]==1
            proof=c.execute('SELECT * FROM pump_stop_receipt_provenance').fetchone()
            data=json.loads(proof['evidence_json'])
            assert (data['principal_ref'],data['credential_id'],data['credential_version'],data['device_id'])==('principal','cred-1',1,'dev-1')
            assert data['receipt_id']==receipts[1]['applied']['receipt_id'] and data['session_id']=='s1' and data['boot_id']=='b1'
            assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='observed'
            with pytest.raises(sqlite3.IntegrityError,match='immutable'):
                c.execute("UPDATE pump_stop_receipt_provenance SET evidence_json='{}'")
        assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
        run_history=receiver.historical_evidence(node,command_id=cmd.command_id)
        stop_history=receiver.historical_evidence(node,command_id=issued.command_id)
        from datetime import datetime as _datetime
        started=_datetime.fromisoformat(run_history['executed_at'].replace('Z','+00:00'))
        stopped=_datetime.fromisoformat(stop_history['executed_at'].replace('Z','+00:00'))
        assert stopped>started  # device journal instants, not network timing or delivered water
        if measurement:
            # The flow model is provisioned independently of owner dose/reservation.
            # Both sample timestamps are committed with the receiver's execution.
            current=pump.get(status['operation_id'],now=clock())
            measurement_version=current['version']+(1 if measurement_badversion else 0)
            raw=receiver.synthetic_operation_evidence(node,run_command_id=cmd.command_id,
                stop_command_id=issued.command_id,operation_version=measurement_version)
            body=json.loads(raw)['content']['body']
            expected=(2000.0 if measurement_excess else 1200.0)*(stopped-started).total_seconds()/60.0
            assert body['evidence']['delivered_ml']==expected and expected>0
            if not measurement_short and not measurement_excess and not measurement_incomplete:
                assert (stopped-started).total_seconds()==7 and expected==140.0
            assert raw==receiver.synthetic_operation_evidence(node,run_command_id=cmd.command_id,
                stop_command_id=issued.command_id,operation_version=measurement_version)
            if measurement_late_failure:
                pump.transition(status['operation_id'],event_type='fail',event_id='failure-before-measurement',
                    expected_version=current['version'],farm='farm-1',plot='plot-1',now=clock(),
                    simulation=True,simulation_confirmed=True,evidence={'reason':'protective fault'})
            if measurement_credential_fault or measurement_credential_bypass:
                from dataclasses import replace as replace_mapping
                verifier._mappings['device-one']=replace_mapping(verifier._mappings['device-one'],credential_id='foreign-credential')
            if measurement_forged:
                import hashlib,rfc8785
                changed=json.loads(raw); changed['content']['body']['evidence']['delivered_ml']+=1
                changed['sha256']=hashlib.sha256(rfc8785.dumps(changed['content'])).hexdigest()
                raw=json.dumps(changed,separators=(',',':')).encode()
            if measurement_missing_duration:
                import hashlib,rfc8785
                changed=json.loads(raw)
                del changed['content']['body']['evidence']['execution_duration_s']
                changed['sha256']=hashlib.sha256(rfc8785.dumps(changed['content'])).hexdigest()
                raw=json.dumps(changed,separators=(',',':')).encode()
            if measurement_source_fault:
                import hashlib,rfc8785
                changed=json.loads(raw); changed['content']['body']['evidence']['source']='unrelated-source'
                changed['sha256']=hashlib.sha256(rfc8785.dumps(changed['content'])).hexdigest()
                raw=json.dumps(changed,separators=(',',':')).encode()
            info=device.client.publish(device.up,raw,qos=1,retain=False)
            info.wait_for_publish(timeout=8); assert info.is_published()
            delivery=transport.receive(timeout_s=8); assert delivery is not None
            if measurement_badversion:
                rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected.get('domain_reconciliation')=='unfinished',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if measurement_missing_duration:
                rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected.get('domain_reconciliation')!='measurement_confirmed',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if measurement_no_source:
                rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected['reason']=='measurement_source_unverified',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if measurement_late_failure:
                rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected.get('domain_reconciliation')!='measurement_confirmed',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='failed'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if measurement_credential_bypass:
                from unittest.mock import patch
                with patch.object(recovered,'_stop_receipt_enrollment',return_value=verifier._mappings['device-one']):
                    rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected.get('domain_reconciliation')=='unfinished',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if measurement_credential_fault:
                rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected['reason']=='measurement_inbound_credential_refused',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if measurement_forged:
                rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected.get('domain_reconciliation')!='measurement_confirmed',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if measurement_source_fault:
                rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected['reason']=='measurement_source_unverified',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if measurement_short or measurement_excess:
                rejected=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert rejected['domain_reconciliation']=='measurement_fault',rejected
                assert pump.get(status['operation_id'],now=clock())['status']=='failed'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                with pump.store._connect() as c:
                    assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='observed'
                return
            if measurement_incomplete:
                from unittest.mock import patch
                with patch.object(recovered,'_persist_measurement_provenance',side_effect=RuntimeError('injected provenance interruption')):
                    result=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert result['reason']=='measurement_provenance_incomplete' and result['receipt_may_be_recorded']
                info=device.client.publish(device.up,raw,qos=1,retain=False)
                info.wait_for_publish(timeout=8); assert info.is_published()
                again=transport.receive(timeout_s=8); assert again is not None
                assert recovered.admit_receipt(again,source_id='synthetic-flow')['reason']=='measurement_provenance_incomplete'
                assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                return
            if confirm_fault:
                from unittest.mock import patch
                original_transition=reopened.transition
                def interrupted(*args,**kwargs):
                    if kwargs.get('event_type')!='confirm':
                        return original_transition(*args,**kwargs)
                    if confirm_fault=='after':
                        original_transition(*args,**kwargs)
                    raise RuntimeError('injected confirmation interruption')
                with patch.object(reopened,'transition',side_effect=interrupted):
                    result=recovered.admit_receipt(delivery,source_id='synthetic-flow')
                assert result['domain_reconciliation']=='unfinished',result
                state=pump.get(status['operation_id'],now=clock())['status']
                assert state==('confirmed' if confirm_fault=='after' else 'awaiting_confirmation')
                with pump.store._connect() as c:
                    assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='observed'
                # Actual reconstructed worker discovers historical measurement; no wire send.
                outbox_before=[tuple(x) for x in ledger.execute('SELECT command_id,state,attempt_no FROM f03_command_outbox ORDER BY command_id')]
                restarted_owner=PumpSimulation(GreenhouseStore(pump.store.db_path))
                restarted_domains=domains_for(pump_domain(service=restarted_owner,farm='farm-1',plot='plot-1',water_source=_fresh_tank))
                if recovery_hook is not None:
                    recovery_hook(ledger,cmd,issued,auth,clock)
                recovery=[]
                observed_work=[]
                for _ in range(12 if expect_selection_mutation else (1120 if recovery_hook is not None else 20)):
                    worker=L.integrated_gateway(executor=executor,environment=L.BROKER_ENV,transport=transport,
                        clock=clock,ledger_conn=ledger,enforce_preflight=False,domain_domains=restarted_domains)
                    kwargs = {'max_payload_decodes': 1} if exhaust_first_recovery and not observed_work else {}
                    current = worker._domain_coordinator.resume_domain_reconciliation(**kwargs)
                    recovery.extend(current)
                    observed_work.append(worker._domain_coordinator.last_recovery_work)
                    if kwargs:
                        assert any(r.get('outcome') == 'budget_exhausted' for r in current), current
                        assert not any(r.get('outcome') == 'no_receipt' for r in current), current
                        assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                        assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                    assert all((expect_budget_violation or w['commands']<=10) and
                               w['rows']<=64 and w['decodes']<=64 and w['attempts']<=10
                               for w in observed_work)
                    if any(x.get('outcome')=='measurement_confirmed' for x in recovery):
                        break
                    if expect_stop_conflict and any(x.get('command_id')==cmd.command_id and
                            x.get('kind')=='operation_evidence' and
                            x.get('reason')=='stop_result_missing_or_conflicting' for x in recovery):
                        break
                if expect_selection_mutation:
                    measurement_id=result['applied']['receipt_id']
                    stored=ledger.execute('SELECT command_id,applied FROM f03_operation_inbox WHERE receipt_id=?',
                                          (measurement_id,)).fetchone()
                    assert tuple(stored)==(cmd.command_id,0)
                    with pump.store._connect() as c:
                        assert c.execute('SELECT receipt_id FROM pump_measurement_provenance WHERE run_command_id=?',
                                         (cmd.command_id,)).fetchone()[0]==measurement_id
                    assert not any(x.get('outcome')=='measurement_confirmed' for x in recovery)
                    assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                    assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                    print('D38_INCOMPLETE_SELECTION_MUTATION',json.dumps({'calls':len(observed_work),
                        'qualified_receipt_present':True,'confirmed':False,'delivered_ml':0}))
                    return
                if expect_stop_conflict:
                    assert any(x.get('command_id')==cmd.command_id and x.get('kind')=='operation_evidence' and
                               x.get('reason')=='stop_result_missing_or_conflicting' for x in recovery),recovery[-10:]
                    assert pump.get(status['operation_id'],now=clock())['status']=='awaiting_confirmation'
                    assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==0
                    print('D38_CONNECTED_STOP_CONFLICT_REFUSED',json.dumps(recovery[-10:]))
                    return
                assert any(x.get('outcome')=='measurement_confirmed' for x in recovery),recovery[-10:]
                if expect_budget_violation:
                    assert max(w['commands'] for w in observed_work)>10,observed_work
                if recovery_hook is not None:
                    print('D37_MUTATED_WORK' if expect_budget_violation else 'D37_ACTUAL_WORK',json.dumps({'calls':len(observed_work),
                        **{k:max(w[k] for w in observed_work) for k in ('commands','rows','decodes','attempts','lookups')}},sort_keys=True))
                again=worker._domain_coordinator.resume_domain_reconciliation()
                assert all(not x.get('domain_advanced') for x in again)
                assert [tuple(x) for x in ledger.execute('SELECT command_id,state,attempt_no FROM f03_command_outbox ORDER BY command_id')]==outbox_before
                assert device.process_one(timeout=.3) is None
                result['domain_reconciliation']='measurement_confirmed'
            else:
                result=recovered.admit_receipt(delivery,source_id='synthetic-flow')
            assert result['outcome']=='recorded',result
            assert result['applied']['command_id']==cmd.command_id
            assert result['applied']['outcome']=='recorded_historical',result
            assert ledger.execute('SELECT disposition FROM f03_command_ledger WHERE command_id=?',(cmd.command_id,)).fetchone()[0]=='SUPERSEDED'
            assert result['domain_reconciliation']=='measurement_confirmed',result
            stored=ledger.execute('SELECT command_id,applied FROM f03_operation_inbox WHERE receipt_id=?',
                                  (result['applied']['receipt_id'],)).fetchone()
            assert tuple(stored)==(cmd.command_id,0)
            info=device.client.publish(device.up,raw,qos=1,retain=False)
            info.wait_for_publish(timeout=8); assert info.is_published()
            repeat=transport.receive(timeout_s=8); assert repeat is not None
            replay=recovered.admit_receipt(repeat,source_id='synthetic-flow')
            assert replay['applied']['outcome']=='duplicate' and replay['applied']['receipt_id']==result['applied']['receipt_id']
            assert replay['domain_reconciliation']=='measurement_confirmed' and replay['domain_reconciled'] is False
            assert pump.get(status['operation_id'],now=clock())['status']=='confirmed'
            assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==expected
            assert expected != reservation  # sensor is not reservation-derived
            with pump.store._connect() as c:
                assert c.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='resolved'
                event=c.execute("SELECT event_id,payload FROM pump_simulation_events WHERE event_type='confirm'").fetchall()
                assert len(event)==1 and event[0]['event_id']=='f04-authenticated-measurement:'+result['applied']['receipt_id']
                assert json.loads(event[0]['payload'])['evidence']['measurement_receipt_id']==result['applied']['receipt_id']
                assert c.execute('SELECT count(*) FROM pump_measurement_provenance').fetchone()[0]==1
                print('D32_ACCOUNTING_EVIDENCE', json.dumps({
                    'operation_id':status['operation_id'], 'run_command_id':cmd.command_id,
                    'stop_command_id':issued.command_id, 'measurement_receipt_id':result['applied']['receipt_id'],
                    'confirmation_event_id':event[0]['event_id'], 'start':run_history['executed_at'],
                    'stop':stop_history['executed_at'], 'duration_s':(stopped-started).total_seconds(),
                    'sensor_flow_ml_per_min':1200.0, 'accounting_delta_ml':expected}, sort_keys=True))
            # Same logical observation with different volume must remain a conflict,
            # never overwrite the established debit or look like a second success.
            import hashlib,rfc8785
            conflicting=json.loads(raw); conflicting['content']['body']['evidence']['delivered_ml']+=1
            conflicting['sha256']=hashlib.sha256(rfc8785.dumps(conflicting['content'])).hexdigest()
            info=device.client.publish(device.up,json.dumps(conflicting,separators=(',',':')).encode(),qos=1,retain=False)
            info.wait_for_publish(timeout=8); assert info.is_published()
            changed=transport.receive(timeout_s=8); assert changed is not None
            conflict=recovered.admit_receipt(changed,source_id='synthetic-flow')
            assert conflict['applied']['outcome']=='conflict' and conflict['domain_reconciliation']=='measurement_conflict',conflict
            assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==expected
            # A genuinely later observation is a different logical identity, not
            # merely a contradiction at the first observation's timestamp.
            clock.advance(1)
            later=json.loads(raw)
            later['content']['event_id']+='-later'
            later['content']['sequence']+=1
            later['content']['sent_at']=_iso(clock())
            later['content']['body']['observed_at']=_iso(clock())
            later['content']['body']['evidence']['evidence_timestamp']=_iso(clock())
            later['content']['body']['evidence']['delivered_ml']+=2
            later['sha256']=hashlib.sha256(rfc8785.dumps(later['content'])).hexdigest()
            info=device.client.publish(device.up,json.dumps(later,separators=(',',':')).encode(),qos=1,retain=False)
            info.wait_for_publish(timeout=8); assert info.is_published()
            delivery=transport.receive(timeout_s=8); assert delivery is not None
            later_result=recovered.admit_receipt(delivery,source_id='synthetic-flow')
            assert later_result['reason']=='measurement_provenance_incomplete',later_result
            assert later_result['receipt_may_be_recorded'] and not later_result['retry_eligible']
            from iot import f03_inbox
            historical=[json.loads(row[3]) for row in f03_inbox.receipts_for(ledger,cmd.command_id)
                        if row[1]=='result' and not row[5] and json.loads(row[3]).get('evidence_kind')=='operation_evidence']
            assert any(row['delivered_ml']==expected+2 for row in historical)
            assert pump.get(status['operation_id'],now=clock())['status']=='confirmed'
            assert pump.accounting_for_resource(auth['resource_key'],now=clock())['delivered_today_ml']==expected
        if qos_failure is not None:
            # Preserve the original DUP assertion failure after collecting the
            # device idempotence and accounting evidence for the same race.
            raise qos_failure
    finally:
        if qos_trace is not None:
            print('D38_QOS_TRACE',json.dumps(qos_trace,sort_keys=True))
        if fault_patches:fault_patches.close()
        if device:device.close()
        if protection:protection.close()
        if transport:transport.close()
        if executor:executor.__exit__(None,None,None)
        if ledger:ledger.close()
        harness.stop()


def test_normal_run_receiver_result_reconciles_original_owner(tmp_path,f04_plugin_path):
    _normal_run(tmp_path, f04_plugin_path, qualified=True, measurement=True)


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


def test_stop_receipt_provenance_interrupted_never_upgrades_on_replay(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,provenance_fault=True)


def test_stop_receipt_wrong_enrolled_credential_refused(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,credential_mismatch=True)


def test_stop_observation_recovers_after_owner_interruption(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,transition_fault=True)


def test_late_stop_observation_never_overrides_owner_failure(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,late_failure=True)


def test_wrong_credential_still_cannot_observe_when_gateway_predicate_removed(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,credential_mismatch=True,enrollment_bypass=True)


def test_stop_receipt_wrong_credential_version_refused(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,version_mismatch=True)


def test_rehashed_wrong_credential_provenance_refused_on_recovery(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,transition_fault=True,tamper_proof=True)


def test_recovery_discovers_stop_receipt_before_link_creation(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,correlation_fault=True)


def test_measurement_missing_provenance_never_upgrades(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_incomplete=True)


def test_measurement_recovery_before_confirmation(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,confirm_fault='before')


def test_measurement_recovery_after_confirmation_before_resolution(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,confirm_fault='after')


def test_measurement_wrong_credential_is_refused(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_credential_fault=True)


def test_measurement_wrong_source_is_unqualified(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_source_fault=True)


def test_measurement_short_duration_produces_protective_fault(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_short=True)


def test_measurement_excess_produces_protective_fault(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_excess=True)


def test_authenticated_measurement_must_match_sensor_journal(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_forged=True)


def test_measurement_requires_enrolled_source(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_no_source=True)


def test_measurement_cannot_override_late_protective_failure(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_late_failure=True)


def test_measurement_wrong_owner_version_cannot_confirm(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_badversion=True)


def test_measurement_consumer_independently_rejects_wrong_credential(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,measurement_credential_bypass=True)


def test_uncertain_stop_after_broker_acceptance_and_sent_persistence_interruption(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,uncertain_stop=True)


def test_actual_stop_lost_puback_and_paho_qos1_retransmission(tmp_path,f04_plugin_path):
    _normal_run(tmp_path,f04_plugin_path,qualified=True,measurement=True,lost_puback_stop=True)
