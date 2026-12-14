"""Durable owner command binding controls; no MQTT publication occurs here."""
from dataclasses import replace
from datetime import timedelta
import sqlite3

import pytest

from iot import f03_connected, f03_ledger, f03_outbox
from services.persistence import GreenhouseStore, PersistenceError
from services.pump_simulation import PumpSimulation, PumpSimulationError
from test_f04_owner_stop_admission import world  # real owner, ledger, normal F04 correlation


def _submit_wire(ledger, stop, now):
    when = now.isoformat().replace('+00:00', 'Z')
    result = f03_ledger.submit(ledger, stop, now_utc=when)
    assert result.outcome == 'recorded'
    command = result.command
    authority = f03_connected.current_authority(ledger, command.node_id)
    frame = f03_connected.build_connected_command(command=command, command_boot_id=authority.boot_id,
        session_id=authority.session_id, sequence=100, event_id='binding-test-event',
        binding_revision=authority.binding_revision, mode=command.mode, environment=command.environment,
        sent_at_utc=when)
    assert frame['content']['body']['parameters'] == {}
    f03_connected.bind_issued_wire(ledger, command_id=command.command_id, frame=frame, now_utc=when)
    return command


def test_bind_exact_issued_stop_and_replay_after_restart(world):
    pump, ledger, stop, now, path, _ = world
    admission = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    command = _submit_wire(ledger, stop, now)
    first = pump.bind_stop_command(ledger=ledger, submission=stop, command_id=command.command_id, now=now)
    assert first == {'authorization_id': admission['authorization_id'], 'state':'queued', 'duplicate':False}
    again = PumpSimulation(GreenhouseStore(path)).bind_stop_command(
        ledger=ledger, submission=stop, command_id=command.command_id, now=now)
    assert again['duplicate'] is True
    with pump.store._connect() as conn:
        binding = conn.execute('SELECT * FROM pump_stop_command_bindings').fetchone()
        assert binding['command_id'] == command.command_id
        assert binding['wire_sha256'] == f03_connected.issued_wire_digest(ledger, command.command_id)
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0] == 'queued'


def test_unissued_and_unadmitted_command_refused(world):
    pump, ledger, stop, now, _, _ = world
    command = f03_ledger.submit(ledger, stop, now_utc=now.isoformat().replace('+00:00', 'Z')).command
    with pytest.raises(PumpSimulationError, match='issued wire'):
        pump.bind_stop_command(ledger=ledger, submission=stop, command_id=command.command_id, now=now)


def test_lost_admission_marker_blocks_binding(world):
    pump, ledger, stop, now, _, _ = world
    auth = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    cmd = _submit_wire(ledger, stop, now)
    with pump.store._connect() as conn:
        conn.execute('DELETE FROM pump_stop_admissions WHERE authorization_id=?', (auth['authorization_id'],))
    with pytest.raises(PumpSimulationError, match='admission evidence'):
        pump.bind_stop_command(ledger=ledger, submission=stop, command_id=cmd.command_id, now=now)


def test_immutable_binding_refuses_update_and_delete(world):
    pump, ledger, stop, now, _, _ = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    cmd = _submit_wire(ledger, stop, now)
    pump.bind_stop_command(ledger=ledger, submission=stop, command_id=cmd.command_id, now=now)
    with pump.store._connect() as conn:
        with pytest.raises(sqlite3.IntegrityError, match='immutable'):
            conn.execute("UPDATE pump_stop_command_bindings SET wire_sha256=?", ('a'*64,))
        with pytest.raises(sqlite3.IntegrityError, match='immutable'):
            conn.execute('DELETE FROM pump_stop_command_bindings')
        row = tuple(conn.execute('SELECT * FROM pump_stop_command_bindings').fetchone())
        with pytest.raises(sqlite3.IntegrityError, match='immutable'):
            conn.execute('INSERT OR REPLACE INTO pump_stop_command_bindings VALUES (?,?,?,?,?,?)',
                         (row[0], row[1], 'b'*64, *row[3:]))


