import copy
import hashlib
import json
import threading
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from pathlib import Path
import pytest

from iot.f02_database import ProvisioningError, create_new
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, ChannelBinding, Registry, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal
from iot.sensor_math_reference import MeasurementRejected
from iot.sensor_profile_catalog import ProfileAuthority, canonical_digest
import iot.sensor_profile_catalog as catalog
from test_f02_b2_managed_database import root_at

ROOT=Path('config/sensor_reference_profiles')
FILES=('f02-b3-1-r2a-authority-v1.json','f02-b3-1-r2a-authority-v2.json')
# Literal pins are trusted harness configuration, not device data.
PINS=((FILES[0],'747f19c30e75f53481e0c392797bb9ed0cf6ce2f217c611ea089889390d93ebf'),(FILES[1],'1ae7a7ef0df5d7f791473e40e996ba130a55d11ae6499e15623b91ed75a00b82'))
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
@pytest.fixture(autouse=True)
def synthetic_registry_clock(monkeypatch):
    # R2-B requires trusted fixture time, not an unrelated historical timestamp.
    import iot.f02_registry as registry_module
    import iot.f02_sessions as sessions_module
    monkeypatch.setattr(registry_module, '_now', lambda: NOW.isoformat().replace('+00:00','Z'))
    monkeypatch.setattr(sessions_module, '_now', lambda: NOW.isoformat().replace('+00:00','Z'))

PID='bme280-air_temperature-f'
PRINCIPAL=SyntheticPrincipal('sim','principal',1)
ARGS=dict(tenant='t',farm='farm',plot='plot',node='n',binding_revision=1,channel='temp',now=NOW)

def auth(n=1):return ProfileAuthority.from_packaged_history(PINS[:n])
def channel(version='1',**kw):
    d=dict(channel_id='temp',farm='farm',plot='plot',hardware_inventory_ref='synthetic-BME280-1',measurement_type='air_temperature',native_unit='°F',canonical_unit='°C',method='driver_compensated',profile_id=PID,profile_version=version,verification_status='synthetic',telemetry=True);d.update(kw);return ChannelBinding(**d)
def setup(tmp_path,ch=None):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        m.install_registry_extension();m.install_b23_boundary()
        r=Registry(m,administrator=SyntheticAdministrator());r.create_tenant('t');r.register_plot('t','farm','plot');r.enroll_node('t','n','main');r.register_credential('n','principal');r.transition_credential('n',1,'active');r.activate_binding('n',Binding(channels=(ch or channel(),)));r.transition_node('n','active')
        Sessions(r).start_boot(PRINCIPAL,'boot','session',authorization=SyntheticAdministrator())
    return root

def sessions(m):return Sessions(Registry(m,administrator=SyntheticAdministrator()))
def resolve(a,s,**kw):return a.resolve_registry(s,PRINCIPAL,'session',**dict(ARGS,**kw))

def test_vertical_slice_read_only_and_restart(tmp_path):
    root=setup(tmp_path);a=auth()
    with ManagedSimulation(root,environment='sim',require_b23=True) as m:
        s=sessions(m);before=tuple(m._conn.iterdump());snapshot,r=a.bme280_temperature(s,PRINCIPAL,'session',**ARGS,observed_at=NOW,value=68,quality='good')
        assert tuple(m._conn.iterdump())==before and r.value==pytest.approx(20) and r.unit=='°C' and r.model_eligible is False
        assert r.inputs[0].value==68 and r.inputs[0].quality=='good' and r.inputs[0].profile.digest==snapshot.profile.digest
        assert r.inputs[0].profile.version=='1' and snapshot.configured_input_stage=='decoded' and snapshot.registry_verification_status=='synthetic'
        assert [t.identity for t in r.transformations]==['bme280_driver_compensated_input','exact_units']
        with pytest.raises(FrozenInstanceError):snapshot.node='other'
        with pytest.raises(TypeError):a._bindings[next(iter(a._bindings))]={}
    with ManagedSimulation(root,environment='sim',require_b23=True) as m:
        assert resolve(a,sessions(m)).profile.digest==snapshot.profile.digest

