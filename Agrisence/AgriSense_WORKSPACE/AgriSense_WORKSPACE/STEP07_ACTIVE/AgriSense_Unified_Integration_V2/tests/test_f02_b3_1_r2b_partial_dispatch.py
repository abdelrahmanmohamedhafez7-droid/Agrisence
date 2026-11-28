"""Offline arithmetic dispatch tests, not evidence of registry authorization."""
import copy
from dataclasses import replace
from datetime import timedelta, timezone
import pytest
import iot.sensor_math_reference as m
from iot.sensor_profile_catalog import (offline_single_source as single, offline_multi_source as multi,
    offline_time_series as series, offline_reference_fit as fit, ProfileAuthority, canonical_digest)
from test_f02_b3_1_r1_math import T, P, P2, source, result, pair, ppfd_series
from test_f02_b3_1_r2a_authority import docs, package


def test_exact_and_bme_and_modbus_dispatch():
    s=source('air_temperature',68,'°F')
    compensated=single('bme280_driver_compensated_input','1',s)
    out=single('exact_units','1',compensated,target_unit='°C')
    assert out.value==20 and out.inputs==(s,) and out.model_eligible is False
    spec=m.RegisterSpec('synthetic-register',16,True,'big','big',.1,0,'°C/count','°C',-1000,1000,-100,100,'soil_temperature','°C','synthetic-ZTS','modbus',P)
    raw=source('soil_temperature',(65526,),'register',stage='raw',sensor='synthetic-ZTS',method='modbus')
    decoded=single('modbus_affine','1',raw,spec=spec)
    assert decoded.value==-1 and decoded.transformations[-1].profile==P and decoded.inputs==(raw,)
    with pytest.raises(m.MeasurementRejected):single('exact_units','1',out,target_unit='°C')
    with pytest.raises(m.MeasurementRejected):single('modbus_affine','1',s,spec=spec)

@pytest.mark.parametrize('mode,expected',[('high',100),('high2',50),('low',100)])
def test_bh_and_light_dispatch(mode,expected):
    raw=source('illuminance',120,'count',stage='raw',sensor='BH1750FVI',method='raw_register')
    lux=single('bh1750_counts','1',raw,mode=mode,mtreg=69,profile=P)
    assert lux.value==pytest.approx(expected) and lux.inputs==(raw,)
    ppfd=m.LightEstimateSpec(P2,'ppfd',.02,'µmol/m²/s/lux',0,1000,'synthetic spectrum','experimental')
    irr=m.LightEstimateSpec(P2,'irradiance',100,'lm/W',0,1000,'synthetic spectrum','experimental')
    assert single('lux_ppfd_estimate','1',lux,spec=ppfd).value==pytest.approx(expected*.02)
    assert single('lux_irradiance_estimate','1',lux,spec=irr).value==pytest.approx(expected/100)
    with pytest.raises(m.MeasurementRejected):single('lux_ppfd_estimate','1',lux,spec=irr)
    saturated=single('bh1750_counts','1',replace(raw,value=65535),mode=mode,mtreg=69,profile=P)
    assert saturated.status=='unsupported' and saturated.value is None

def test_linear_and_reference_fit_dispatch():
    inp=result('air_temperature',20,'°C');c=m.LinearCalibration(P,'air_temperature','°C','°C',2,1,'°C/°C','°C',0,100,'synthetic','synthetic reference')
    out=single('linear_calibration','1',inp,spec=c);assert out.value==41 and out.transformations[-1].profile==P
    points=tuple(m.CalibrationPoint(source('air_temperature',x,'°C',channel='probe',time=T+timedelta(seconds=i)),source('air_temperature',2*x+1,'°C',node='ref',channel='r',time=T+timedelta(seconds=i))) for i,x in enumerate((1,2,3)))
    f=fit('referenced_linear_fit','1',points=points,profile=P,instrument_reference='synthetic',max_pair_skew_seconds=0)
    assert f.fit.slope==pytest.approx(2) and f.fit.rmse==pytest.approx(0) and f.points==points

