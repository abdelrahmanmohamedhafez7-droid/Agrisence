"""B2.3-R1 supported migration and runtime boundary tests."""
from concurrent.futures import CancelledError, TimeoutError
import json
import sqlite3
import threading

import pytest

from iot.f02_b23_executor import ResultHandle, SimulationExecutor
from iot.f02_b23_validation import validate_boundary
from iot.f02_database import DB_NAME, RECORD, ProvisioningError, create_new, migrate_copy, reopen
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, Registry, SyntheticAdministrator
from iot.f02_registry_extension import validate_extension
from iot.f02_schema import SchemaError
from iot.f02_sessions import Sessions, SyntheticPrincipal
from test_f02_b2_3_sessions import authority, provision
from test_f02_b2_managed_database import root_at
from test_f02_b2_2_registry import bound
from test_f02_b1_3_database import sha


def admin():return SyntheticAdministrator()
def reg(m):return Registry(m,administrator=admin())


def test_supported_path_a_fresh_bootstrap_and_restart(tmp_path):
    root=root_at(tmp_path);path=create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_b23_from_verified_v1();assert validate_boundary(m._conn,required=True)
    p=SyntheticPrincipal('sim','principal',1)
    with SimulationExecutor(root,environment='sim') as e:
        e.create_tenant('t').result(10);e.register_plot('t','farm','plot').result(10)
        e.enroll_node('t','n','main').result(10);assert e.register_credential('n','principal').result(10)==1
        e.transition_credential('n',1,'active').result(10);assert e.activate_binding('n',bound()).result(10)==1
        e.transition_node('n','active').result(10)
        e.start_boot(p,'boot','session',authorization=admin()).result(10)
    assert reopen(root,environment='sim')==path
    with SimulationExecutor(root,environment='sim') as e:
        a=e.authorize_session(p,'session').result(10)
        assert (a.node_id,a.boot_id,a.replay.telemetry,a.replay.heartbeat)==('n','boot',None,None)
        e.reconnect(p,'boot','new-session').result(10)
    with ManagedSimulation(root,environment='sim',require_b23=True) as m:
        assert m._conn.execute("SELECT session_id,state FROM iot_session ORDER BY session_id").fetchall()==[('new-session','active'),('session','superseded')]
        assert m._conn.execute('SELECT count(*) FROM iot_stream_cursor').fetchone()==(2,)
        assert m._conn.execute('SELECT count(*) FROM f02_registry_channel_metadata').fetchone()==(1,)


def test_supported_path_b_verified_nonempty_unextended_v1(tmp_path):
    root=root_at(tmp_path);path=migrate_copy(root,environment='sim',source='moving',authorized=True)
    provenance=json.loads((root/RECORD).read_text())['provenance']
    with ManagedSimulation(root,environment='sim') as m:
        r=reg(m);r.create_tenant('t');r.register_plot('t','farm','plot');r.enroll_node('t','n','main')
        c=m._conn
        c.execute("INSERT INTO iot_binding_revision VALUES ('simulation','sim','n',1,'t','active','2026-01-01T00:00:00Z',NULL)")
        c.execute("INSERT INTO iot_channel VALUES ('simulation','sim','n','legacy','2026-01-01T00:00:00Z')")
        c.execute("INSERT INTO iot_channel_revision(mode,environment,node_id,binding_revision,channel_id,tenant_id,farm_key,plot_key,calibration_ref,verification_status,status) VALUES ('simulation','sim','n',1,'legacy','t','farm','plot','legacy-profile','unverified','enabled')");c.commit()
    assert reopen(root,environment='sim')==path
    with ManagedSimulation(root,environment='sim') as m:
        c=m._conn;old=c.execute('SELECT * FROM iot_channel_revision').fetchall()
        vent=c.execute('SELECT * FROM vent_simulation_states').fetchall();assert vent
        m.install_b23_from_verified_v1()
        assert c.execute('SELECT * FROM iot_channel_revision').fetchall()==old
        assert c.execute('SELECT * FROM vent_simulation_states').fetchall()==vent
        assert c.execute('SELECT channel_id FROM f02_b23_legacy_channel').fetchall()==[('legacy',)]
        assert c.execute('SELECT count(*) FROM f02_registry_channel_metadata').fetchone()==(0,)
    assert json.loads((root/RECORD).read_text())['provenance']==provenance
    assert reopen(root,environment='sim')==path


