"""B1.3 isolated coordinator, real SQLite and spawned cooperating processes."""
from __future__ import annotations
import hashlib
import json
import multiprocessing
import queue
import os
from pathlib import Path
import shutil
import sqlite3
import time
from urllib.parse import quote

import pytest

from iot.f02_b1_preflight import SnapshotRejected
from iot.f02_database import (
    DB_NAME, FIXTURES, RECORD, SOURCE, SOURCE_RECORD, ProvisioningError,
    create_new, create_synthetic_source, migrate_copy, reopen,
)
from iot.f02_schema import validate_schema

FIXTURE_DIR=Path(__file__).parent/'fixtures'
TS='2026-01-01T00:00:00Z'
DOMAIN=('light_samples','irrigation_states','irrigation_events','pump_simulation_operations','pump_simulation_events','vent_simulation_states','vent_simulation_operations','vent_simulation_events')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def sandbox(tmp_path):
    root=tmp_path/'sandbox';root.mkdir(mode=0o700)
    fd=os.open(root/'.f02-b1-startup.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    return root


def ro(path):
    return sqlite3.connect('file:'+quote(str(path),safe='/')+'?mode=ro&immutable=1',uri=True)


def dump(path):
    c=ro(path)
    try:
        names={r[0] for r in c.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        return {t:c.execute(f'SELECT * FROM {t} ORDER BY 1').fetchall() for t in DOMAIN if t in names}
    finally:c.close()


def record(root):return json.loads((root/RECORD).read_text())


def seed(c):
    assert c.execute('PRAGMA journal_mode').fetchone()==('wal',)
    assert c.execute('PRAGMA foreign_keys').fetchone()==(1,)
    assert c.execute('PRAGMA synchronous').fetchone()==(2,)
    c.execute("INSERT INTO light_samples(kind,timestamp_utc,farm,plot,payload,created_at) VALUES ('lux',?,'farm','plot','{\"value\":3}',?)",(TS,TS))
    c.execute("INSERT INTO irrigation_states VALUES ('state1','tomato','soil','capacitance','{\"v\":1}',?)",(TS,))
    c.execute("INSERT INTO irrigation_events VALUES ('irrigation-event','state1',?,'{\"ml\":12}')",(TS,))
    c.execute("INSERT INTO pump_simulation_operations(operation_id,resource_key,farm,plot,crop,medium,method,environment,status,version,proposed_dose_ml,estimated_run_s,nominal_flow_ml_per_min,created_by_event_id,created_at,updated_at,payload) VALUES ('pump-op','v1:[\"farm\",\"plot\"]','farm','plot','tomato','soil','capacitance','test','confirmed',4,12,1,100,'pump-event',?,?,'{\"pump\":1}')",(TS,TS))
    c.execute("INSERT INTO pump_simulation_events(event_id,operation_id,resource_key,event_type,expected_version,timestamp_utc,outcome,payload) VALUES ('pump-event','pump-op','v1:[\"farm\",\"plot\"]','confirm',3,?,'confirmed','{\"event\":1}')",(TS,))
    c.execute("INSERT INTO vent_simulation_states(resource_key,farm,plot,reported_state,reported_quality,initialization_timestamp,state_version,updated_at,payload) VALUES ('vent_v1:[\"farm\",\"plot\"]','farm','plot','closed','ok',?,7,?,'{\"vent\":1}')",(TS,TS))
    c.execute("INSERT INTO vent_simulation_operations(operation_id,resource_key,farm,plot,status,version,desired_state,previous_reported_state,created_by_event_id,created_at,payload) VALUES ('vent-op','vent_v1:[\"farm\",\"plot\"]','farm','plot','confirmed',5,'open','closed','vent-event',?,'{\"op\":1}')",(TS,))
    c.execute("INSERT INTO vent_simulation_events(event_id,operation_id,resource_key,event_type,expected_version,timestamp_utc,outcome,payload) VALUES ('vent-event','vent-op','vent_v1:[\"farm\",\"plot\"]','confirm',4,?,'confirmed','{\"event\":1}')",(TS,))


def test_fresh_create_and_idempotent_reopen(tmp_path):
    root=sandbox(tmp_path);p=create_new(root,environment='sim-1')
    assert p==root/DB_NAME and record(root)['state']=='ready'
    before=sha(p); assert reopen(root,environment='sim-1')==p; assert reopen(root,environment='sim-1')==p and sha(p)==before
    c=ro(p)
    try:
        c.execute('PRAGMA foreign_keys=ON');validate_schema(c,expected_environment='sim-1')
        assert c.execute('PRAGMA user_version').fetchone()==(2,)
        assert c.execute('SELECT component,version FROM iot_schema_meta').fetchall()==[('f02_iot',1)]
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
        assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
        assert p.read_bytes()[18:20]==b'\x02\x02'
    finally:c.close()
    with pytest.raises(ProvisioningError):reopen(root,environment='wrong')
    assert sha(p)==before


@pytest.mark.parametrize('which', ['moving','awaiting'])
def test_migrate_both_frozen_fixtures_preserves_history(tmp_path,which):
    root=sandbox(tmp_path);name,expected=FIXTURES[which];source=FIXTURE_DIR/name
    before=sha(source);assert before==expected
    # Fixtures are pinned quiescent files; inspect only a distinct test copy.
    probe=tmp_path/'probe.sqlite';shutil.copyfile(source,probe); rows=dump(probe)
    p=migrate_copy(root,environment='sim',source=which,authorized=True)
    assert source.stat().st_ino!=p.stat().st_ino and sha(source)==before
    assert dump(p)==rows and reopen(root,environment='sim')==p
    c=ro(p)
    try:
        assert c.execute('PRAGMA user_version').fetchone()==(2,)
        assert c.execute('SELECT version FROM iot_schema_meta').fetchone()==(1,)
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
        assert c.execute('PRAGMA integrity_check').fetchone()==('ok',)
        for (key,) in c.execute('SELECT resource_key FROM vent_simulation_states'):
            assert len(json.loads(key.split(':',1)[1]))==2
        assert c.execute('SELECT count(*) FROM iot_resource_binding').fetchone()==(0,)
    finally:c.close()


def test_synthetic_wal_backup_nonempty_v2_migration(tmp_path):
    root=sandbox(tmp_path);create_synthetic_source(root,builder=seed)
    source=root/SOURCE;source_before=sha(source);rows=dump(source)
    assert all(rows[t] for t in DOMAIN)
    p=migrate_copy(root,environment='sim',source='synthetic',authorized=True)
    assert sha(source)==source_before and p.stat().st_ino!=source.stat().st_ino
    assert dump(p)==rows and record(root)['provenance']['source_sha256']==source_before
    c=ro(p)
    try:
        assert c.execute('PRAGMA user_version').fetchone()==(2,)
        assert c.execute("SELECT operation_id,version,payload FROM vent_simulation_operations").fetchall()==[('vent-op',5,'{"op":1}')]
        assert c.execute("SELECT event_id FROM pump_simulation_events").fetchall()==[('pump-event',)]
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
    finally:c.close()
    assert reopen(root,environment='sim')==p


@pytest.mark.parametrize('stage',['before_domain','after_domain','ddl:0','ddl:45','before_marker','after_marker','after_schema','before_publish'])
def test_failure_quarantine_and_rollback_boundaries(tmp_path,stage):
    root=sandbox(tmp_path);name,expected=FIXTURES['moving'];fixture=FIXTURE_DIR/name
    before=sha(fixture)
    probe=tmp_path/'probe.sqlite';shutil.copyfile(fixture,probe);original_rows=dump(probe)
    with pytest.raises(RuntimeError,match='synthetic'):
        migrate_copy(root,environment='sim',source='moving',authorized=True,_fail_at=stage)
    p=root/DB_NAME;assert p.exists() and sha(fixture)==before==expected
    assert dump(p)==original_rows
    assert record(root)['state']=='quarantined'
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source='moving',authorized=True)
    c=ro(p)
    try:
        names={row[0] for row in c.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        version=c.execute('PRAGMA user_version').fetchone()[0]
        if stage=='before_domain':assert version==0
        else:assert version==2
        if stage in ('before_domain','after_domain','ddl:0','ddl:45','before_marker','after_marker'):
            assert 'iot_schema_meta' not in names and not any(n.startswith('iot_') for n in names)
        else: assert 'iot_schema_meta' in names
    finally:c.close()


def test_unauthorized_unknown_provenance_and_no_path_fallback(tmp_path):
    root=sandbox(tmp_path)
    with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source='moving',authorized=False)
    with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source=str(FIXTURE_DIR/FIXTURES['moving'][0]),authorized=True)
    with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source='synthetic',authorized=True)
    assert not (root/DB_NAME).exists()
    with pytest.raises(TypeError):create_new(environment='sim')
    with pytest.raises(ProvisioningError):create_new(root,environment='bad environment')
    assert not (root/DB_NAME).exists()