def test_vpd_and_dli_dispatch():
    t=result('air_temperature',20,'°C',channel='t');h=result('relative_humidity',60,'%RH',channel='h')
    a=multi('fao56_instantaneous_air_vpd','1',temperature=t,humidity=h,policy=pair())
    b=multi('rule3_air_vpd_diagnostic','1',temperature=t,humidity=h,policy=pair())
    assert a.value==pytest.approx(.935313,rel=1e-5) and b.value==pytest.approx(.933376,rel=1e-5) and a.inputs==t.inputs+h.inputs
    data=series('dli_civil_day_trapezoid','1',samples=ppfd_series(T,24),local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600,min_coverage=.9)
    assert data.result.value==pytest.approx(8.64) and data.complete and data.coverage==1
    partial=series('dli_civil_day_trapezoid','1',samples=ppfd_series(T,2,step=2),local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600,min_coverage=.9)
    assert partial.coverage==0 and not partial.complete

def test_mq_dispatch_circuit_and_experimental_gas():
    voltage=result('voltage',2.5,'V',sensor='MQ135',method='adc_calibrated')
    ctx=m.DividerContext('sensor_series_load_to_ground',source('voltage',5,'V',channel='supply',sensor='circuit',method='reference'),source('resistance',10000,'ohm',channel='load',sensor='circuit',method='reference'),3.3,'synthetic adc',1,.5,'synthetic circuit')
    resistance=multi('mq135_load_divider','1',voltage=voltage,context=ctx);assert resistance.value==10000
    gas=m.GasFit(P,'ammonia',10000,-.5,1,.5,2,1,1000,0,40,0,100,'synthetic fit','experimental')
    t=result('air_temperature',20,'°C',channel='t');h=result('relative_humidity',50,'%RH',channel='h')
    out=multi('mq135_gas_log_fit','1',resistance=resistance,temperature=t,humidity=h,fit=gas,policy=pair())
    assert out.value==pytest.approx(100) and out.model_eligible is False and len(out.inputs)==5

def test_counter_volume_flow_and_fit_dispatch():
    prev=source('flow_pulses',98,'count',sensor='YF-unverified',method='counter',time=T)
    cur=replace(prev,value=2,observed_at=T+timedelta(seconds=60))
    pulses=multi('same_boot_counter_delta','1',previous=m.CounterObservation(prev,'boot'),current=m.CounterObservation(cur,'boot'),modulus=100,classification='confirmed_single_wrap',classification_evidence='synthetic')
    assert pulses.value==4
    cal=m.FlowCalibration(P,200,0,1000,'synthetic','synthetic')
    kw=dict(pulses=pulses,interval_start=T,interval_end=cur.observed_at,boot_id='boot',calibration=cal)
    assert multi('pulse_volume','1',**kw).value==20
    assert multi('pulse_flow','1',**kw).value==20
    a=source('flow_pulses',100,'count',sensor='YF',channel='pulse',method='reference_run')
    b=source('water_volume',500,'mL',sensor='reference',node='lab',channel='volume',method='graduated_reference')
    run=m.FlowCalibrationRun('synthetic','sim','greenhouse','node','pulse','lab','volume',T-timedelta(seconds=1),T+timedelta(seconds=1),1)
    f=fit('referenced_flow_fit','1',pulse_reference=a,volume_reference=b,profile=P,reference_instrument='beaker',run=run)
    assert f.pulses_per_litre==200 and f.pulse_reference is a and f.volume_reference is b

def test_independent_switch_dispatch_uncommissioned():
    lo=source('float_switch',True,'boolean',channel='low',sensor='float',method='switch')
    hi=source('float_switch',False,'boolean',channel='high',sensor='float',method='switch')
    cfg=m.SwitchConfiguration(True,True,False,'greenhouse',5,'synthetic')
    out=multi('independent_float_switches','1',low=lo,high=hi,configuration=cfg)
    assert out.value=='uncommissioned' and out.model_eligible is False
    assert multi('independent_float_switches','1',low=lo,high=hi,configuration=replace(cfg,commissioned=True)).value=='between_levels'

@pytest.mark.parametrize('bad',['2','0','',None])
def test_unknown_formula_versions_fail(bad):
    s=result('air_temperature',20,'°C')
    with pytest.raises(m.MeasurementRejected):single('exact_units',bad,s,target_unit='K')