def test_supported_path_c_complete_nonempty_already_extended(tmp_path):
    root=root_at(tmp_path);path=create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);r.create_tenant('t');r.register_plot('t','farm','plot');r.enroll_node('t','n','main');r.activate_binding('n',bound())
        before=m._conn.execute('SELECT * FROM f02_registry_channel_metadata').fetchall();assert before
        audit=m._conn.execute('SELECT * FROM f02_registry_audit_payload').fetchall();assert audit
    with ManagedSimulation(root,environment='sim') as m:
        m.install_b23_boundary()
        assert m._conn.execute('SELECT * FROM f02_registry_channel_metadata').fetchall()==before
        assert m._conn.execute('SELECT * FROM f02_registry_audit_payload').fetchall()==audit
        assert validate_boundary(m._conn,required=True)
    assert reopen(root,environment='sim')==path


def test_unsupported_path_d_rejects_without_db_change_or_migration_publication(tmp_path):
    root=root_at(tmp_path);path=create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        reg(m).create_tenant('pre-extension');m.install_registry_extension()
    before=sha(path);prior=json.loads((root/RECORD).read_text())
    with ManagedSimulation(root,environment='sim') as m:
        with pytest.raises(ProvisioningError,match='unproven pre-extension history'):m.install_b23_boundary()
        assert not validate_boundary(m._conn)
    after=json.loads((root/RECORD).read_text())
    assert sha(path)==before and after['published_fingerprint']==prior['published_fingerprint']
    assert after['provenance']==prior['provenance'] and after['lifecycle']==prior['lifecycle']
    assert after['managed_runtime']['state']=='clean' and after['managed_runtime']['generation']==prior['managed_runtime']['generation']+1
    before_failed_admission=(root/RECORD).read_bytes()
    with pytest.raises(ProvisioningError):
        with SimulationExecutor(root,environment='sim'):pass
    assert (root/RECORD).read_bytes()==before_failed_admission
    assert sha(path)==before and reopen(root,environment='sim')==path


def test_result_handle_has_no_caller_callback_and_cancellation_is_bounded(tmp_path,monkeypatch):
    root=provision(tmp_path);started=threading.Event();release=threading.Event();orig=Registry.create_tenant
    def slow(self,tenant):
        if tenant=='slow':started.set();assert release.wait(10)
        return orig(self,tenant)
    monkeypatch.setattr(Registry,'create_tenant',slow)
    try:
        with SimulationExecutor(root,environment='sim',capacity=1) as e:
            running=e.create_tenant('slow');assert started.wait(5)
            assert isinstance(running,ResultHandle) and not hasattr(running,'add_done_callback')
            assert running.cancel() is False
            queued=e.create_tenant('cancelled');assert queued.cancel() is True and queued.cancelled()
            with pytest.raises(CancelledError):queued.result(1)
            with pytest.raises(ProvisioningError,match='queue full'):e.create_tenant('overflow')
            with pytest.raises(TimeoutError):running.result(.05)
            release.set();assert running.result(10) is None
            assert queued.done()
    finally:release.set()
    with ManagedSimulation(root,environment='sim') as m:
        assert m._conn.execute("SELECT count(*) FROM iot_tenant WHERE tenant_id IN ('cancelled','overflow')").fetchone()==(0,)


