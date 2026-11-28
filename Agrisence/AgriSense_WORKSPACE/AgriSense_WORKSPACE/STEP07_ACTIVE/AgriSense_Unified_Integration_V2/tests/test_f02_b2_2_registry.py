import json
import sqlite3
import threading
import pytest
from iot.f02_database import ProvisioningError, create_new, reopen
from iot.f01_contracts import ContractRejected
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator, Binding, ChannelBinding, ResourceBinding
from iot.f02_schema import MAX_SAFE, SchemaError, validate_schema
from iot.f02_registry_extension import validate_extension
from services.pump_simulation import resource_key
from services.vent_contracts import vent_resource_key
from test_f02_b2_managed_database import root_at


def reg(lease):return Registry(lease,administrator=SyntheticAdministrator())
def setup(r):
    r.create_tenant('tenant');r.create_tenant('other');r.register_plot('tenant','farm','plot');r.register_plot('other','otherfarm','plot');r.enroll_node('tenant','node','main');assert r.register_credential('node','principal')==1

def bound(variant='celsius'):
    return Binding(channels=(ChannelBinding('temp','farm','plot',hardware_inventory_ref='HW-611',measurement_type='temperature',native_unit='°C',canonical_unit=variant,method='synthetic',profile_id='profile',profile_version='1',verification_status='synthetic',telemetry=True),),resources=(ResourceBinding('pump','farm','plot',operation_evidence=True),ResourceBinding('window','farm','plot','a'),ResourceBinding('window','farm','plot','b')),heartbeat=True)


