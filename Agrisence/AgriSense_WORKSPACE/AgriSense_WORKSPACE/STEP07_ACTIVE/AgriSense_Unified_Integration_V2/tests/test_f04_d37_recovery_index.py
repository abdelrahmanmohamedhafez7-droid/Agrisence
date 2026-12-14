"""Index semantics and installation controls; not full recovery qualification."""
import json
import sqlite3

import pytest

from iot import f03_schema, f04_recovery_index as index
from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
import f04_lifecycle_support as lifecycle


def test_index_selects_exact_established_semantics_across_5000_rows():
    conn = sqlite3.connect(':memory:')
    index.register(conn)
    conn.execute('CREATE TABLE f03_operation_inbox(receipt_id TEXT PRIMARY KEY,kind TEXT, '
                 'command_id TEXT,command_sha256 TEXT,payload_json TEXT,received_at_utc TEXT,applied INTEGER)')
    conn.executemany('INSERT INTO f03_operation_inbox VALUES(?,?,?,?,?,?,?)', (
        (f'row-{i:05d}', 'result', 'cmd', 'a'*64,
         json.dumps({'observed_at_utc': f'2026-01-01T00:00:{i%60:02d}Z',
                     'evidence_kind': 'operation_evidence' if i%3 == 0 else 'result',
                     'delivered_ml': 1 if i%5 == 0 else None,
                     'execution_duration_s': 7 if i%5 == 0 else None}),
         '2026-01-01T00:00:59Z', int(i%7 != 0)) for i in range(5000)))
    # Capture the original full-scan result before installing either index.
    worker = DomainReconciliationCoordinator(ledger_conn=conn, domains={}, clock=lambda: None)
    expected_by_kind = {kind: worker._admitted_receipt('cmd',kind)
                        for kind in ('ack','result','operation_evidence')}
    conn.execute('CREATE TABLE f03_command_ledger(command_id TEXT PRIMARY KEY,operation_id TEXT,intent TEXT)')
    # The full build cost is intentionally separate from recurring indexed reads.
    conn.execute(index.INDEX_DDL)
    conn.execute(index.RUN_INDEX_DDL)
    for kind in ('ack', 'result', 'operation_evidence'):
        expected = expected_by_kind[kind]
        result = index.admitted(conn, 'cmd', kind)
        projected = None if result is None else (result[0], kind, result[2], result[3], result[4])
        assert projected == expected
        assert worker._admitted_receipt('cmd',kind) == expected
        plan = conn.execute('EXPLAIN QUERY PLAN '+index.SELECT_ADMITTED, ('cmd',kind)).fetchall()
        assert any('f04_receipt_selection_v1' in r[3] and 'command_id=?' in r[3] for r in plan), plan
        assert not any('TEMP B-TREE' in r[3] for r in plan), plan
    plan = conn.execute('EXPLAIN QUERY PLAN '+index.SELECT_STOP_STATES, ('cmd',)).fetchall()
    assert any('f04_receipt_selection_v1' in r[3] for r in plan), plan
    assert len(index.stop_states(conn,'cmd')) == 2
    conn.close()


def test_owned_install_is_atomic_reopenable_and_refuses_unowned(tmp_path):
    handle = lifecycle.admitted_ledger(tmp_path)
    assignment = handle.assignment
    assert index.install_owned(handle) is True
    assert index.install_owned(handle) is False
    f03_schema.validate(handle)
    handle.close()
    reopened = f03_schema.admit_owned(assignment)
    try:
        assert index.install_owned(reopened) is False
        f03_schema.validate(reopened)
    finally:
        reopened.close()
    raw = sqlite3.connect(':memory:')
    try:
        with pytest.raises(f03_schema.OwnershipRecordError):
            index.install_owned(raw)
    finally:
        raw.close()


def test_incomplete_or_incompatible_owned_index_installation_refuses(tmp_path):
    handle = lifecycle.admitted_ledger(tmp_path)
    try:
        handle.execute(index.RUN_INDEX_DDL)
        with pytest.raises(RuntimeError, match='incomplete'):
            index.install_owned(handle)
        handle.execute('DROP INDEX f04_recovery_run_lookup_v1')
        handle.execute('CREATE INDEX f04_recovery_run_lookup_v1 ON f03_command_ledger(intent)')
        with pytest.raises(RuntimeError, match='incompatible'):
            index.install_owned(handle)
    finally:
        handle.close()


