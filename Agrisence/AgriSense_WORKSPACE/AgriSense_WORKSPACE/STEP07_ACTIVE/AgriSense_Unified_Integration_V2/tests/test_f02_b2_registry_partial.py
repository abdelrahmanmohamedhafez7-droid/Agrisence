"""Partial B2 registry: pending synthetic identities and transactional audit."""
import sqlite3
import pytest
from iot.f02_database import ProvisioningError, create_new, reopen
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from test_f02_b2_managed_database import root_at


def registry(lease):return Registry(lease,administrator=SyntheticAdministrator())


def test_pending_identities_and_audit_survive_clean_reopen(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as lease:
        r=registry(lease);r.create_tenant('one');r.create_tenant('two')
        r.register_plot('one','farm','plot');r.register_plot('two','other','plot')
        r.enroll_node('one','node1','main',inventory_ref='planned-sensor')
        r.enroll_node('two','cam1','camera')
        assert r.register_credential('node1','synthetic-principal')==1
        assert r.register_credential('node1','synthetic-principal')==2
        assert lease._conn.execute('SELECT lifecycle FROM iot_node ORDER BY node_id').fetchall()==[('pending',),('pending',)]
        assert lease._conn.execute('SELECT status FROM iot_credential_ref').fetchall()==[('pending',),('pending',)]
        assert lease._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==(8,)
    assert reopen(root,environment='sim')==root/'f02-simulation.sqlite3'
    with ManagedSimulation(root,environment='sim') as lease:
        assert lease._conn.execute('SELECT count(*) FROM iot_node').fetchone()==(2,)
        assert lease._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==(8,)


def test_cross_tenant_scope_duplicate_and_untrusted_admin_fail(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as lease:
        with pytest.raises(ProvisioningError):SyntheticAdministrator(actor_ref='untrusted')
        with pytest.raises(ProvisioningError):Registry(lease,administrator=object())
        r=registry(lease);r.create_tenant('one');r.create_tenant('two');r.register_plot('one','farm','plot')
        with pytest.raises(sqlite3.IntegrityError):r.register_plot('two','farm','plot')
        with pytest.raises(ProvisioningError):r.register_plot('one',' Farm ','plot')
        with pytest.raises(ProvisioningError):r.enroll_node('missing','node','main')
        r.enroll_node('one','node','main')
        with pytest.raises(sqlite3.IntegrityError):r.enroll_node('two','node','camera')
        assert lease._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==(4,)


def test_audit_failure_rolls_back_registry_mutation(tmp_path,monkeypatch):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as lease:
        r=registry(lease);r.create_tenant('one')
        def fail(*args):raise sqlite3.OperationalError('synthetic audit failure')
        monkeypatch.setattr(r,'_audit',fail)
        with pytest.raises(sqlite3.OperationalError):r.enroll_node('one','node','main')
        assert lease._conn.execute('SELECT count(*) FROM iot_node').fetchone()==(0,)
        assert lease._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==(1,)


def test_registry_requires_live_lease(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as lease:r=registry(lease)
    with pytest.raises(ProvisioningError):r.create_tenant('later')


def test_credential_exhaustion_does_not_wrap_or_audit(tmp_path):
    from iot.f02_schema import MAX_SAFE
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as lease:
        r=registry(lease);r.create_tenant('t');r.enroll_node('t','n','main')
        # Test-only seed of the upper boundary, not a public allocation method.
        lease._conn.execute("INSERT INTO iot_credential_ref(mode,environment,node_id,credential_version,principal_ref,status,created_at_utc) VALUES ('simulation','sim','n',?,'last','pending','2026-01-01T00:00:00Z')",(MAX_SAFE,));lease._conn.commit()
        with pytest.raises(ProvisioningError,match='exhausted'):r.register_credential('n','next')
        assert lease._conn.execute('SELECT credential_version FROM iot_credential_ref').fetchall()==[(MAX_SAFE,)]
        assert lease._conn.execute('SELECT count(*) FROM iot_registry_audit').fetchone()==(2,)
