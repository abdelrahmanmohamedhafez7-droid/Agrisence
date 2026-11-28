"""B2.3 managed synthetic session/replay tests; no ingress implementation."""
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import threading
import pytest

from iot.f02_b23_executor import SimulationExecutor
from iot.f02_b23_validation import validate_boundary
from iot.f02_database import ProvisioningError, create_new, reopen
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal, validate_replay
from iot.f02_schema import MAX_SAFE, SchemaError
from test_f02_b2_managed_database import root_at
from test_f02_b2_2_registry import bound


def provision(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();m.install_b23_boundary()
        r=Registry(m,administrator=SyntheticAdministrator());r.create_tenant('t');r.register_plot('t','farm','plot');r.enroll_node('t','n','main');r.register_credential('n','principal');r.transition_credential('n',1,'active');r.activate_binding('n',bound());r.transition_node('n','active')
    return root


def authority():return SyntheticPrincipal('sim','principal',1)


def test_initial_reconnect_new_boot_restart_and_tombstones(tmp_path):
    root=provision(tmp_path);p=authority()
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()))
        with pytest.raises(ProvisioningError):s.start_boot(p,'b1','s1',authorization=None)
        with pytest.raises(ProvisioningError):s.start_boot(p,'b1','s1',authorization=SyntheticAdministrator(),claimed_node='other')
        s.start_boot(p,'b1','s1',authorization=SyntheticAdministrator(),claimed_node='n')
        assert (s.replay_state(p,'b1').telemetry,s.replay_state(p,'b1').heartbeat)==(None,None)
        s.reconnect(p,'b1','s2')
        with pytest.raises(sqlite3.IntegrityError):s.reconnect(p,'b1','s1')
        with pytest.raises(ProvisioningError):s.start_boot(p,'b2','s3',authorization=SyntheticAdministrator())
        s.start_boot(p,'b2','s3',authorization=SyntheticAdministrator(),new_boot=True)
        assert s.replay_state(p,'b1').telemetry is None
        with pytest.raises(ProvisioningError):s.start_boot(p,'b1','s4',authorization=SyntheticAdministrator(),new_boot=True)
        with pytest.raises(ProvisioningError):s.reconnect(p,'b1','s4')
        assert m._conn.execute('SELECT boot_id,state FROM iot_boot ORDER BY boot_id').fetchall()==[('b1','superseded'),('b2','active')]
        assert m._conn.execute('SELECT session_id,state FROM iot_session ORDER BY session_id').fetchall()==[('s1','superseded'),('s2','superseded'),('s3','active')]
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()));assert s.replay_state(p,'b1').heartbeat is None
        assert m._conn.execute('SELECT count(*) FROM iot_stream_cursor').fetchone()==(4,)


@pytest.mark.parametrize('context,claim',[(SyntheticPrincipal('sim','unknown',1),None),(SyntheticPrincipal('sim','principal',2),None),(SyntheticPrincipal('other','principal',1),None),(SyntheticPrincipal('sim','principal',1),'other')])
def test_authority_does_not_trust_claimed_node(tmp_path,context,claim):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()))
        with pytest.raises(ProvisioningError):s.start_boot(context,'boot','session',authorization=SyntheticAdministrator(),claimed_node=claim)
        assert m._conn.execute('SELECT count(*) FROM iot_boot').fetchone()==(0,)


@pytest.mark.parametrize('stage',['after_boot','cursor:telemetry','cursor:heartbeat','before_session'])
def test_boot_and_cursor_faults_atomic(tmp_path,stage):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());s=Sessions(r);before=m._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()
        with pytest.raises(RuntimeError):s.start_boot(authority(),'b','s',authorization=SyntheticAdministrator(),_fail_at=stage)
        for table in ('iot_boot','iot_session','iot_stream_cursor'):assert m._conn.execute('SELECT count(*) FROM '+table).fetchone()==(0,)
        assert m._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==before
        s.start_boot(authority(),'b','s',authorization=SyntheticAdministrator())


@pytest.mark.parametrize('stage',['after_session_supersession','before_session'])
def test_reconnect_fault_preserves_old_session_and_cursors(tmp_path,stage):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()));s.start_boot(authority(),'b','s1',authorization=SyntheticAdministrator())
        before=m._conn.execute('SELECT * FROM iot_stream_cursor').fetchall()
        with pytest.raises(RuntimeError):s.reconnect(authority(),'b','s2',_fail_at=stage)
        assert m._conn.execute('SELECT session_id,state FROM iot_session').fetchall()==[('s1','active')]
        assert m._conn.execute('SELECT * FROM iot_stream_cursor').fetchall()==before


