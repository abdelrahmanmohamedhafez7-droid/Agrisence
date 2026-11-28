"""Partial B2 managed lifecycle exercises, isolated synthetic SQLite only."""
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3

import pytest

from iot.f02_b1_preflight import SnapshotRejected
from iot.f02_database import DB_NAME, RECORD, ProvisioningError, create_new, migrate_copy, reopen
from iot.f02_managed_database import ManagedSimulation


def root_at(tmp_path):
    root=tmp_path/'private';root.mkdir(mode=0o700)
    fd=os.open(root/'.f02-b1-startup.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    return root


def record(root):
    return json.loads((root/RECORD).read_text())


def synthetic_write(runtime, tenant):
    # The B2 registry does not exist yet. Test-only direct SQL demonstrates
    # actual WAL mutation, not an authorized product registry interface.
    c=runtime._conn
    c.execute('BEGIN IMMEDIATE')
    c.execute("INSERT INTO iot_tenant VALUES ('simulation',?,?,'active')",(runtime._environment,tenant))
    c.commit()


def test_admission_dirty_before_write_clean_close_and_reopen(tmp_path):
    root=root_at(tmp_path);p=create_new(root,environment='sim');r0=record(root)
    with ManagedSimulation(root,environment='sim') as m:
        assert record(root)['managed_runtime']['state']=='active'
        assert record(root)['published_fingerprint']==r0['published_fingerprint']
        assert m._conn.execute('PRAGMA journal_mode').fetchone()==('wal',)
        assert m._conn.execute('PRAGMA synchronous').fetchone()==(2,)
        assert m._conn.execute('PRAGMA foreign_keys').fetchone()==(1,)
        assert m._conn.execute('PRAGMA ignore_check_constraints').fetchone()==(0,)
        synthetic_write(m,'tenant')
        with pytest.raises(SnapshotRejected):
            with ManagedSimulation(root,environment='sim'):pass
    r1=record(root);assert r1['managed_runtime']['state']=='clean'
    assert r1['managed_runtime']['generation']==1
    assert r1['provenance']==r0['provenance'] and r1['lifecycle']==r0['lifecycle']
    assert r1['published_fingerprint']!=r0['published_fingerprint']
    assert reopen(root,environment='sim')==p
    with ManagedSimulation(root,environment='sim') as again:
        assert again._conn.execute('SELECT tenant_id FROM iot_tenant').fetchall()==[('tenant',)]
    assert record(root)['managed_runtime']['generation']==2


def test_rollback_unfinished_transaction_and_fail_closed(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with pytest.raises(ProvisioningError,match='unowned transaction'):
        with ManagedSimulation(root,environment='sim') as m:
            m._conn.execute('BEGIN IMMEDIATE')
            m._conn.execute("INSERT INTO iot_tenant VALUES ('simulation','sim','rolled-back','active')")
    assert record(root)['managed_runtime']['state']=='active'
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root,environment='sim'):pass
    c=sqlite3.connect(root/DB_NAME)
    try: assert c.execute('SELECT count(*) FROM iot_tenant').fetchone()==(0,)
    finally:c.close()


def test_exception_does_not_publish_or_automatically_recover(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    before=record(root)['published_fingerprint']
    with pytest.raises(RuntimeError):
        with ManagedSimulation(root,environment='sim') as m:
            synthetic_write(m,'committed')
            raise RuntimeError('synthetic exception after commit')
    assert record(root)['managed_runtime']['state']=='active'
    assert record(root)['published_fingerprint']==before
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root,environment='sim'):pass


def test_bad_environment_missing_history_and_uncoordinated_change(tmp_path):
    root=root_at(tmp_path);p=create_new(root,environment='sim')
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root,environment='other'):pass
    manifest=root/RECORD;saved=manifest.read_bytes();manifest.unlink()
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root,environment='sim'):pass
    manifest.write_bytes(saved);os.chmod(manifest,0o600)
    with p.open('ab') as f:f.write(b'uncoordinated change')
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root,environment='sim'):pass
    assert record(root).get('managed_runtime') is None