def test_closed_argument_schemas_and_coefficient_validation():
    s=result('air_temperature',20,'°C')
    for f,kw in [('exact_units',{}),('exact_units',dict(target_unit='K',extra=1)),('eval',dict(target_unit='K'))]:
        with pytest.raises(m.MeasurementRejected):single(f,'1',s,**kw)
    with pytest.raises(m.MeasurementRejected):multi('fao56_instantaneous_air_vpd','1',temperature=s)
    with pytest.raises(m.MeasurementRejected):m.LinearCalibration(P,'air_temperature','°C','°C',1,0,'wrong','°C',0,100,'synthetic','ref')
    with pytest.raises(m.MeasurementRejected):m.LightEstimateSpec(P,'ppfd',.02,'wrong',0,100,'spectrum','experimental')

@pytest.mark.parametrize('field,value',[('tenant','other'),('farm','other'),('plot','other'),('hardware_inventory_ref','synthetic-other'),('profile_version','2')])
def test_pa02_registry_channel_identity_not_scope_identity(tmp_path,monkeypatch,field,value):
    d=docs();d[1]['profile_states'][0]['state']='active'
    b=copy.deepcopy(d[0]['bindings'][0]);b[field]=value
    if field=='profile_version':b['profile_digest']=d[1]['profiles'][1]['digest']
    d[1]['bindings'].append(b)
    with pytest.raises(m.MeasurementRejected,match='binding history rewritten'):ProfileAuthority.from_packaged_history(package(tmp_path,monkeypatch,d))

from test_f02_b3_1_r2a_authority import (synthetic_registry_clock, setup, sessions, PINS, PRINCIPAL, NOW, ARGS, channel)
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator, Binding, ChannelBinding
from pathlib import Path
import json

V3=('f02-b3-1-r2b-authority-v3.json','ab28652fb8bdf8888fd84114a1d36e018a41e4e17d7ebedea750d5a28c0b2688')
def registry_fixture(tmp_path):
    root=setup(tmp_path);v3=json.loads((Path('config/sensor_reference_profiles')/V3[0]).read_text())
    bindings=[b for b in v3['bindings'] if b['binding_revision']==3]
    profiles={(p['id'],p['version']):p for p in v3['profiles']}
    with ManagedSimulation(root,environment='sim') as m:
        r=Registry(m,administrator=SyntheticAdministrator());r.activate_binding('n',Binding(channels=(channel('2'),)))
        channels=[]
        for b in bindings:
            p=profiles[(b['profile_id'],b['profile_version'])]
            channels.append(ChannelBinding(b['channel'],'farm','plot',hardware_inventory_ref=b['hardware_inventory_ref'],measurement_type=p['measurement_type'],native_unit=p['input_unit'],canonical_unit=p['output_unit'],method=p['method'],profile_id=p['id'],profile_version=p['version'],verification_status='synthetic',telemetry=True))
        assert r.activate_binding('n',Binding(channels=tuple(channels)))==3
        s=sessions(m);s.reconnect(PRINCIPAL,'boot','new')
    return root,ProfileAuthority.from_packaged_history(PINS+(V3,))

@pytest.mark.parametrize('cid,value,expected',[
 ('bme280-air_temperature-c',20,20),('bme280-air_temperature-f',68,20),('bme280-air_temperature-k',293.15,20),
 ('bme280-relative_humidity-percent',50,50),('bme280-relative_humidity-fraction',.5,50),
 ('bme280-pressure-pa',100000,100),('bme280-pressure-hpa',1000,100),('bme280-pressure-kpa',100,100),
 ('bh1750-high-mt69',120,100),('synthetic-zts-temperature',(65526,),-1),('synthetic-zts-nitrogen',(250,),25),('synthetic-zts-temperature-f',(680,),pytest.approx(37.7777777778))])
