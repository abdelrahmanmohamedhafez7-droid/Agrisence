from dataclasses import replace, FrozenInstanceError
from datetime import datetime, date, timedelta, timezone
from zoneinfo import ZoneInfo
import math
import pytest
import iot.sensor_math_reference as m

T=datetime(2026,1,1,tzinfo=timezone.utc)
P=m.ProfileIdentity('synthetic','1','a'*64)
P2=m.ProfileIdentity('synthetic','2','b'*64)

def source(kind,value,unit,*,stage='decoded',quality='ok',node='node',channel='c',location='greenhouse',method='driver_compensated',sensor='BME280',time=T):
    return m.SourceEvidence('sim',node,channel,location,sensor,kind,method,value,unit,stage,quality,time)

def result(kind,value,unit,**kwargs):return m.source_result(source(kind,value,unit,**kwargs))

def test_sm_r01_r02_full_structured_chain_preserves_exact_original_and_profiles():
    raw=source('soil_temperature',(100,), 'register',stage='raw',quality='stale',sensor='ZTS-unverified',method='modbus',channel='soil')
    spec=m.RegisterSpec('register 12',16,True,'big','big',.1,0,'°C/count','°C',-1000,1000,-100,100,'soil_temperature','°C','ZTS-unverified','modbus',P)
    decoded=m.decode_modbus(raw,spec); converted=m.convert_measurement(decoded,'°C')
    cal=m.LinearCalibration(P2,'soil_temperature','°C','°C',1,1,'°C/°C','°C',-100,100,'synthetic','lab-synthetic')
    calibrated=m.calibrate_measurement(converted,cal)
    assert calibrated.value==11 and calibrated.inputs==(raw,) and calibrated.inputs[0].value==(100,)
    assert calibrated.inputs[0].quality=='stale' and [t.identity for t in calibrated.transformations]==['modbus_affine','exact_units','linear_calibration']
    assert [t.profile for t in calibrated.transformations]==[P,None,P2]
    assert calibrated.model_eligible is False
    with pytest.raises(FrozenInstanceError):raw.quality='ok'
    with pytest.raises(m.MeasurementRejected):m.convert_measurement(converted,'°C')
    with pytest.raises(m.MeasurementRejected):m.calibrate_measurement(calibrated,cal)

@pytest.mark.parametrize('quality',['ok','good','fault','stale','unknown'])
def test_f01_quality_explicit_and_never_upgraded(quality):
    s=source('air_temperature',20,'°C',quality=quality)
    r=m.convert_measurement(m.source_result(s),'K')
    assert r.inputs[0] is s and r.inputs[0].quality==quality
    assert r.value==pytest.approx(293.15)

@pytest.mark.parametrize('bad',[None,'', 'unsupported','valid'])
def test_quality_must_be_in_f01_contract(bad):
    with pytest.raises(m.MeasurementRejected):source('air_temperature',20,'°C',quality=bad)

def test_quality_and_identity_are_not_implicit():
    with pytest.raises(TypeError):m.SourceEvidence('sim','node','channel','loc','sensor','air_temperature','method',20,'°C','decoded')
    with pytest.raises(m.MeasurementRejected):source('air_temperature',20,'°C',channel='')
    with pytest.raises(m.MeasurementRejected):source('air_temperature',20,'°C',time=datetime(2026,1,1))

@pytest.mark.parametrize('kind,v,src,target,expected',[
    ('air_temperature',32,'°F','°C',0),('soil_temperature',273.15,'K','°C',0),('air_temperature',0,'°C','°F',32),('air_temperature',0,'°C','K',273.15),
    ('relative_humidity',.25,'fraction','%RH',25),('relative_humidity',50,'%RH','fraction',.5),('pressure',100000,'Pa','kPa',100),('pressure',1000,'hPa','kPa',100),('pressure',100,'kPa','Pa',100000),
    ('soil_ec',1000,'µS/cm','dS/m',1),('soil_vwc',.3,'fraction','%VWC',30),('voltage',1000,'mV','V',1),('resistance',2,'kohm','ohm',2000),('water_volume',1,'L','mL',1000),('water_flow',1,'L/min','mL/min',1000)])