def test_alias_symlink_hardlink_and_sidecars_rejected(tmp_path):
    root=sandbox(tmp_path);outside=tmp_path/'outside';outside.write_text('untouched')
    (root/DB_NAME).symlink_to(outside)
    with pytest.raises(ProvisioningError):create_new(root,environment='sim')
    assert outside.read_text()=='untouched';(root/DB_NAME).unlink()
    p=create_new(root,environment='sim');h=tmp_path/'hardlink';os.link(p,h)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    h.unlink();sidecar=Path(str(p)+'-wal');sidecar.write_bytes(b'')
    with pytest.raises(SnapshotRejected):reopen(root,environment='sim')
    sidecar.unlink();assert reopen(root,environment='sim')==p
    alias=tmp_path/'alias';alias.symlink_to(root,target_is_directory=True)
    with pytest.raises(SnapshotRejected):reopen(alias,environment='sim')


def _tamper_db(path,mutation):
    c=sqlite3.connect(path)
    try:
        c.execute('PRAGMA foreign_keys=OFF')
        for stmt in mutation:c.execute(stmt)
        c.commit()
    finally:c.close()


def _trusted_repin_for_schema_test(root):
    # Fault injection simulates a corrupt DB with its trusted file fingerprint
    # refreshed. It is NOT an operational recovery or authorization API.
    p=root/DB_NAME;s=p.stat();r=record(root)
    r['published_fingerprint']={'device':s.st_dev,'inode':s.st_ino,'size':s.st_size,'sha256':sha(p)}
    (root/RECORD).write_text(json.dumps(r))


