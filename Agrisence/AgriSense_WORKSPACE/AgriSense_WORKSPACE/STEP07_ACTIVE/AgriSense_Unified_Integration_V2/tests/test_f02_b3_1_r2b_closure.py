"""Pinned policy math only; input records are synthetic, not authenticated."""
import copy
import json
from dataclasses import replace
from datetime import timedelta, timezone, datetime
from pathlib import Path
import pytest
from iot import sensor_math_reference as m
from iot.sensor_profile_catalog import ProfileAuthority, _profile, canonical_digest
from test_f02_b3_1_r1_math import T, P, source, result
from test_f02_b3_1_r2a_authority import PINS
from test_f02_b3_1_r2b_partial_dispatch import V3

V4=('f02-b3-1-r2bc-authority-v4.json','12a60529069d374a1bd4a0a7840c3f1145a7a566b24eca1a81c44ef1005b1ba1')
ROOT=Path('config/sensor_reference_profiles')
NOW=T+timedelta(days=1)

def authority():return ProfileAuthority.from_packaged_history(PINS+(V3,V4))
def run(a,formula,**inputs):
    pid='r2bc-'+formula;p=a.historical_profile(pid,'1')
    return a.execute_reference(pid,'1',digest=p.digest,now=NOW,**inputs)
def check(a,f,out):
    result=out.result if isinstance(out,m.DailyIntegral) else out
    identity=result.transformations[-1].profile;p=a.historical_profile('r2bc-'+f,'1')
    assert (identity.id,identity.version,identity.digest)==(p.id,p.version,p.digest) and result.model_eligible is False

def test_pinned_linear_and_light():
    a=authority();temp=result('air_temperature',20,'°C')
    out=run(a,'linear_calibration',input=temp);assert out.value==41 and out.inputs==temp.inputs;check(a,'linear_calibration',out)
    light=result('illuminance',100,'lux',sensor='lux',method='meter')
    for f,expected in [('lux_ppfd_estimate',2),('lux_irradiance_estimate',1)]:
        out=run(a,f,input=light);assert out.value==expected;check(a,f,out)
    p=next(p for p in json.loads((ROOT/V4[0]).read_text())['profiles'] if p['id']=='r2bc-lux_ppfd_estimate')
    assert _profile(p).formula=='lux_ppfd_estimate'

def test_pinned_fao_and_rule3_and_dli():
    a=authority();t=result('air_temperature',20,'°C',channel='t');h=result('relative_humidity',60,'%RH',channel='h')
    for f,v in [('fao56_instantaneous_air_vpd',.935313),('rule3_air_vpd_diagnostic',.933376)]:
        out=run(a,f,temperature=t,humidity=h);assert out.value==pytest.approx(v,rel=1e-5);check(a,f,out)
    samples=[]
    for i in range(25):
        at=T+timedelta(hours=i);s=replace(source('ppfd',100,'µmol/m²/s',sensor='PAR',method='ppfd_meter',time=at),profile=P)
        samples.append((at,m.source_result(s)))
    out=run(a,'dli_civil_day_trapezoid',samples=samples,local_date=T.date());assert out.result.value==pytest.approx(8.64) and out.complete;check(a,'dli_civil_day_trapezoid',out)
    out=run(a,'dli_civil_day_trapezoid',samples=[samples[0],samples[2]],local_date=T.date());assert out.coverage==0 and not out.complete
    with pytest.raises(m.MeasurementRejected):run(a,'dli_civil_day_trapezoid',samples=[(t,replace(r,inputs=(replace(r.inputs[0],profile=None),))) for t,r in samples],local_date=T.date())

def test_pinned_mq_divider_and_experimental_gas():
    a=authority();v=result('voltage',2.5,'V',sensor='MQ135',method='adc_calibrated')
    supply=source('voltage',5,'V',channel='supply',sensor='circuit',method='reference');load=source('resistance',10000,'ohm',channel='load',sensor='circuit',method='reference')
    resistance=run(a,'mq135_load_divider',voltage=v,supply=supply,load=load);assert resistance.value==10000;check(a,'mq135_load_divider',resistance)
    t=result('air_temperature',20,'°C',channel='t');h=result('relative_humidity',50,'%RH',channel='h')
    gas=run(a,'mq135_gas_log_fit',resistance=resistance,temperature=t,humidity=h);assert gas.value==pytest.approx(100);check(a,'mq135_gas_log_fit',gas)