def test_independent_unit_vectors(kind,v,src,target,expected):
    assert m.convert_measurement(result(kind,v,src),target).value==pytest.approx(expected)

@pytest.mark.parametrize('kind,v,unit', [('air_temperature',-274,'°C'),('air_temperature',-1,'K'),('relative_humidity',101,'%RH'),('soil_vwc',1.1,'fraction'),('soil_ph',14.1,'pH'),('pressure',-1,'Pa'),('pressure',1,'°C'),('flow_pulses',True,'count'),('voltage',float('nan'),'V'),('voltage',float('inf'),'V')])
def test_unit_numeric_invalid(kind,v,unit):
    with pytest.raises(m.MeasurementRejected):source(kind,v,unit)

def test_underflow_overflow_and_wrong_stages():
    with pytest.raises(m.MeasurementRejected):m.convert_measurement(result('pressure',1e-320,'Pa'),'kPa')
    with pytest.raises(m.MeasurementRejected):m.convert_measurement(result('pressure',1e308,'kPa'),'Pa')
    with pytest.raises(m.MeasurementRejected):m.source_result(source('illuminance',120,'count',stage='raw'))

@pytest.mark.parametrize('width,signed,byte,word,words,expected',[
 (16,True,'big','big',(65526,),-10),(16,False,'big','big',(65535,),65535),
 (32,True,'big','big',(65535,65526),-10),(32,False,'big','big',(1,2),65538),
 (32,False,'little','little',(512,256),65538),(16,False,'little','big',(256,),1)])
def test_modbus_vectors(width,signed,byte,word,words,expected):
    kind='soil_temperature' if expected<0 else 'device_nitrogen';unit='°C' if expected<0 else 'mg/kg'
    low=-(2**(width-1)) if signed else 0; high=2**(width-1)-1 if signed else 2**width-1
    dlo=-273 if signed else 0;dhi=2**32
    spec=m.RegisterSpec('addr:10',width,signed,byte,word,1,0,f'{unit}/count',unit,low,high,dlo,dhi,kind,unit,'variant-x','modbus',P)
    r=m.decode_modbus(source(kind,words,'register',stage='raw',sensor='variant-x',method='modbus'),spec)
    assert r.value==expected and r.inputs[0].value==words and r.transformations[0].profile==P

def test_register_rejects_wrong_count_scale_profile_and_limits():
    kw=dict(register_ref='x',width=16,signed=False,byte_order='big',word_order='big',scale=1,offset=0,scale_unit='mg/kg/count',offset_unit='mg/kg',raw_min=0,raw_max=65535,decoded_min=0,decoded_max=65535,kind='device_nitrogen',unit='mg/kg',sensor_variant='ZTS',method='modbus',profile=P)
    spec=m.RegisterSpec(**kw)
    with pytest.raises(m.MeasurementRejected):m.decode_modbus(source('device_nitrogen',(1,2),'register',stage='raw',sensor='ZTS',method='modbus'),spec)
    with pytest.raises(m.MeasurementRejected):m.RegisterSpec(**dict(kw,scale=0))
    with pytest.raises(m.MeasurementRejected):m.RegisterSpec(**dict(kw,raw_max=65536))
    with pytest.raises(m.MeasurementRejected):m.RegisterSpec(**dict(kw,scale_unit='wrong'))

@pytest.mark.parametrize('mode,mtreg,expected',[('high',69,100),('high2',69,50),('low',69,100),('high',31,120/1.2*69/31),('high2',254,120/1.2*69/254/2)])
def test_bh1750_modes_and_mtreg(mode,mtreg,expected):
    raw=source('illuminance',120,'count',stage='raw',sensor='BH1750FVI',method='raw_register')
    r=m.decode_bh1750(raw,mode=mode,mtreg=mtreg,profile=P)
    assert r.value==pytest.approx(expected) and r.inputs==(raw,)