def test_audit_failure_rolls_back_boot_and_session(tmp_path,monkeypatch):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()))
        def failure(*a):raise sqlite3.OperationalError('audit injection')
        monkeypatch.setattr(s,'_audit',failure)
        with pytest.raises(sqlite3.OperationalError):s.start_boot(authority(),'b','s',authorization=SyntheticAdministrator())
        assert m._conn.execute('SELECT count(*) FROM iot_boot').fetchone()==(0,)
        assert m._conn.execute('SELECT count(*) FROM iot_stream_cursor').fetchone()==(0,)


@pytest.mark.parametrize('mutation',['credential_suspend','credential_revoke','node_suspend','node_retire','binding_replace','binding_revoke','capability'])
def test_authority_change_invalidates_current_session_atomically(tmp_path,mutation):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());s=Sessions(r);p=authority();s.start_boot(p,'boot','sess',authorization=SyntheticAdministrator())
        actions={'credential_suspend':lambda:r.transition_credential('n',1,'suspended'),
                 'credential_revoke':lambda:r.transition_credential('n',1,'revoked'),
                 'node_suspend':lambda:r.transition_node('n','suspended'),
                 'node_retire':lambda:r.transition_node('n','retired'),
                 'binding_replace':lambda:r.activate_binding('n',bound('kelvin')),
                 'binding_revoke':lambda:r.revoke_binding('n'),
                 'capability':lambda:r.transition_capability('n',1,kind='node_grant',target='revoked',channel_id='heartbeat_node')}
        actions[mutation]()
        assert m._conn.execute('SELECT state FROM iot_session').fetchone()==('revoked',)
        assert m._conn.execute("SELECT count(*) FROM iot_registry_audit WHERE action='authority_session_invalidated'").fetchone()==(1,)
        if mutation in ('credential_suspend','credential_revoke','node_suspend','node_retire','binding_revoke'):
            with pytest.raises(ProvisioningError):s.reconnect(p,'boot','new')
        else:
            s.reconnect(p,'boot','new')
            with pytest.raises(sqlite3.IntegrityError):s.reconnect(p,'boot','sess')


def test_invalidation_and_audit_failure_roll_back_authority(tmp_path,monkeypatch):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());s=Sessions(r);s.start_boot(authority(),'b','s',authorization=SyntheticAdministrator())
        orig=r._audit
        def fail(c,action,node,details):
            if action=='authority_session_invalidated':raise sqlite3.OperationalError('invalidation audit failure')
            return orig(c,action,node,details)
        monkeypatch.setattr(r,'_audit',fail)
        with pytest.raises(sqlite3.OperationalError):r.transition_node('n','suspended')
        assert m._conn.execute('SELECT lifecycle FROM iot_node').fetchone()==('active',)
        assert m._conn.execute('SELECT state FROM iot_session').fetchone()==('active',)


def _simultaneous(callables):
    barrier=threading.Barrier(len(callables))
    def submit(fn):
        barrier.wait(timeout=5)
        try:return ('ok',fn().result(timeout=15))
        except Exception as exc:return ('error',type(exc).__name__)
    with ThreadPoolExecutor(max_workers=len(callables)) as pool:return list(pool.map(submit,callables))


def test_concurrent_submissions_are_serialized_not_parallel_sqlite_writers(tmp_path):
    root=provision(tmp_path);p=authority()
    with SimulationExecutor(root,environment='sim') as e:
        results=_simultaneous([lambda:e.enroll_node('t','dup','main'),lambda:e.enroll_node('t','dup','main')])
        assert sum(x[0]=='ok' for x in results)==1
        results=_simultaneous([lambda:e.start_boot(p,'b1','s1',authorization=SyntheticAdministrator()),lambda:e.start_boot(p,'b2','s2',authorization=SyntheticAdministrator())])
        assert sum(x[0]=='ok' for x in results)==1
        winner=next(x[1] for x in results if x[0]=='ok');boot=winner['new_boot']
        results=_simultaneous([lambda:e.reconnect(p,boot,'s3'),lambda:e.reconnect(p,boot,'s4')])
        assert [x[0] for x in results].count('ok')==2
        results=_simultaneous([lambda:e.activate_binding('n',bound('unit1')),lambda:e.activate_binding('n',bound('unit2'))])
        assert sorted(x[1] for x in results)==[2,3]
        assert e.replay_state(p,boot).result(timeout=10).telemetry is None
    with pytest.raises(ProvisioningError):e.create_tenant('late')
    with ManagedSimulation(root,environment='sim') as m:
        validate_replay(m._conn,environment='sim')
        assert m._conn.execute("SELECT count(*) FROM iot_session WHERE state='active'").fetchone()==(0,)
        assert m._conn.execute("SELECT count(*) FROM iot_binding_revision WHERE status='active'").fetchone()==(1,)