def test_registry_resolved_bme_and_bh_dispatch(tmp_path,cid,value,expected):
    root,a=registry_fixture(tmp_path)
    with ManagedSimulation(root,environment='sim') as m:
        s=sessions(m);args=dict(ARGS,channel=cid,binding_revision=3)
        before=tuple(m._conn.iterdump());snap,out=a.normalize_registry(s,PRINCIPAL,'new',**args,observed_at=NOW,value=value,quality='good')
        assert out.value==pytest.approx(expected) and out.model_eligible is False
        assert out.inputs[0].value==value and out.inputs[0].profile.digest==snap.profile.digest
        assert snap.approval_document_sha256==V3[1] and snap.session_id=='new' and snap.boot_id=='boot'
        assert tuple(m._conn.iterdump())==before
        with pytest.raises(TypeError):a.normalize_registry(s,PRINCIPAL,'new',**args,observed_at=NOW,value=value,quality='good',formula='exact_units')

def test_temporal_policy_and_saturation(tmp_path):
    root,a=registry_fixture(tmp_path)
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease);args=dict(ARGS,channel='bh1750-high-mt69',binding_revision=3)
        # This approved BH profile excludes the saturation sentinel from its range.
        with pytest.raises(m.MeasurementRejected,match='outside range'):a.normalize_registry(s,PRINCIPAL,'new',**args,observed_at=NOW,value=65535,quality='ok')
        for observed in (NOW-timedelta(seconds=1),NOW+timedelta(seconds=1)):
            with pytest.raises(m.MeasurementRejected):a.normalize_registry(s,PRINCIPAL,'new',**args,observed_at=observed,value=100,quality='ok')
        with pytest.raises(m.MeasurementRejected):a.normalize_registry(s,PRINCIPAL,'new',**dict(args,now=NOW-timedelta(days=1)),observed_at=NOW-timedelta(days=1),value=100,quality='ok')

@pytest.mark.parametrize('mutation',['extra','missing','dimension','signed_type','width','raw_range','output_unit','version','model_status'])
def test_modbus_profile_schema_rejects_bad_inputs(mutation):
    from iot.sensor_profile_catalog import _profile
    d=json.loads((Path('config/sensor_reference_profiles')/V3[0]).read_text())
    p=copy.deepcopy(next(p for p in d['profiles'] if p['id']=='synthetic-zts-temperature'))
    if mutation=='extra':p['coefficients']['extra']={'value':1,'unit':'count'}
    elif mutation=='missing':del p['coefficients']['scale']
    elif mutation=='dimension':p['coefficients']['scale']['unit']='kPa/count'
    elif mutation=='signed_type':p['register_encoding']['signed']=1
    elif mutation=='width':p['register_encoding']['width']=8
    elif mutation=='raw_range':p['register_encoding']['raw_max']=65536
    elif mutation=='output_unit':p['output_unit']='kPa'
    elif mutation=='version':p['formula_version']='2'
    elif mutation=='model_status':p['verification_status']='physical_calibration';p['commissioning_status']='physically_commissioned'
    p['digest']=canonical_digest(p)
    with pytest.raises(m.MeasurementRejected):_profile(p)

def test_modbus_conversion_chain_and_invalid_words(tmp_path):
    root,a=registry_fixture(tmp_path)
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease);args=dict(ARGS,channel='synthetic-zts-temperature-f',binding_revision=3)
        snap,out=a.normalize_registry(s,PRINCIPAL,'new',**args,observed_at=NOW,value=(680,),quality='ok')
        assert [step.identity for step in out.transformations]==['modbus_affine','exact_units']
        assert out.inputs[0].unit=='register' and out.unit=='°C' and out.transformations[0].profile.digest==snap.profile.digest
        with pytest.raises(m.MeasurementRejected):a.normalize_registry(s,PRINCIPAL,'new',**args,observed_at=NOW,value=(680,1),quality='ok')

def test_temporal_inconsistent_session_binding_is_rejected(tmp_path,monkeypatch):
    import iot.f02_registry as registry_module
    # Test-only skewed trusted fixture: bindings are created after the session.
    monkeypatch.setattr(registry_module,'_now',lambda:(NOW+timedelta(seconds=1)).isoformat())
    root,a=registry_fixture(tmp_path)
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease);later=NOW+timedelta(seconds=2)
        args=dict(ARGS,channel='bme280-air_temperature-c',binding_revision=3,now=later)
        with pytest.raises(m.MeasurementRejected,match='inconsistent binding'):
            a.normalize_registry(s,PRINCIPAL,'new',**args,observed_at=later,value=20,quality='ok')