def test_nonempty_v1_extension_install_restart_and_long_exact_audit(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as lease:
        r=reg(lease);r.create_tenant('tenant');r.register_plot('tenant','before','plot')
    with ManagedSimulation(root,environment='sim') as lease:
        c=lease._conn;before=c.execute('SELECT * FROM iot_plot').fetchall();old_audit=c.execute('SELECT * FROM iot_registry_audit').fetchall();validate_schema(c)
        lease.install_registry_extension();assert validate_extension(c,required=True)
        assert c.execute('SELECT * FROM iot_plot').fetchall()==before and c.execute('SELECT * FROM iot_registry_audit').fetchall()==old_audit
        r=reg(lease); farm='é\x00"\\'+('x'*700);r.register_plot('tenant',farm,'p')
        assert c.execute('SELECT farm_key FROM iot_plot WHERE farm_key=?',(farm,)).fetchone()==(farm,)
        data=c.execute("SELECT p.payload FROM f02_registry_audit_payload p JOIN iot_registry_audit a USING(audit_id) WHERE a.action='plot_registered'").fetchall()
        assert json.loads(data[-1][0])['farm']==farm
        assert len(data[-1][0])>512
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'
    with ManagedSimulation(root,environment='sim') as m:assert validate_extension(m._conn,required=True)


@pytest.mark.parametrize('stage',['ddl:0','ddl:3','marker'])
def test_extension_install_is_atomic_and_explicit(tmp_path,stage):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        with pytest.raises(RuntimeError):m.install_registry_extension(_fail_at=stage)
        assert not validate_extension(m._conn);validate_schema(m._conn)
        m.install_registry_extension();assert validate_extension(m._conn)
        with pytest.raises(SchemaError):m.install_registry_extension()
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'


def test_lifecycle_principal_and_terminal_states(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r)
        with pytest.raises(ProvisioningError):r.transition_node('node','active')
        r.transition_credential('node',1,'active')
        with pytest.raises(ProvisioningError):r.resolve_principal('principal',1)
        r.activate_binding('node',bound());r.transition_node('node','active');assert r.resolve_principal('principal',1)=='node'
        r.transition_credential('node',1,'suspended')
        with pytest.raises(ProvisioningError):r.resolve_principal('principal',1)
        r.transition_credential('node',1,'active');r.transition_node('node','suspended')
        with pytest.raises(ProvisioningError):r.resolve_principal('principal',1)
        r.transition_node('node','active');r.transition_credential('node',1,'revoked')
        with pytest.raises(ProvisioningError):r.transition_credential('node',1,'active')
        r.transition_node('node','revoked')
        with pytest.raises(ProvisioningError):r.transition_node('node','active')
        r.transition_node('node','retired')
        with pytest.raises(ProvisioningError):r.transition_node('node','active')
        with pytest.raises(ProvisioningError):r.transition_node('missing','active')


def test_binding_revisions_metadata_and_independent_resources(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r)
        assert r.activate_binding('node',bound())==1
        c=m._conn
        assert c.execute('SELECT canonical_unit,profile_id,profile_version,hardware_inventory_ref FROM f02_registry_channel_metadata').fetchone()==('celsius','profile','1','HW-611')
        assert {x[0] for x in c.execute('SELECT resource_key FROM iot_resource_binding')}=={resource_key('farm','plot'),vent_resource_key('farm','plot','a'),vent_resource_key('farm','plot','b')}
        assert c.execute('SELECT count(*) FROM iot_resource_grant').fetchone()==(4,)
        assert r.activate_binding('node',bound('kelvin'))==2
        assert c.execute('SELECT status FROM iot_binding_revision ORDER BY binding_revision').fetchall()==[('superseded',),('active',)]
        assert c.execute('SELECT canonical_unit FROM f02_registry_channel_metadata ORDER BY binding_revision').fetchall()==[('celsius',),('kelvin',)]
        with pytest.raises(sqlite3.IntegrityError):c.execute("UPDATE f02_registry_channel_metadata SET canonical_unit='rewrite'")
        c.rollback()  # Close the test-only failed SQL transaction.
        r.transition_capability('node',2,kind='channel_grant',target='revoked',channel_id='temp')
        r.transition_capability('node',2,kind='resource',target='suspended',resource_type='window',resource_key=vent_resource_key('farm','plot','a'))
        assert c.execute("SELECT status FROM iot_resource_binding WHERE binding_revision=2 AND window_id='b'").fetchone()==('enabled',)
    with ManagedSimulation(root,environment='sim') as m:assert m._conn.execute('SELECT count(*) FROM iot_binding_revision').fetchone()==(2,)


def test_camera_scope_invalid_metadata_and_atomic_rollback(tmp_path,monkeypatch):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r);r.enroll_node('tenant','cam','camera')
        assert r.activate_binding('cam',Binding(heartbeat=True,camera_capture=True))==1
        with pytest.raises(ProvisioningError):r.activate_binding('cam',bound())
        with pytest.raises(ProvisioningError):r.activate_binding('node',Binding(camera_capture=True))
        assert r.activate_binding('node',bound())==1
        c=m._conn;before=c.execute('SELECT count(*) FROM iot_registry_audit').fetchone()
        with pytest.raises(ProvisioningError):r.activate_binding('node',Binding(channels=(ChannelBinding('x','otherfarm','plot'),)))
        with pytest.raises(ProvisioningError):r.activate_binding('node',Binding(channels=(ChannelBinding('x','farm','plot',profile_id='orphan'),)))
        with pytest.raises(ProvisioningError):r.activate_binding('node',Binding(resources=(ResourceBinding('window','farm','plot','legacy'),)))
        with pytest.raises(sqlite3.IntegrityError):r.activate_binding('node',Binding(resources=(ResourceBinding('pump','farm','plot'),ResourceBinding('pump','farm','plot'))))
        assert c.execute("SELECT binding_revision,status FROM iot_binding_revision WHERE node_id='node'").fetchall()==[(1,'active')]
        assert c.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==before
        def fail(*args):raise sqlite3.OperationalError('audit fault')
        monkeypatch.setattr(r,'_audit',fail)
        with pytest.raises(sqlite3.OperationalError):r.activate_binding('node',bound('other'))
        assert c.execute("SELECT binding_revision,status FROM iot_binding_revision WHERE node_id='node'").fetchall()==[(1,'active')]