def test_no_boundary_no_complete_runtime(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with pytest.raises(ProvisioningError):
        with SimulationExecutor(root,environment='sim'):pass
    # Admission fails before marking an otherwise untouched B1 database dirty.
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'


def test_current_session_query_and_revocation(tmp_path):
    root=provision(tmp_path);p=authority()
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()));s.start_boot(p,'b','s1',authorization=SyntheticAdministrator())
        a=s.authorize_session(p,'s1');assert (a.node_id,a.boot_id,a.credential_version,a.binding_revision)==('n','b',1,1)
        s.reconnect(p,'b','s2')
        with pytest.raises(ProvisioningError):s.authorize_session(p,'s1')
        s.revoke_session(p,'s2')
        with pytest.raises(ProvisioningError):s.authorize_session(p,'s2')
        s.reconnect(p,'b','s3');assert s.authorize_session(p,'s3').session_id=='s3'


def test_maximum_sequence_with_test_only_seeded_history_and_no_reset(tmp_path):
    root=provision(tmp_path);p=authority()
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()));s.start_boot(p,'b','s1',authorization=SyntheticAdministrator());c=m._conn
        c.execute("""INSERT INTO iot_event(mode,environment,node_id,boot_id,stream,sequence,event_id,protocol_version,content_sha256,session_id,credential_version,binding_revision,tenant_id,kind,raw_utf8,received_at_utc,disposition)
            VALUES ('simulation','sim','n','b','heartbeat',?,'event','f01-msg/3.0',?,'s1',1,1,'t','heartbeat',X'7B7D','2026-01-01T00:00:00Z','accepted')""",(MAX_SAFE,'a'*64))
        c.execute("UPDATE iot_stream_cursor SET last_sequence=? WHERE boot_id='b' AND stream='heartbeat'",(MAX_SAFE,));c.commit()
        state=s.replay_state(p,'b');assert state.heartbeat==MAX_SAFE and state.exhausted_streams==('heartbeat',)
        s.reconnect(p,'b','s2');assert s.replay_state(p,'b').heartbeat==MAX_SAFE
        s.start_boot(p,'b2','s3',authorization=SyntheticAdministrator(),new_boot=True)
        assert s.replay_state(p,'b').heartbeat==MAX_SAFE and s.replay_state(p,'b2').heartbeat is None


@pytest.mark.parametrize('kind',['telemetry','heartbeat','manifest','history'])
def test_cursor_inconsistency_fails_closed(tmp_path,kind):
    root=provision(tmp_path);p=authority()
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()));s.start_boot(p,'b','s',authorization=SyntheticAdministrator());c=m._conn
        c.execute('SAVEPOINT corruption')
        if kind in ('telemetry','heartbeat'):
            trigger=c.execute("SELECT sql FROM sqlite_schema WHERE name='iot_stream_cursor_no_delete'").fetchone()[0]
            c.execute('DROP TRIGGER iot_stream_cursor_no_delete');c.execute('DELETE FROM iot_stream_cursor WHERE stream=?',(kind,));c.execute(trigger)
        elif kind=='manifest':
            trigger=c.execute("SELECT sql FROM sqlite_schema WHERE name='iot_boot_immutable'").fetchone()[0]
            c.execute('DROP TRIGGER iot_boot_immutable');c.execute('UPDATE iot_boot SET cursor_manifest_version=2');c.execute(trigger)
        else:c.execute("UPDATE iot_stream_cursor SET last_sequence=4 WHERE stream='telemetry'")
        with pytest.raises(ProvisioningError):validate_replay(c,environment='sim')
        c.execute('ROLLBACK TO corruption');c.execute('RELEASE corruption')
        assert s.authorize_session(p,'s').session_id=='s'


