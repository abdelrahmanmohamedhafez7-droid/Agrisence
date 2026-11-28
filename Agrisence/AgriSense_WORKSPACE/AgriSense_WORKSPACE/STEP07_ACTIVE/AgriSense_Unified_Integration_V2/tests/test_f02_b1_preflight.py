"""Offline snapshot inspection only; deliberately no migration service."""
import hashlib
import multiprocessing
import os
from pathlib import Path
import sqlite3
import shutil
import time

import pytest

from iot.f02_b1_preflight import SnapshotRejected, inspect_quiescent_snapshot, sandbox_startup_lock

FIXTURES = Path(__file__).parent / 'fixtures'
HASHES = {
    'vent_legacy_v1_moving.sqlite3': 'fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8',
    'vent_legacy_v1_awaiting.sqlite3': '616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c',
}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def db(path, sql=()):
    conn = sqlite3.connect(path)
    try:
        for statement in sql:
            conn.execute(statement)
        conn.commit()
    finally:
        conn.close()


@pytest.mark.parametrize('name', list(HASHES))
def test_frozen_fixture_inspection_without_write(name, tmp_path):
    source = (FIXTURES / name).absolute()
    before = sha(source)
    copied = tmp_path / name
    shutil.copyfile(source, copied)
    result = inspect_quiescent_snapshot(copied, sandbox_root=tmp_path)
    assert before == HASHES[name] == result.sha256 == sha(source)
    assert result.vent_user_version == 0
    assert result.classification == 'NO_IOT_OBJECTS_HISTORY_UNVERIFIED'
    assert result.sqlite_integrity == 'ok'
    with pytest.raises(SnapshotRejected, match='inside'):
        inspect_quiescent_snapshot(source, sandbox_root=tmp_path)


def test_existing_snapshot_never_creates_file_or_mutates(tmp_path):
    missing = tmp_path / 'missing.sqlite'
    with pytest.raises(SnapshotRejected): inspect_quiescent_snapshot(missing, sandbox_root=tmp_path)
    assert not missing.exists()
    p = tmp_path / 'plain.sqlite'
    db(p, ['CREATE TABLE example (id INTEGER PRIMARY KEY)', 'INSERT INTO example VALUES (1)', 'PRAGMA user_version=2'])
    before = sha(p)
    result = inspect_quiescent_snapshot(p, sandbox_root=tmp_path)
    assert result.vent_user_version == 2 and sha(p) == before
    assert sorted(x.name for x in tmp_path.iterdir()) == ['plain.sqlite']


def test_future_vent_rejected_without_modification(tmp_path):
    p = tmp_path / 'future.sqlite'; db(p, ['PRAGMA user_version=3'])
    before = sha(p)
    with pytest.raises(SnapshotRejected, match='vent schema'): inspect_quiescent_snapshot(p, sandbox_root=tmp_path)
    assert sha(p) == before and list(tmp_path.iterdir()) == [p]


@pytest.mark.parametrize('statements,reason', [
    (["CREATE TABLE iot_boot(x INTEGER)"], 'partial IoT'),
    (["CREATE TABLE iot_schema_meta(x INTEGER)"], 'malformed'),
    (["CREATE VIEW iot_schema_meta AS SELECT 1"], 'malformed'),
    (["CREATE TABLE iot_schema_meta(component TEXT,version INTEGER,migrated_at_utc TEXT)"], 'malformed'),
    (["CREATE TABLE iot_schema_meta(component TEXT,version INTEGER,migrated_at_utc TEXT)", "INSERT INTO iot_schema_meta VALUES ('f02_iot',2,'now')"], 'future IoT'),
    (["CREATE TABLE iot_schema_meta(component TEXT,version INTEGER,migrated_at_utc TEXT)", "INSERT INTO iot_schema_meta VALUES ('f02_iot',1,'now')"], 'validation is not implemented'),
    (["CREATE TABLE iot_schema_meta(component TEXT,version INTEGER,migrated_at_utc TEXT)", "INSERT INTO iot_schema_meta VALUES ('f02_iot',1,'now'),('other',1,'now')"], 'malformed'),
    (["CREATE TABLE iot_schema_meta(component TEXT,version INTEGER,migrated_at_utc TEXT)", "INSERT INTO iot_schema_meta VALUES ('f02_iot',NULL,'now')"], 'malformed'),
])
def test_iot_meta_fails_closed(tmp_path,statements,reason):
    p=tmp_path / 'metadata.sqlite';db(p,statements); before=sha(p)
    with pytest.raises(SnapshotRejected,match=reason): inspect_quiescent_snapshot(p, sandbox_root=tmp_path)
    assert sha(p)==before
    assert sorted(x.name for x in tmp_path.iterdir())==['metadata.sqlite']


@pytest.mark.parametrize('suffix',['-wal','-shm','-journal'])
def test_sidecars_block_immutable_inspection(tmp_path,suffix):
    p=tmp_path / 'db.sqlite';db(p)
    sidecar=Path(str(p)+suffix);sidecar.write_bytes(b'')
    before=sha(p)
    with pytest.raises(SnapshotRejected,match='sidecar'): inspect_quiescent_snapshot(p, sandbox_root=tmp_path)
    assert sha(p)==before and sidecar.read_bytes()==b''