def test_possible_send_persisted_before_handoff_and_never_automatically_retried(world):
    pump, ledger, stop, now, path, op = world
    auth = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    cmd = _submit_wire(ledger, stop, now)
    pump.bind_stop_command(ledger=ledger, submission=stop, command_id=cmd.command_id, now=now)
    claim = f03_outbox.claim_specific(ledger, cmd.command_id, 1, owner_token='owner-token',
                                     now_utc=now.isoformat().replace('+00:00', 'Z'))
    with pytest.raises(PumpSimulationError, match='owned claim'):
        pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=cmd.command_id,
            attempt_no=1, owner_token='wrong', now=now)
    outcome = pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=cmd.command_id,
        attempt_no=claim.attempt_no, owner_token=claim.owner_token, now=now)
    assert outcome['state'] == 'possibly_sent' and outcome['dispatch_authorized'] is False
    assert outcome['automatic_retry_allowed'] is False
    restarted = PumpSimulation(GreenhouseStore(path))
    with pytest.raises(PumpSimulationError):
        restarted.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=cmd.command_id,
            attempt_no=1, owner_token='owner-token', now=now)
    with pytest.raises(PumpSimulationError):
        restarted.bind_stop_command(ledger=ledger, submission=stop, command_id=cmd.command_id, now=now)
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations WHERE authorization_id=?',
                            (auth['authorization_id'],)).fetchone()[0] == 'possibly_sent'
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_intents').fetchone()[0] == 1
    assert pump.get(op['operation_id'], now=now)['version'] == op['version']


def test_wrong_command_is_refused(world):
    pump, ledger, stop, now, _, _ = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    cmd = _submit_wire(ledger, stop, now)
    with pytest.raises(PumpSimulationError, match='does not match'):
        pump.bind_stop_command(ledger=ledger, submission=replace(stop, request_id='other'), command_id=cmd.command_id, now=now)


def test_wrong_owner_version_blocks_binding(world):
    pump, ledger, stop, now, _, op = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    cmd = _submit_wire(ledger, stop, now)
    pump.transition(op['operation_id'], event_type='fail', event_id='protective-fail-binding',
        expected_version=op['version'], farm=op['farm'], plot=op['plot'], now=now,
        simulation=True, simulation_confirmed=True, evidence={'reason':'safety'})
    with pytest.raises(PumpSimulationError, match='terminal'):
        pump.bind_stop_command(ledger=ledger, submission=stop, command_id=cmd.command_id, now=now)


def test_issued_stop_cannot_bind_without_owner_admission(world):
    pump, ledger, stop, now, _, _ = world
    command = _submit_wire(ledger, stop, now)
    with pytest.raises(PumpSimulationError, match='authorization missing'):
        pump.bind_stop_command(ledger=ledger, submission=stop, command_id=command.command_id, now=now)


def test_wire_digest_corruption_cannot_bind(world):
    from iot.f03_connected import OperationEvidenceRefused
    pump, ledger, stop, now, _, _ = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    command = _submit_wire(ledger, stop, now)
    ledger.execute("UPDATE f03_command_ledger SET wire_sha256=?,wire_payload_sha256=? WHERE command_id=?",
                   ('a'*64, 'a'*64, command.command_id))
    ledger.commit()
    with pytest.raises(OperationEvidenceRefused, match='issued_wire_digest_moved'):
        pump.bind_stop_command(ledger=ledger, submission=stop, command_id=command.command_id, now=now)


def test_publication_intent_refuses_unbound_state(world):
    pump, ledger, stop, now, _, _ = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    command = _submit_wire(ledger, stop, now)
    with pytest.raises(PumpSimulationError, match='admission evidence'):
        pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=command.command_id,
            attempt_no=1, owner_token='owner-token', now=now)


