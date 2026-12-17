"""Finite freshness regressions: disposable CP02 fixtures only."""
import os
import sqlite3
import subprocess
import sys
import threading
import pytest
from scripts.parallel.p5_storage_auth import cp02_authorization as az, cp02_fixture_db as fx, cp02_interface as it
from scripts.parallel.p5_storage_auth import cp02_revocation as rev, cp04_backup as backup, cp04_restore as restore
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider

P = FixturePrincipalProvider()
C = it.RequestClaims(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1', record_id='rec-1')

@pytest.fixture
def live():
    f = fx.create_fixture()
    bk = backup.backup_snapshot(f['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
    r = restore.restore_backup(bk['backup_root'], current_authority_path=f['db_path'])
    try:
        assert r['trusted_fixture_binding_established']
        yield f,bk,r
    finally:
        backup.dispose_root(r['restored_root']); backup.dispose_root(bk['backup_root']); fx.dispose_fixture_root(f['root'])

def call(path, name='detail', principal=fx.CTX_BOB, **extra):
    c=fx.open_connection(path)
    try:
        if name=='update': extra['new_value']='test-value'
        return getattr(az,'op_'+name)(c,provider=P,context_ref=principal,claims=C,now_tick=50,correlation_id='fresh-'+name,**extra)
    finally: c.close()

@pytest.mark.parametrize('name',['list','detail','download','export','nested_lookup','history','paginate','update','delete'])
def test_divergence_denies_every_entrypoint_and_audits(live,name):
    f,b,r=live
    assert call(r['restored_db_path']).allowed
    rev.revoke_membership_on_connection(f['db_path'],'m-bob')
    c=fx.open_connection(r['restored_db_path'])
    try: before=fx.domain_digest(c); n=fx.audit_count(c)
    finally: c.close()
    result=call(r['restored_db_path'], name)
    assert not result.allowed and result.value is None
    assert result.decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
    c=fx.open_connection(r['restored_db_path'])
    try:
        assert fx.domain_digest(c)==before and fx.audit_count(c)==n+1
        assert tuple(c.execute('SELECT outcome,reason_class FROM c02_auth_audit ORDER BY audit_seq DESC LIMIT 1').fetchone()) == ('denied',it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED)
    finally: c.close()

@pytest.mark.parametrize('sql', [
    "UPDATE c02_membership SET role='viewer' WHERE membership_id='m-bob'",
    "UPDATE c02_user SET status='disabled' WHERE user_id='bob'",
    "UPDATE c02_device_grant SET status='revoked' WHERE status='active'",
])
def test_role_principal_and_grant_changes_fail_closed(live,sql):
    f,_,r=live
    c=sqlite3.connect(str(f['db_path']),isolation_level=None)
    try: c.execute(sql)
    finally: c.close()
    assert call(r['restored_db_path']).decision.reason_class==it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
    assert call(r['restored_db_path'],'update').value is None

def test_missing_source_and_process_restart_deny(live):
    f,_,r=live
    assert call(r['restored_db_path']).allowed
    code = '''from scripts.parallel.p5_storage_auth import cp02_fixture_db as f, cp02_authorization as a, cp02_interface as i
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider
import sys
c=f.open_connection(sys.argv[1])
r=a.op_detail(c,provider=FixturePrincipalProvider(),context_ref=f.CTX_BOB,claims=i.RequestClaims(tenant_id='p5-ta',farm_id='f1',plot_id='p1',crop_session_id='c1',record_id='rec-1'),now_tick=50,correlation_id='restart')
print(r.allowed,r.decision.reason_class); c.close()
'''
    result=subprocess.run([sys.executable,'-c',code,str(r['restored_db_path'])],capture_output=True,text=True,check=True)
    assert result.stdout.strip()=='False DENY_RESTORED_AUTHORITY_NOT_ACTIVATED'
    os.unlink(f['db_path'])
    assert call(r['restored_db_path']).decision.reason_class==it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED

def test_writer_waits_until_protected_operation_commits(live):
    f,_,r=live
    entered=threading.Event(); start_writer=threading.Event(); writer_attempt=threading.Event(); writer_done=threading.Event(); release=threading.Event(); results=[]; errors=[]
    def hook():
        entered.set()
        assert start_writer.wait(5)
        assert writer_attempt.wait(5)
        # Verify SQLite's writer slot is actually held without sleep-based timing.
        check=sqlite3.connect(str(f['db_path']),timeout=0,isolation_level=None)
        try:
            with pytest.raises(sqlite3.OperationalError, match='locked'):
                check.execute('BEGIN IMMEDIATE')
        finally: check.close()
        assert not writer_done.is_set()
        release.set()
    def reader():
        try: results.append(call(r['restored_db_path'],in_finalize_hook=hook))
        except BaseException as e: errors.append(e); release.set()
    def writer():
        try:
            assert entered.wait(5); start_writer.set(); writer_attempt.set()
            rev.revoke_membership_on_connection(f['db_path'],'m-bob'); writer_done.set()
        except BaseException as e: errors.append(e)
    a=threading.Thread(target=reader); b=threading.Thread(target=writer); a.start(); b.start(); a.join(10); b.join(10)
    assert not a.is_alive() and not b.is_alive() and not errors and release.is_set()
    assert results[0].allowed and writer_done.is_set()
    assert call(r['restored_db_path']).decision.reason_class==it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED

def test_revocation_committed_first_denies(live):
    f,_,r=live
    done=threading.Event()
    def revoke(): rev.revoke_membership_on_connection(f['db_path'],'m-bob'); done.set()
    t=threading.Thread(target=revoke);t.start();t.join(5)
    assert done.is_set()
    assert call(r['restored_db_path']).decision.reason_class==it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED

def test_arbitrary_source_path_is_not_trusted(live):
    f,b,_ = live
    root=fx.make_fixture_root()
    copy = root / 'copied.sqlite3'
    src = sqlite3.connect(str(f['db_path']))
    dst = sqlite3.connect(str(copy))
    try: src.backup(dst)
    finally: dst.close(); src.close()
    try:
        r=restore.restore_backup(b['backup_root'], current_authority_path=copy)
        try:
            assert not r['trusted_fixture_binding_established']
            assert call(r['restored_db_path']).decision.reason_class==it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        finally: backup.dispose_root(r['restored_root'])
    finally: fx.dispose_fixture_root(root)