def test_altered_schema_rejected_without_repin(tmp_path):
    root=root_at(tmp_path);p=create_new(root,environment='sim');r=record(root)
    c=sqlite3.connect(p)
    try:c.execute('DROP TRIGGER iot_boot_no_delete');c.commit()
    finally:c.close()
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root,environment='sim'):pass
    assert record(root)==r


def test_changed_external_record_blocks_close(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with pytest.raises(ProvisioningError,match='runtime record changed'):
        with ManagedSimulation(root,environment='sim'):
            r=record(root);r['provenance']={'kind':'moving','source_sha256':'0'*64}
            (root/RECORD).write_text(json.dumps(r))
    assert record(root)['managed_runtime']['state']=='active'
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_fixture_provenance_survives_clean_close(tmp_path):
    root=root_at(tmp_path);migrate_copy(root,environment='sim',source='moving',authorized=True)
    prior=record(root)
    with ManagedSimulation(root,environment='sim') as m:synthetic_write(m,'t')
    after=record(root)
    assert after['provenance']==prior['provenance']
    assert after['pre_domain_snapshot_sha256']==prior['pre_domain_snapshot_sha256']
    assert reopen(root,environment='sim')==root/DB_NAME


def _holder(root,q):
    with ManagedSimulation(root,environment='sim') as m:
        synthetic_write(m,'first')
        q.put('owned')
        import time
        time.sleep(30)


def test_real_process_competition_and_interruption(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    ctx=multiprocessing.get_context('spawn');q=ctx.Queue();p=ctx.Process(target=_holder,args=(root,q));p.start()
    try:
        assert q.get(timeout=15)=='owned'
        with pytest.raises(SnapshotRejected,match='ownership already held'):
            with ManagedSimulation(root,environment='sim'):pass
        p.terminate();p.join(15);assert p.exitcode is not None and p.exitcode!=0
        assert record(root)['managed_runtime']['state']=='active'
        with pytest.raises(ProvisioningError):
            with ManagedSimulation(root,environment='sim'):pass
    finally:
        if p.is_alive():p.kill();p.join(15)


def _clean_writer(root,q):
    try:
        with ManagedSimulation(root,environment='sim') as m:synthetic_write(m,'across-process')
        q.put('ok')
    except Exception as exc:q.put(repr(exc))


def test_actual_process_clean_restart(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    ctx=multiprocessing.get_context('spawn');q=ctx.Queue();p=ctx.Process(target=_clean_writer,args=(root,q));p.start()
    assert q.get(timeout=15)=='ok';p.join(15);assert p.exitcode==0
    with ManagedSimulation(root,environment='sim') as m:
        assert m._conn.execute('SELECT tenant_id FROM iot_tenant').fetchall()==[('across-process',)]


def test_admission_failure_after_dirty_marker_is_uncertain(tmp_path,monkeypatch):
    import iot.f02_managed_database as managed
    root=root_at(tmp_path);create_new(root,environment='sim');prior=record(root)['published_fingerprint']
    def fail_writer(_):raise OSError('injected writer-open failure')
    monkeypatch.setattr(managed,'_writer',fail_writer)
    with pytest.raises(OSError,match='writer-open'):
        with ManagedSimulation(root,environment='sim'):pass
    assert record(root)['managed_runtime']['state']=='active'
    assert record(root)['published_fingerprint']==prior
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_failed_clean_publication_does_not_repin(tmp_path,monkeypatch):
    import iot.f02_managed_database as managed
    root=root_at(tmp_path);create_new(root,environment='sim');prior=record(root)['published_fingerprint']
    original=managed._record_write
    def fail_clean(root,name,data):
        if data.get('managed_runtime',{}).get('state')=='clean':raise OSError('injected publication failure')
        return original(root,name,data)
    monkeypatch.setattr(managed,'_record_write',fail_clean)
    with pytest.raises(OSError,match='publication'):
        with ManagedSimulation(root,environment='sim') as m:synthetic_write(m,'committed')
    assert record(root)['managed_runtime']['state']=='active'
    assert record(root)['published_fingerprint']==prior
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