def test_expired_possible_send_keeps_uncertainty_and_accounting(world):
    pump, ledger, stop, now, path, op = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    command = _submit_wire(ledger, stop, now)
    pump.bind_stop_command(ledger=ledger, submission=stop, command_id=command.command_id, now=now)
    f03_outbox.claim_specific(ledger, command.command_id, 1, owner_token='token',
        now_utc=now.isoformat().replace('+00:00', 'Z'))
    pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=command.command_id,
        attempt_no=1, owner_token='token', now=now)
    future = now + timedelta(seconds=51)
    with pytest.raises(PumpSimulationError, match='expired'):
        PumpSimulation(GreenhouseStore(path)).bind_stop_command(ledger=ledger, submission=stop,
            command_id=command.command_id, now=future)
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0] == 'possibly_sent'
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_intents').fetchone()[0] == 1
    current = pump.get(op['operation_id'], now=future)
    assert current['reservation_ml'] == op['reservation_ml']


def test_raw_queued_state_without_binding_is_not_publication_authority(world):
    pump, ledger, stop, now, _, _ = world
    auth = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    command = _submit_wire(ledger, stop, now)
    f03_outbox.claim_specific(ledger, command.command_id, 1, owner_token='token',
        now_utc=now.isoformat().replace('+00:00', 'Z'))
    with pump.store._connect() as conn:
        conn.execute("UPDATE pump_stop_authorizations SET state='queued' WHERE authorization_id=?", (auth['authorization_id'],))
    with pytest.raises(PumpSimulationError, match='requires exact durable binding'):
        pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=command.command_id,
            attempt_no=1, owner_token='token', now=now)


def test_authority_change_blocks_publication_intent(world):
    from f04_test_support import record_f03_authority
    pump, ledger, stop, now, _, _ = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    command = _submit_wire(ledger, stop, now)
    pump.bind_stop_command(ledger=ledger, submission=stop, command_id=command.command_id, now=now)
    f03_outbox.claim_specific(ledger, command.command_id, 1, owner_token='token',
        now_utc=now.isoformat().replace('+00:00', 'Z'))
    record_f03_authority(ledger, device_id='dev-1', session_id='new', authority_revision=2)
    with pytest.raises(PumpSimulationError, match='issuance authority'):
        pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=command.command_id,
            attempt_no=1, owner_token='token', now=now)
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0] == 'queued'
        assert conn.execute('SELECT count(*) FROM pump_stop_publication_intents').fetchone()[0] == 0


def test_owner_fail_still_allowed_after_possible_send(world):
    pump, ledger, stop, now, _, op = world
    pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    command = _submit_wire(ledger, stop, now)
    pump.bind_stop_command(ledger=ledger, submission=stop, command_id=command.command_id, now=now)
    f03_outbox.claim_specific(ledger, command.command_id, 1, owner_token='token',
        now_utc=now.isoformat().replace('+00:00', 'Z'))
    pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=command.command_id,
        attempt_no=1, owner_token='token', now=now)
    result = pump.transition(op['operation_id'], event_type='fail', event_id='after-intent-fail',
        expected_version=op['version'], farm=op['farm'], plot=op['plot'], now=now,
        simulation=True, simulation_confirmed=True, evidence={'reason':'safety'})
    assert result['status'] == 'failed' and result['uncertain_ml'] > 0
    with pump.store._connect() as conn:
        assert conn.execute('SELECT state FROM pump_stop_authorizations').fetchone()[0] == 'possibly_sent'


def test_incompatible_binding_trigger_refused_without_rewrite(tmp_path):
    path = tmp_path / 'incompatible.sqlite'
    store = GreenhouseStore(path)
    with store._connect() as conn:
        conn.execute('DROP TRIGGER pump_stop_command_bindings_no_update')
        conn.execute('CREATE TRIGGER pump_stop_command_bindings_no_update BEFORE UPDATE ON pump_stop_command_bindings BEGIN SELECT 1; END')
    with pytest.raises(PersistenceError, match='incompatible pump stop binding schema'):
        GreenhouseStore(path)
    with sqlite3.connect(path) as conn:
        assert 'SELECT 1' in conn.execute("SELECT sql FROM sqlite_master WHERE name='pump_stop_command_bindings_no_update'").fetchone()[0]


