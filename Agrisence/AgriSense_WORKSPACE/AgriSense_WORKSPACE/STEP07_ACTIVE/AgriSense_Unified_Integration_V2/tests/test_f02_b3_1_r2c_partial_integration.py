"""R2-C partial current VPD integration and two reviewer corrections.

The simulation harness is trusted; outputs are read-time evidence, not tokens.
"""
import copy
import json
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
from pathlib import Path
from types import MappingProxyType

import pytest
from iot import sensor_math_reference as m
from iot.f02_database import ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator
from iot.sensor_profile_catalog import (CurrentSourceBinding, ProfileAuthority,
    _execute_reference_policy, _profile, canonical_digest)
from test_f02_b3_1_r1_math import T, source, result
from test_f02_b3_1_r2a_authority import PINS, PRINCIPAL, package, sessions, synthetic_registry_clock
from test_f02_b3_1_r2b_partial_dispatch import V3
from test_f02_b3_1_r2b_closure import V4, NOW, provision_v4

V5=('f02-b3-1-r2c-authority-v5.json','fa636b810a08d61915f27476cbea2c4f5cef2aeaec9daa19faf371551501b136')
ROOT=Path('config/sensor_reference_profiles')

def authority():return ProfileAuthority.from_packaged_history(PINS+(V3,V4,V5))
def binding(a,role,channel):
    p=a.historical_profile(channel,'2' if channel=='bme280-air_temperature-f' else '1')
    return CurrentSourceBinding(role,PRINCIPAL,'v4','n',4,channel,p.id,p.version,p.digest)
def config(a):
    return (binding(a,'temperature','bme280-air_temperature-f'),binding(a,'humidity','bme280-relative_humidity-percent'))
def execute(a,s,roles=None,values=None,formula='fao56_instantaneous_air_vpd',**kw):
    p=a.historical_profile('r2c-sim-farm-plot-'+formula,'1')
    args=dict(tenant='t',farm='farm',plot='plot',now=T,policy_id=p.id,policy_version=p.version,policy_digest=p.digest,role_bindings=config(a) if roles is None else roles,readings=values if values is not None else {'temperature':(68,'good'),'humidity':(60,'good')})
    args.update(kw);return a.execute_current_vpd(s,**args)

@pytest.mark.parametrize('formula,expected',[('fao56_instantaneous_air_vpd',.935313),('rule3_air_vpd_diagnostic',.933376)])
def test_current_multi_source_transaction_and_envelope(tmp_path,formula,expected):
    root=provision_v4(tmp_path);a=authority()
    with ManagedSimulation(root,environment='sim',require_b23=True) as lease:
        before=tuple(lease._conn.iterdump());out=execute(a,sessions(lease),formula=formula)
        assert tuple(lease._conn.iterdump())==before
        assert out.calculation.value==pytest.approx(expected,rel=1e-5)
        assert out.calculation.inputs==tuple(r.inputs[0] for r in out.source_results)
        assert out.roles==('temperature','humidity') and len(out.sources)==2 and all(x.session_id=='v4' and x.boot_id=='boot' and x.credential_version==1 for x in out.sources)
        assert out.approval_document_sha256==V5[1] and out.model_eligible is False
        assert out.calculation.transformations[-1].profile.digest==a.historical_profile('r2c-sim-farm-plot-'+formula,'1').digest
        with pytest.raises(FrozenInstanceError):out.deployment_mode='production'
    with ManagedSimulation(root,environment='sim',require_b23=True) as lease:
        assert execute(a,sessions(lease),formula=formula).calculation.value==pytest.approx(expected,rel=1e-5)