def test_owner_reentrancy_rejected_before_shutdown_changes_state(tmp_path,monkeypatch):
    root=provision(tmp_path);reached=threading.Event();release=threading.Event();holder={};orig=Registry.create_tenant
    def owner_attempt(self,tenant):
        if tenant=='reentrant':
            reached.set();assert release.wait(10)
            with pytest.raises(ProvisioningError,match='owner thread'):holder['executor'].__exit__(None,None,None)
            with pytest.raises(ProvisioningError,match='owner thread'):holder['executor'].create_tenant('forbidden')
            with pytest.raises(ProvisioningError,match='owner thread'):holder['handle'].result(.1)
        return orig(self,tenant)
    monkeypatch.setattr(Registry,'create_tenant',owner_attempt)
    try:
        with SimulationExecutor(root,environment='sim') as e:
            holder['executor']=e;handle=e.create_tenant('reentrant');holder['handle']=handle
            assert reached.wait(5);release.set();assert handle.result(10) is None
            assert e.create_tenant('after-rejection').result(10) is None
    finally:release.set()


def test_uncertain_commit_rejects_all_direct_operations_and_never_publishes(tmp_path,monkeypatch):
    import iot.f02_managed_database as managed
    root=provision(tmp_path);prior=json.loads((root/RECORD).read_text())['published_fingerprint']
    with pytest.raises(ProvisioningError,match='uncertain commit'):
        with ManagedSimulation(root,environment='sim',require_b23=True) as m:
            r=reg(m);s=Sessions(r);p=authority();s.start_boot(p,'boot','session',authorization=admin())
            def ambiguous(_):raise sqlite3.OperationalError('simulated commit uncertainty')
            monkeypatch.setattr(managed,'_commit_connection',ambiguous)
            with pytest.raises(sqlite3.OperationalError,match='uncertainty'):r.create_tenant('may-or-may-not-commit')
            for op in (lambda:r.create_tenant('later'),lambda:r.resolve_principal('principal',1),
                       lambda:s.authorize_session(p,'session'),lambda:s.replay_state(p,'boot'),
                       lambda:s.reconnect(p,'boot','later-session'),lambda:m.install_registry_extension(),
                       lambda:m.install_b23_boundary(),lambda:m.install_b23_from_verified_v1()):
                with pytest.raises(ProvisioningError,match='uncertain'):op()
    record=json.loads((root/RECORD).read_text())
    assert record['managed_runtime']['state']=='active' and record['published_fingerprint']==prior
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