def test_pinned_counter_flow_and_switches():
    a=authority();s=source('flow_pulses',98,'count',sensor='YF-unverified',method='counter',time=T);end=T+timedelta(seconds=60)
    pulses=run(a,'same_boot_counter_delta',previous=m.CounterObservation(s,'boot'),current=m.CounterObservation(replace(s,value=2,observed_at=end),'boot'),classification='confirmed_single_wrap',classification_evidence='synthetic run');assert pulses.value==4;check(a,'same_boot_counter_delta',pulses)
    for f in ('pulse_volume','pulse_flow'):
        out=run(a,f,pulses=pulses,interval_start=T,interval_end=end,boot_id='boot');assert out.value==20;check(a,f,out)
    low=source('float_switch',True,'boolean',channel='low',sensor='float',method='switch');high=source('float_switch',True,'boolean',channel='high',sensor='float',method='switch')
    out=run(a,'independent_float_switches',low=low,high=high);assert out.value=='uncommissioned';check(a,'independent_float_switches',out)

POLICIES=['linear_calibration','lux_ppfd_estimate','lux_irradiance_estimate','fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic','dli_civil_day_trapezoid','mq135_load_divider','mq135_gas_log_fit','same_boot_counter_delta','pulse_volume','pulse_flow','independent_float_switches','referenced_linear_fit','referenced_flow_fit']

@pytest.mark.parametrize('formula',POLICIES)
@pytest.mark.parametrize('mutation',['extra_parameter','missing_parameter','invalid_unit','invalid_type','bad_version','bad_context','bad_classification','bad_output','bad_role'])
def test_invalid_policy_documents(formula,mutation):
    raw=next(p for p in json.loads((ROOT/V4[0]).read_text())['profiles'] if p['id']=='r2bc-'+formula);p=copy.deepcopy(raw);params=p['parameters']
    numeric=next((k for k,v in params.items() if isinstance(v,dict) and 'value' in v),None)
    if mutation=='extra_parameter':params['extra']={'value':1,'unit':'bogus'}
    elif mutation=='missing_parameter':params.pop(next(iter(params)))
    elif mutation=='invalid_unit':params[numeric]['unit']='wrong'
    elif mutation=='invalid_type':params[numeric]['value']=True
    elif mutation=='bad_version':p['formula_version']='2'
    elif mutation=='bad_context':p['execution_context']='production'
    elif mutation=='bad_classification':p['classification']='physically_commissioned'
    elif mutation=='bad_output':p['output']['unit']='wrong'
    else:p['roles'][next(iter(p['roles']))]['unit']='wrong'
    p['digest']=canonical_digest(p)
    with pytest.raises(m.MeasurementRejected):_profile(p)

@pytest.mark.parametrize('f',POLICIES)
def test_profile_lifetime_digest_context_and_override(f):
    a=authority();p=a.historical_profile('r2bc-'+f,'1')
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,p.version,digest='0'*64,now=NOW)
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,p.version,digest=p.digest,now=datetime(2101,1,1,tzinfo=timezone.utc))
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,p.version,digest=p.digest,now=NOW,coefficient=1)

from test_f02_b3_1_r2a_authority import synthetic_registry_clock, setup, sessions, PRINCIPAL, ARGS
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Registry, SyntheticAdministrator, Binding, ChannelBinding
from test_f02_b3_1_r2b_partial_dispatch import registry_fixture

def provision_v4(tmp_path):
    root,_=registry_fixture(tmp_path);doc=json.loads((ROOT/V4[0]).read_text());profiles={(p['id'],p['version']):p for p in doc['profiles']}
    with ManagedSimulation(root,environment='sim') as lease:
        r=Registry(lease,administrator=SyntheticAdministrator());channels=[]
        for b in doc['bindings']:
            if b['binding_revision']!=4:continue
            p=profiles[(b['profile_id'],b['profile_version'])]
            channels.append(ChannelBinding(b['channel'],'farm','plot',hardware_inventory_ref=b['hardware_inventory_ref'],measurement_type=p['measurement_type'],native_unit=p['input_unit'],canonical_unit=p['output_unit'],method=p['method'],profile_id=p['id'],profile_version=p['version'],verification_status='synthetic',telemetry=True))
        assert r.activate_binding('n',Binding(channels=tuple(channels)))==4
        sessions(lease).reconnect(PRINCIPAL,'boot','v4')
    return root