def test_sm_r04_saturation_and_quality_exclusion(monkeypatch):
    raw=source('illuminance',65535,'count',stage='raw',sensor='BH1750FVI',method='raw_register')
    assert m.decode_bh1750(raw,mode='high',mtreg=69,profile=P).status=='unsupported'
    raw=replace(raw,value=120,quality='fault');lux=m.decode_bh1750(raw,mode='high',mtreg=69,profile=P)
    spec=m.LightEstimateSpec(P2,'ppfd',.02,'µmol/m²/s/lux',0,1000,'synthetic spectrum','experimental')
    out=m.estimate_light(lux,spec)
    assert out.status=='unsupported' and out.value is None and out.inputs[0].quality=='fault'
    coeff=m.Coefficients('x','1','illuminance','lux','µmol/m²/s',.02,0,'µmol/m²/s/lux','µmol/m²/s',0,1000,'test','experimental',T,T+timedelta(days=1))
    legacy=m.Quantity('illuminance',100,'lux','decoded','test',source_quality='fault')
    with pytest.raises(m.MeasurementRejected):m.estimate_ppfd(legacy,coeff,T)
    monkeypatch.setattr(m,'convert_lux_series_to_ppfd',lambda *args:([],{}))
    with pytest.raises(m.MeasurementRejected,match='no admissible'):m.estimate_ppfd(replace(legacy,source_quality='ok'),coeff,T)

def test_light_estimate_provenance_and_invalid_calibration():
    raw=source('illuminance',120,'count',stage='raw',sensor='BH1750FVI',method='raw_register')
    lux=m.decode_bh1750(raw,mode='high',mtreg=69,profile=P)
    spec=m.LightEstimateSpec(P2,'ppfd',.02,'µmol/m²/s/lux',0,1000,'synthetic spectrum','experimental')
    out=m.estimate_light(lux,spec)
    assert out.value==2 and [s.profile for s in out.transformations]==[P,P2]
    assert out.inputs==(raw,) and out.stage=='estimated'
    with pytest.raises(m.MeasurementRejected):m.estimate_light(out,spec)
    with pytest.raises(m.MeasurementRejected):m.LightEstimateSpec(P,'ppfd',.02,'wrong',0,1,'spectrum','experimental')


def pair():return m.PairingPolicy(5,'greenhouse',('driver_compensated',),('driver_compensated',))
def test_sm_r05_pairing_vpd_and_source_quality():
    temp=result('air_temperature',20,'°C',channel='temp');hum=result('relative_humidity',50,'%RH',channel='rh',time=T+timedelta(seconds=5))
    out=m.derive_air_vpd(temp,hum,pair())
    assert out.value==pytest.approx(1.1691406) and out.inputs==temp.inputs+hum.inputs
    bad=result('relative_humidity',50,'%RH',channel='rh',quality='stale')
    assert m.derive_air_vpd(temp,bad,pair()).status=='unsupported'
    for wrong in (result('relative_humidity',50,'%RH',location='outdoors'),result('relative_humidity',50,'%RH',time=T+timedelta(seconds=6)),result('relative_humidity',50,'%RH',method='unknown')):
        with pytest.raises(m.MeasurementRejected):m.derive_air_vpd(temp,wrong,pair())


def ppfd_series(start,hours,*,step=1,quality='ok',profile=None):
    out=[]
    for i in range(0,hours+1,step):
        t=start+timedelta(hours=i);r=result('ppfd',100,'µmol/m²/s',sensor='PAR',method='ppfd_meter',time=t,quality=quality)
        if profile:r=replace(r,transformations=(m.TransformEvidence('calibration','1',profile),),stage='calibrated')
        out.append((t,r))
    return out

@pytest.mark.parametrize('day,tz,hours',[(date(2026,1,1),timezone.utc,24),(date(2026,3,8),ZoneInfo('America/New_York'),23),(date(2026,11,1),ZoneInfo('America/New_York'),25)])
def test_sm_r06_daily_exact_coverage_and_dst(day,tz,hours):
    start=datetime(day.year,day.month,day.day,tzinfo=tz).astimezone(timezone.utc)
    out=m.integrate_daily_ppfd(ppfd_series(start,hours),local_date=day,timezone_info=tz,max_gap_seconds=3600)
    assert out.expected_seconds==hours*3600 and out.covered_seconds==hours*3600 and out.coverage==1 and out.complete
    assert out.result.value==pytest.approx(100*hours*3600/1e6) and len(out.result.inputs)==hours+1