def test_oversized_audit_rolls_back_and_thread_owner_is_enforced(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);r.create_tenant('tenant')
        with pytest.raises(sqlite3.IntegrityError):
            r._transaction('oversized',None,{'value':'x'*65537},lambda c:c.execute("INSERT INTO iot_tenant VALUES ('simulation','sim','rolledback','active')"))
        assert m._conn.execute("SELECT count(*) FROM iot_tenant WHERE tenant_id='rolledback'").fetchone()==(0,)
        errors=[]
        def worker():
            try:r.create_tenant('otherthread')
            except Exception as e:errors.append(e)
        t=threading.Thread(target=worker);t.start();t.join(5)
        assert not t.is_alive() and len(errors)==1 and isinstance(errors[0],ProvisioningError)
        r.create_tenant('ownerthread')


def test_long_unicode_nul_canonical_resource_and_audit_exact(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    prefix='é\x00"\\'
    farm=prefix+'x'*(4096-len(vent_resource_key(prefix,'p','a')))
    assert len(vent_resource_key(farm,'p','a'))==4096
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);r.create_tenant('tenant');r.register_plot('tenant',farm,'p');r.enroll_node('tenant','node','main')
        r.activate_binding('node',Binding(resources=(ResourceBinding('window',farm,'p','a'),),heartbeat=True))
        key=vent_resource_key(farm,'p','a')
        assert m._conn.execute('SELECT farm_key,resource_key FROM iot_resource_binding').fetchone()==(farm,key)
        assert m._conn.execute('SELECT resource_key FROM iot_resource_grant').fetchone()==(key,)
        audit=m._conn.execute("SELECT p.payload FROM f02_registry_audit_payload p JOIN iot_registry_audit a USING(audit_id) WHERE a.action='plot_registered'").fetchone()[0]
        assert json.loads(audit)['farm']==farm
        r.transition_capability('node',1,kind='resource',target='suspended',resource_type='window',resource_key=key)
        audit=m._conn.execute("SELECT p.payload FROM f02_registry_audit_payload p JOIN iot_registry_audit a USING(audit_id) WHERE a.action='capability_transition'").fetchone()[0]
        assert json.loads(audit)['identity'][1]==key


@pytest.mark.parametrize('channel',[
    ChannelBinding('x','farm','plot',measurement_type='invalid type'),
    ChannelBinding('x','farm','plot',native_unit='bad unit'),
    ChannelBinding('x','farm','plot',profile_version='only-version'),
    ChannelBinding('x','farm','plot',verification_status='calibrated'),
    ChannelBinding('x','farm','plot',canonical_unit='bad\x00unit'),
])
def test_invalid_channel_metadata_rolls_back(tmp_path,channel):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r)
        with pytest.raises((ProvisioningError,ValueError)):r.activate_binding('node',Binding(channels=(channel,)))
        assert m._conn.execute('SELECT count(*) FROM iot_binding_revision').fetchone()==(0,)


