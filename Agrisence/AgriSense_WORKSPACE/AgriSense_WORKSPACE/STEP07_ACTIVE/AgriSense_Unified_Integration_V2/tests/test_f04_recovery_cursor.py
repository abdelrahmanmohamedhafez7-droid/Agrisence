"""Bounded recovery scheduling is durable; it is not execution authority."""
import sqlite3

import pytest

from iot.f04_domain_reconciliation import DomainReconciliationCoordinator


def _open(path):
    conn = sqlite3.connect(path, isolation_level=None)
    return conn


def _worker(conn):
    return DomainReconciliationCoordinator(ledger_conn=conn, domains={}, clock=lambda: None)


def _seed(conn):
    conn.executescript('''
        CREATE TABLE f03_domain_link(command_id TEXT PRIMARY KEY, operation_id TEXT,
                                     resource_key TEXT, resolved INTEGER);
        CREATE TABLE f03_command_ledger(command_id TEXT PRIMARY KEY, operation_id TEXT,
                                        resource_key TEXT, intent TEXT);
        CREATE TABLE f03_operation_inbox(command_id TEXT, kind TEXT, applied INTEGER);
        INSERT INTO f03_domain_link VALUES ('a','opa','pump',1),('b','opb','pump',1),
                                           ('c','opc','pump',1),('d','opd','pump',1);
        INSERT INTO f03_command_ledger VALUES ('a','opa','pump','pump_run'),('b','opb','pump','pump_run'),
            ('c','opc','pump','pump_run'),('d','opd','pump','pump_run'),('z','opz','pump','pump_stop');
        INSERT INTO f03_operation_inbox VALUES ('z','result',1);
    ''')


def test_recovery_cursor_survives_repeated_reopen_and_wraps(tmp_path):
    path = tmp_path / 'ledger.sqlite'
    with _open(path) as conn:
        _seed(conn)
    found = []
    for _ in range(6):
        conn = _open(path)
        try:
            rows = list(_worker(conn)._unfinished_links(limit=1))
            found.extend(row[0] for row in rows)
        finally:
            conn.close()
    assert found == ['a', 'b', 'c', 'd', 'z', 'a']


def test_recovery_cursor_does_not_skip_interrupted_item(tmp_path):
    path = tmp_path / 'ledger.sqlite'
    conn = _open(path)
    _seed(conn)
    rows = _worker(conn)._unfinished_links(limit=2)
    assert next(rows)[0] == 'a'
    rows.close()  # worker dies before completing processing
    conn.close()
    conn = _open(path)
    try:
        assert [row[0] for row in _worker(conn)._unfinished_links(limit=2)] == ['a', 'b']
        assert list(_worker(conn)._unfinished_links(limit=1))[0][0] == 'c'
        conn.execute('BEGIN')
        with pytest.raises(RuntimeError, match='transaction boundary'):
            _worker(conn)._unfinished_links(limit=1)
        conn.rollback()
    finally:
        conn.close()


def test_recovery_scheduler_does_not_break_owned_f03_reopening(tmp_path):
    import f04_lifecycle_support as lifecycle
    from iot import f03_schema

    handle = lifecycle.admitted_ledger(tmp_path)
    assignment = handle.assignment
    assert list(_worker(handle)._unfinished_links(limit=1)) == []
    handle.execute("INSERT INTO f04_recovery_cursor VALUES(1,'scheduling-hint')")
    handle.close()
    reopened = f03_schema.admit_owned(assignment)
    try:
        f03_schema.validate(reopened)
        assert reopened.execute('SELECT command_id FROM f04_recovery_cursor').fetchone()[0] == 'scheduling-hint'
    finally:
        reopened.close()


def test_scan_budget_counts_ineligible_history_across_restarts(tmp_path):
    path = tmp_path / 'ledger.sqlite'
    conn = _open(path)
    _seed(conn)
    for name in ('e', 'f', 'g', 'h'):
        conn.execute("INSERT INTO f03_command_ledger VALUES (?,?,?,?)", (name, name, 'pump', 'pump_run'))
    assert [row[0] for row in _worker(conn)._unfinished_links(limit=4)] == ['a', 'b', 'c', 'd']
    conn.close()
    seen = []
    for _ in range(5):
        conn = _open(path)
        try:
            seen.append([row[0] for row in _worker(conn)._unfinished_links(limit=1)])
        finally:
            conn.close()
    assert seen == [[], [], [], [], ['z']]
    conn = _open(path)
    try:
        plan = conn.execute("EXPLAIN QUERY PLAN SELECT c.command_id,c.operation_id,c.resource_key,l.resolved,c.intent,"
            "CASE WHEN c.intent='pump_stop' AND (l.command_id IS NULL OR l.resolved=0) "
            "THEN EXISTS(SELECT 1 FROM f03_operation_inbox i WHERE i.command_id=c.command_id "
            "AND i.kind='result' AND i.applied=1) ELSE 0 END "
            "FROM f03_command_ledger c LEFT JOIN f03_domain_link l ON l.command_id=c.command_id "
            "WHERE c.command_id>? ORDER BY c.command_id LIMIT ?", ('d', 1)).fetchall()
        detail = [row[3] for row in plan]
        assert any('INDEX' in row and 'command_id>?' in row for row in detail), plan
        assert any('f04_recovery_inbox_lookup' in row for row in detail), plan
        assert not any('TEMP B-TREE' in row for row in detail), plan
    finally:
        conn.close()