@pytest.mark.parametrize('channel_name,value,expected,formula',[
 ('bme280-air_temperature-f',68,20,'exact_units'),('bh1750-high-mt69',120,100,'bh1750_counts'),
 ('bh1750-high2-mt69',120,50,'bh1750_counts'),('bh1750-low-mt69',120,100,'bh1750_counts'),
 ('synthetic-zts-temperature',(65526,),-1,'modbus_affine'),('synthetic-zts-soil_vwc',(500,),50,'exact_units'),
 ('synthetic-zts-soil_ec',(1000,),1,'exact_units'),('synthetic-zts-soil_ph',(700,),7,'modbus_affine'),
 ('synthetic-zts-nitrogen',(250,),25,'modbus_affine'),('synthetic-zts-device_phosphorus',(250,),25,'modbus_affine'),('synthetic-zts-device_potassium',(250,),25,'modbus_affine')])
def test_approved_registry_sensor_profiles_v4(tmp_path,channel_name,value,expected,formula):
    root=provision_v4(tmp_path);a=authority()
    with ManagedSimulation(root,environment='sim') as lease:
        s=sessions(lease);args=dict(ARGS,channel=channel_name,binding_revision=4)
        snap,out=a.normalize_registry(s,PRINCIPAL,'v4',**args,observed_at=T,value=value,quality='good')
        assert out.value==pytest.approx(expected) and out.model_eligible is False
        assert out.transformations[-1].identity==formula and out.transformations[-1].profile.digest==snap.profile.digest
        assert out.inputs[0].profile.digest==snap.profile.digest and out.inputs[0].value==value
        if snap.profile.sensor_model=='BME280':assert [x.identity for x in out.transformations]==['bme280_driver_compensated_input','exact_units']

@pytest.mark.parametrize('f',POLICIES)
def test_retired_policy_cannot_execute(tmp_path,monkeypatch,f):
    from test_f02_b3_1_r2a_authority import package
    files=[x[0] for x in PINS]+[V3[0],V4[0]]
    docs=[json.loads((ROOT/file).read_text()) for file in files]
    next(s for s in docs[-1]['profile_states'] if s['id']=='r2bc-'+f)['state']='retired'
    a=ProfileAuthority.from_packaged_history(package(tmp_path,monkeypatch,docs));p=a.historical_profile('r2bc-'+f,'1')
    assert a.historical_state(p.id,p.version)=='retired'
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,p.version,digest=p.digest,now=NOW)

def test_pinned_reference_fit_policies_preserve_points():
    a=authority()
    pts=tuple(m.CalibrationPoint(source('air_temperature',x,'°C',channel='probe',time=T+timedelta(seconds=i)),source('air_temperature',2*x+1,'°C',node='ref',channel='r',time=T+timedelta(seconds=i))) for i,x in enumerate((1,2,3)))
    fitted=run(a,'referenced_linear_fit',points=pts)
    assert fitted.result.fit.slope==pytest.approx(2) and fitted.result.fit.rmse==pytest.approx(0) and fitted.result.points==pts and fitted.model_eligible is False
    assert fitted.result.profile==fitted.profile and fitted.profile.digest==a.historical_profile('r2bc-referenced_linear_fit','1').digest
    pulse=source('flow_pulses',100,'count',sensor='YF',channel='pulse',method='reference_run')
    vol=source('water_volume',500,'mL',sensor='reference',node='lab',channel='volume',method='graduated_reference')
    flow=run(a,'referenced_flow_fit',pulse_reference=pulse,volume_reference=vol,interval_start=T-timedelta(seconds=1),interval_end=T+timedelta(seconds=1))
    assert flow.result.pulses_per_litre==200 and flow.result.pulse_reference is pulse and flow.result.volume_reference is vol and flow.model_eligible is False
    with pytest.raises(m.MeasurementRejected):run(a,'referenced_flow_fit',pulse_reference=pulse,volume_reference=vol,interval_start=T-timedelta(seconds=1),interval_end=NOW+timedelta(seconds=1))

def test_reference_policy_time_not_current_reading_policy():
    a=authority();p=a.historical_profile('r2bc-lux_ppfd_estimate','1');light=result('illuminance',100,'lux',sensor='lux',method='meter',time=T)
    assert a.execute_reference(p.id,'1',digest=p.digest,now=NOW,input=light).value==2
    future=result('illuminance',100,'lux',sensor='lux',method='meter',time=NOW+timedelta(seconds=1))
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,'1',digest=p.digest,now=NOW,input=future)