def test_unknown_historical_channel_metadata_is_not_invented(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        r=reg(m);setup(r);c=m._conn
        c.execute("INSERT INTO iot_binding_revision VALUES ('simulation','sim','node',1,'tenant','active','2026-01-01T00:00:00Z',NULL)")
        c.execute("INSERT INTO iot_channel VALUES ('simulation','sim','node','legacy','2026-01-01T00:00:00Z')")
        c.execute("INSERT INTO iot_channel_revision(mode,environment,node_id,binding_revision,channel_id,tenant_id,farm_key,plot_key,calibration_ref,verification_status,status) VALUES ('simulation','sim','node',1,'legacy','tenant','farm','plot','legacy-profile','unverified','enabled')")
        c.commit(); old=c.execute('SELECT * FROM iot_channel_revision').fetchall()
        m.install_registry_extension(); assert c.execute('SELECT * FROM iot_channel_revision').fetchall()==old
        assert c.execute('SELECT count(*) FROM f02_registry_channel_metadata').fetchone()==(0,)
        r.activate_binding('node',bound());assert c.execute('SELECT * FROM iot_channel_revision WHERE binding_revision=1').fetchall()==old
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'


def test_binding_version_exhaustion_no_wrap(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r)
        m._conn.execute("INSERT INTO iot_binding_revision VALUES ('simulation','sim','node',?,'tenant','active','2026-01-01T00:00:00Z',NULL)",(MAX_SAFE,));m._conn.commit()
        with pytest.raises(ProvisioningError,match='exhausted'):r.activate_binding('node',Binding())
        assert m._conn.execute('SELECT binding_revision,status FROM iot_binding_revision').fetchall()==[(MAX_SAFE,'active')]


def test_credentials_unique_principal_version_across_nodes(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r);r.enroll_node('other','node2','main')
        with pytest.raises(sqlite3.IntegrityError):r.register_credential('node2','principal')
        assert m._conn.execute("SELECT count(*) FROM iot_credential_ref WHERE node_id='node2'").fetchone()==(0,)


def test_grant_revocation_and_suspension_are_irreversible(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r);r.activate_binding('node',bound())
        pump=resource_key('farm','plot')
        r.transition_capability('node',1,kind='node_grant',target='revoked',channel_id='heartbeat_node')
        r.transition_capability('node',1,kind='resource_grant',target='revoked',resource_type='pump',resource_key=pump,channel_id='pump_resource')
        r.transition_capability('node',1,kind='channel',target='suspended',channel_id='temp')
        with pytest.raises(ProvisioningError):r.transition_capability('node',1,kind='node_grant',target='revoked',channel_id='heartbeat_node')
        with pytest.raises(ProvisioningError):r.transition_capability('node',1,kind='channel',target='enabled',channel_id='temp')
        assert m._conn.execute("SELECT status FROM iot_resource_grant WHERE grant_kind='operation_evidence_pump'").fetchone()==('active',)


def test_session_invalidation_boundary_refuses_mutation_without_b2_3(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r);r.transition_credential('node',1,'active');r.activate_binding('node',bound());r.transition_node('node','active')
        # Test-only preexisting SQL rows: this checkpoint implements no session operation.
        c=m._conn
        c.execute("INSERT INTO iot_boot VALUES ('simulation','sim','node','boot','active','2026-01-01T00:00:00Z',NULL,1)")
        c.execute("INSERT INTO iot_session VALUES ('simulation','sim','node','session','boot',1,1,'active','2026-01-01T00:00:00Z',NULL)");c.commit()
        for operation in (lambda:r.activate_binding('node',Binding()),lambda:r.transition_credential('node',1,'revoked'),lambda:r.transition_node('node','suspended')):
            with pytest.raises(ProvisioningError,match='B2.3'):operation()
        assert c.execute('SELECT state FROM iot_session').fetchall()==[('active',)]
        assert c.execute('SELECT status FROM iot_binding_revision').fetchall()==[('active',)]
        assert c.execute('SELECT status FROM iot_credential_ref').fetchall()==[('active',)]


def test_multiple_nodes_channels_and_revision_metadata_is_immutable(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r);r.register_plot('tenant','farm2','plot2');r.enroll_node('tenant','second','main')
        two=Binding(channels=(ChannelBinding('t','farm','plot',measurement_type='temperature',native_unit='°C',telemetry=True),ChannelBinding('humidity','farm2','plot2',measurement_type='humidity',native_unit='%RH',telemetry=True)))
        assert r.activate_binding('node',two)==1;assert r.activate_binding('second',two)==1
        assert m._conn.execute('SELECT count(*) FROM iot_channel_grant').fetchone()==(4,)
        with pytest.raises(sqlite3.IntegrityError):m._conn.execute("UPDATE iot_channel_revision SET measurement_type='rewritten'")
        m._conn.rollback()
        replacement=Binding(channels=(ChannelBinding('t','farm','plot',measurement_type='temperature',native_unit='K',profile_id='cal',profile_version='v2',telemetry=True),))
        assert r.activate_binding('node',replacement)==2
        assert m._conn.execute("SELECT declared_unit FROM iot_channel_revision WHERE node_id='node' AND channel_id='t' ORDER BY binding_revision").fetchall()==[('°C',),('K',)]


def test_future_extension_version_rejected():
    from iot.f02_registry_extension import DDL
    c=sqlite3.connect(':memory:')
    try:
        for sql in DDL:c.execute(sql)
        c.execute("INSERT INTO f02_registry_ext_meta VALUES ('registry_extension',1)")
        trigger=c.execute("SELECT sql FROM sqlite_schema WHERE name='f02_registry_ext_meta_no_update'").fetchone()[0]
        c.execute('DROP TRIGGER f02_registry_ext_meta_no_update');c.execute('PRAGMA ignore_check_constraints=ON')
        c.execute('UPDATE f02_registry_ext_meta SET version=2');c.execute(trigger);c.execute('PRAGMA ignore_check_constraints=OFF')
        with pytest.raises(SchemaError,match='version'):validate_extension(c,required=True)
    finally:c.close()


def test_reject_unbound_grants_and_duplicate_channel(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r);r.activate_binding('node',bound())
        before=m._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()
        with pytest.raises(ProvisioningError):r.transition_capability('node',1,kind='channel_grant',target='revoked',channel_id='unknown')
        with pytest.raises(ContractRejected):r.transition_capability('node',1,kind='resource_grant',target='revoked',resource_type='window',resource_key=vent_resource_key('farm','plot'),channel_id='window_resource')
        duplicate=Binding(channels=(ChannelBinding('dup','farm','plot'),ChannelBinding('dup','farm','plot')))
        with pytest.raises(sqlite3.IntegrityError):r.activate_binding('node',duplicate)
        assert m._conn.execute('SELECT binding_revision,status FROM iot_binding_revision').fetchall()==[(1,'active')]
        assert m._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==before


def test_unknown_missing_extension_and_physical_configuration_rejected(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with pytest.raises(TypeError):ManagedSimulation(root,environment='sim',mode='physical')
    with ManagedSimulation(root,environment='sim') as m:
        r=reg(m);setup(r)
        with pytest.raises(SchemaError,match='required'):r.activate_binding('node',bound())
        m.install_registry_extension()
        with pytest.raises(ProvisioningError):r.activate_binding('unknown',bound())
        with pytest.raises(ProvisioningError):r.resolve_principal('unregistered',1)
        assert m._conn.execute('SELECT count(*) FROM iot_binding_revision').fetchone()==(0,)


def test_failure_during_grant_insertion_rolls_back_full_revision(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r);r.activate_binding('node',bound())
        c=m._conn
        before={table:c.execute('SELECT * FROM '+table).fetchall() for table in ('iot_binding_revision','iot_channel_revision','iot_resource_binding','iot_resource_grant','iot_registry_audit','f02_registry_channel_metadata','f02_registry_audit_payload')}
        c.execute("CREATE TEMP TRIGGER synthetic_failure BEFORE INSERT ON main.iot_resource_grant WHEN NEW.grant_kind='window_resource' BEGIN SELECT RAISE(ABORT,'grant injection'); END")
        try:
            with pytest.raises(sqlite3.IntegrityError,match='grant injection'):r.activate_binding('node',bound('changed'))
            for table,rows in before.items():assert c.execute('SELECT * FROM '+table).fetchall()==rows
        finally:c.execute('DROP TRIGGER synthetic_failure')


def test_wrong_thread_cannot_close_lease_but_owner_can(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        errors=[]
        def worker():
            try:m.__exit__(None,None,None)
            except Exception as e:errors.append(e)
        t=threading.Thread(target=worker);t.start();t.join(5)
        assert not t.is_alive() and len(errors)==1 and isinstance(errors[0],ProvisioningError)
        reg(m).create_tenant('owner')
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'


def test_unknown_inventory_reference_rejected_and_synthetic_allowed(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();r=reg(m);setup(r)
        with pytest.raises(ProvisioningError):r.activate_binding('node',Binding(channels=(ChannelBinding('x','farm','plot',hardware_inventory_ref='HW-999'),)))
        assert r.activate_binding('node',Binding(channels=(ChannelBinding('x','farm','plot',hardware_inventory_ref='synthetic-replacement'),)))==1