@pytest.mark.parametrize('mutation',[
    ['PRAGMA user_version=3'],
    ['DROP TABLE iot_schema_meta'],
    ['DROP TABLE iot_heartbeat'],
    ['DROP INDEX iot_one_active_boot'],
    ['DROP TRIGGER iot_boot_no_delete'],
    ['ALTER TABLE iot_node RENAME COLUMN inventory_ref TO changed'],
    ['DROP TRIGGER iot_schema_meta_immutable', 'PRAGMA ignore_check_constraints=ON', "UPDATE iot_schema_meta SET version=2"],
    ['DROP TRIGGER iot_deployment_immutable','PRAGMA ignore_check_constraints=ON',"UPDATE iot_deployment SET mode='physical'"],
])
def test_reopen_rejects_corrupt_schema_and_future_versions_without_write(tmp_path,mutation):
    root=sandbox(tmp_path);p=create_new(root,environment='sim')
    _tamper_db(p,mutation)
    _trusted_repin_for_schema_test(root)
    before=sha(p);m_before=sha(root/RECORD)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    assert sha(p)==before and sha(root/RECORD)==m_before


def test_reopen_fails_missing_history_and_untrusted_fingerprint(tmp_path):
    root=sandbox(tmp_path);p=create_new(root,environment='sim')
    saved=(root/RECORD).read_bytes();(root/RECORD).unlink()
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    (root/RECORD).write_bytes(saved);os.chmod(root/RECORD,0o600)
    r=record(root);r['provenance']={'kind':'unknown'};(root/RECORD).write_text(json.dumps(r))
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    (root/RECORD).write_bytes(saved)
    with open(p,'ab') as f:f.write(b'corruption')
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def _process_creator(root,started,release,queue,mode):
    import iot.f02_database as db
    original=db._ClosingGreenhouseStore
    class Paused(original):
        def __init__(self,*a,**kw):
            started.set()
            if not release.wait(15):raise RuntimeError('test barrier timeout')
            super().__init__(*a,**kw)
    db._ClosingGreenhouseStore=Paused
    try:
        if mode=='fresh':db.create_new(root,environment='sim')
        else:db.migrate_copy(root,environment='sim',source='moving',authorized=True)
        queue.put(('creator','success'))
    except Exception as e:queue.put(('creator',type(e).__name__))