def test_symlinks_hardlinks_and_parent_traversal_rejected(tmp_path):
    p=tmp_path / 'db.sqlite';db(p)
    symlink=tmp_path/'alias';symlink.symlink_to(p)
    with pytest.raises(SnapshotRejected,match='symlink'):inspect_quiescent_snapshot(symlink, sandbox_root=tmp_path)
    hardlink=tmp_path/'hard';os.link(p,hardlink)
    with pytest.raises(SnapshotRejected,match='singly-linked'):inspect_quiescent_snapshot(p, sandbox_root=tmp_path)
    hardlink.unlink()
    with pytest.raises(SnapshotRejected,match='traversal'):inspect_quiescent_snapshot(tmp_path/'..'/tmp_path.name/'db.sqlite',sandbox_root=tmp_path)


def test_invalid_sqlite_and_foreign_key_violation(tmp_path):
    invalid=tmp_path/'invalid';invalid.write_bytes(b'not a database')
    with pytest.raises(SnapshotRejected,match='SQLite'):inspect_quiescent_snapshot(invalid, sandbox_root=tmp_path)
    p=tmp_path/'badfk';db(p,['CREATE TABLE parent (id INTEGER PRIMARY KEY)',
        'CREATE TABLE child (pid INTEGER REFERENCES parent(id))', 'INSERT INTO child VALUES (99)'])
    with pytest.raises(SnapshotRejected,match='foreign key'):inspect_quiescent_snapshot(p, sandbox_root=tmp_path)


def make_lock(root):
    p=root/'.f02-b1-startup.lock'
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)


def _lock_worker(root, queue):
    with sandbox_startup_lock(root):
        queue.put(('entered', time.monotonic()))
        time.sleep(.25)
        queue.put(('leaving', time.monotonic()))


def test_lock_serializes_actual_processes(tmp_path):
    os.chmod(tmp_path, 0o700)
    make_lock(tmp_path)
    ctx=multiprocessing.get_context('spawn');queue=ctx.Queue()
    a=ctx.Process(target=_lock_worker,args=(tmp_path,queue));b=ctx.Process(target=_lock_worker,args=(tmp_path,queue))
    a.start();b.start()
    messages=[queue.get(timeout=15) for _ in range(4)]
    a.join(15);b.join(15)
    assert a.exitcode==b.exitcode==0
    assert [m[0] for m in messages]==['entered','leaving','entered','leaving']


def test_lock_refuses_nonprivate_or_symlink_and_releases_on_exception(tmp_path):
    os.chmod(tmp_path,0o755)
    with pytest.raises(SnapshotRejected,match='private'):
        with sandbox_startup_lock(tmp_path): pass
    os.chmod(tmp_path,0o700)
    with pytest.raises(SnapshotRejected,match='lock safely'):
        with sandbox_startup_lock(tmp_path): pass
    assert list(tmp_path.iterdir())==[]
    make_lock(tmp_path)
    with pytest.raises(RuntimeError):
        with sandbox_startup_lock(tmp_path): raise RuntimeError('fault')
    with sandbox_startup_lock(tmp_path): pass
    lock=tmp_path/'.f02-b1-startup.lock';lock.unlink();lock.symlink_to(tmp_path/'other')
    with pytest.raises(SnapshotRejected,match='lock safely'):
        with sandbox_startup_lock(tmp_path): pass


def test_backup_of_live_wal_is_a_consistent_snapshot(tmp_path):
    source=tmp_path/'source.sqlite'; snapshot=tmp_path/'snapshot.sqlite'
    writer=sqlite3.connect(source)
    target=None
    try:
        assert writer.execute('PRAGMA journal_mode=WAL').fetchone()[0]=='wal'
        writer.execute('CREATE TABLE entries(value TEXT NOT NULL)')
        writer.execute("INSERT INTO entries VALUES ('committed in WAL')")
        writer.commit()
        assert Path(str(source)+'-wal').exists()
        with pytest.raises(SnapshotRejected,match='sidecar'): inspect_quiescent_snapshot(source, sandbox_root=tmp_path)
        # Genuine SQLite backup, not a bare copy of the main DB. The source
        # writer stays open and the committed row is read from its WAL.
        target=sqlite3.connect(snapshot)
        writer.backup(target)
        target.close(); target=None
        check=sqlite3.connect(snapshot)
        try:
            assert check.execute('SELECT value FROM entries').fetchall()==[('committed in WAL',)]
            assert check.execute('PRAGMA journal_mode=DELETE').fetchone()[0]=='delete'
        finally: check.close()
    finally:
        if target is not None: target.close()
        writer.close()
    # The destination alone was quiesced via SQLite, never a source-file copy.
    assert inspect_quiescent_snapshot(snapshot, sandbox_root=tmp_path).classification=='NO_IOT_OBJECTS_HISTORY_UNVERIFIED'


def _hold_lock(root, event):
    with sandbox_startup_lock(root):
        event.set()
        time.sleep(30)


def test_lock_released_on_process_termination(tmp_path):
    os.chmod(tmp_path,0o700)
    make_lock(tmp_path)
    ctx=multiprocessing.get_context('spawn');event=ctx.Event()
    child=ctx.Process(target=_hold_lock,args=(tmp_path,event));child.start()
    try:
        assert event.wait(15)
        child.terminate();child.join(15)
        assert child.exitcode is not None and child.exitcode != 0
        with sandbox_startup_lock(tmp_path): pass
    finally:
        if child.is_alive(): child.kill();child.join(15)