def test_actual_competing_revocation_and_reconnect(tmp_path):
    root=provision(tmp_path);p=authority()
    with SimulationExecutor(root,environment='sim') as e:
        e.start_boot(p,'boot','session',authorization=SyntheticAdministrator()).result(timeout=10)
        out=_simultaneous([lambda:e.transition_credential('n',1,'revoked'),lambda:e.reconnect(p,'boot','replacement')])
        assert out[0][0]=='ok'
        assert out[1][0] in ('ok','error')
        with pytest.raises(ProvisioningError):e.authorize_session(p,'replacement').result(timeout=10)
    with ManagedSimulation(root,environment='sim') as m:
        assert m._conn.execute("SELECT count(*) FROM iot_session WHERE state='active'").fetchone()==(0,)
        assert m._conn.execute("SELECT status FROM iot_credential_ref").fetchone()==('revoked',)


def test_actual_competing_binding_replacement_and_reconnect(tmp_path):
    root=provision(tmp_path);p=authority()
    with SimulationExecutor(root,environment='sim') as e:
        e.start_boot(p,'boot','session',authorization=SyntheticAdministrator()).result(timeout=10)
        out=_simultaneous([lambda:e.activate_binding('n',bound('new')),lambda:e.reconnect(p,'boot','replacement')])
        assert [v[0] for v in out]==['ok','ok']
    with ManagedSimulation(root,environment='sim') as m:
        rows=m._conn.execute("SELECT session_id,binding_revision FROM iot_session WHERE state='active'").fetchall()
        assert rows in ([],[('replacement',2)])
        assert m._conn.execute("SELECT binding_revision FROM iot_binding_revision WHERE status='active'").fetchone()==(2,)


def test_concurrent_authorized_new_boot_requests_keep_tombstones(tmp_path):
    root=provision(tmp_path);p=authority()
    with SimulationExecutor(root,environment='sim') as e:
        e.start_boot(p,'initial','session',authorization=SyntheticAdministrator()).result(timeout=10)
        out=_simultaneous([lambda:e.start_boot(p,'b2','s2',authorization=SyntheticAdministrator(),new_boot=True),lambda:e.start_boot(p,'b3','s3',authorization=SyntheticAdministrator(),new_boot=True)])
        assert [v[0] for v in out]==['ok','ok']
    with ManagedSimulation(root,environment='sim') as m:
        assert m._conn.execute('SELECT count(*) FROM iot_boot').fetchone()==(3,)
        assert m._conn.execute("SELECT count(*) FROM iot_boot WHERE state='active'").fetchone()==(1,)
        assert m._conn.execute('SELECT count(*) FROM iot_stream_cursor').fetchone()==(6,)


@pytest.mark.parametrize('corruption',['missing_payload','wrong_reference','malformed_reference','profile_conflict','missing_metadata','invalid_metadata','bad_profile_pair'])
def test_extension_semantic_corruption_rejected_without_repair(tmp_path,corruption):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        c=m._conn;c.execute('SAVEPOINT injected_corruption')
        if corruption in ('missing_payload','missing_metadata'):
            table='f02_registry_audit_payload' if corruption=='missing_payload' else 'f02_registry_channel_metadata'
            trigger=table+'_no_delete';sql=c.execute('SELECT sql FROM sqlite_schema WHERE name=?',(trigger,)).fetchone()[0]
            c.execute('DROP TRIGGER '+trigger);c.execute('DELETE FROM '+table);c.execute(sql)
        elif corruption in ('wrong_reference','malformed_reference'):
            trigger='iot_registry_audit_immutable';sql=c.execute('SELECT sql FROM sqlite_schema WHERE name=?',(trigger,)).fetchone()[0]
            c.execute('DROP TRIGGER '+trigger)
            target=c.execute("SELECT audit_id FROM iot_registry_audit WHERE action='binding_activated'").fetchone()[0]
            value='{"payload_id":"wrong"}' if corruption=='wrong_reference' else '{bad'
            c.execute('UPDATE iot_registry_audit SET details_json=? WHERE audit_id=?',(value,target));c.execute(sql)
        else:
            trigger='f02_registry_channel_metadata_no_update';sql=c.execute('SELECT sql FROM sqlite_schema WHERE name=?',(trigger,)).fetchone()[0]
            c.execute('DROP TRIGGER '+trigger);c.execute('PRAGMA ignore_check_constraints=ON')
            if corruption=='profile_conflict':c.execute("UPDATE f02_registry_channel_metadata SET profile_id='different'")
            elif corruption=='invalid_metadata':c.execute("UPDATE f02_registry_channel_metadata SET canonical_unit=X'0102'")
            else:c.execute('UPDATE f02_registry_channel_metadata SET profile_version=NULL')
            c.execute('PRAGMA ignore_check_constraints=OFF');c.execute(sql)
        with pytest.raises(ProvisioningError):validate_boundary(c,required=True)
        c.execute('ROLLBACK TO injected_corruption');c.execute('RELEASE injected_corruption')
        assert validate_boundary(c,required=True)