def test_daily_rejects_inconsistent_history_and_partial_remains_partial():
    samples=ppfd_series(T,1);r=m.integrate_daily_ppfd(samples,local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600)
    assert r.coverage==pytest.approx(1/24) and not r.complete
    mutations=[[(samples[0][0],samples[0][1]),(samples[0][0],samples[1][1])],list(reversed(samples)),
               [samples[0],(samples[1][0],replace(samples[1][1],inputs=(replace(samples[1][1].inputs[0],channel='other'),)))],
               [samples[0],(samples[1][0],replace(samples[1][1],transformations=(m.TransformEvidence('calibration','1',P),)))],
               [samples[0],(samples[1][0],replace(samples[1][1],inputs=(replace(samples[1][1].inputs[0],observed_at=T),)))]]
    for bad in mutations:
        with pytest.raises(m.MeasurementRejected):m.integrate_daily_ppfd(bad,local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600)


def test_daily_excludes_fault_and_gaps_without_extrapolation():
    samples=ppfd_series(T,2);s=samples[1][1].inputs[0]
    samples[1]=(samples[1][0],replace(samples[1][1],inputs=(replace(s,quality='fault'),)))
    r=m.integrate_daily_ppfd(samples,local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600)
    assert r.result.value==0 and r.covered_seconds==0 and r.excluded_intervals==2 and not r.complete
    r=m.integrate_daily_ppfd(ppfd_series(T,2,step=2),local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600)
    assert r.covered_seconds==0 and r.excluded_intervals==1


def test_mq135_context_and_experimental_fit():
    v=result('voltage',2.5,'V',sensor='MQ135',method='adc_calibrated')
    circuit=m.DividerContext('sensor_series_load_to_ground',source('voltage',5,'V',channel='supply',sensor='circuit',method='reference'),source('resistance',10000,'ohm',channel='load',sensor='circuit',method='reference'),3.3,'external-divider calibrated',1,0.5,'synthetic circuit')
    rs=m.mq135_resistance(v,circuit);assert rs.value==10000 and rs.inputs[0]==v.inputs[0] and len(rs.inputs)==3
    gas=m.GasFit(P,'ammonia',10000,-.5,1,.5,2,1,1000,0,40,0,100,'synthetic fit','experimental')
    t=result('air_temperature',20,'°C',channel='temp');h=result('relative_humidity',50,'%RH',channel='rh')
    estimate=m.mq135_experimental_gas(rs,t,h,fit=gas,policy=pair())
    assert estimate.value==pytest.approx(100) and estimate.kind=='experimental_gas_concentration' and estimate.model_eligible is False
    assert len(estimate.inputs)==5 and estimate.transformations[-1].profile==P
    with pytest.raises(m.MeasurementRejected):m.mq135_resistance(result('voltage',0,'V'),circuit)
    with pytest.raises(m.MeasurementRejected):m.DividerContext('unknown',source('voltage',5,'V',channel='supply'),source('resistance',1000,'ohm',channel='load'),3.3,'adc',1,1,'x')
    with pytest.raises(m.MeasurementRejected):m.GasFit(P,'co2',10000,0,1,.5,2,1,1000,0,40,0,100,'evidence','experimental')
    with pytest.raises(m.MeasurementRejected):m.mq135_experimental_gas(rs,t,h,fit=replace(gas,ratio_max=.9),policy=pair())