def test_index_tracks_earlier_receipt_and_conflict_transactionally():
    conn = sqlite3.connect(':memory:', isolation_level=None)
    index.register(conn)
    conn.execute('CREATE TABLE f03_operation_inbox(receipt_id TEXT PRIMARY KEY,kind TEXT, '
                 'command_id TEXT,command_sha256 TEXT,payload_json TEXT,received_at_utc TEXT,applied INTEGER)')
    conn.execute(index.INDEX_DDL)
    def insert(key, instant, value=1):
        body=json.dumps({'observed_at_utc': instant, 'delivered_ml': value, 'execution_duration_s': 7})
        conn.execute('INSERT INTO f03_operation_inbox VALUES (?,?,?,?,?,?,?)',
                     (key,'result','cmd','a'*64,body,'2026-01-01T00:00:59Z',1))
    insert('z-later','2026-01-01T00:00:05Z')
    assert index.admitted(conn,'cmd','result')[0]=='z-later'
    conn.execute('BEGIN')
    insert('a-earlier','2026-01-01T00:00:01Z')
    assert index.admitted(conn,'cmd','result')[0]=='a-earlier'
    assert len(index.stop_states(conn,'cmd'))==2
    conn.rollback()
    assert index.admitted(conn,'cmd','result')[0]=='z-later'
    assert len(index.stop_states(conn,'cmd'))==1
    conn.execute('BEGIN')
    insert('a-earlier','2026-01-01T00:00:01Z')
    conn.commit()
    assert index.admitted(conn,'cmd','result')[0]=='a-earlier'
    assert len(index.stop_states(conn,'cmd'))==2
    plan=conn.execute('EXPLAIN QUERY PLAN '+index.SELECT_HISTORICAL_MEASUREMENT,('cmd',)).fetchall()
    assert not any('TEMP B-TREE' in row[3] for row in plan),plan
    conn.close()


def test_work_limits_reject_values_above_shared_ceilings():
    from iot.f04_recovery_work import RecoveryWork, RecoveryBudgetExhausted
    for name, value in (('max_commands', 11), ('max_rows', 65),
                        ('max_decodes', 65), ('max_attempts', 11)):
        with pytest.raises(ValueError):
            RecoveryWork(**{name: value})
    budget = RecoveryWork(max_rows=1)
    budget.charge('rows')
    with pytest.raises(RecoveryBudgetExhausted):
        budget.charge('rows')
    assert budget.rows == 1 and budget.exhausted


@pytest.mark.parametrize('name', sorted(index.OBJECTS))
def test_owned_installed_object_deletion_is_refused(tmp_path, name):
    handle = lifecycle.admitted_ledger(tmp_path)
    try:
        index.install_owned(handle)
        kind = index.OBJECTS[name][0]
        handle.execute('DROP '+kind.upper()+' '+name)
        with pytest.raises(RuntimeError, match='missing recovery installation object'):
            index.install_owned(handle)
    finally:
        handle.close()


def test_installed_all_artifacts_deleted_does_not_become_legacy(tmp_path):
    handle = lifecycle.admitted_ledger(tmp_path)
    try:
        index.install_owned(handle)
        for name, (kind, _) in index.OBJECTS.items():
            handle.execute('DROP '+kind.upper()+' '+name)
        with pytest.raises(RuntimeError, match='missing recovery installation object'):
            index.install_owned(handle)
    finally:
        handle.close()


def test_installed_marker_and_scheduling_must_be_exact(tmp_path):
    handle = lifecycle.admitted_ledger(tmp_path)
    try:
        index.install_owned(handle)
        handle.execute('DELETE FROM f04_recovery_meta')
        with pytest.raises(RuntimeError, match='metadata'):
            index.install_owned(handle)
        handle.execute('INSERT INTO f04_recovery_meta VALUES(1,1)')
        handle.execute('DROP TABLE f04_recovery_phase')
        handle.execute('CREATE TABLE f04_recovery_phase(command_id TEXT PRIMARY KEY, phase INTEGER)')
        with pytest.raises(RuntimeError, match='incompatible'):
            index.install_owned(handle)
    finally:
        handle.close()


def test_existing_legacy_scheduling_migrates_atomically_and_reopens(tmp_path):
    handle = lifecycle.admitted_ledger(tmp_path)
    assignment = handle.assignment
    handle.execute(index.CURSOR_DDL)
    handle.execute(index.LOOKUP_DDL)
    handle.execute("INSERT INTO f04_recovery_cursor VALUES(1,'old-cursor')")
    assert index.install_owned(handle)
    assert handle.execute('SELECT command_id FROM f04_recovery_cursor').fetchone()[0] == 'old-cursor'
    f03_schema.validate(handle)
    handle.close()
    reopened=f03_schema.admit_owned(assignment)
    try:
        assert not index.install_owned(reopened)
        assert reopened.execute('SELECT command_id FROM f04_recovery_cursor').fetchone()[0] == 'old-cursor'
        f03_schema.validate(reopened)
    finally:
        reopened.close()