@pytest.mark.parametrize('kwargs',[{'tenant':'other'},{'farm':'other'},{'plot':'other'},{'node':'other'},{'channel':'other'},{'binding_revision':2},{'now':datetime(2101,1,1,tzinfo=timezone.utc)},{'now':datetime(2019,1,1,tzinfo=timezone.utc)}])
def test_wrong_scope_or_time(tmp_path,kwargs):
    root=setup(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        with pytest.raises((ProvisioningError,MeasurementRejected,ValueError)):resolve(auth(),sessions(m),**kwargs)

@pytest.mark.parametrize('mutation',[{'hardware_inventory_ref':'synthetic-other'},{'measurement_type':'pressure'},{'method':'other'},{'native_unit':'°C'},{'canonical_unit':'K'},{'profile_id':'other'},{'profile_version':'2'},{'verification_status':'unverified'}])
def test_registry_metadata_must_match(tmp_path,mutation):
    root=setup(tmp_path,channel(**mutation))
    with ManagedSimulation(root,environment='sim') as m:
        with pytest.raises((ProvisioningError,MeasurementRejected)):resolve(auth(),sessions(m))

@pytest.mark.parametrize('mutation',['node_suspend','node_revoke','channel_suspend','grant_revoke','binding_revoke','binding_supersede'])
def test_authority_transitions_fail_closed(tmp_path,mutation):
    root=setup(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());s=Sessions(r)
        if mutation=='node_suspend':r.transition_node('n','suspended')
        elif mutation=='node_revoke':r.transition_node('n','revoked')
        elif mutation=='channel_suspend':r.transition_capability('n',1,kind='channel',target='suspended',channel_id='temp')
        elif mutation=='grant_revoke':r.transition_capability('n',1,kind='channel_grant',target='revoked',channel_id='temp')
        elif mutation=='binding_revoke':r.revoke_binding('n')
        else:r.activate_binding('n',Binding(channels=(channel('2'),)))
        # Invalidation is itself decisive; reconnect where possible to also test
        # channel/grant and revision checks independently of the old session.
        if mutation in ('channel_suspend','grant_revoke','binding_supersede'):
            s.reconnect(PRINCIPAL,'boot','new')
            with pytest.raises((ProvisioningError,MeasurementRejected)):auth().resolve_registry(s,PRINCIPAL,'new',**ARGS)
        with pytest.raises((ProvisioningError,MeasurementRejected)):resolve(auth(),s)

def test_version_replacement_and_retirement(tmp_path):
    root=setup(tmp_path);v1=auth();v2=auth(2)
    assert v1.historical_state(PID,'1')=='active' and v2.historical_state(PID,'1')=='retired'
    assert v2.historical_profile(PID,'1').digest==v1.historical_profile(PID,'1').digest
    assert v2.historical_profile(PID,'1').digest!=v2.historical_profile(PID,'2').digest
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());s=Sessions(r)
        assert resolve(v1,s).profile.version=='1'
        with pytest.raises(MeasurementRejected):resolve(v2,s) # v1 retired in current config
        assert r.activate_binding('n',Binding(channels=(channel('2'),)))==2
        s.reconnect(PRINCIPAL,'boot','new')
        before=tuple(m._conn.iterdump())
        snap,result=v2.bme280_temperature(s,PRINCIPAL,'new',**dict(ARGS,binding_revision=2),observed_at=NOW,value=68,quality='ok')
        assert result.value==20 and result.inputs[0].profile.digest==snap.profile.digest and snap.profile.version=='2'
        with pytest.raises((ProvisioningError,MeasurementRejected)):v2.resolve_registry(s,PRINCIPAL,'new',**ARGS)
        with pytest.raises(MeasurementRejected):v1.resolve_registry(s,PRINCIPAL,'new',**dict(ARGS,binding_revision=2))
        assert m._conn.execute("SELECT binding_revision,status FROM iot_binding_revision ORDER BY binding_revision").fetchall()==[(1,'superseded'),(2,'active')]
        assert tuple(m._conn.iterdump())==before
    with ManagedSimulation(root,environment='sim',require_b23=True) as m:
        assert v2.resolve_registry(sessions(m),PRINCIPAL,'new',**dict(ARGS,binding_revision=2)).profile.version=='2'