def test_sm_r07_flow_counter_evidence_and_wrap():
    assert m.reference_pulses_per_litre(100,0.5)==200
    a=source('flow_pulses',98,'count',sensor='YF-unverified',method='counter',time=T)
    b=replace(a,value=2,observed_at=T+timedelta(seconds=60))
    old=m.CounterObservation(a,'boot');new=m.CounterObservation(b,'boot')
    with pytest.raises(m.MeasurementRejected):m.counter_delta(old,new,modulus=100,classification='no_wrap',classification_evidence='test')
    r=m.counter_delta(old,new,modulus=100,classification='confirmed_single_wrap',classification_evidence='independent-counter-evidence')
    assert r.value==4 and r.inputs==(a,b)
    cal=m.FlowCalibration(P,200,0,1000,'synthetic reference','synthetic')
    volume,flow=m.flow_measurement(r,interval_start=T,interval_end=T+timedelta(seconds=60),boot_id='boot',calibration=cal)
    assert volume.value==pytest.approx(20) and flow.value==pytest.approx(20)
    assert volume.inputs==(a,b) and volume.transformations[-1].profile==P
    for args in [dict(modulus=None,classification='confirmed_single_wrap',classification_evidence='yes'),dict(modulus=100,classification='reset',classification_evidence='yes'),dict(modulus=100,classification='confirmed_single_wrap',classification_evidence='')]:
        with pytest.raises(m.MeasurementRejected):m.counter_delta(old,new,**args)
    with pytest.raises(m.MeasurementRejected):m.counter_delta(old,replace(new,boot_id='other'),modulus=100,classification='confirmed_single_wrap',classification_evidence='x')
    with pytest.raises(m.MeasurementRejected):m.flow_measurement(r,interval_start=T,interval_end=T+timedelta(seconds=30),boot_id='boot',calibration=cal)


def test_zero_pulse_and_invalid_calibration():
    s=source('flow_pulses',0,'count',sensor='YF',method='interval_counter',time=T+timedelta(seconds=60))
    p=m.source_result(s);cal=m.FlowCalibration(P,100,0,100,'synthetic','synthetic')
    v,f=m.flow_measurement(p,interval_start=T,interval_end=T+timedelta(seconds=60),boot_id='b',calibration=cal)
    assert v.value==f.value==0
    with pytest.raises(m.MeasurementRejected):m.reference_pulses_per_litre(0,1)
    with pytest.raises(m.MeasurementRejected):m.reference_pulses_per_litre(1,0)


@pytest.mark.parametrize('lowpol,highpol,l,h,expected',[(lp,hp,l,h,('below_low','contradiction','between_levels','above_high')[(l<<1)|h]) for lp in (False,True) for hp in (False,True) for l in (False,True) for h in (False,True)])
def test_switch_polarities(lowpol,highpol,l,h,expected):
    lo=source('float_switch',l if lowpol else not l,'boolean',node='node',channel='low',sensor='float',method='digital',location='tank')
    hi=source('float_switch',h if highpol else not h,'boolean',node='node',channel='high',sensor='float',method='digital',location='tank')
    cfg=m.SwitchConfiguration(lowpol,highpol,True,'tank',5,'configuration')
    out=m.interpret_tank(lo,hi,cfg)
    assert out.value==expected and out.inputs==(lo,hi) and not out.model_eligible


def test_switch_fault_missing_scope_and_alignment():
    lo=source('float_switch',True,'boolean',channel='low',sensor='float',method='digital',location='tank')
    hi=replace(lo,channel='high',value=False)
    cfg=m.SwitchConfiguration(True,False,True,'tank',5,'configuration')
    assert m.interpret_tank(lo,replace(hi,quality='stale'),cfg).value=='fault_or_unknown'
    assert m.interpret_tank(lo,replace(hi,value=None),cfg).value=='missing'
    assert m.interpret_tank(lo,hi,replace(cfg,commissioned=False)).value=='uncommissioned'
    with pytest.raises(m.MeasurementRejected):m.interpret_tank(lo,lo,cfg)
    with pytest.raises(m.MeasurementRejected):m.interpret_tank(lo,replace(hi,location='other'),cfg)
    with pytest.raises(m.MeasurementRejected):m.interpret_tank(lo,replace(hi,observed_at=T+timedelta(seconds=6)),cfg)


