"""Stop adapter selection must use the real ledger and live assignment."""
import pytest
from iot import f03_outbox
from test_f04_owner_stop_admission import world
from test_f04_owner_gateway_submission import gateway


@pytest.mark.parametrize('value', ['sim','fixture','missing'])
def test_broker_stop_rejects_ledger_environment_contradiction(world,value):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    stamp=now.isoformat().replace('+00:00','Z')
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=stamp)
    class Counter:
        calls=0
        def send(self,**kw): self.calls+=1
    counter=Counter()
    try:
        if value=='missing':
            ledger.execute("DELETE FROM f03_ledger_meta WHERE component='f03_command_ledger'")
        else:
            ledger.execute("UPDATE f03_ledger_meta SET environment=? WHERE component='f03_command_ledger'",(value,))
        with pytest.raises(f03_outbox.DispatchInterrupted,match='deployment'):
            f03_outbox.dispatch(ledger,claim,counter,now_utc=stamp)
        assert counter.calls==0 and not transport.sent
        row=ledger.execute('SELECT state,reserved_at_utc FROM f03_command_outbox WHERE command_id=?',(command.command_id,)).fetchone()
        assert row[0]=='CLAIMED' and row[1] is None
    finally:
        if value=='missing':
            # Roll back controlled corruption, retaining the previously committed claim.
            ledger.rollback()
        else:
            ledger.execute("UPDATE f03_ledger_meta SET environment='broker' WHERE component='f03_command_ledger'")


def test_inert_sink_sent_does_not_create_owner_publication_or_debit(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    stamp=now.isoformat().replace('+00:00','Z')
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=stamp)
    before=pump.accounting_for_resource(op['resource_key'],now=now)
    sink=f03_outbox.SimulationDispatchAdapter()
    outcome=f03_outbox.dispatch(ledger,claim,sink,now_utc=stamp)
    assert outcome.outcome=='dispatched' and len(sink.sent)==1 and not transport.sent
    from services.pump_simulation import PumpSimulationError
    with pytest.raises(PumpSimulationError):
        pump.record_stop_publication_intent(ledger=ledger,submission=stop,command_id=command.command_id,
                                            attempt_no=1,owner_token='worker',now=now)
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='queued'
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_intents').fetchone()[0]==0
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==0
    after=pump.accounting_for_resource(op['resource_key'],now=now)
    assert after['delivered_today_ml']==before['delivered_today_ml']==0


def test_command_deployment_mismatch_cannot_use_broker_sink(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    stamp=now.isoformat().replace('+00:00','Z')
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=stamp)
    trigger=ledger.execute("SELECT sql FROM sqlite_master WHERE name='f03_command_ledger_identity_immutable'").fetchone()[0]
    try:
        # Controlled corruption, with the original schema restored before use.
        ledger.execute('DROP TRIGGER f03_command_ledger_identity_immutable')
        ledger.execute("UPDATE f03_command_ledger SET environment='sim' WHERE command_id=?",(command.command_id,))
        ledger.execute(trigger)
        sink=f03_outbox.SimulationDispatchAdapter()
        with pytest.raises(f03_outbox.DispatchInterrupted,match='deployment'):
            f03_outbox.dispatch(ledger,claim,sink,now_utc=stamp)
        assert sink.sent==[] and not transport.sent
    finally:
        ledger.execute('DROP TRIGGER f03_command_ledger_identity_immutable')
        ledger.execute("UPDATE f03_command_ledger SET environment='broker' WHERE command_id=?",(command.command_id,))
        ledger.execute(trigger)
