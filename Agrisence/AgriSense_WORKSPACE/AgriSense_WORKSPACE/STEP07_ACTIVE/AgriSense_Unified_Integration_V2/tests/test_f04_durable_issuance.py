"""Atomic F03 issuance, without opening production stop dispatch."""
from dataclasses import replace
import json
from datetime import timedelta

import pytest

from iot import f03_connected, f03_ledger
from iot.f04_gateway import GatewayRefused
from test_f04_owner_stop_admission import world
from test_f04_owner_stop_binding import _submit_wire
from test_f04_owner_gateway_submission import gateway
from test_f04_pump_lifecycle import _submission
from test_f04_pump_connected import _prepare


def content(ledger, command_id):
    row=ledger.execute('SELECT wire_payload,wire_sha256,wire_session_id FROM f03_command_ledger WHERE command_id=?',(command_id,)).fetchone()
    return json.loads(bytes(row[0])),row[1],row[2]


def test_restart_sequences_progress_and_exact_replay_is_immutable(world):
    pump,ledger,stop,now,path,op=world
    run=stop.parameters['stop_run_command_id']; old,_,_=content(ledger,run)
    gw,_=gateway(ledger,pump,now)
    result=gw.issue_command(submission=stop)
    first=content(ledger,result.command.command_id)
    assert first[0]['sequence']==old['sequence']+1
    second=gateway(ledger,pump,now)[0].issue_command(submission=stop)
    assert second.outcome=='idempotent_replay' and second.command.command_id==result.command.command_id
    assert content(ledger,second.command.command_id)==first


def test_request_conflict_is_refused_without_new_sequence(world):
    pump,ledger,stop,now,path,op=world
    gw,_=gateway(ledger,pump,now); issued=gw.issue_command(submission=stop)
    changed=replace(stop,expires_at_utc=(now+timedelta(seconds=49)).isoformat().replace('+00:00','Z'))
    with pytest.raises(GatewayRefused,match='stop_owner_admission_refused'):
        gw.issue_command(submission=changed)
    assert content(ledger,issued.command.command_id)[0]['sequence']==2
    assert len(f03_ledger.commands_for_operation(ledger,op['operation_id'],scoped_to=stop.scope))==2


def test_historical_highwater_is_used_from_real_wire_record(world):
    pump,ledger,stop,now,path,op=world
    existing=_submit_wire(ledger,stop,now)  # valid pre-existing issued frame with sequence 100
    assert content(ledger,existing.command_id)[0]['sequence']==100
    from iot.f03_contracts import OperationIdentity
    req=replace(stop,request_id='next-sequence-command',intent='pump_run',
        operation=OperationIdentity('different-operation',1),parameters={'authorized_runtime_s':5},
        expires_at_utc=(now+timedelta(seconds=60)).isoformat().replace('+00:00','Z'))
    nextcmd=gateway(ledger,pump,now)[0].issue_command(submission=req).command
    assert content(ledger,nextcmd.command_id)[0]['sequence']==101


def test_legacy_incomplete_stop_is_not_fabricated_or_reissued(world):
    pump,ledger,stop,now,path,op=world
    pump.authorize_stop(ledger=ledger,submission=stop,now=now)
    legacy=f03_ledger.submit(ledger,stop,now_utc=now.isoformat().replace('+00:00','Z')).command
    gw,transport=gateway(ledger,pump,now)
    with pytest.raises(GatewayRefused,match='legacy incomplete issuance'):
        gw.issue_command(submission=stop)
    assert f03_ledger.find_by_request(ledger,stop.scope,stop.request_id).command_id==legacy.command_id
    assert ledger.execute('SELECT wire_payload FROM f03_command_ledger WHERE command_id=?',(legacy.command_id,)).fetchone()[0] is None
    assert not transport.sent


def test_malformed_historical_issuance_blocks_new_allocation(world):
    pump,ledger,stop,now,path,op=world
    run=stop.parameters['stop_run_command_id']
    ledger.execute('UPDATE f03_command_ledger SET wire_payload=? WHERE command_id=?',(b'broken',run))
    from iot.f03_contracts import OperationIdentity
    request=replace(stop,request_id='fresh-run',intent='pump_run',
                    operation=OperationIdentity('fresh-op',1),parameters={'authorized_runtime_s':5})
    with pytest.raises(GatewayRefused,match='malformed historical issuance'):
        gateway(ledger,pump,now)[0].issue_command(submission=request)
    assert f03_ledger.find_by_request(ledger,request.scope,request.request_id) is None


