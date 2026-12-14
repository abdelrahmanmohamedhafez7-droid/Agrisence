"""Additive owner storage only: these rows do NOT authorize F04 dispatch."""
import sqlite3
from datetime import datetime, timezone

import pytest

from services.persistence import GreenhouseStore, PersistenceError
from services.pump_simulation import PumpSimulation
from test_m3_d_pump_simulation import _create

TABLE = 'pump_stop_authorizations'


def _row(operation, *, auth='auth-1', request='request-1'):
    return (auth, request, 'run-1', 'device-op-1', operation, 1, 'event-1',
            'v1:["al_zahra","a-7"]', 'simulation', 'broker', 'tenant-1', 'node-1',
            'session-1', '2030-01-01T00:00:00Z', 'a' * 64, 'authorized',
            '2026-01-01T00:00:00Z')


def _insert(conn, row):
    conn.execute(f'INSERT INTO {TABLE} VALUES (' + ','.join('?' for _ in row) + ')', row)


def test_clean_install_idempotent_reopen_and_constraints(tmp_path):
    path = tmp_path / 'owner.sqlite'
    store = GreenhouseStore(path)
    now = datetime.now(timezone.utc)
    operation = _create(PumpSimulation(store), now=now)
    with store._connect() as conn:
        before_events = conn.execute('SELECT COUNT(*) FROM pump_simulation_events').fetchone()[0]
        _insert(conn, _row(operation['operation_id']))
        with pytest.raises(sqlite3.IntegrityError):
            _insert(conn, _row(operation['operation_id'], auth='auth-2'))
        with pytest.raises(sqlite3.IntegrityError):
            _insert(conn, _row('missing-operation', auth='auth-3', request='request-3'))
        conn.commit()
    reopened = GreenhouseStore(path)
    with reopened._connect() as conn:
        assert conn.execute(f'SELECT COUNT(*) FROM {TABLE}').fetchone()[0] == 1
        assert conn.execute('SELECT COUNT(*) FROM pump_simulation_events').fetchone()[0] == before_events
    assert PumpSimulation(reopened).get(operation['operation_id'], now=now)['version'] == operation['version']


def test_upgrade_adds_only_empty_table_without_touching_owner_history(tmp_path):
    path = tmp_path / 'upgrade.sqlite'
    store = GreenhouseStore(path)
    now = datetime.now(timezone.utc)
    operation = _create(PumpSimulation(store), now=now)
    with store._connect() as conn:
        before_op = tuple(conn.execute('SELECT * FROM pump_simulation_operations').fetchone())
        before_events = [tuple(row) for row in conn.execute('SELECT * FROM pump_simulation_events')]
        before_version = conn.execute('PRAGMA user_version').fetchone()[0]
        conn.execute(f'DROP TABLE {TABLE}')
        conn.commit()
    upgraded = GreenhouseStore(path)
    with upgraded._connect() as conn:
        assert conn.execute(f'SELECT COUNT(*) FROM {TABLE}').fetchone()[0] == 0
        assert tuple(conn.execute('SELECT * FROM pump_simulation_operations').fetchone()) == before_op
        assert [tuple(row) for row in conn.execute('SELECT * FROM pump_simulation_events')] == before_events
        assert conn.execute('PRAGMA user_version').fetchone()[0] == before_version
    assert PumpSimulation(upgraded).get(operation['operation_id'], now=now)['version'] == operation['version']


def test_incompatible_preexisting_table_refused_without_rewrite(tmp_path):
    path = tmp_path / 'incompatible.sqlite'
    store = GreenhouseStore(path)
    with store._connect() as conn:
        conn.execute(f'DROP TABLE {TABLE}')
        conn.execute(f'CREATE TABLE {TABLE} (unexpected TEXT)')
        conn.execute(f'INSERT INTO {TABLE} VALUES (?)', ('preserve',))
        conn.commit()
    with pytest.raises(PersistenceError, match='incompatible pump stop'):
        GreenhouseStore(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute(f'SELECT unexpected FROM {TABLE}').fetchall() == [('preserve',)]


def test_partial_request_uniqueness_substitute_is_refused(tmp_path):
    """OWNER_STORAGE_01: authorized duplicates bypass a resolved-only index."""
    path = tmp_path / 'partial.sqlite'
    store = GreenhouseStore(path)
    operation = _create(PumpSimulation(store), now=datetime.now(timezone.utc))
    with store._connect() as conn:
        sql = conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (TABLE,)).fetchone()[0]
        conn.execute(f'DROP TABLE {TABLE}')
        conn.execute(sql.replace('request_key TEXT NOT NULL UNIQUE', 'request_key TEXT NOT NULL'))
        conn.execute(f"CREATE UNIQUE INDEX partial_req ON {TABLE}(request_key) WHERE state='resolved'")
        _insert(conn, _row(operation['operation_id']))
        _insert(conn, _row(operation['operation_id'], auth='auth-2'))
        assert conn.execute(f"SELECT count(*) FROM {TABLE} WHERE state='authorized'").fetchone()[0] == 2
        conn.commit()
    with pytest.raises(PersistenceError, match='request uniqueness missing'):
        GreenhouseStore(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT sql FROM sqlite_master WHERE name='partial_req'").fetchone() is not None
        assert conn.execute(f"SELECT count(*) FROM {TABLE} WHERE state='authorized'").fetchone()[0] == 2