@pytest.mark.parametrize('stage',['ddl:0','ddl:5','before_marker','after_marker'])
def test_explicit_boundary_migration_failure_is_atomic(tmp_path,stage):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=Registry(m,administrator=SyntheticAdministrator());r.create_tenant('t')
        before=m._conn.execute('SELECT * FROM iot_registry_audit').fetchall()
        with pytest.raises(RuntimeError):m.install_b23_boundary(_fail_at=stage)
        assert not validate_boundary(m._conn)
        assert m._conn.execute('SELECT * FROM iot_registry_audit').fetchall()==before
        m.install_b23_boundary();assert validate_boundary(m._conn,required=True)
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'


def test_historical_v1_unknowns_are_recorded_without_invention(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());r.create_tenant('t');r.register_plot('t','farm','plot');r.enroll_node('t','n','main')
        c=m._conn
        c.execute("INSERT INTO iot_binding_revision VALUES ('simulation','sim','n',1,'t','active','2026-01-01T00:00:00Z',NULL)")
        c.execute("INSERT INTO iot_channel VALUES ('simulation','sim','n','legacy','2026-01-01T00:00:00Z')")
        c.execute("INSERT INTO iot_channel_revision(mode,environment,node_id,binding_revision,channel_id,tenant_id,farm_key,plot_key,calibration_ref,verification_status,status) VALUES ('simulation','sim','n',1,'legacy','t','farm','plot','legacy-profile','unverified','enabled')");c.commit()
        old=c.execute('SELECT * FROM iot_channel_revision').fetchall();m.install_b23_from_verified_v1()
        assert c.execute('SELECT * FROM iot_channel_revision').fetchall()==old
        assert c.execute('SELECT count(*) FROM f02_registry_channel_metadata').fetchone()==(0,)
        assert c.execute('SELECT channel_id FROM f02_b23_legacy_channel').fetchall()==[('legacy',)]
        assert c.execute('SELECT count(*) FROM f02_b23_legacy_audit').fetchone()==(3,)
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'


def test_reopen_rejects_missing_durable_cursor_even_if_test_repins(tmp_path):
    from test_f02_b1_3_database import _trusted_repin_for_schema_test, sha
    root=provision(tmp_path);p=authority()
    with ManagedSimulation(root,environment='sim') as m:Sessions(Registry(m,administrator=SyntheticAdministrator())).start_boot(p,'b','s',authorization=SyntheticAdministrator())
    path=root/'f02-simulation.sqlite3';c=sqlite3.connect(path)
    try:
        sql=c.execute("SELECT sql FROM sqlite_schema WHERE name='iot_stream_cursor_no_delete'").fetchone()[0]
        c.execute('DROP TRIGGER iot_stream_cursor_no_delete');c.execute("DELETE FROM iot_stream_cursor WHERE stream='telemetry'");c.execute(sql);c.commit()
    finally:c.close()
    _trusted_repin_for_schema_test(root);before=sha(path)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')
    with pytest.raises(ProvisioningError):
        with SimulationExecutor(root,environment='sim'):pass
    assert sha(path)==before


def _child_reconnect(root,q):
    try:
        with SimulationExecutor(root,environment='sim') as e:
            q.put(e.reconnect(SyntheticPrincipal('sim','principal',1),'b2','s2').result(timeout=10)['new_session'])
    except Exception as exc:q.put(type(exc).__name__+': '+str(exc))


