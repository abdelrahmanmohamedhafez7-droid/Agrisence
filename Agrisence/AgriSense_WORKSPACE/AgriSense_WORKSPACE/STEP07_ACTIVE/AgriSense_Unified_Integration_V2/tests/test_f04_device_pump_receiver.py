"""Simulation-only device receiver, with no MQTT or physical actuator claim."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import pytest
import rfc8785

from iot import f01_contracts as F01
from iot.f03_wire import build_wire_command
from iot.f04_main_node import DurablePumpReceiver, MainNodeSimulator, PumpReceiverRefused
from services.pump_simulation import resource_key


@pytest.fixture
def device(tmp_path):
    now = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
    node = MainNodeSimulator('node-1', 'boot-1', 'session-1', binding_revision=2)
    key = resource_key('farm-1', 'plot-1')
    path = tmp_path / 'device.sqlite'
    receiver = DurablePumpReceiver(path=path, node=node, resource_key=key, create=True)
    return node, receiver, now, key, path


def command(now, key, *, operation='op-a', version=1, intent='pump_run', command_id='cmd-a',
            sequence=1, expires=None, node='node-1', boot='boot-1', session='session-1',
            binding=2, mode='simulation', environment='broker', duration=120):
    params = {'authorized_runtime_s':duration} if intent == 'pump_run' else {
        'stop_operation_id':operation, 'stop_operation_version':version,
        'stop_run_command_id':'internal-original-run', 'stop_target_event_id':'internal-correlation'}
    frame = build_wire_command(command_id=command_id, operation_id=operation, operation_version=version,
        resource_type='pump', resource_key=key, intent=intent, parameters=params,
        expires_at_utc=(expires or (now+timedelta(seconds=90))).isoformat().replace('+00:00','Z'),
        node_id=node, boot_id=boot, session_id=session, mode=mode, environment=environment,
        sequence=sequence, event_id='event-'+command_id, binding_revision=binding,
        sent_at_utc=now.isoformat().replace('+00:00','Z'))
    if intent == 'pump_stop':
        assert frame['content']['body']['parameters'] == {}
    return rfc8785.dumps(frame)


def receive(node, receiver, raw, now):
    return node.receive_pump_command(receiver, raw, now=now)


def test_run_then_exact_stop_produce_correlated_state_results(device):
    node, receiver, now, key, _ = device
    run = command(now,key)
    output = receive(node,receiver,run,now)
    assert not output['duplicate']
    assert receiver.snapshot(node,now=now)['operation_id'] == 'op-a'
    assert receiver.snapshot(node,now=now)['state'] == 'running'
    stop = command(now,key,version=3,intent='pump_stop',command_id='stop-a',sequence=2)
    ended = receive(node,receiver,stop,now+timedelta(seconds=1))
    assert receiver.snapshot(node,now=now+timedelta(seconds=1))['state'] == 'stopped'
    for raw, response in ((run,output),(stop,ended)):
        incoming = F01.validate_message(raw,expected_deployment=F01.Deployment('simulation','broker'),expected_protocol_version=F01.PROTOCOL_VERSION_V3)
        for kind in ('ack','result'):
            evidence = F01.validate_message(response[kind],expected_deployment=F01.Deployment('simulation','broker'),expected_protocol_version=F01.PROTOCOL_VERSION_V3)
            F01.correlate_command_claims(incoming,evidence)
            if kind == 'result':
                assert evidence.body.evidence.synthetic is True
                assert evidence.body.evidence.reported_state == ('running' if raw == run else 'stopped')


def test_delayed_stop_for_a_cannot_stop_new_run_b(device):
    node,r,now,key,_ = device
    receive(node,r,command(now,key),now)
    receive(node,r,command(now,key,version=2,intent='pump_stop',command_id='stop-a',sequence=2),now)
    receive(node,r,command(now,key,operation='op-b',command_id='run-b',sequence=3),now)
    delayed = command(now,key,version=4,intent='pump_stop',command_id='late-a',sequence=4)
    with pytest.raises(PumpReceiverRefused,match='active original operation'):
        receive(node,r,delayed,now)
    current = r.snapshot(node,now=now)
    assert current['operation_id'] == 'op-b' and current['state'] == 'running'


@pytest.mark.parametrize('version', [1])
def test_stop_version_must_be_newer_than_original_run(device,version):
    node,r,now,key,_ = device
    receive(node,r,command(now,key),now)
    with pytest.raises(PumpReceiverRefused,match='newer version'):
        receive(node,r,command(now,key,version=version,intent='pump_stop',command_id='bad-stop',sequence=2),now)
    assert r.snapshot(node,now=now)['state'] == 'running'


@pytest.mark.parametrize('override', [dict(node='other'),dict(boot='other'),dict(session='other'),dict(binding=3),dict(environment='other'),dict(mode='physical')])
def test_wrong_authority_or_deployment_refused(device,override):
    node,r,now,key,_ = device
    with pytest.raises(PumpReceiverRefused):
        receive(node,r,command(now,key,**override),now)
    assert r.snapshot(node,now=now)['state'] == 'idle'


def test_wrong_resource_refused(device):
    node,r,now,key,_ = device
    with pytest.raises(PumpReceiverRefused,match='resource mismatch'):
        receive(node,r,command(now,resource_key('farm-1','plot-2')),now)
    assert r.snapshot(node,now=now)['state'] == 'idle'


def test_expiry_and_clock_rollback_fail_closed(device):
    node,r,now,key,_ = device
    raw = command(now,key,expires=now+timedelta(seconds=1))
    with pytest.raises(PumpReceiverRefused,match='expired'):
        receive(node,r,raw,now+timedelta(seconds=1))
    with pytest.raises(PumpReceiverRefused,match='clock regressed'):
        receive(node,r,raw,now)


def test_duplicate_run_and_stop_replay_no_second_effect_even_after_restart(device):
    node,r,now,key,path = device
    run = command(now,key)
    first = receive(node,r,run,now)
    again = receive(node,DurablePumpReceiver(path=path,node=node,resource_key=key),run,now)
    assert again['duplicate'] and (again['ack'],again['result']) == (first['ack'],first['result'])
    stop = command(now,key,version=2,intent='pump_stop',command_id='stop-a',sequence=2)
    stopped = receive(node,r,stop,now)
    replay = receive(node,DurablePumpReceiver(path=path,node=node,resource_key=key),stop,now)
    assert replay['duplicate'] and replay['result'] == stopped['result']
    with r._connect() as conn:
        assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0] == 2
        assert conn.execute('SELECT count(*) FROM device_operations').fetchone()[0] == 1


def test_conflicting_reused_command_identity_is_refused(device):
    node,r,now,key,_ = device
    receive(node,r,command(now,key),now)
    altered = command(now,key,operation='op-b',sequence=2)
    with pytest.raises(PumpReceiverRefused,match='conflicts'):
        receive(node,r,altered,now)
    assert r.snapshot(node,now=now)['operation_id'] == 'op-a'


def test_reordered_command_and_reused_operation_are_refused(device):
    node,r,now,key,_ = device
    receive(node,r,command(now,key),now)
    receive(node,r,command(now,key,version=2,intent='pump_stop',command_id='stop',sequence=3),now)
    with pytest.raises(PumpReceiverRefused,match='sequence'):
        receive(node,r,command(now,key,operation='op-b',command_id='old',sequence=2),now)
    with pytest.raises(PumpReceiverRefused,match='operation identity'):
        receive(node,r,command(now,key,command_id='reuse',sequence=4),now)


def test_competing_runs_are_serialized_across_independent_receivers(device):
    node,r,now,key,path = device
    second = DurablePumpReceiver(path=path,node=node,resource_key=key)
    barrier = Barrier(2)
    def attempt(receiver, op, seq):
        barrier.wait(timeout=5)
        try:
            receive(node,receiver,command(now,key,operation=op,command_id='run-'+op,sequence=seq),now)
            return 'accepted'
        except PumpReceiverRefused:
            return 'refused'
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(attempt,r,'op-a',1),pool.submit(attempt,second,'op-b',2)]
        results=[f.result(timeout=10) for f in futures]
    assert sorted(results)==['accepted','refused']
    with r._connect() as conn:
        assert conn.execute('SELECT count(*) FROM device_operations').fetchone()[0] == 1


def test_identity_replacement_fails_closed_without_resetting_history(device):
    node,r,now,key,path = device
    receive(node,r,command(now,key),now)
    node.new_session(session_id='session-2')
    with pytest.raises(PumpReceiverRefused,match='identity changed'):
        r.snapshot(node,now=now)
    with pytest.raises(PumpReceiverRefused,match='identity or state'):
        DurablePumpReceiver(path=path,node=node,resource_key=key)
    node.replace_boot(boot_id='boot-2',session_id='session-3')
    with pytest.raises(PumpReceiverRefused,match='identity changed'):
        r.snapshot(node,now=now)


def test_protective_fail_and_timeout_do_not_create_results(device):
    node,r,now,key,path = device
    receive(node,r,command(now,key,duration=2),now)
    assert r.snapshot(node,now=now+timedelta(seconds=2))['state'] == 'failed'
    with r._connect() as conn:
        assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0] == 1
    later=now+timedelta(seconds=3)
    receive(node,r,command(later,key,operation='op-b',command_id='run-b',sequence=2),later)
    assert r.protective_fail(node,now=later)['state'] == 'failed'
    assert r.snapshot(node,now=later)['state'] == 'failed'


def test_missing_or_existing_store_is_not_silently_recreated(device,tmp_path):
    node,r,now,key,path = device
    with pytest.raises(PumpReceiverRefused,match='absent'):
        DurablePumpReceiver(path=tmp_path/'absent.sqlite',node=node,resource_key=key)
    with pytest.raises(PumpReceiverRefused,match='newly provisioned'):
        DurablePumpReceiver(path=path,node=node,resource_key=key,create=True)


def test_invalid_frame_integrity_has_no_effect(device):
    node,r,now,key,_ = device
    raw = bytearray(command(now,key))
    raw[raw.index(b'cmd-a')] = ord('x')
    with pytest.raises(PumpReceiverRefused, match='invalid simulation command frame'):
        receive(node,r,bytes(raw),now)
    assert r.snapshot(node,now=now)['state'] == 'idle'


def test_corrupt_replay_evidence_is_not_returned(device):
    node,r,now,key,_ = device
    raw=command(now,key)
    receive(node,r,raw,now)
    with r._connect() as conn:
        conn.execute("UPDATE device_commands SET result=? WHERE command_id='cmd-a'", (b'{}',))
    with pytest.raises(PumpReceiverRefused,match='stored replay evidence'):
        receive(node,r,raw,now)
    assert r.snapshot(node,now=now)['state'] == 'running'


def test_missing_store_after_construction_is_not_recreated(device):
    node,r,now,key,path = device
    path.unlink()
    with pytest.raises(PumpReceiverRefused,match='unavailable'):
        r.snapshot(node,now=now)
    assert not path.exists()


# Uses the existing normal-coordinator owner fixture; this is not MQTT execution.
from test_f04_owner_stop_admission import world


def test_actual_owner_running_version_is_newer_than_durable_run(world, tmp_path):
    import hashlib
    import json
    from iot.f03_ledger import get_command
    pump, ledger, stop, now, _, op = world
    run = get_command(ledger, stop.parameters['stop_run_command_id'])
    assert run.operation_id == stop.operation.operation_id == op['operation_id']
    assert run.operation_version < stop.operation.operation_version == op['version']
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    row = ledger.execute('SELECT wire_payload,wire_session_id FROM f03_command_ledger WHERE command_id=?', (run.command_id,)).fetchone()
    content = json.loads(bytes(row[0]))
    wrapper = {'content':content,'session_id':row[1], 'sha256':hashlib.sha256(rfc8785.dumps(content)).hexdigest()}
    raw = rfc8785.dumps(wrapper)
    wire = F01.validate_message(raw,expected_deployment=F01.Deployment('simulation',run.environment),expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    node = MainNodeSimulator(wire.node_id,wire.boot_id,wire.session_id,environment=run.environment,binding_revision=wire.binding_revision)
    receiver = DurablePumpReceiver(path=tmp_path/'actual-device.sqlite',node=node,resource_key=run.resource_key,create=True)
    receive(node,receiver,raw,now)
    wire_stop = build_wire_command(command_id='actual-stop', operation_id=stop.operation.operation_id,
        operation_version=stop.operation.operation_version, resource_type='pump', resource_key=run.resource_key,
        intent='pump_stop',parameters=stop.parameters, expires_at_utc=stop.expires_at_utc,
        node_id=wire.node_id, boot_id=wire.boot_id, session_id=wire.session_id, mode='simulation',
        environment=run.environment, sequence=wire.sequence+1, event_id='actual-stop-event',
        binding_revision=wire.binding_revision, sent_at_utc=now.isoformat().replace('+00:00','Z'))
    assert wire_stop['content']['body']['parameters'] == {}
    receive(node,receiver,rfc8785.dumps(wire_stop),now)
    assert receiver.snapshot(node,now=now)['state'] == 'stopped'


def test_expired_command_is_not_replayed_but_committed_history_remains_readable(device):
    node,r,now,key,path=device
    raw=command(now,key,expires=now+timedelta(seconds=2))
    first=receive(node,r,raw,now)
    reopened=DurablePumpReceiver(path=path,node=node,resource_key=key)
    with pytest.raises(PumpReceiverRefused,match='expired'):
        receive(node,reopened,raw,now+timedelta(seconds=2))
    history=reopened.historical_evidence(node,command_id='cmd-a')
    assert history['historical'] and history['result']==first['result']
    with reopened._connect() as conn:
        assert conn.execute('SELECT count(*) FROM device_operations').fetchone()[0]==1
        assert conn.execute('SELECT count(*) FROM device_commands').fetchone()[0]==1


def test_synthetic_flow_history_uses_execution_and_is_replayable(tmp_path):
    import json
    node=MainNodeSimulator('node-1','boot-1','session-1',binding_revision=2)
    key=resource_key('farm-1','plot-1')
    path=tmp_path/'model.sqlite'
    r=DurablePumpReceiver(path=path,node=node,resource_key=key,create=True,synthetic_flow_ml_per_min=120.0)
    now=datetime(2026,12,14,12,tzinfo=timezone.utc)
    receive(node,r,command(now,key),now)
    receive(node,r,command(now,key,version=2,intent='pump_stop',command_id='stop-a',sequence=2),now+timedelta(seconds=7))
    wire=r.synthetic_operation_evidence(node,run_command_id='cmd-a',stop_command_id='stop-a',operation_version=3)
    payload=json.loads(wire)['content']['body']['evidence']
    assert (payload['delivered_ml'],payload['flow_ml_per_min'],payload['execution_duration_s'])==(14.0,120.0,7.0)
    resumed=DurablePumpReceiver(path=path,node=node,resource_key=key)
    assert resumed.synthetic_operation_evidence(node,run_command_id='cmd-a',stop_command_id='stop-a',operation_version=3)==wire
    with pytest.raises(PumpReceiverRefused,match='conflicts'):
        resumed.synthetic_operation_evidence(node,run_command_id='cmd-a',stop_command_id='stop-a',operation_version=4)
    import sqlite3
    with resumed._connect() as c:
        with pytest.raises(sqlite3.IntegrityError,match='immutable'):
            c.execute('UPDATE synthetic_flow_samples SET rate=999')


def test_broken_synthetic_sensor_does_not_block_stop(tmp_path):
    node=MainNodeSimulator('node-1','boot-1','session-1',binding_revision=2)
    key=resource_key('farm-1','plot-1')
    r=DurablePumpReceiver(path=tmp_path/'model.sqlite',node=node,resource_key=key,create=True,synthetic_flow_ml_per_min=120.0)
    now=datetime(2026,12,14,12,tzinfo=timezone.utc)
    receive(node,r,command(now,key),now)
    with r._connect() as c:
        c.execute('DROP TABLE synthetic_flow_samples')
    receive(node,r,command(now,key,version=2,intent='pump_stop',command_id='stop-a',sequence=2),now+timedelta(seconds=7))
    assert r.snapshot(node,now=now+timedelta(seconds=7))['state']=='stopped'
    with pytest.raises(PumpReceiverRefused,match='history unavailable'):
        r.synthetic_operation_evidence(node,run_command_id='cmd-a',stop_command_id='stop-a',operation_version=3)


def test_synthetic_flow_rejects_missing_and_contradictory_history(tmp_path):
    node=MainNodeSimulator('node-1','boot-1','session-1',binding_revision=2)
    key=resource_key('farm-1','plot-1')
    r=DurablePumpReceiver(path=tmp_path/'model.sqlite',node=node,resource_key=key,create=True,synthetic_flow_ml_per_min=120.0)
    now=datetime(2026,12,14,12,tzinfo=timezone.utc)
    receive(node,r,command(now,key),now)
    with pytest.raises(PumpReceiverRefused,match='incomplete'):
        r.synthetic_operation_evidence(node,run_command_id='cmd-a',stop_command_id='missing',operation_version=3)
    receive(node,r,command(now,key,version=2,intent='pump_stop',command_id='stop-a',sequence=2),now+timedelta(seconds=7))
    with r._connect() as c:
        c.execute('DROP TRIGGER synthetic_flow_samples_no_update')
        c.execute("UPDATE synthetic_flow_samples SET rate=121.0 WHERE command_id='stop-a'")
    with pytest.raises(PumpReceiverRefused,match='contradicts execution'):
        r.synthetic_operation_evidence(node,run_command_id='cmd-a',stop_command_id='stop-a',operation_version=3)
