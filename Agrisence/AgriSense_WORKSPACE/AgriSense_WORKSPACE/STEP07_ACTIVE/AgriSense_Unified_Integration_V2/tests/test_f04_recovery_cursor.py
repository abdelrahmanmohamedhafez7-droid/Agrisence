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
        INSERT INTO f03_command_ledger VALUES ('z','opz','pump','pump_stop');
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