def test_device_override_and_wrong_principal_and_constructed_binding(tmp_path):
    root=setup(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        s=sessions(m);a=auth()
        with pytest.raises(TypeError):a.resolve_registry(s,PRINCIPAL,'session',profile_id=PID,**ARGS)
        with pytest.raises(ProvisioningError):a.resolve_registry(s,SyntheticPrincipal('other','principal',1),'session',**ARGS)
        with pytest.raises(ProvisioningError):a.resolve_registry(s,SyntheticPrincipal('sim','other',1),'session',**ARGS)
        with pytest.raises(ProvisioningError):a.resolve_registry(channel(),PRINCIPAL,'session',**ARGS)
        with pytest.raises(MeasurementRejected):a.bme280_temperature(s,PRINCIPAL,'session',**ARGS,observed_at=NOW,value=68,quality='stale')

def test_lease_owner_liveness_and_transaction(tmp_path):
    root=setup(tmp_path);a=auth()
    with ManagedSimulation(root,environment='sim') as m:
        s=sessions(m); errors=[]
        def wrong_thread():
            try:resolve(a,s)
            except Exception as e:errors.append(e)
        t=threading.Thread(target=wrong_thread);t.start();t.join();assert len(errors)==1 and isinstance(errors[0],ProvisioningError)
        m._uncertain=True
        with pytest.raises(ProvisioningError):resolve(a,s)
        m._uncertain=False
        m._conn.execute('BEGIN')
        with pytest.raises(ProvisioningError):resolve(a,s)
        m._rollback()
    with pytest.raises(ProvisioningError):resolve(a,s)

def package(tmp_path,monkeypatch,docs):
    fake=tmp_path/'files';(fake/'iot').mkdir(parents=True);dest=fake/'config'/'sensor_reference_profiles';dest.mkdir(parents=True)
    monkeypatch.setattr(catalog,'__file__',str(fake/'iot'/'sensor_profile_catalog.py'))
    pins=[];previous=None
    for i,doc in enumerate(docs,1):
        doc=copy.deepcopy(doc);doc['previous_document_sha256']=previous
        data=(json.dumps(doc,ensure_ascii=False)+'\n').encode();name=f'v{i}.json';(dest/name).write_bytes(data)
        previous=hashlib.sha256(data).hexdigest();pins.append((name,previous))
    return tuple(pins)

def docs():return [json.loads((ROOT/f).read_text()) for f in FILES]

@pytest.mark.parametrize('mutation',['model','stage','digest','duplicate','physical','history_rewrite','history_remove','retired_reactivate','ambiguous_inventory','binding_rewrite','corrupt_profile_digest','retired_selection'])
def test_reject_inconsistent_configuration(tmp_path,monkeypatch,mutation):
    d=docs()
    if mutation=='model':d[0]['bindings'][0]['sensor_model']='other'
    elif mutation=='stage':d[0]['bindings'][0]['input_stage']='raw'
    elif mutation=='digest':d[0]['bindings'][0]['profile_digest']='0'*64
    elif mutation=='duplicate':d[0]['bindings'].append(copy.deepcopy(d[0]['bindings'][0]))
    elif mutation=='corrupt_profile_digest':d[0]['profiles'][0]['digest']='0'*64
    elif mutation=='retired_selection':d[1]['bindings'].append(copy.deepcopy(d[0]['bindings'][0]))
    elif mutation=='physical':
        p=d[0]['profiles'][0];p['verification_status']='physical_calibration';p['commissioning_status']='physically_commissioned';p['calibration_evidence']='untrusted';p['digest']=canonical_digest(p)
    elif mutation=='history_rewrite':
        p=d[1]['profiles'][0];p['uncertainty']='rewritten';p['digest']=canonical_digest(p)
    elif mutation=='history_remove':d[1]['profiles'].pop(0);d[1]['profile_states'].pop(0)
    elif mutation=='ambiguous_inventory':
        b=copy.deepcopy(d[0]['bindings'][0]);b['hardware_inventory_ref']='synthetic-other';d[0]['bindings'].append(b)
    elif mutation=='binding_rewrite':
        b=copy.deepcopy(d[0]['bindings'][0]);b['hardware_inventory_ref']='synthetic-other';d[1]['bindings'].append(b);d[1]['profile_states'][0]['state']='active'
    else:
        old=copy.deepcopy(d[1]);old['revision']=3;old['profile_states'][0]['state']='active';d.append(old)
    pins=package(tmp_path,monkeypatch,d)
    with pytest.raises(MeasurementRejected):ProfileAuthority.from_packaged_history(pins)

def test_document_pin_and_history_cannot_be_skipped(tmp_path,monkeypatch):
    pins=package(tmp_path,monkeypatch,docs())
    with pytest.raises(MeasurementRejected):ProfileAuthority.from_packaged_history(((pins[0][0],'0'*64),))
    with pytest.raises(MeasurementRejected):ProfileAuthority.from_packaged_history((pins[1],))

def test_historical_missing_extension_metadata_is_not_authority(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());r.create_tenant('t');r.register_plot('t','farm','plot');r.enroll_node('t','n','main');r.register_credential('n','principal');r.transition_credential('n',1,'active')
        c=m._conn
        c.execute("INSERT INTO iot_binding_revision VALUES ('simulation','sim','n',1,'t','active','2026-01-01T00:00:00Z',NULL)")
        c.execute("INSERT INTO iot_channel VALUES ('simulation','sim','n','temp','2026-01-01T00:00:00Z')")
        c.execute("INSERT INTO iot_channel_revision VALUES ('simulation','sim','n',1,'temp','t','farm','plot','air_temperature','°F','driver_compensated',?,'synthetic','enabled')",(PID,))
        c.execute("INSERT INTO iot_channel_grant VALUES ('simulation','sim','n',1,'temp','telemetry_channel','active')");c.commit()
    with ManagedSimulation(root,environment='sim') as m:
        m.install_b23_from_verified_v1();r=Registry(m,administrator=SyntheticAdministrator());r.transition_node('n','active');s=Sessions(r)
        s.start_boot(PRINCIPAL,'boot','session',authorization=SyntheticAdministrator())
        assert m._conn.execute('SELECT count(*) FROM f02_registry_channel_metadata').fetchone()==(0,)
        before=tuple(m._conn.iterdump())
        with pytest.raises((ProvisioningError,MeasurementRejected)):resolve(auth(),s)
        assert tuple(m._conn.iterdump())==before

def test_closed_connection_rejected(tmp_path):
    root=setup(tmp_path);m=ManagedSimulation(root,environment='sim');m.__enter__();s=sessions(m)
    m._conn.close()
    with pytest.raises(ProvisioningError,match='closed'):resolve(auth(),s)
    with pytest.raises(ProvisioningError,match='uncertain'):m.__exit__(None,None,None)

@pytest.mark.parametrize('table,column,where',[('iot_deployment','status',"environment='sim'"),('iot_tenant','status',"tenant_id='t'"),('iot_plot','status',"farm_key='farm'"),('iot_node','lifecycle',"node_id='n'")])
def test_inactive_database_entities_reject(tmp_path,table,column,where):
    root=setup(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        s=sessions(m);c=m._conn
        # Test-only isolated corruption; restore before clean shutdown.
        c.execute(f"UPDATE {table} SET {column}='suspended' WHERE {where}");c.commit()
        with pytest.raises((ProvisioningError,MeasurementRejected)):resolve(auth(),s)
        c.execute(f"UPDATE {table} SET {column}='active' WHERE {where}");c.commit()

def test_missing_boundary_and_profile_override(tmp_path):
    root=root_at(tmp_path);create_new(root,environment='sim')
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator())
        with pytest.raises(Exception):Sessions(r)
    with pytest.raises((ProvisioningError,MeasurementRejected)):ProfileAuthority()

def test_same_profile_duplicate_and_corrupt_digest(tmp_path,monkeypatch):
    d=docs();d[0]['profiles'].append(copy.deepcopy(d[0]['profiles'][0]))
    with pytest.raises(MeasurementRejected):ProfileAuthority.from_packaged_history(package(tmp_path,monkeypatch,d))

def test_reading_range_quality_and_snapshot_facts(tmp_path):
    root=setup(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        s=sessions(m);a=auth();snap,result=a.bme280_temperature(s,PRINCIPAL,'session',**ARGS,observed_at=NOW,value=68,quality='ok')
        assert (snap.registry_calibration_ref,snap.registry_profile_id,snap.registry_profile_version)==(PID,PID,'1')
        assert snap.configured_profile_digest==snap.profile.digest and snap.node_role=='main' and snap.telemetry_grant_status=='active'
        for value,quality in [(300,'ok'),(68,'unknown'),(float('nan'),'ok')]:
            with pytest.raises(MeasurementRejected):a.bme280_temperature(s,PRINCIPAL,'session',**ARGS,observed_at=NOW,value=value,quality=quality)