def test_linear_policy_accepts_explicit_soil_quantity_and_dimensions():
    doc=json.loads((ROOT/V4[0]).read_text());p=copy.deepcopy(next(p for p in doc['profiles'] if p['id']=='r2bc-linear_calibration'))
    p['roles']['input']={'kind':'soil_ec','unit':'dS/m','stage':'decoded'};p['output']={'kind':'soil_ec','unit':'dS/m','stage':'calibrated'}
    for k,u in [('factor','dS/m/dS/m'),('offset','dS/m'),('minimum','dS/m'),('maximum','dS/m')]:p['parameters'][k]['unit']=u
    p['digest']=canonical_digest(p);assert _profile(p).output['kind']=='soil_ec'

@pytest.mark.parametrize('f,field,value',[
 ('linear_calibration','factor',0),('lux_ppfd_estimate','coefficient',0),('lux_irradiance_estimate','coefficient',0),
 ('fao56_instantaneous_air_vpd','max_skew',-1),('rule3_air_vpd_diagnostic','max_skew',-1),
 ('dli_civil_day_trapezoid','max_gap',0),('mq135_load_divider','divider_ratio',0),('mq135_gas_log_fit','r0',0),
 ('same_boot_counter_delta','modulus',1),('pulse_volume','pulses_per_litre',0),('pulse_flow','pulses_per_litre',0),
 ('independent_float_switches','max_skew',-1),('referenced_linear_fit','max_skew',-1),('referenced_flow_fit','max_skew',-1)])
def test_policy_numeric_domains(f,field,value):
    raw=next(p for p in json.loads((ROOT/V4[0]).read_text())['profiles'] if p['id']=='r2bc-'+f);p=copy.deepcopy(raw)
    p['parameters'][field]['value']=value;p['digest']=canonical_digest(p)
    with pytest.raises(m.MeasurementRejected):_profile(p)

def test_reference_history_unchanged_and_profile_is_immutable():
    a=authority();p=a.historical_profile('r2bc-lux_ppfd_estimate','1')
    with pytest.raises(TypeError):p.parameters['coefficient']['value']=5
    assert a.historical_state('bme280-air_temperature-f','1')=='retired'
    with pytest.raises(m.MeasurementRejected):a.execute_reference('bme280-air_temperature-f','1',digest=a.historical_profile('bme280-air_temperature-f','1').digest,now=NOW)

def test_operator_parameters_cannot_be_overridden():
    a=authority();p=a.historical_profile('r2bc-lux_ppfd_estimate','1');light=result('illuminance',100,'lux',sensor='lux',method='meter')
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,'1',digest=p.digest,now=NOW,input=light,coefficient=10)
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,'1',digest=p.digest,now=NOW,input=light,output_unit='W/m²')
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,'1',digest=p.digest,now=NOW,input=light,execution_context='production')
    with pytest.raises(m.MeasurementRejected):a.execute_reference(p.id,'1',digest=p.digest,now=NOW,input=result('voltage',100,'V'))

@pytest.mark.parametrize('formula',['fao56_instantaneous_air_vpd','rule3_air_vpd_diagnostic'])
def test_vpd_converted_canonical_inputs_have_explicit_profiles(formula):
    a=authority();p=a.historical_profile('r2bc-'+formula+'-converted','1')
    temp=m.convert_measurement(result('air_temperature',68,'°F',channel='t'),'°C')
    humidity=m.convert_measurement(result('relative_humidity',.6,'fraction',channel='h'),'%RH')
    out=a.execute_reference(p.id,'1',digest=p.digest,now=NOW,temperature=temp,humidity=humidity)
    assert out.value==pytest.approx(.935313 if formula.startswith('fao') else .933376,rel=1e-5)
    assert len(out.transformations)==3 and out.transformations[-1].profile.digest==p.digest

def test_machine_readable_matrix_matches_approved_history():
    matrix=json.loads((ROOT/'f02-b3-1-r2bc-transformation-coverage-v1.json').read_text())
    assert matrix['profile_document_sha256']==V4[1] and len(matrix['transformations'])==16
    assert len({x['formula'] for x in matrix['transformations']})==16
    a=authority()
    for item in matrix['transformations']:
        p=a.historical_profile(item['profile_or_composite'],item['profile_version'])
        assert a.historical_state(p.id,p.version)=='active' and item['formula_version']=='1'
        assert item['physical_commissioning']=='not_authorized'

@pytest.mark.parametrize('f',['linear_calibration','pulse_volume','pulse_flow'])
def test_uncommissioned_offline_policy_is_allowed_without_physical_claim(f):
    doc=json.loads((ROOT/V4[0]).read_text());p=copy.deepcopy(next(p for p in doc['profiles'] if p['id']=='r2bc-'+f))
    p['classification']='uncommissioned';p['digest']=canonical_digest(p)
    assert _profile(p).classification=='uncommissioned'