@pytest.mark.parametrize('install',['registry','boundary','from_v1'])
def test_all_install_commit_failures_poison_lease(tmp_path,monkeypatch,install):
    import iot.f02_managed_database as managed
    root=root_at(tmp_path);path=create_new(root,environment='sim')
    if install=='boundary':
        with ManagedSimulation(root,environment='sim') as m:m.install_registry_extension()
    fingerprint=json.loads((root/RECORD).read_text())['published_fingerprint'];before=sha(path)
    with pytest.raises(ProvisioningError,match='uncertain commit'):
        with ManagedSimulation(root,environment='sim') as m:
            def ambiguous(_):raise sqlite3.OperationalError('synthetic installation commit failure')
            monkeypatch.setattr(managed,'_commit_connection',ambiguous)
            operation={'registry':m.install_registry_extension,'boundary':m.install_b23_boundary,'from_v1':m.install_b23_from_verified_v1}[install]
            with pytest.raises(sqlite3.OperationalError,match='commit failure'):operation()
            assert m._uncertain and not m._conn.in_transaction
            with pytest.raises(ProvisioningError,match='uncertain'):m.install_b23_boundary()
    rec=json.loads((root/RECORD).read_text())
    assert rec['managed_runtime']['state']=='active' and rec['published_fingerprint']==fingerprint
    assert sha(path)==before
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_executor_commit_uncertainty_stops_worker_and_rejects_work(tmp_path,monkeypatch):
    import iot.f02_managed_database as managed
    root=provision(tmp_path)
    with pytest.raises(ProvisioningError,match='executor failed|publication'):
        with SimulationExecutor(root,environment='sim') as e:
            def ambiguous(_):raise sqlite3.OperationalError('commit outcome uncertain')
            monkeypatch.setattr(managed,'_commit_connection',ambiguous)
            with pytest.raises(sqlite3.OperationalError,match='uncertain'):e.create_tenant('t2').result(10)
    with pytest.raises(ProvisioningError):e.create_tenant('after')
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_closed_owned_connection_is_detected_and_uncertain(tmp_path):
    root=provision(tmp_path)
    with pytest.raises(ProvisioningError,match='uncertain commit'):
        with ManagedSimulation(root,environment='sim') as m:
            r=reg(m);m._conn.close()
            with pytest.raises(ProvisioningError,match='closed'):r.create_tenant('cannot')
            with pytest.raises(ProvisioningError,match='uncertain'):r.resolve_principal('principal',1)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_exact_credential_session_revocation_and_audit_rollback(tmp_path,monkeypatch):
    root=provision(tmp_path);p=authority();p2=SyntheticPrincipal('sim','principal2',2)
    with ManagedSimulation(root,environment='sim') as m:
        r=reg(m);assert r.register_credential('n','principal2')==2;r.transition_credential('n',2,'active')
        r.enroll_node('t','foreign','main');r.register_credential('foreign','foreign-principal');r.transition_credential('foreign',1,'active');r.activate_binding('foreign',Binding());r.transition_node('foreign','active')
        foreign=SyntheticPrincipal('sim','foreign-principal',1)
        s=Sessions(r);s.start_boot(p,'boot','one',authorization=admin())
        count=m._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()
        for caller,target,claim in ((p2,'one',None),(foreign,'one',None),(p,'unknown',None),(p,'one','foreign')):
            with pytest.raises(ProvisioningError):s.revoke_session(caller,target,claimed_node=claim)
        assert m._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==count
        assert s.authorize_session(p,'one').session_id=='one'
        original=s._audit
        def fail(c,principal,node,action,details):
            if action=='session_revoked':raise sqlite3.OperationalError('audit failure')
            return original(c,principal,node,action,details)
        monkeypatch.setattr(s,'_audit',fail)
        with pytest.raises(sqlite3.OperationalError,match='audit failure'):s.revoke_session(p,'one')
        assert s.authorize_session(p,'one').session_id=='one'
        monkeypatch.setattr(s,'_audit',original)
        s.revoke_session(p,'one')
        with pytest.raises(ProvisioningError):s.revoke_session(p,'one')
        s.reconnect(p,'boot','two');s.reconnect(p,'boot','three')
        with pytest.raises(ProvisioningError):s.revoke_session(p,'two')
        r.transition_credential('n',1,'revoked')
        with pytest.raises(ProvisioningError):s.revoke_session(p,'three')
        assert m._conn.execute("SELECT session_id,state FROM iot_session ORDER BY session_id").fetchall()==[('one','revoked'),('three','revoked'),('two','superseded')]


@pytest.mark.parametrize('ddl,validator',[
    ("CREATE TEMP TABLE f02_registry_ext_meta(component TEXT,version INTEGER)",'extension'),
    ("CREATE TEMP TRIGGER evil BEFORE UPDATE ON main.f02_registry_channel_metadata BEGIN SELECT RAISE(ABORT,'x'); END",'extension'),
    ("CREATE TEMP TABLE F02_B23_meta(component TEXT,version INTEGER)",'boundary'),
    ("CREATE TEMP TRIGGER evil BEFORE UPDATE ON main.f02_b23_meta BEGIN SELECT RAISE(ABORT,'x'); END",'boundary'),
    ("CREATE TEMP VIEW iot_node AS SELECT * FROM main.iot_node",'boundary'),
])
def test_temp_schema_conflicts_rejected(tmp_path,ddl,validator):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        c=m._conn;c.execute('SAVEPOINT tmp_test');c.execute(ddl)
        expected=SchemaError if validator=='extension' else ProvisioningError
        with pytest.raises(expected,match='temporary'):
            (validate_extension(c,required=True) if validator=='extension' else validate_boundary(c,required=True))
        c.execute('ROLLBACK TO tmp_test');c.execute('RELEASE tmp_test')
        assert validate_boundary(c,required=True)