def _process_open(root,queue,entered):
    from iot.f02_database import reopen
    entered.set()
    try:reopen(root,environment='sim');queue.put(('opener','success'))
    except Exception as e:queue.put(('opener',type(e).__name__))


def _process_competing(root,queue,mode,entered):
    from iot.f02_database import create_new,migrate_copy
    entered.set()
    try:
        if mode=='fresh':create_new(root,environment='sim')
        else:migrate_copy(root,environment='sim',source='moving',authorized=True)
        queue.put(('competing','success'))
    except Exception as e:queue.put(('competing',type(e).__name__))


@pytest.mark.parametrize('mode,competitor',[('fresh','fresh'),('fresh','migrate'),('migrate','fresh'),('migrate','migrate')])
def test_actual_processes_cannot_open_partial_initialization(tmp_path,mode,competitor):
    root=sandbox(tmp_path);ctx=multiprocessing.get_context('spawn');started=ctx.Event();release=ctx.Event();q=ctx.Queue()
    a=ctx.Process(target=_process_creator,args=(root,started,release,q,mode));a.start()
    b=d=None
    try:
        assert started.wait(15)
        assert record(root)['state']=='initializing'
        enter_b=ctx.Event();enter_d=ctx.Event()
        b=ctx.Process(target=_process_open,args=(root,q,enter_b));d=ctx.Process(target=_process_competing,args=(root,q,competitor,enter_d));b.start();d.start()
        assert enter_b.wait(15) and enter_d.wait(15)
        with pytest.raises(queue.Empty):q.get(timeout=.3)
        assert b.is_alive() and d.is_alive()
        release.set()
        results=dict(q.get(timeout=20) for _ in range(3))
        assert results=={'creator':'success','opener':'success','competing':'ProvisioningError'}
        for process in (a,b,d):process.join(15);assert process.exitcode==0
        assert reopen(root,environment='sim')==root/DB_NAME
    finally:
        release.set()
        for p in (a,b,d):
            if p is not None and p.is_alive():p.kill();p.join(15)


def test_marker_free_untrusted_copy_cannot_authorize_migration(tmp_path):
    root=sandbox(tmp_path);source=root/SOURCE
    shutil.copyfile(FIXTURE_DIR/FIXTURES['moving'][0],source);os.chmod(source,0o600)
    source_hash=sha(source)
    with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source='synthetic',authorized=True)
    assert sha(source)==source_hash and not (root/DB_NAME).exists()


def test_synthetic_source_fingerprint_mismatch_fails_before_copy(tmp_path):
    root=sandbox(tmp_path);create_synthetic_source(root,builder=seed)
    source=root/SOURCE
    with source.open('ab') as f:f.write(b'tamper')
    before=sha(source)
    with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source='synthetic',authorized=True)
    assert sha(source)==before and not (root/DB_NAME).exists()


def test_future_pre_f02_snapshot_rejected_before_destination_creation(tmp_path):
    root=sandbox(tmp_path)
    with pytest.raises(SnapshotRejected,match='vent schema'):create_synthetic_source(root,builder=lambda c:c.execute('PRAGMA user_version=3'))
    assert not (root/SOURCE_RECORD).exists() and not (root/DB_NAME).exists()
    with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source='synthetic',authorized=True)
    assert not (root/DB_NAME).exists()


def test_fresh_failure_never_publishes_or_reuses(tmp_path):
    root=sandbox(tmp_path)
    with pytest.raises(RuntimeError):create_new(root,environment='sim',_fail_at='after_schema')
    assert record(root)['state']=='quarantined'
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    with pytest.raises(ProvisioningError):create_new(root,environment='sim')


def test_incomplete_record_and_nonprivate_manifest_rejected(tmp_path):
    root=sandbox(tmp_path);p=create_new(root,environment='sim')
    r=record(root);r['state']='initializing';(root/RECORD).write_text(json.dumps(r));before=sha(p)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    assert sha(p)==before
    os.chmod(root/RECORD,0o644)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_foreign_key_violations_rejected_on_reopen(tmp_path):
    root=sandbox(tmp_path);p=create_new(root,environment='sim')
    _tamper_db(p,["INSERT INTO iot_tenant(mode,environment,tenant_id,status) VALUES ('simulation','other','orphan','active')"])
    _trusted_repin_for_schema_test(root);before=sha(p)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    assert sha(p)==before