def test_fit_reference_pairs_residual_and_immutable_evidence():
    points=tuple(m.CalibrationPoint(source('air_temperature',x,'°C',channel='probe',time=T+timedelta(seconds=i)),source('air_temperature',y,'°C',node='reference',channel='ref',method='reference',time=T+timedelta(seconds=i))) for i,(x,y) in enumerate(((0,1),(1,3),(2,6))))
    f=m.fit_referenced_linear(points,profile=P,instrument_reference='synthetic reference',max_pair_skew_seconds=0)
    assert f.fit.slope==pytest.approx(2.5) and f.fit.rmse==pytest.approx(math.sqrt(1/18)) and f.points==points
    assert f.fit.residuals==pytest.approx((1/6,-1/3,1/6)) and f.fit.status=='synthetic_or_unverified'
    with pytest.raises(m.MeasurementRejected):m.fit_referenced_linear(points[:2],profile=P,instrument_reference='ref',max_pair_skew_seconds=0)
    with pytest.raises(m.MeasurementRejected):m.CalibrationPoint(points[0].input,points[0].input)
    with pytest.raises(m.MeasurementRejected):m.fit_linear_evidence([(1,2),(1,3),(1,4)],reference_id='x',profile_id='p',profile_version='1')
    with pytest.raises(m.MeasurementRejected):m.fit_linear_evidence([(0,2),(1,2),(2,2)],reference_id='x',profile_id='p',profile_version='1')


def test_profile_origin_and_history_stay_immutable():
    origin=replace(source('air_temperature',20,'°C'),profile=P)
    r=m.source_result(origin);out=m.convert_measurement(r,'K')
    assert out.inputs[0].profile==P
    with pytest.raises(TypeError):m.MEASUREMENT_UNITS['pressure']=('Pa',)
    samples=ppfd_series(T,1)
    samples[1]=(samples[1][0],replace(samples[1][1],inputs=(replace(samples[1][1].inputs[0],profile=P2),)))
    with pytest.raises(m.MeasurementRejected):m.integrate_daily_ppfd(samples,local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600)


def test_numerical_rejection_and_fit_pair_structure():
    for pairs in ([(0,0),(1,1),(2,float('nan'))],[(1e200,1),(2e200,2),(3e200,3)],[(1,2),(1,2),(1,2)],[(0,1),(1,2),('bad',3)],[None]):
        with pytest.raises(m.MeasurementRejected):m.fit_linear_evidence(pairs,reference_id='ref',profile_id='x',profile_version='1')
    with pytest.raises(m.MeasurementRejected):m.flow_from_pulses(1,1e-320,1)
    with pytest.raises(m.MeasurementRejected):m.mq_estimate(1,1,0,0,experimental=True)


def test_distinct_rule3_diagnostic_and_fao_formula_identities():
    t=result('air_temperature',20,'°C',channel='temp');h=result('relative_humidity',50,'%RH',channel='humidity')
    a=m.derive_air_vpd(t,h,pair());b=m.derive_rule3_air_diagnostic(t,h,pair())
    assert a.transformations[-1].identity=='fao56_instantaneous_air_vpd'
    assert b.transformations[-1].identity=='rule3_air_vpd_diagnostic'
    assert b.value==pytest.approx(.61094*math.exp(17.625*20/(20+243.04))*.5) and a.value!=b.value


def test_missing_boundary_never_called_full_day():
    samples=ppfd_series(T,24)[1:]
    r=m.integrate_daily_ppfd(samples,local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600,min_coverage=.9)
    assert r.coverage_acceptable and not r.complete and r.coverage==pytest.approx(23/24)


def test_flow_reference_calibration_preserves_both_measurements():
    pulse=source('flow_pulses',100,'count',sensor='YF',channel='pulse',method='reference_run')
    volume=source('water_volume',500,'mL',sensor='reference',node='lab',channel='volume',method='graduated_reference')
    run=m.FlowCalibrationRun('synthetic-run','sim','greenhouse','node','pulse','lab','volume',T-timedelta(seconds=1),T+timedelta(seconds=1),1)
    out=m.fit_flow_reference(pulse,volume,profile=P,reference_instrument='synthetic beaker',run=run)
    assert out.pulses_per_litre==200 and out.pulse_reference is pulse and out.volume_reference is volume
    with pytest.raises(m.MeasurementRejected):m.fit_flow_reference(pulse,replace(volume,quality='fault'),profile=P,reference_instrument='x',run=run)