def test_actual_process_restart_preserves_active_and_old_session(tmp_path):
    import multiprocessing
    root=provision(tmp_path);p=authority()
    with SimulationExecutor(root,environment='sim') as e:
        e.start_boot(p,'b1','old-session',authorization=SyntheticAdministrator()).result(timeout=10)
        e.start_boot(p,'b2','s1',authorization=SyntheticAdministrator(),new_boot=True).result(timeout=10)
    ctx=multiprocessing.get_context('spawn');q=ctx.Queue();child=ctx.Process(target=_child_reconnect,args=(root,q));child.start()
    assert q.get(timeout=15)=='s2';child.join(15);assert child.exitcode==0
    with SimulationExecutor(root,environment='sim') as e:
        assert e.authorize_session(p,'s2').result(timeout=10).boot_id=='b2'
        assert e.replay_state(p,'b1').result(timeout=10).heartbeat is None
        with pytest.raises(ProvisioningError):e.authorize_session(p,'s1').result(timeout=10)
    with ManagedSimulation(root,environment='sim') as m:
        assert m._conn.execute("SELECT boot_id,state FROM iot_boot ORDER BY boot_id").fetchall()==[('b1','superseded'),('b2','active')]


@pytest.mark.parametrize('stage',['extension:0','boundary:3','before_marker'])
def test_verified_v1_combined_install_rolls_back_all_objects(tmp_path,stage):
    from iot.f02_registry_extension import validate_extension
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());r.create_tenant('legacy')
        rows=m._conn.execute('SELECT * FROM iot_registry_audit').fetchall()
        with pytest.raises(RuntimeError):m.install_b23_from_verified_v1(_fail_at=stage)
        assert not validate_extension(m._conn) and not validate_boundary(m._conn)
        assert m._conn.execute('SELECT * FROM iot_registry_audit').fetchall()==rows
        m.install_b23_from_verified_v1();assert validate_boundary(m._conn,required=True)