def test_only_owned_transaction_can_allocate_sequence(world):
    pump,ledger,stop,now,path,op=world
    with pytest.raises(f03_connected.ConnectedAuthorityRefused,match='transaction'):
        f03_connected.next_durable_command_sequence(ledger,node_id=stop.device.node_id,boot_id='b1',mode='simulation',environment=stop.scope.environment)


def test_session_change_cannot_make_old_issue_current_on_replay(world):
    from f04_test_support import record_f03_authority
    pump,ledger,stop,now,path,op=world
    gw,_=gateway(ledger,pump,now)
    issued=gw.issue_command(submission=stop)
    record_f03_authority(ledger,device_id='dev-1',session_id='replacement',authority_revision=2)
    with pytest.raises(GatewayRefused): gw.issue_command(submission=stop)
    assert content(ledger,issued.command.command_id)[0]['sequence']==2


def test_unbound_legacy_history_blocks_other_new_issue(world):
    from iot.f03_contracts import OperationIdentity
    pump,ledger,stop,now,path,op=world
    legacy=f03_ledger.submit(ledger,stop,now_utc=now.isoformat().replace('+00:00','Z')).command
    other=replace(stop,request_id='new-operation',intent='pump_run',
                  operation=OperationIdentity('new-op',1),parameters={'authorized_runtime_s':5})
    with pytest.raises(GatewayRefused,match='legacy incomplete issuance'):
        gateway(ledger,pump,now)[0].issue_command(submission=other)
    assert f03_ledger.find_by_request(ledger,other.scope,other.request_id) is None
    assert f03_ledger.find_by_request(ledger,stop.scope,stop.request_id).command_id==legacy.command_id


def test_wrong_device_cannot_acquire_new_issuance_snapshot(world):
    from iot.f03_contracts import DeviceIdentity,OperationIdentity
    pump,ledger,stop,now,path,op=world
    request=replace(stop,request_id='wrong-device',intent='pump_run',
                    device=DeviceIdentity(stop.device.node_id,'wrong-device'),
                    operation=OperationIdentity('new-op',1),parameters={'authorized_runtime_s':5})
    with pytest.raises(GatewayRefused,match='authority or deployment'):
        gateway(ledger,pump,now)[0].issue_command(submission=request)
    assert f03_ledger.find_by_request(ledger,request.scope,request.request_id) is None


def test_private_join_rejects_unrelated_transaction_and_no_row_commits(world):
    import sqlite3
    pump,ledger,stop,now,path,op=world
    with f03_ledger.transaction(ledger):
        with pytest.raises(sqlite3.ProgrammingError,match='no owned F03 issuance transaction'):
            f03_ledger.submit(ledger,stop,now_utc=now.isoformat().replace('+00:00','Z'),_join_issuance=True)
    assert f03_ledger.find_by_request(ledger,stop.scope,stop.request_id) is None


def test_owned_issuance_cannot_commit_partial_even_if_caller_omits_wire(world):
    import sqlite3
    pump,ledger,stop,now,path,op=world
    run_id=stop.parameters['stop_run_command_id']
    with pytest.raises(sqlite3.IntegrityError,match='incomplete new issuance'):
        with f03_ledger.issuance_transaction(ledger):
            f03_ledger.submit(ledger,stop,now_utc=now.isoformat().replace('+00:00','Z'),_join_issuance=True)
    assert f03_ledger.find_by_request(ledger,stop.scope,stop.request_id) is None
    assert f03_ledger.get_command(ledger,run_id).disposition=='AUTHORIZED'


def test_standalone_nested_transaction_still_refused(world):
    import sqlite3
    pump,ledger,stop,now,path,op=world
    with f03_ledger.issuance_transaction(ledger):
        with pytest.raises(sqlite3.ProgrammingError,match='refuses to join'):
            f03_ledger.submit(ledger,stop,now_utc=now.isoformat().replace('+00:00','Z'))
    assert f03_ledger.find_by_request(ledger,stop.scope,stop.request_id) is None
