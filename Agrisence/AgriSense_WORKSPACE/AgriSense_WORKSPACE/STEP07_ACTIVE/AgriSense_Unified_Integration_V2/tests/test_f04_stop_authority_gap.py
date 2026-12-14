"""Concrete same-operation owner-revocation gap; never opens production stop gate."""
import hashlib
import json
import rfc8785

from iot import f01_contracts as F01, f03_outbox
from iot.f04_main_node import DurablePumpReceiver, MainNodeSimulator
from test_f04_owner_stop_admission import world
from test_f04_owner_gateway_submission import gateway


def test_after_owner_failure_frozen_wire_can_still_stop_same_active_device_operation(world,tmp_path):
    """A pre-send owner check cannot invalidate bytes already in flight.

    This drives the real owner API and receiver locally; it does not claim broker or
    actual gateway publication. It establishes why the effecting stop gate remains shut.
    """
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    def issued(command_id):
        row=ledger.execute('SELECT wire_payload,wire_session_id,wire_sha256 FROM f03_command_ledger WHERE command_id=?',(command_id,)).fetchone()
        content=json.loads(bytes(row[0]))
        assert hashlib.sha256(rfc8785.dumps(content)).hexdigest()==row[2]
        return rfc8785.dumps({'content':content,'session_id':row[1],'sha256':row[2]})
    run=issued(stop.parameters['stop_run_command_id']); later_stop=issued(command.command_id)
    msg=F01.validate_message(run,expected_deployment=F01.Deployment('simulation',stop.scope.environment),expected_protocol_version=F01.PROTOCOL_VERSION_V3)
    node=MainNodeSimulator(msg.node_id,msg.boot_id,msg.session_id,environment=stop.scope.environment,binding_revision=msg.binding_revision)
    receiver=DurablePumpReceiver(path=tmp_path/'node.sqlite',node=node,resource_key=msg.body.resource.resource_key,create=True)
    node.receive_pump_command(receiver,run,now=now)
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='boundary-owner',now_utc=now.isoformat().replace('+00:00','Z'))
    pump.record_stop_publication_intent(ledger=ledger,submission=stop,command_id=command.command_id,attempt_no=1,owner_token=claim.owner_token,now=now)
    fail=pump.transition(op['operation_id'],event_type='fail',event_id='owner-revocation-gap',expected_version=op['version'],
        farm=op['farm'],plot=op['plot'],now=now,simulation=True,simulation_confirmed=True,evidence={'reason':'safety fault'})
    assert fail['status']=='failed'
    # These bytes were constructed before the fail; their frozen F01 stop body
    # has no owner-currentness/revocation token and parameters remain {}.
    result=node.receive_pump_command(receiver,later_stop,now=now)
    assert not result['duplicate'] and receiver.snapshot(node,now=now)['state']=='stopped'
    assert not transport.sent
    assert gw.dispatch_claimed(claim,owner_token=claim.owner_token)['wire']=='not_attempted'
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
