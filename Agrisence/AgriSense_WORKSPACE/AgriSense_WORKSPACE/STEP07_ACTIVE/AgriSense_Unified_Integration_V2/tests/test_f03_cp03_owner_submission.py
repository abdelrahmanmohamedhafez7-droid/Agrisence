"""A1: a refused or expired command must never partially supersede a live run."""
from dataclasses import replace

import pytest

from iot import f03_ledger as ledger, f03_schema as schema
from iot.f03_contracts import OperationIdentity, F03ContractError
from test_f03_cp03_entry import submission, NOW, EXPIRES


@pytest.fixture
def db(tmp_path):
    conn = schema.provision(tmp_path, installed_at_utc=NOW)
    yield conn
    conn.close()


def _sub(name, version, *, expiry=EXPIRES):
    return submission(request_id=name, operation=OperationIdentity('op-atomic', version),
                      expires=expiry)


def _state(db, command):
    return ledger.get_command(db, command.command_id).disposition


def test_expired_newer_stop_cannot_supersede_original(db):
    run = ledger.submit(db, _sub('run', 1), now_utc=NOW).command
    stop = replace(_sub('expired-stop', 2, expiry=NOW), intent='pump_stop',
                   parameters={'stop_operation_id': 'op-atomic', 'stop_operation_version': 2,
                               'stop_run_command_id': run.command_id,
                               'stop_target_event_id': 'run-event'})
    result = ledger.submit(db, stop, now_utc=NOW)
    assert result.command.disposition == 'EXPIRED'
    assert _state(db, run) == 'AUTHORIZED'
    assert db.execute('SELECT COUNT(*) FROM f03_command_outbox WHERE command_id=?',
                      (result.command.command_id,)).fetchone()[0] == 0


def test_conflict_does_not_supersede_any_earlier_live_record(db):
    old = ledger.submit(db, _sub('old', 1), now_utc=NOW).command
    newer = ledger.submit(db, _sub('newer', 3), now_utc=NOW).command
    # Construct a valid legacy multi-live state inside the actual owner DB to exercise
    # a historical inconsistency: a normal submit would supersede the old record.
    db.execute("UPDATE f03_command_ledger SET disposition='AUTHORIZED' WHERE command_id=?",
               (old.command_id,))
    result = ledger.submit(db, _sub('conflicting', 2), now_utc=NOW)
    assert result.outcome == 'refused' and result.reason == 'OPERATION_VERSION_ALREADY_LIVE'
    assert _state(db, old) == 'AUTHORIZED'
    assert _state(db, newer) == 'AUTHORIZED'


def test_valid_newer_supersedes_once_and_exact_replay_is_idempotent(db):
    old = ledger.submit(db, _sub('run', 1), now_utc=NOW).command
    request = _sub('next', 2)
    result = ledger.submit(db, request, now_utc=NOW)
    assert _state(db, old) == 'SUPERSEDED'
    assert result.command.disposition == 'AUTHORIZED'
    replay = ledger.submit(db, request, now_utc=NOW)
    assert replay.outcome == 'idempotent_replay'
    assert replay.command.command_id == result.command.command_id
    assert db.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 2


def test_invalid_stop_shape_cannot_mutate_ledger(db):
    run = ledger.submit(db, _sub('run', 1), now_utc=NOW).command
    with pytest.raises(F03ContractError):
        replace(_sub('invalid', 2), intent='pump_stop',
                parameters={'stop_operation_id': 'op-atomic'})
    assert _state(db, run) == 'AUTHORIZED'
    assert db.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 1


def test_insert_failure_rolls_back_supersession(db):
    import sqlite3
    run = ledger.submit(db, _sub('run-rollback', 1), now_utc=NOW,
                        command_id='fixed-existing-command').command
    with pytest.raises(sqlite3.IntegrityError):
        ledger.submit(db, _sub('new-rollback', 2), now_utc=NOW,
                      command_id=run.command_id)
    assert _state(db, run) == 'AUTHORIZED'
    assert db.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 1


def test_request_identity_conflict_does_not_change_live_run(db):
    run = ledger.submit(db, _sub('same-request', 1), now_utc=NOW).command
    outcome = ledger.submit(db, _sub('same-request', 2), now_utc=NOW)
    assert outcome.outcome == 'refused'
    assert outcome.reason == 'REQUEST_IDENTITY_CONFLICT'
    assert _state(db, run) == 'AUTHORIZED'
    assert db.execute('SELECT COUNT(*) FROM f03_command_ledger').fetchone()[0] == 1