@pytest.mark.parametrize('mutation',['swap','wrong_channel','wrong_digest','wrong_tenant','wrong_plot','bad_quality','bad_policy','bad_readings'])
def test_current_integration_rejects_substitution(tmp_path,mutation):
    root=provision_v4(tmp_path);a=authority();roles=config(a);kwargs={}
    if mutation=='swap':roles=(replace(roles[0],role='humidity'),replace(roles[1],role='temperature'))
    elif mutation=='wrong_channel':roles=(replace(roles[0],channel='bme280-pressure-pa'),roles[1])
    elif mutation=='wrong_digest':roles=(replace(roles[0],profile_digest='0'*64),roles[1])
    elif mutation=='wrong_tenant':kwargs['tenant']='other'
    elif mutation=='wrong_plot':kwargs['plot']='other'
    elif mutation=='bad_quality':kwargs['values']={'temperature':(68,'stale'),'humidity':(60,'good')}
    elif mutation=='bad_policy':kwargs['policy_digest']='0'*64
    else:kwargs['values']={'temperature':m.source_result(source('air_temperature',20,'°C')),'humidity':(60,'good')}
    with ManagedSimulation(root,environment='sim') as lease:
        before=tuple(lease._conn.iterdump())
        with pytest.raises((m.MeasurementRejected,ProvisioningError)):execute(a,sessions(lease),roles,**kwargs)
        assert tuple(lease._conn.iterdump())==before and not lease._conn.in_transaction

def test_current_revocation_prevents_reuse(tmp_path):
    root=provision_v4(tmp_path);a=authority()
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease);old=execute(a,s)
        s.revoke_session(PRINCIPAL,'v4')
        with pytest.raises((m.MeasurementRejected,ProvisioningError)):execute(a,s)
        assert old.calculation.value==pytest.approx(.935313,rel=1e-5) # evidence, not renewed authority

@pytest.mark.parametrize('formula,wrong',[
    ('linear_calibration',{'input':source('air_temperature',20,'°C')}),
    ('lux_ppfd_estimate',{'input':source('illuminance',100,'lux')}),
    ('fao56_instantaneous_air_vpd',{'temperature':source('air_temperature',20,'°C'),'humidity':result('relative_humidity',60,'%RH')}),
    ('dli_civil_day_trapezoid',{'samples':[(T,source('ppfd',100,'µmol/m²/s')),(T+timedelta(hours=1),source('ppfd',100,'µmol/m²/s',time=T+timedelta(hours=1)))],'local_date':T.date()}),
    ('independent_float_switches',{'low':m.MeasurementResult('float_switch',None,'boolean','decoded','unsupported',(source('float_switch',True,'boolean'),),(),reason='no'),'high':source('float_switch',True,'boolean',channel='high')})])
def test_rc01_rejects_wrong_record_classes(formula,wrong):
    a=authority();p=a.historical_profile('r2bc-'+formula,'1')
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,'1',digest=p.digest,now=NOW,**wrong)

def test_rc02_loader_and_execution_domain(tmp_path,monkeypatch):
    docs=[json.loads((ROOT/f).read_text()) for f,_ in PINS+(V3,V4)]
    p=next(x for x in docs[-1]['profiles'] if x['id']=='r2bc-dli_civil_day_trapezoid')
    p['parameters']['min_coverage']['value']=0;p['digest']=canonical_digest(p)
    with pytest.raises(m.MeasurementRejected,match='DLI policy'):ProfileAuthority.from_packaged_history(package(tmp_path,monkeypatch,docs))
    # Defense in depth: even a manually constructed policy cannot execute at zero.
    original=json.loads((ROOT/V4[0]).read_text())
    valid=_profile(next(x for x in original['profiles'] if x['id']=='r2bc-dli_civil_day_trapezoid'))
    params=dict(valid.parameters);params['min_coverage']=MappingProxyType({'value':0,'unit':'fraction'})
    invalid=replace(valid,parameters=MappingProxyType(params))
    from test_f02_b3_1_r1_math import P
    samples=[]
    for i in range(2):
        at=T+timedelta(hours=i);s=replace(source('ppfd',100,'µmol/m²/s',sensor='PAR',method='ppfd_meter',time=at),profile=P)
        samples.append((at,m.source_result(s)))
    with pytest.raises(m.MeasurementRejected,match='invalid integration options'):_execute_reference_policy(invalid,{'samples':samples,'local_date':T.date()},NOW)