@pytest.mark.parametrize('kind,value,unit',[('air_temperature',-40,'°C'),('air_temperature',185,'°F'),('relative_humidity',0,'%RH'),('relative_humidity',1,'fraction'),('pressure',300,'hPa'),('pressure',110000,'Pa')])
def test_bme_driver_boundary_operating_endpoints(kind,value,unit):
    out=m.bme280_compensated(source(kind,value,unit))
    assert out.value==value and out.transformations[0].identity=='bme280_driver_compensated_input'

@pytest.mark.parametrize('kind,value,unit',[('air_temperature',86,'°C'),('pressure',29.9,'kPa'),('pressure',110.1,'kPa')])
def test_bme_driver_boundary_rejects_outside_operating_range(kind,value,unit):
    with pytest.raises(m.MeasurementRejected):m.bme280_compensated(source(kind,value,unit))


def test_bme_raw_compensation_is_never_guessed():
    with pytest.raises(m.MeasurementRejected):m.bme280_compensated(source('air_temperature',(10,),'register',stage='raw',method='raw_adc'))


def test_bh_zero_invalid_mode_mtreg_wrong_stage_and_original_quality():
    q=source('illuminance',0,'count',stage='raw',sensor='BH1750FVI',method='raw_register',quality='unknown')
    r=m.decode_bh1750(q,mode='low',mtreg=31,profile=P)
    assert r.value==0 and r.inputs[0].quality=='unknown'
    for changes in (dict(mode='bad',mtreg=69,profile=P),dict(mode='high',mtreg=30,profile=P),dict(mode='high',mtreg=True,profile=P)):
        with pytest.raises(m.MeasurementRejected):m.decode_bh1750(q,**changes)
    with pytest.raises(m.MeasurementRejected):m.decode_bh1750(source('illuminance',1,'lux',sensor='BH1750FVI',method='driver_lux'),mode='high',mtreg=69,profile=P)


def test_daily_zero_outside_and_invalid_options():
    s=ppfd_series(T,24)
    s=[(t,replace(r,value=0)) for t,r in s]
    out=m.integrate_daily_ppfd(s,local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600)
    assert out.result.value==0 and out.complete
    with pytest.raises(m.MeasurementRejected):m.integrate_daily_ppfd(s,local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=0)
    with pytest.raises(m.MeasurementRejected):m.integrate_daily_ppfd(s+[(T+timedelta(hours=25),replace(s[-1][1],inputs=(replace(s[-1][1].inputs[0],observed_at=T+timedelta(hours=25)),)))],local_date=T.date(),timezone_info=timezone.utc,max_gap_seconds=3600)


def test_mq_domains_and_gas_not_model_co2():
    circuit=m.DividerContext('sensor_series_load_to_ground',source('voltage',5,'V',channel='supply',sensor='circuit',method='reference'),source('resistance',10000,'ohm',channel='load',sensor='circuit',method='reference'),3.3,'calibrated ADC',1,.5,'reference')
    for bad in (0,5,6):
        with pytest.raises(m.MeasurementRejected):m.mq135_resistance(result('voltage',bad,'V'),circuit)
    with pytest.raises(m.MeasurementRejected):m.mq135_resistance(result('voltage',2,'V'),replace(circuit,adc_reference_v=.1))
    for args in ((1,0,1,0),(1,1,1e-320,1e308),(0,1,1,0)):
        with pytest.raises(m.MeasurementRejected):m.mq_estimate(*args,experimental=True)


