"""M10A: real scoped six-reading snapshots -> metadata-only durable audit.

Production routes, model weights, old history, irrigation and all existing endpoints
remain untouched. No user data or hardware commands are recorded in this ledger.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from contextlib import closing

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.scoped_history_m10a import router
from api.scoped_v2 import scoped_store
from config.settings import SELECTED_FEATURES
from services.scoped_history_m10a import (HistoryRejected, query_checkpoints,
    safe_db_path, save_checkpoint, snapshot_metadata, validate_scope)

SCOPE = dict(farm_id='farm10', plot_id='plot10', crop_id='cucumber',
             device_id='dev10', session_id='sim10')


def scope(**changes):
    value = SCOPE.copy()
    value.update(changes)
    return value


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    scoped_store.clear_for_tests()
    folder = tmp_path / 'STEP07_ACTIVE' / '_GATES' / 'GATE04_IMPLEMENTATION' / 'M10A_SCOPED_HISTORY'
    folder.mkdir(parents=True)
    path = folder / 'scoped_history_m10a.sqlite3'
    monkeypatch.setenv('AGRISENSE_ENABLE_DEV_SCOPED_V2', '1')
    monkeypatch.setenv('AGRISENSE_ENABLE_M10A_SCOPED_HISTORY', '1')
    monkeypatch.setenv('AGRISENSE_M10A_HISTORY_DB', str(path))
    app = FastAPI()
    app.include_router(router)
    yield TestClient(app), path, monkeypatch
    scoped_store.clear_for_tests()


def fill(scope_data=SCOPE, *, from_sequence=0, count=6, start=None):
    from services.scoped_readings import ScopeKey
    start = start or datetime.now(timezone.utc) - timedelta(minutes=45)
    for i in range(count):
        n = from_sequence + i
        scoped_store.ingest(
            scope=ScopeKey(**scope_data), event_id=f'e{n}', sequence=n,
            timestamp=start + timedelta(minutes=5 * n),
            features={name: float(n + 1) for name in SELECTED_FEATURES})


def test_disabled_by_default(env):
    cli, db, mp = env
    mp.delenv('AGRISENSE_ENABLE_M10A_SCOPED_HISTORY')
    assert cli.post('/api/v2/history/scoped/checkpoint', json={'scope': SCOPE}).status_code == 503
    assert not db.exists()


def test_requires_previous_v2_opt_in(env):
    cli, db, mp = env
    mp.delenv('AGRISENSE_ENABLE_DEV_SCOPED_V2')
    assert cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE}).status_code == 503
    assert not db.exists()


def test_does_not_create_database_when_buffer_not_ready(env):
    cli, db, _ = env
    res = cli.post('/api/v2/history/scoped/checkpoint', json={'scope':SCOPE})
    assert res.status_code == 409 and res.json()['detail']['code'] == 'm10a_six_readings_required'
    assert not db.exists()


def test_checkpoint_from_six_real_scoped_frames(env):
    cli, db, _ = env
    fill()
    res = cli.post('/api/v2/history/scoped/checkpoint', json={'scope':SCOPE})
    assert res.status_code == 200, res.text
    row = res.json()
    assert row['status'] == 'recorded' and row['snapshot_sequence'] == 5
    assert row['readings_used'] == 6 and len(row['snapshot_sha256']) == 64
    assert row['physical_command_sent'] is False and row['simulation_command_sent'] is False
    assert row['raw_readings_persisted'] is False and row['decision_persisted'] is False
    assert db.exists()
    with closing(sqlite3.connect(db)) as inspector:
        cols = {r[1] for r in inspector.execute('PRAGMA table_info(scoped_checkpoints)')}
    assert not {'Tair', 'Rhair', 'CO2air', 'features', 'image', 'commands', 'dose_ml'} & cols
    output = cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE})
    assert output.status_code == 200 and output.json()['returned'] == 1
    assert output.json()['checkpoints'][0]['snapshot_sequence'] == 5


def test_checkpoint_idempotency(env):
    cli, _, _ = env
    fill()
    first = cli.post('/api/v2/history/scoped/checkpoint', json={'scope':SCOPE}).json()
    second = cli.post('/api/v2/history/scoped/checkpoint', json={'scope':SCOPE}).json()
    assert first['status'] == 'recorded' and second['status'] == 'already_recorded'
    assert cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE}).json()['returned'] == 1


@pytest.mark.parametrize('changed',[
    {'plot_id':'different'}, {'farm_id':'different'}, {'crop_id':'tomato'},
    {'device_id':'different'}, {'session_id':'different'}])
def test_exact_five_part_scope_isolation(env, changed):
    cli, _, _ = env
    fill()
    assert cli.post('/api/v2/history/scoped/checkpoint', json={'scope':SCOPE}).status_code == 200
    other = scope(**changed)
    assert cli.post('/api/v2/history/scoped/query', json={'scope':other}).json()['returned'] == 0
    assert cli.post('/api/v2/history/scoped/checkpoint', json={'scope':other}).status_code == 409


def test_query_does_not_write_database(env):
    cli, db, _ = env
    response = cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE})
    assert response.status_code == 200 and response.json()['checkpoints'] == []
    assert not db.exists()


def test_multiple_scoped_checkpoints_sorted_by_sequence(env):
    cli, db, _ = env
    dt = datetime.now(timezone.utc) - timedelta(minutes=50)
    frames = [dict(timestamp=dt+timedelta(minutes=5*i), Tair=25.0) for i in range(6)]
    assert save_checkpoint(db, SCOPE, frames, 5)['status'] == 'recorded'
    assert save_checkpoint(db, SCOPE, frames, 6)['status'] == 'recorded'
    q = cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE}).json()
    assert [x['snapshot_sequence'] for x in q['checkpoints']] == [6, 5]


def test_conflicting_sequence_is_rejected_without_overwrite(env):
    _, db, _ = env
    dt = datetime.now(timezone.utc) - timedelta(minutes=50)
    frames = [dict(timestamp=dt+timedelta(minutes=5*i), Tair=25.0) for i in range(6)]
    save_checkpoint(db,SCOPE,frames,5)
    frames[0]['Tair']=29.0
    with pytest.raises(HistoryRejected,match='conflicting_checkpoint_sequence'):
        save_checkpoint(db,SCOPE,frames,5)
    assert query_checkpoints(db,SCOPE)['returned']==1


def test_nonmonotonic_sequence_is_rejected(env):
    _, db, _ = env
    dt = datetime.now(timezone.utc)-timedelta(minutes=50)
    frames = [dict(timestamp=dt+timedelta(minutes=5*i), Tair=25.0) for i in range(6)]
    save_checkpoint(db,SCOPE,frames,7)
    with pytest.raises(HistoryRejected,match='nonmonotonic_checkpoint_sequence'):
        save_checkpoint(db,SCOPE,frames,6)


def test_history_max_per_scope_fail_closed(env, monkeypatch):
    import services.scoped_history_m10a as ledger
    _, db, _ = env
    dt = datetime.now(timezone.utc)-timedelta(minutes=50)
    frames=[dict(timestamp=dt+timedelta(minutes=5*i),Tair=25.0) for i in range(6)]
    monkeypatch.setattr(ledger,'_MAX_SCOPE',1)
    save_checkpoint(db,SCOPE,frames,5)
    with pytest.raises(HistoryRejected,match='limit_reached'):
        save_checkpoint(db,SCOPE,frames,6)


def test_db_guard_requires_exact_m10_stage_folder(env, tmp_path, monkeypatch):
    cli, db, mp = env
    monkeypatch.setenv('AGRISENSE_M10A_HISTORY_DB', str(tmp_path/'outside.sqlite3'))
    assert cli.post('/api/v2/history/scoped/query',json={'scope':SCOPE}).status_code == 503
    assert not (tmp_path/'outside.sqlite3').exists()


def test_db_guard_rejects_symlink(env, tmp_path, monkeypatch):
    cli, db, mp = env
    target=tmp_path/'unsafe.db'
    target.write_bytes(b'protected')
    try: db.symlink_to(target)
    except (OSError,NotImplementedError): pytest.skip('symlink unavailable')
    assert cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE}).status_code == 503
    assert target.read_bytes()==b'protected'


@pytest.mark.parametrize('bad',[{'farm_id':'bad space'}, {'plot_id':'/x'}, {'crop_id':'a'*65}])
def test_input_scope_validation(env,bad):
    cli,_,_=env
    res=cli.post('/api/v2/history/scoped/query', json={'scope':scope(**bad)})
    assert res.status_code == 422


def test_extra_fields_and_invalid_limit_rejected(env):
    cli,_,_=env
    assert cli.post('/api/v2/history/scoped/checkpoint', json={'scope':SCOPE, 'commands':['on']}).status_code == 422
    assert cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE,'limit':-1}).status_code == 422
    assert cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE,'limit':True}).status_code == 422
    assert cli.post('/api/v2/history/scoped/query', json={'scope':SCOPE,'limit':101}).status_code == 422


def test_snapshot_requires_aware_timestamps():
    frames=[{'timestamp':datetime.now(),'Tair':25.0} for _ in range(6)]
    with pytest.raises(HistoryRejected,match='timezone_aware'):
        snapshot_metadata(frames,5)


def test_snapshot_does_not_accept_raw_command_values():
    dt=datetime.now(timezone.utc)-timedelta(minutes=35)
    frames=[{'timestamp':dt+timedelta(minutes=5*i), 'commands':{'pump_on':True}} for i in range(6)]
    with pytest.raises(HistoryRejected,match='invalid_snapshot_feature'):
        snapshot_metadata(frames,5)


def test_loopback_guard_is_reused(env):
    from starlette.requests import Request
    from api.scoped_history_m10a import _guard
    request = Request({'type':'http', 'method':'POST','path':'/', 'headers': [], 'client':('192.0.2.3',12345)})
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        _guard(request)
    assert exc.value.status_code==403


def test_hf01_success_and_error_paths_close_sqlite_connections(env, monkeypatch):
    """SQLite transaction managers do not close handles; HF01 explicitly does."""
    import services.scoped_history_m10a as ledger
    _, db, _ = env
    opened = []
    original_connect = sqlite3.connect

    def tracked_connect(*args, **kwargs):
        kwargs['factory'] = sqlite3.Connection
        conn = original_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr(ledger.sqlite3, 'connect', tracked_connect)
    start = datetime.now(timezone.utc) - timedelta(minutes=50)
    frames = [dict(timestamp=start + timedelta(minutes=5*i), Tair=25.0) for i in range(6)]
    assert save_checkpoint(db, SCOPE, frames, 5)['status'] == 'recorded'
    assert save_checkpoint(db, SCOPE, frames, 5)['status'] == 'already_recorded'
    assert query_checkpoints(db, SCOPE)['returned'] == 1
    changed = [dict(row) for row in frames]
    changed[0]['Tair'] = 27.0
    with pytest.raises(HistoryRejected, match='conflicting_checkpoint_sequence'):
        save_checkpoint(db, SCOPE, changed, 5)
    assert len(opened) == 4
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError, match='closed'):
            conn.execute('SELECT 1')
    # Windows must be able to delete a transient SQLite file after the operation.
    db.unlink()
    assert not db.exists()


def test_hf01_database_cleanup_after_history_queries(env):
    _, db, _ = env
    start = datetime.now(timezone.utc) - timedelta(minutes=40)
    frames = [dict(timestamp=start + timedelta(minutes=5*i), Tair=23.0) for i in range(6)]
    save_checkpoint(db, SCOPE, frames, 5)
    query_checkpoints(db, SCOPE)
    db.unlink()  # This fails with WinError 32 if connections remain open.
    assert not db.exists()
