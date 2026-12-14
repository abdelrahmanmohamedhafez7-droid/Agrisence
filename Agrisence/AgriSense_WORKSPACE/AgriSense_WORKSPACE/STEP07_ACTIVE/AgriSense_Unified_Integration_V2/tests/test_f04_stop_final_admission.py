"""Reserved-attempt owner admission, not a transport permit or E2E claim."""
import sqlite3
import pytest
from iot import f03_outbox
from services.pump_simulation import PumpSimulationError
from services.persistence import GreenhouseStore, PersistenceError
from test_f04_owner_stop_admission import world
from test_f04_owner_gateway_submission import gateway


def prepare(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    command=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,command.command_id,1,owner_token='worker',now_utc=now.isoformat().replace('+00:00','Z'))
    pump.record_stop_publication_intent(ledger=ledger,submission=stop,command_id=command.command_id,
                                       attempt_no=1,owner_token='worker',now=now)
    return pump,ledger,stop,now,op,command,claim,gw,transport


def admit(pump,ledger,stop,now,command,token='worker',attempt=1):
    return pump.admit_reserved_stop_publication(ledger=ledger,submission=stop,command_id=command.command_id,
                                                attempt_no=attempt,owner_token=token,now=now)


def reserve(ledger,claim,now):
    result=f03_outbox._reserve_for_send(ledger,claim,now.isoformat().replace('+00:00','Z'))
    assert result.refusal is None


def test_final_admission_requires_exact_reservation_and_is_immutable_and_single_use(world):
    pump,ledger,stop,now,op,cmd,claim,gw,transport=prepare(world)
    with pytest.raises(PumpSimulationError,match='reserved owned attempt'):
        admit(pump,ledger,stop,now,cmd)
    reserve(ledger,claim,now)
    with pytest.raises(PumpSimulationError,match='exact binding and possible-send'):
        admit(pump,ledger,stop,now,cmd,token='other')
    result=admit(pump,ledger,stop,now,cmd)
    assert result['command_id']==cmd.command_id and result['attempt_no']==1
    with pytest.raises(PumpSimulationError,match='already exists'):
        admit(pump,ledger,stop,now,cmd)
    with pump.store._connect() as conn:
        row=tuple(conn.execute('SELECT * FROM pump_stop_publication_admissions').fetchone())
        assert row[1]==cmd.command_id and row[2]==ledger.execute('SELECT wire_sha256 FROM f03_command_ledger WHERE command_id=?',(cmd.command_id,)).fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError,match='immutable'):
            conn.execute("UPDATE pump_stop_publication_admissions SET attempt_no=2")
        with pytest.raises(sqlite3.IntegrityError,match='immutable'):
            conn.execute('DELETE FROM pump_stop_publication_admissions')
        with pytest.raises(sqlite3.IntegrityError,match='immutable'):
            conn.execute('INSERT OR REPLACE INTO pump_stop_publication_admissions VALUES (?,?,?,?,?,?,?,?)',row)
    assert not transport.sent
    assert gw.dispatch_claimed(claim,owner_token='worker')['wire']=='not_attempted'


def test_owner_failure_after_intent_before_final_admission_refused(world):
    pump,ledger,stop,now,op,cmd,claim,gw,transport=prepare(world)
    reserve(ledger,claim,now)
    pump.transition(op['operation_id'],event_type='fail',event_id='fail-before-admission',expected_version=op['version'],
                    farm=op['farm'],plot=op['plot'],now=now,simulation=True,simulation_confirmed=True,evidence={'reason':'protective'})
    with pytest.raises(PumpSimulationError,match='terminal'):
        admit(pump,ledger,stop,now,cmd)
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==0
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
    assert not transport.sent


def test_authority_revocation_before_final_admission_refused(world):
    from f04_test_support import record_f03_authority
    pump,ledger,stop,now,op,cmd,claim,gw,transport=prepare(world)
    reserve(ledger,claim,now)
    record_f03_authority(ledger,device_id='dev-1',session_id='new',authority_revision=2)
    with pytest.raises(PumpSimulationError,match='authority'):
        admit(pump,ledger,stop,now,cmd)
    assert not transport.sent


def test_incompatible_admission_trigger_refused_on_reopen(world):
    pump,ledger,stop,now,path,op=world
    with pump.store._connect() as conn:
        conn.execute('DROP TRIGGER pump_stop_publication_admissions_no_update')
        conn.execute('CREATE TRIGGER pump_stop_publication_admissions_no_update BEFORE UPDATE ON pump_stop_publication_admissions BEGIN SELECT 1; END')
    with pytest.raises(PersistenceError,match='incompatible pump stop publication admission schema'):
        GreenhouseStore(path)