def test_modbus_extremes_and_wrong_signed_config():
    kw=dict(register_ref='x',width=16,signed=True,byte_order='big',word_order='big',scale=.001,offset=0,scale_unit='°C/count',offset_unit='°C',raw_min=-32768,raw_max=32767,decoded_min=-32.768,decoded_max=32.767,kind='soil_temperature',unit='°C',sensor_variant='ZTS',method='modbus',profile=P)
    p=m.RegisterSpec(**kw)
    assert m.decode_modbus(source('soil_temperature',(32768,),'register',stage='raw',sensor='ZTS',method='modbus'),p).value==pytest.approx(-32.768)
    assert m.decode_modbus(source('soil_temperature',(32767,),'register',stage='raw',sensor='ZTS',method='modbus'),p).value==pytest.approx(32.767)
    with pytest.raises(m.MeasurementRejected):m.RegisterSpec(**dict(kw,signed=1))


def test_very_small_and_malformed_fit_rejects_consistently():
    for pairs in ([(1e-300,1),(2e-300,2),(3e-300,3)],[(1,2),(2,3),(3,4,5)],[(0,1),(1,2),(2,float('inf'))]):
        with pytest.raises(m.MeasurementRejected):m.fit_linear_evidence(pairs,reference_id='reference',profile_id='fit',profile_version='1')


def test_versioned_machine_readable_units_match_code():
    import json
    from pathlib import Path
    data=json.loads(Path('config/sensor_reference_profiles/f02-b3-1-r1-measurements-v1.json').read_text())
    assert data['schema_version']=='1.0.0' and data['all_model_eligible'] is False
    assert {k:tuple(v['units']) for k,v in data['kinds'].items()}==dict(m.MEASUREMENT_UNITS)


def test_material_underflow_coefficient_rejected():
    with pytest.raises(m.MeasurementRejected):m.LightEstimateSpec(P,'ppfd',1e-320,'µmol/m²/s/lux',0,1,'spectrum','experimental')
    with pytest.raises(m.MeasurementRejected):m.FlowCalibration(P,1e-320,0,1,'reference','synthetic')


def test_vpd_multi_input_provenance_preserves_calibration_and_indexes():
    t=replace(source('air_temperature',68,'°F',channel='air_t'),profile=P)
    r=m.convert_measurement(m.bme280_compensated(t),'°C')
    spec=m.LinearCalibration(P2,'air_temperature','°C','°C',1,0,'°C/°C','°C',-40,85,'synthetic','reference')
    r=m.calibrate_measurement(r,spec)
    h=source('relative_humidity',50,'%RH',channel='air_h',quality='good')
    out=m.derive_air_vpd(r,m.bme280_compensated(h),pair())
    assert out.inputs==(t,h) and out.value==pytest.approx(1.1691406)
    assert out.inputs[0].profile==P and out.transformations[2].profile==P2
    assert [step.input_indexes for step in out.transformations]==[(0,),(0,),(0,),(1,),(0,1)]


def test_calibration_pair_times_must_be_independent_and_aligned():
    pts=tuple(m.CalibrationPoint(source('air_temperature',x,'°C',channel='probe',time=T+timedelta(seconds=i)),source('air_temperature',x+1,'°C',node='ref',channel='r',time=T+timedelta(seconds=i))) for i,x in enumerate((1,2,3)))
    with pytest.raises(m.MeasurementRejected):m.fit_referenced_linear((pts[0],pts[0],pts[2]),profile=P,instrument_reference='x',max_pair_skew_seconds=0)
    drift=replace(pts[1],reference=replace(pts[1].reference,observed_at=T+timedelta(seconds=8)))
    with pytest.raises(m.MeasurementRejected):m.fit_referenced_linear((pts[0],drift,pts[2]),profile=P,instrument_reference='x',max_pair_skew_seconds=1)


def test_legacy_malformed_inputs_normalized_without_trusting_legacy_quality():
    for operation in (lambda:m.fit_linear([None]),lambda:m.decode_register(1,signed=True,profile=None,now=T),lambda:m.dli_reference(None,expected_seconds=86400,max_gap_seconds=900),lambda:m.fit_linear([(1e300,1),(-1e300,2)])):
        with pytest.raises(m.MeasurementRejected):operation()
    with pytest.raises(m.MeasurementRejected):m.LinearCalibration(P,[], '°C','°C',1,0,'°C/°C','°C',0,1,'synthetic','reference')