def test_mutation_stale_population_misses_earlier_committed_append(monkeypatch):
    conn=sqlite3.connect(':memory:',isolation_level=None)
    index.register(conn)
    conn.execute('CREATE TABLE f03_operation_inbox(receipt_id TEXT PRIMARY KEY,kind TEXT, '
                 'command_id TEXT,command_sha256 TEXT,payload_json TEXT,received_at_utc TEXT,applied INTEGER)')
    conn.execute(index.INDEX_DDL)
    def put(key, instant):
        conn.execute('INSERT INTO f03_operation_inbox VALUES(?,?,?,?,?,?,?)',
            (key,'result','cmd','a'*64,json.dumps({'observed_at_utc':instant}),instant,1))
    put('late','2026-01-01T00:00:20Z')
    stale=index.admitted(conn,'cmd','result')
    conn.execute('BEGIN')
    put('early','2026-01-01T00:00:01Z')
    conn.commit()
    assert index.admitted(conn,'cmd','result')[0]=='early'
    monkeypatch.setattr(index,'admitted',lambda *_: stale)
    assert index.admitted(conn,'cmd','result')[0]=='late'  # wrong authority choice
    conn.close()


def test_mutation_incomplete_selection_hides_admitted_receipt(monkeypatch):
    conn=sqlite3.connect(':memory:',isolation_level=None)
    index.register(conn)
    conn.execute('CREATE TABLE f03_operation_inbox(receipt_id TEXT PRIMARY KEY,kind TEXT, '
                 'command_id TEXT,command_sha256 TEXT,payload_json TEXT,received_at_utc TEXT,applied INTEGER)')
    conn.execute('CREATE TABLE f03_command_ledger(command_id TEXT PRIMARY KEY,operation_id TEXT,intent TEXT)')
    conn.execute(index.INDEX_DDL); conn.execute(index.RUN_INDEX_DDL)
    conn.execute('INSERT INTO f03_operation_inbox VALUES(?,?,?,?,?,?,?)',
                 ('real','result','cmd','a'*64,'{}','2026-01-01T00:00:01Z',1))
    worker=DomainReconciliationCoordinator(ledger_conn=conn,domains={},clock=lambda: None)
    assert worker._admitted_receipt('cmd','result')[0]=='real'
    monkeypatch.setattr(index,'admitted',lambda *_: None)
    assert worker._admitted_receipt('cmd','result') is None  # false missing evidence
    conn.close()


def test_mutation_removing_nested_get_command_enforcement_exceeds_limit(tmp_path, monkeypatch):
    from iot import f03_ledger
    from iot.f04_recovery_work import CURRENT, RecoveryWork, RecoveryBudgetExhausted
    handle=lifecycle.admitted_ledger(tmp_path)
    try:
        budget=RecoveryWork()
        token=CURRENT.set(budget)
        try:
            for i in range(10):
                assert f03_ledger.get_command(handle,f'missing-{i}') is None
            with pytest.raises(RecoveryBudgetExhausted):
                f03_ledger.get_command(handle,'missing-10')
        finally:
            CURRENT.reset(token)
        # Causal mutation: keep the measurement but remove enforcement only on
        # command visits. The identical actual nested retrieval path exceeds 10.
        original=RecoveryWork.require
        def mutant(self,name,amount=1):
            if name != 'commands':
                original(self,name,amount)
        monkeypatch.setattr(RecoveryWork,'require',mutant)
        budget=RecoveryWork(); token=CURRENT.set(budget)
        try:
            for i in range(11):
                assert f03_ledger.get_command(handle,f'missing-{i}') is None
            assert budget.commands==11 and budget.commands>budget.max_commands
        finally:
            CURRENT.reset(token)
    finally:
        handle.close()


def test_available_validates_real_installed_metadata_and_deleted_indexes(tmp_path):
    handle=lifecycle.admitted_ledger(tmp_path)
    try:
        assert index.install_owned(handle)
        assert index.available(handle)
        handle.execute('DROP INDEX f04_receipt_selection_v1')
        handle.execute('DROP INDEX f04_recovery_run_lookup_v1')
        with pytest.raises(RuntimeError,match='missing or incompatible'):
            index.available(handle)
    finally:
        handle.close()