def test_missing_lifecycle_and_source_history_rejected(tmp_path):
    root=sandbox(tmp_path);create_synthetic_source(root,builder=seed)
    p=migrate_copy(root,environment='sim',source='synthetic',authorized=True)
    r=record(root);r['lifecycle']=r['lifecycle'][:-1];(root/RECORD).write_text(json.dumps(r))
    with pytest.raises(ProvisioningError,match='lifecycle'):reopen(root,environment='sim')
    # Restore the record as test harness, then remove a required external source record.
    r['lifecycle'].append({'stage':'published','at_utc':TS});(root/RECORD).write_text(json.dumps(r))
    (root/SOURCE_RECORD).unlink()
    before=sha(p)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    assert sha(p)==before


def test_rechecked_vent_version_inside_install_transaction():
    from iot.f02_schema import install_schema,SchemaError
    c=sqlite3.connect(':memory:')
    try:
        c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA user_version=3')
        with pytest.raises(SchemaError,match='vent user_version'):install_schema(c,migrated_at_utc=TS,expected_user_version=2)
        assert c.execute('PRAGMA user_version').fetchone()==(3,)
        assert c.execute("SELECT name FROM sqlite_schema WHERE name LIKE 'iot_%'").fetchall()==[]
    finally:c.close()


@pytest.mark.parametrize('field,value',[('version',2),('migrated_at_utc','bad-timestamp')])
def test_metadata_tamper_with_original_trigger_restored_rejected_readonly(tmp_path,field,value):
    root=sandbox(tmp_path);p=create_new(root,environment='sim')
    c=sqlite3.connect(p)
    try:
        trigger=c.execute("SELECT sql FROM sqlite_schema WHERE name='iot_schema_meta_immutable'").fetchone()[0]
        c.execute('DROP TRIGGER iot_schema_meta_immutable')
        c.execute('PRAGMA ignore_check_constraints=ON')
        c.execute(f'UPDATE iot_schema_meta SET {field}=?',(value,))
        c.execute(trigger);c.execute('PRAGMA ignore_check_constraints=OFF');c.commit()
    finally:c.close()
    _trusted_repin_for_schema_test(root);before=sha(p);before_record=sha(root/RECORD)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    assert sha(p)==before and sha(root/RECORD)==before_record



def _process_interrupted_creator(root, q):
    import iot.f02_database as db
    original=db._ClosingGreenhouseStore
    class Paused(original):
        def __init__(self,*a,**kw):
            q.put('locked-before-domain')
            time.sleep(60)
            super().__init__(*a,**kw)
    db._ClosingGreenhouseStore=Paused
    db.migrate_copy(root,environment='sim',source='moving',authorized=True)


def test_actual_process_termination_leaves_unpublished_state(tmp_path):
    root=sandbox(tmp_path);ctx=multiprocessing.get_context('spawn');q=ctx.Queue()
    child=ctx.Process(target=_process_interrupted_creator,args=(root,q));child.start()
    try:
        assert q.get(timeout=15)=='locked-before-domain' and record(root)['state']=='initializing'
        child.terminate();child.join(15);assert child.exitcode is not None and child.exitcode!=0
        with pytest.raises(ProvisioningError):reopen(root,environment='sim')
        with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source='moving',authorized=True)
        other=tmp_path/'replacement';other.mkdir(mode=0o700)
        fd=os.open(other/'.f02-b1-startup.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        p=migrate_copy(other,environment='sim',source='moving',authorized=True)
        assert reopen(other,environment='sim')==p
    finally:
        if child.is_alive():child.kill();child.join(15)


def test_same_file_source_destination_and_physical_mode_rejected(tmp_path):
    root=sandbox(tmp_path);create_synthetic_source(root,builder=seed)
    src=root/SOURCE;before=sha(src);os.link(src,root/DB_NAME)
    with pytest.raises(ProvisioningError):migrate_copy(root,environment='sim',source='synthetic',authorized=True)
    assert sha(src)==before
    with pytest.raises(TypeError):create_new(root,environment='sim',mode='physical')