def test_no_automatic_grandfathering_after_extension_already_exists(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        Registry(m,administrator=SyntheticAdministrator()).create_tenant('legacy')
        m.install_registry_extension()
    with ManagedSimulation(root,environment='sim') as m:
        before=m._conn.execute('SELECT * FROM iot_registry_audit').fetchall()
        with pytest.raises(ProvisioningError,match='unproven pre-extension history'):m.install_b23_boundary()
        assert m._conn.execute('SELECT * FROM iot_registry_audit').fetchall()==before
        assert not validate_boundary(m._conn)


def test_concurrent_node_suspension_vs_session_creation(tmp_path):
    root=provision(tmp_path);p=authority()
    with SimulationExecutor(root,environment='sim') as e:
        e.start_boot(p,'b','s',authorization=SyntheticAdministrator()).result(timeout=10)
        out=_simultaneous([lambda:e.transition_node('n','suspended'),lambda:e.reconnect(p,'b','s2')])
        assert out[0][0]=='ok' and out[1][0] in ('ok','error')
    with ManagedSimulation(root,environment='sim') as m:
        assert m._conn.execute('SELECT lifecycle FROM iot_node').fetchone()==('suspended',)
        assert m._conn.execute("SELECT count(*) FROM iot_session WHERE state='active'").fetchone()==(0,)


def test_executor_queue_bounds_rejection_and_clean_drain(tmp_path,monkeypatch):
    root=provision(tmp_path);started=threading.Event();release=threading.Event();original=Registry.create_tenant
    def slow(self,tenant_id):
        if tenant_id=='slow':
            started.set()
            if not release.wait(10):raise RuntimeError('test barrier timeout')
        return original(self,tenant_id)
    monkeypatch.setattr(Registry,'create_tenant',slow)
    try:
        with SimulationExecutor(root,environment='sim',capacity=1) as e:
            first=e.create_tenant('slow');assert started.wait(5)
            second=e.create_tenant('queued')
            with pytest.raises(ProvisioningError,match='queue full'):e.create_tenant('rejected')
            with pytest.raises(ProvisioningError,match='too large'):e.create_tenant('a'*65537)
            release.set();assert first.result(timeout=10) is None and second.result(timeout=10) is None
    finally:release.set()
    with ManagedSimulation(root,environment='sim') as m:
        assert m._conn.execute("SELECT count(*) FROM iot_tenant WHERE tenant_id IN ('slow','queued')").fetchone()==(2,)
        assert m._conn.execute("SELECT count(*) FROM iot_tenant WHERE tenant_id='rejected'").fetchone()==(0,)


def test_executor_fatal_worker_failure_completes_future_and_fails_closed(tmp_path,monkeypatch):
    root=provision(tmp_path)
    def die(self,tenant_id):raise SystemExit('test-only fatal worker')
    monkeypatch.setattr(Registry,'create_tenant',die)
    with pytest.raises(ProvisioningError,match='publication|executor failed'):
        with SimulationExecutor(root,environment='sim') as e:
            f=e.create_tenant('fatal')
            with pytest.raises(ProvisioningError):f.result(timeout=10)
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


@pytest.mark.parametrize('stage',['after_session_supersession','after_boot','cursor:telemetry','before_session'])
def test_new_boot_fault_rolls_back_prior_active_boot_and_session(tmp_path,stage):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        s=Sessions(Registry(m,administrator=SyntheticAdministrator()));p=authority();s.start_boot(p,'b1','s1',authorization=SyntheticAdministrator())
        old_cursors=m._conn.execute('SELECT * FROM iot_stream_cursor').fetchall()
        with pytest.raises(RuntimeError):s.start_boot(p,'b2','s2',authorization=SyntheticAdministrator(),new_boot=True,_fail_at=stage)
        assert m._conn.execute('SELECT boot_id,state FROM iot_boot').fetchall()==[('b1','active')]
        assert m._conn.execute('SELECT session_id,state FROM iot_session').fetchall()==[('s1','active')]
        assert m._conn.execute('SELECT * FROM iot_stream_cursor').fetchall()==old_cursors


def test_executor_publication_failure_leaves_uncertain_state(tmp_path,monkeypatch):
    import iot.f02_managed_database as managed
    root=provision(tmp_path);original=managed._record_write
    def fail_clean(root,name,data):
        if data.get('managed_runtime',{}).get('state')=='clean':raise OSError('publication failure')
        return original(root,name,data)
    monkeypatch.setattr(managed,'_record_write',fail_clean)
    with pytest.raises(ProvisioningError,match='publication'):
        with SimulationExecutor(root,environment='sim') as e:
            e.start_boot(authority(),'boot','session',authorization=SyntheticAdministrator()).result(timeout=10)
    record=json.loads((root/'.f02-provision.json').read_text())
    assert record['managed_runtime']['state']=='active'
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def test_uncertain_commit_failure_prevents_clean_publication(tmp_path,monkeypatch):
    root=provision(tmp_path)
    with pytest.raises(ProvisioningError,match='uncertain commit'):
        with ManagedSimulation(root,environment='sim') as m:
            r=Registry(m,administrator=SyntheticAdministrator())
            def uncertain():
                m._uncertain=True
                raise sqlite3.OperationalError('synthetic ambiguous commit')
            monkeypatch.setattr(m,'_commit',uncertain)
            with pytest.raises(sqlite3.OperationalError):r.create_tenant('uncertain')
    with pytest.raises(ProvisioningError):reopen(root,environment='sim')


def _child_owned_runtime(root,q):
    import time
    with SimulationExecutor(root,environment='sim') as e:
        e.start_boot(SyntheticPrincipal('sim','principal',1),'boot','session',authorization=SyntheticAdministrator()).result(timeout=10)
        q.put('owned')
        time.sleep(30)


def test_interrupted_b23_process_fails_closed(tmp_path):
    import multiprocessing
    root=provision(tmp_path);ctx=multiprocessing.get_context('spawn');q=ctx.Queue();child=ctx.Process(target=_child_owned_runtime,args=(root,q));child.start()
    try:
        assert q.get(timeout=15)=='owned'
        child.terminate();child.join(15);assert child.exitcode is not None and child.exitcode!=0
        with pytest.raises(ProvisioningError):reopen(root,environment='sim')
        with pytest.raises(ProvisioningError):
            with SimulationExecutor(root,environment='sim'):pass
    finally:
        if child.is_alive():child.kill();child.join(15)


def test_partial_extension_shape_is_rejected(tmp_path):
    root=provision(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        c=m._conn;c.execute('SAVEPOINT corrupt')
        c.execute('DROP TRIGGER f02_registry_channel_metadata_no_delete')
        with pytest.raises(SchemaError,match='extension shape'):validate_boundary(c,required=True)
        c.execute('ROLLBACK TO corrupt');c.execute('RELEASE corrupt')
        assert validate_boundary(c,required=True)