def test_historical_exception_sets_are_not_extendable(tmp_path):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        c=m._conn;audit=c.execute('SELECT audit_id FROM iot_registry_audit LIMIT 1').fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError,match='immutable boundary'):
            c.execute('INSERT INTO f02_b23_legacy_audit VALUES (?)',(audit,))
        c.rollback()
        key=c.execute('SELECT mode,environment,node_id,binding_revision,channel_id FROM iot_channel_revision LIMIT 1').fetchone()
        with pytest.raises(sqlite3.IntegrityError,match='immutable boundary'):
            c.execute('INSERT INTO f02_b23_legacy_channel VALUES (?,?,?,?,?)',key)
        c.rollback();assert validate_boundary(c,required=True)


@pytest.mark.parametrize('operation',['authorize','replay','reconnect'])
def test_direct_session_commit_errors_make_all_paths_unusable(tmp_path,monkeypatch,operation):
    import iot.f02_managed_database as managed
    root=provision(tmp_path);p=authority()
    with pytest.raises(ProvisioningError,match='uncertain commit'):
        with ManagedSimulation(root,environment='sim') as m:
            r=reg(m);s=Sessions(r);s.start_boot(p,'boot','session',authorization=admin())
            def fail(_):raise sqlite3.OperationalError('synthetic uncertain session commit')
            monkeypatch.setattr(managed,'_commit_connection',fail)
            call={'authorize':lambda:s.authorize_session(p,'session'),
                  'replay':lambda:s.replay_state(p,'boot'),
                  'reconnect':lambda:s.reconnect(p,'boot','s2')}[operation]
            with pytest.raises(sqlite3.OperationalError,match='uncertain session commit'):call()
            assert m._uncertain
            with pytest.raises(ProvisioningError,match='uncertain'):s.authorize_session(p,'session')
            with pytest.raises(ProvisioningError,match='uncertain'):r.create_tenant('later')
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_rollback_failure_poisoning_prevents_later_operations(tmp_path,monkeypatch):
    import iot.f02_managed_database as managed
    root=provision(tmp_path)
    with pytest.raises(ProvisioningError,match='uncertain commit'):
        with ManagedSimulation(root,environment='sim') as m:
            r=reg(m)
            def fail(_):raise sqlite3.OperationalError('synthetic rollback failure')
            monkeypatch.setattr(managed,'_rollback_connection',fail)
            with pytest.raises(sqlite3.OperationalError,match='rollback failure'):
                r.create_tenant('t')  # duplicate: transaction must roll back
            with pytest.raises(ProvisioningError,match='uncertain'):r.resolve_principal('principal',1)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_conflicting_temporary_schema_rejects_direct_authority_query(tmp_path):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        r=reg(m);assert r.resolve_principal('principal',1)=='n'
        m._conn.execute('SAVEPOINT temp_conflict')
        m._conn.execute('CREATE TEMP TABLE f02_registry_ext_meta(component,version)')
        with pytest.raises(SchemaError,match='temporary'):r.resolve_principal('principal',1)
        m._conn.execute('ROLLBACK TO temp_conflict');m._conn.execute('RELEASE temp_conflict')
        assert r.resolve_principal('principal',1)=='n'


@pytest.mark.parametrize('pragma',['PRAGMA foreign_keys=OFF','PRAGMA ignore_check_constraints=ON','PRAGMA query_only=ON','PRAGMA synchronous=NORMAL'])
def test_runtime_profile_drift_poisoning(tmp_path,pragma):
    root=provision(tmp_path)
    with pytest.raises(ProvisioningError):
        with ManagedSimulation(root,environment='sim') as m:
            r=reg(m);m._conn.execute(pragma)
            with pytest.raises(ProvisioningError,match='runtime profile'):r.resolve_principal('principal',1)
            with pytest.raises(ProvisioningError,match='uncertain'):Sessions(r).authorize_session(authority(),'s')
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