def test_gateway_owner_fails_after_intent_before_reservation_no_final_admission(world,monkeypatch):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    cmd=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,cmd.command_id,1,owner_token='worker',now_utc=now.isoformat().replace('+00:00','Z'))
    original=pump.record_stop_publication_intent
    def change_owner(**kwargs):
        result=original(**kwargs)
        pump.transition(op['operation_id'],event_type='fail',event_id='after-intent-fail',expected_version=op['version'],
                        farm=op['farm'],plot=op['plot'],now=now,simulation=True,simulation_confirmed=True,
                        evidence={'reason':'protective fault'})
        return result
    monkeypatch.setattr(pump,'record_stop_publication_intent',change_owner)
    response=gw.dispatch_claimed(claim,owner_token='worker')
    assert response['wire']=='not_attempted' and not transport.sent
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==0
    assert pump.get(op['operation_id'],now=now)['status']=='failed'


def test_gateway_retains_one_shot_admission_and_never_automatically_resends(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    cmd=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,cmd.command_id,1,owner_token='worker',now_utc=now.isoformat().replace('+00:00','Z'))
    first=gw.dispatch_claimed(claim,owner_token='worker')
    assert first['wire']=='not_attempted' and first['retry_eligible'] is False
    second=gw.dispatch_claimed(claim,owner_token='worker')
    assert second['wire']=='not_attempted' and not transport.sent
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_intents').fetchone()[0]==1
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==1
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'


def test_gateway_authority_changes_after_intent_before_reservation_no_final_admission(world,monkeypatch):
    from f04_test_support import record_f03_authority
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    cmd=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,cmd.command_id,1,owner_token='worker',now_utc=now.isoformat().replace('+00:00','Z'))
    original=pump.record_stop_publication_intent
    def revoke(**kwargs):
        result=original(**kwargs)
        record_f03_authority(ledger,device_id='dev-1',session_id='revoked-old',authority_revision=2)
        return result
    monkeypatch.setattr(pump,'record_stop_publication_intent',revoke)
    response=gw.dispatch_claimed(claim,owner_token='worker')
    assert response['outcome'] in ('refused','failed') and not transport.sent
    with pump.store._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==0
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'


def test_protective_failure_remains_available_after_admission_without_network(world):
    pump,ledger,stop,now,path,op=world
    gw,transport=gateway(ledger,pump,now)
    cmd=gw.issue_command(submission=stop).command
    claim=f03_outbox.claim_specific(ledger,cmd.command_id,1,owner_token='worker',now_utc=now.isoformat().replace('+00:00','Z'))
    assert gw.dispatch_claimed(claim,owner_token='worker')['wire']=='not_attempted'
    failed=pump.transition(op['operation_id'],event_type='fail',event_id='post-admission-failure',expected_version=op['version'],
        farm=op['farm'],plot=op['plot'],now=now,simulation=True,simulation_confirmed=True,evidence={'reason':'safety'})
    assert failed['status']=='failed' and failed['uncertain_ml']>0 and not transport.sent
    reopened=GreenhouseStore(path)
    with reopened._connect() as conn:
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_admissions').fetchone()[0]==1
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0]=='possibly_sent'


def test_legacy_owner_database_adds_empty_provenance_storage(world):
    pump,ledger,stop,now,path,op=world
    with pump.store._connect() as c:
        c.execute('DROP TABLE pump_stop_receipt_provenance')
    reopened=GreenhouseStore(path)
    with reopened._connect() as c:
        assert c.execute('SELECT count(*) FROM pump_stop_receipt_provenance').fetchone()[0]==0
        assert c.execute('SELECT count(*) FROM pump_stop_authorizations').fetchone()[0] == 0
    assert not reopened.db_path.is_dir()


def test_corrupted_provenance_guard_blocks_owner_reopen(world):
    pump,ledger,stop,now,path,op=world
    with pump.store._connect() as c:
        c.execute('DROP TRIGGER pump_stop_receipt_provenance_no_update')
        c.execute('CREATE TRIGGER pump_stop_receipt_provenance_no_update BEFORE UPDATE ON pump_stop_receipt_provenance BEGIN SELECT 1; END')
    with pytest.raises(PersistenceError,match='incompatible stop receipt provenance schema'):
        GreenhouseStore(path)