@pytest.mark.parametrize('name,ddl', [
    ('f04_recovery_cursor', 'CREATE TABLE f04_recovery_cursor(singleton INTEGER PRIMARY KEY, command_id TEXT)'),
    ('f04_recovery_inbox_lookup', 'CREATE INDEX f04_recovery_inbox_lookup ON f03_operation_inbox(kind)')])
def test_incompatible_recovery_schema_fails_closed(tmp_path, name, ddl):
    conn = _open(tmp_path / 'ledger.sqlite')
    try:
        _seed(conn)
        conn.execute(ddl)
        with pytest.raises(RuntimeError, match='incompatible recovery scheduling schema: '+name):
            list(_worker(conn)._unfinished_links(limit=1))
    finally:
        conn.close()


def test_missing_recovery_index_is_additively_provisioned(tmp_path):
    conn = _open(tmp_path / 'ledger.sqlite')
    try:
        _seed(conn)
        conn.execute('CREATE TABLE f04_recovery_cursor '
                     '(singleton INTEGER PRIMARY KEY CHECK(singleton=1), command_id TEXT NOT NULL)')
        conn.execute("INSERT INTO f04_recovery_cursor VALUES(1,'b')")
        assert [row[0] for row in _worker(conn)._unfinished_links(limit=1)] == ['c']
        ddl = conn.execute("SELECT sql FROM sqlite_master WHERE name='f04_recovery_inbox_lookup'").fetchone()[0]
        assert ddl == 'CREATE INDEX f04_recovery_inbox_lookup ON f03_operation_inbox(command_id,kind,applied)'
    finally:
        conn.close()


def test_large_history_command_cursor_budget_is_not_a_receipt_budget(tmp_path):
    """Characterize the open limitation; this is NOT bounded-recovery PASS."""
    from iot import f03_inbox

    conn = _open(tmp_path / 'large.sqlite')
    try:
        conn.executescript('''
            CREATE TABLE f03_domain_link(command_id TEXT PRIMARY KEY, operation_id TEXT,
                                         resource_key TEXT, resolved INTEGER);
            CREATE TABLE f03_command_ledger(command_id TEXT PRIMARY KEY, operation_id TEXT,
                                            resource_key TEXT, intent TEXT);
            CREATE TABLE f03_operation_inbox(receipt_id TEXT PRIMARY KEY, kind TEXT,
                command_id TEXT, command_sha256 TEXT, payload_json TEXT,
                received_at_utc TEXT, applied INTEGER);
        ''')
        conn.executemany('INSERT INTO f03_command_ledger VALUES(?,?,?,?)',
                         ((f'cmd-{i:05d}', f'op-{i}', 'pump', 'pump_run') for i in range(10000)))
        conn.executemany('INSERT INTO f03_operation_inbox VALUES(?,?,?,?,?,?,?)',
                         ((f'receipt-{i:05d}', 'result', 'cmd-00000', 'a'*64,
                           '{}', '2026-01-01T00:00:00Z', 0) for i in range(5000)))
        assert list(_worker(conn)._unfinished_links(limit=10)) == []
        assert conn.execute('SELECT command_id FROM f04_recovery_cursor').fetchone()[0] == 'cmd-00009'
        # The existing recovery consumer invokes this full fetch for one command;
        # the 10-command scan budget does not limit its 5,000 result rows.
        receipts=f03_inbox.receipts_for(conn,'cmd-00000')
        assert len(receipts)==5000
        print('D34_WORK_CHARACTERIZATION commands=10000 page=10 receipts_one_command=5000 '
              'receipts_fetched=5000 verdict=unbounded_receipt_work')
    finally:
        conn.close()


def test_unclean_owned_worker_death_requires_review_not_blind_takeover(tmp_path):
    """Real process death releases the OS lock but not F03's active record."""
    import subprocess
    import sys
    import f04_lifecycle_support as lifecycle
    from iot import f03_schema

    holder=lifecycle.admitted_ledger(tmp_path)
    assignment=holder.assignment
    holder.close()
    code = '''
import os, sys
from iot import f03_schema
from iot.f04_domain_reconciliation import DomainReconciliationCoordinator
assignment=f03_schema.assign(sys.argv[1],environment=sys.argv[2])
holder=f03_schema.admit_owned(assignment)
list(DomainReconciliationCoordinator(ledger_conn=holder,domains={},clock=lambda: None)._unfinished_links(limit=1))
os._exit(0)
'''
    child=subprocess.run([sys.executable,'-c',code,str(assignment.root),assignment.environment],
                         capture_output=True,text=True,timeout=15)
    assert child.returncode==0,child.stderr
    with pytest.raises(f03_schema.OwnershipRecordError,match='holder.*ACTIVE|holder.*active|previous holder'):
        f03_schema.admit_owned(assignment)


def test_budgeted_wrap_bounds_query_before_fetching_out_of_range(tmp_path):
    from iot.f04_recovery_work import CURRENT, RecoveryWork
    conn=_open(tmp_path/'bounded-wrap.sqlite')
    try:
        _seed(conn)
        worker=_worker(conn)
        worker._prepare_recovery_cursor()
        conn.execute("INSERT INTO f04_recovery_cursor VALUES(1,'0')")
        queries=[]; conn.set_trace_callback(queries.append)
        work=RecoveryWork(); token=CURRENT.set(work)
        try:
            assert [r[0] for r in worker._unfinished_links(limit=10)]==['a','b','c','d','z']
        finally:
            CURRENT.reset(token)
        assert work.commands==5 and work.rows==1
        assert any("c.command_id<='0' ORDER BY c.command_id LIMIT 1" in sql for sql in queries),queries
    finally:
        conn.close()