def test_possibly_sent_evidence_cannot_be_downgraded_by_state_rewrite(world):
    pump, ledger, stop, now, _, _ = world
    auth = pump.authorize_stop(ledger=ledger, submission=stop, now=now)
    cmd = _submit_wire(ledger, stop, now)
    pump.bind_stop_command(ledger=ledger, submission=stop, command_id=cmd.command_id, now=now)
    f03_outbox.claim_specific(ledger, cmd.command_id, 1, owner_token='token',
        now_utc=now.isoformat().replace('+00:00', 'Z'))
    pump.record_stop_publication_intent(ledger=ledger, submission=stop, command_id=cmd.command_id,
        attempt_no=1, owner_token='token', now=now)
    # Fault injection: a state string and outbox row are incorrectly reset.
    # The separate immutable intent still prevents the normal bind consumer.
    with pump.store._connect() as conn:
        conn.execute("UPDATE pump_stop_authorizations SET state='queued' WHERE authorization_id=?", (auth['authorization_id'],))
    ledger.execute("UPDATE f03_command_outbox SET state='PENDING',claimed_at_utc=NULL,owner_token=NULL WHERE command_id=?", (cmd.command_id,))
    ledger.commit()
    with pytest.raises(PumpSimulationError, match='uncertainty already exists'):
        pump.bind_stop_command(ledger=ledger, submission=stop, command_id=cmd.command_id, now=now)


def test_missing_binding_trigger_refused_on_reopen(tmp_path):
    path = tmp_path / 'missing-trigger.sqlite'
    store = GreenhouseStore(path)
    with store._connect() as conn:
        conn.execute('DROP TRIGGER pump_stop_command_bindings_no_replace')
    with pytest.raises(PersistenceError, match='missing pump stop binding schema'):
        GreenhouseStore(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='pump_stop_command_bindings_no_replace'").fetchone() is None


def test_owner_storage_03_glob_literal_case_is_preserved(tmp_path):
    path = tmp_path / 'glob-case.sqlite'
    store = GreenhouseStore(path)
    with store._connect() as conn:
        original = conn.execute("SELECT sql FROM sqlite_master WHERE name='pump_stop_command_bindings'").fetchone()[0]
        assert "wire_sha256 NOT GLOB '*[^0-9a-f]*'" in original
        assert conn.execute("SELECT ? NOT GLOB '*[^0-9a-f]*', ? NOT GLOB '*[^0-9a-f]*'", ('a'*64, 'A'*64)).fetchone()[:] == (1, 0)
        assert conn.execute("SELECT ? NOT GLOB '*[^0-9A-F]*', ? NOT GLOB '*[^0-9A-F]*'", ('a'*64, 'A'*64)).fetchone()[:] == (0, 1)
        changed = original.replace("wire_sha256 NOT GLOB '*[^0-9a-f]*'", "wire_sha256 NOT GLOB '*[^0-9A-F]*'")
        conn.execute('PRAGMA writable_schema=ON')
        conn.execute("UPDATE sqlite_master SET sql=? WHERE name='pump_stop_command_bindings'", (changed,))
        conn.commit()
    with pytest.raises(PersistenceError, match='incompatible pump stop binding schema'):
        GreenhouseStore(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT sql FROM sqlite_master WHERE name='pump_stop_command_bindings'").fetchone()[0] == changed


@pytest.mark.parametrize('altered_literal', ['IMMUTABLE STOP EVIDENCE', 'immutable  stop evidence'])
def test_binding_trigger_literal_changes_are_not_normalized(tmp_path, altered_literal):
    path = tmp_path / 'trigger-case.sqlite'
    store = GreenhouseStore(path)
    with store._connect() as conn:
        name = 'pump_stop_command_bindings_no_update'
        original = conn.execute('SELECT sql FROM sqlite_master WHERE name=?', (name,)).fetchone()[0]
        altered = original.replace('immutable stop evidence', altered_literal)
        assert altered != original
        conn.execute('PRAGMA writable_schema=ON')
        conn.execute('UPDATE sqlite_master SET sql=? WHERE name=?', (altered, name))
        conn.commit()
    with pytest.raises(PersistenceError, match='incompatible pump stop binding schema'):
        GreenhouseStore(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT sql FROM sqlite_master WHERE name=?', (name,)).fetchone()[0] == altered
