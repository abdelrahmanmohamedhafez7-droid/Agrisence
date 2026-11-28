from datetime import datetime, timedelta, date, timezone
from zoneinfo import ZoneInfo
from dataclasses import FrozenInstanceError
import math
import pytest
from iot.sensor_math_reference import (Quantity, MeasurementRejected, exact_convert, air_vpd_measurement,
    bh1750_lux, decode_modbus_registers, tank_float_state_independent, integrate_ppfd_day,
    fit_linear_evidence, flow_from_pulses, pulse_counter_delta, mq_resistance, mq_estimate)
from iot.sensor_profile_catalog import ProfileCatalog, canonical_digest, _profile
import json
from pathlib import Path

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
PIN='0a18e085921f267bdc43f82e61824dbb672995399808ce5173d27d01c8210db2'

def catalog():return ProfileCatalog.from_packaged('f02-b3-1-candidate-v1.json',expected_sha256=PIN)

def test_sm01_provenance_through_exact_and_derived():
    t=Quantity('air_temperature',68,'°F','decoded','bme-1',source_quality='stale',method='driver_compensated',observed_at=NOW)
    h=Quantity('relative_humidity',50,'%RH','decoded','bme-2',source_quality='fault',method='driver_compensated',observed_at=NOW)
    tc=exact_convert(t,'°C');v=air_vpd_measurement(tc,h)
    assert tc.value==20 and tc.source_quality=='stale' and tc.source_unit=='°F' and tc.source_stage=='decoded'
    assert tc.provenance=='bme-1' and tc.transformations==('exact_units:1',)
    assert v.value==pytest.approx(1.1691406) and v.source_quality=='fault' and v.model_eligible is False
    assert any('bme-2:fault' in s for s in v.input_provenance)
    with pytest.raises(FrozenInstanceError):v.value=0
    with pytest.raises(MeasurementRejected):exact_convert(tc,'°C')

@pytest.mark.parametrize('quality',['fault','stale','unknown','unsupported'])
def test_sm01_unhealthy_quality_preserved_in_catalog(quality):
    q=Quantity('air_temperature',68,'°F','decoded','node',source_quality=quality,method='driver_compensated',observed_at=NOW)
    out=catalog().normalize(q,profile_id='bme280-air_temperature-f',version='1',now=NOW,sensor_model='BME280')
    assert out.source_quality==quality and out.source_unit=='°F' and out.provenance=='node'
    assert out.profile_id=='bme280-air_temperature-f' and not out.model_eligible


def test_sm02_reference_vpd_is_not_rule3_formula():
    from iot.sensor_math_reference import air_vpd_kpa
    from rules.rule3_dynamic import _vpd_kpa_air_estimate
    assert air_vpd_kpa(20,50)==pytest.approx(.5*.6108*math.exp(17.27*20/(20+237.3)))
    assert air_vpd_kpa(20,50)!=_vpd_kpa_air_estimate(20,50)
    assert air_vpd_kpa(20,100)==0


def test_sm03_pinned_profile_resolution_and_guards():
    c=catalog();q=Quantity('air_temperature',20,'°C','decoded','node',method='driver_compensated')
    r=c.normalize(q,profile_id='bme280-air_temperature-c',version='1',now=NOW,sensor_model='BME280')
    assert r.value==20 and r.derivation_status=='documented_uncommissioned'
    with pytest.raises(MeasurementRejected):c.normalize(r,profile_id='bme280-air_temperature-c',version='1',now=NOW,sensor_model='BME280')
    for kwargs in [dict(profile_id='missing',version='1',now=NOW,sensor_model='BME280'),dict(profile_id='bme280-air_temperature-c',version='2',now=NOW,sensor_model='BME280'),dict(profile_id='bme280-air_temperature-c',version='1',now=NOW,sensor_model='wrong'),dict(profile_id='bme280-air_temperature-c',version='1',now=datetime(2100,1,1,tzinfo=timezone.utc),sensor_model='BME280')]:
        with pytest.raises(MeasurementRejected):c.normalize(q,**kwargs)
    with pytest.raises(MeasurementRejected):ProfileCatalog.from_packaged('../x.json',expected_sha256=PIN)
    with pytest.raises(MeasurementRejected):ProfileCatalog.from_packaged('f02-b3-1-candidate-v1.json',expected_sha256='0'*64)
    p=c.resolve('bme280-air_temperature-c','1',now=NOW,sensor_model='BME280',measurement_type='air_temperature',method='driver_compensated',input_stage='decoded',input_unit='°C',output_unit='°C')
    with pytest.raises(TypeError):p.applicability['minimum']=-100
    with pytest.raises(FrozenInstanceError):p.version='2'


def test_profile_conflicting_digest_and_invalid_content(tmp_path,monkeypatch):
    path=Path('config/sensor_reference_profiles/f02-b3-1-candidate-v1.json')
    d=json.loads(path.read_text())['profiles'][0];a=_profile(d)
    bad=dict(d);bad['uncertainty']='changed';bad['digest']=canonical_digest(bad);b=_profile(bad)
    import hashlib
    import iot.sensor_profile_catalog as module
    (tmp_path/'iot').mkdir(); root=tmp_path/'config'/'sensor_reference_profiles'; root.mkdir(parents=True)
    monkeypatch.setattr(module,'__file__',str(tmp_path/'iot'/'sensor_profile_catalog.py'))
    data=json.dumps({'catalog_version':1,'profiles':[d,bad]}).encode();(root/'conflict.json').write_bytes(data)
    with pytest.raises(MeasurementRejected,match='conflicting'):ProfileCatalog.from_packaged('conflict.json',expected_sha256=hashlib.sha256(data).hexdigest())
    with pytest.raises(MeasurementRejected):ProfileCatalog([d])
    for key,value in [('digest','x'),('source_reference','invalid'),('formula','arbitrary_python'),('uncertainty','')]:
        bad=dict(d);bad[key]=value
        if key!='digest':bad['digest']=canonical_digest(bad)
        with pytest.raises(MeasurementRejected):_profile(bad)


def test_sm04_independent_polarity():
    assert tank_float_state_independent(True,True,low_active_high=True,high_active_high=False,commissioned=True)=='between_levels'
    assert tank_float_state_independent(False,False,low_active_high=True,high_active_high=False,commissioned=True)=='contradiction'
    assert tank_float_state_independent(None,False,low_active_high=True,high_active_high=False,commissioned=True)=='missing'
    assert tank_float_state_independent(True,False,low_active_high=True,high_active_high=False,commissioned=False)=='uncommissioned'


def test_sm05_units_and_bh1750():
    def q(k,v,u):return Quantity(k,v,u,'decoded','x')
    assert exact_convert(q('pressure',1000,'hPa'),'kPa').value==100
    assert exact_convert(q('soil_ec',1000,'µS/cm'),'dS/m').value==1
    assert exact_convert(q('soil_vwc',.3,'fraction'),'%VWC').value==30
    assert exact_convert(q('air_temperature',273.15,'K'),'°C').value==0
    assert exact_convert(q('relative_humidity',50,'%RH'),'fraction').value==.5
    assert bh1750_lux(120,mode='high2',mtreg=69,driver_state='raw_counts').value==50
    with pytest.raises(MeasurementRejected):bh1750_lux(65535,mode='high',mtreg=69,driver_state='raw_counts')
    with pytest.raises(MeasurementRejected):exact_convert(q('pressure',20,'°C'),'kPa')
    for bad in (True,float('nan'),float('inf')):
        with pytest.raises(MeasurementRejected):q('pressure',bad,'Pa')


def test_modbus_parameterized_and_evidence():
    kwargs=dict(width=32,signed=True,byte_order='big',word_order='big',scale=.01,offset=0,raw_min=-100000,raw_max=100000,decoded_min=-1000,decoded_max=1000,kind='soil_temperature',unit='°C',source='sensor',quality='unknown',method='variant_unverified',observed_at=NOW)
    q=decode_modbus_registers((65535,65436),**kwargs)
    assert q.value==-1 and q.source_quality=='unknown' and q.derivation_status=='uncommissioned'
    assert q.source_unit=='register' and q.source_stage=='raw'
    with pytest.raises(MeasurementRejected):decode_modbus_registers((1,2),**dict(kwargs,width=16))


def test_full_civil_day_dli_gaps_quality_and_duplicates():
    day=date(2026,1,1);start=datetime(2026,1,1,tzinfo=timezone.utc)
    q=Quantity('ppfd',100,'µmol/m²/s','decoded','reference',source_quality='ok')
    r=integrate_ppfd_day([(start,q),(start+timedelta(hours=1),q)],local_date=day,timezone_info=timezone.utc,max_gap_seconds=3600)
    assert r['dli_mol']==pytest.approx(.36) and r['covered_seconds']==3600 and r['coverage']==pytest.approx(1/24) and not r['complete']
    bad=Quantity('ppfd',100,'µmol/m²/s','decoded','reference',source_quality='stale')
    r=integrate_ppfd_day([(start,q),(start+timedelta(hours=1),bad)],local_date=day,timezone_info=timezone.utc,max_gap_seconds=3600)
    assert r['covered_seconds']==0 and not r['complete']
    with pytest.raises(MeasurementRejected):integrate_ppfd_day([(start,q),(start,q)],local_date=day,timezone_info=timezone.utc,max_gap_seconds=3600)
    r=integrate_ppfd_day([(start,q),(start+timedelta(hours=1),q)],local_date=day,timezone_info=timezone.utc,max_gap_seconds=100)
    assert r['rejected_intervals']==1
    dstday=date(2026,3,8);tz=ZoneInfo('America/New_York');a=datetime(2026,3,8,tzinfo=tz);b=datetime(2026,3,9,tzinfo=tz)
    r=integrate_ppfd_day([(a,q),(b,q)],local_date=dstday,timezone_info=tz,max_gap_seconds=90000)
    assert r['period_seconds']==23*3600 and r['coverage']==1


def test_fit_residual_and_invalid_domains():
    f=fit_linear_evidence([(0,1),(1,3),(2,6)],reference_id='synthetic',profile_id='fit',profile_version='1')
    assert (f.slope,f.intercept)==pytest.approx((2.5,5/6))
    assert f.residuals==pytest.approx((1/6,-1/3,1/6)) and f.rmse==pytest.approx(math.sqrt(1/18))
    for pairs in ([(0,1),(0,2),(1,3)],[(0,2),(1,2),(2,2)],[(1e15,1),(1e15+1,2),(1e15+2,3)]):
        with pytest.raises(MeasurementRejected):fit_linear_evidence(pairs,reference_id='synthetic',profile_id='x',profile_version='1')


def test_flow_and_mq_domain():
    assert flow_from_pulses(100,1000,60)==pytest.approx((100,100))
    assert flow_from_pulses(0,1000,60)==(0,0)
    assert pulse_counter_delta(98,2,same_boot=True,confirmed_wrap=True,modulus=100)==4
    for args in [dict(previous=98,current=2,same_boot=True),dict(previous=4,current=5,same_boot=True,modulus=4),dict(previous=1,current=1,same_boot=False)]:
        with pytest.raises(MeasurementRejected):pulse_counter_delta(**args)
    assert mq_resistance(5,2.5,10000)==10000
    with pytest.raises(MeasurementRejected):mq_resistance(5,0,10000)
    with pytest.raises(MeasurementRejected):mq_estimate(1,1,0,0,experimental=True)


def test_b2_channel_reference_resolves_exact_catalog_version():
    from iot.f02_registry import ChannelBinding
    c=catalog()
    ch=ChannelBinding('air','farm','plot',measurement_type='air_temperature',method='driver_compensated',native_unit='°C',canonical_unit='°C',profile_id='bme280-air_temperature-c',profile_version='1')
    p=c.resolve_binding(ch,now=NOW,sensor_model='BME280',input_stage='decoded')
    assert p.id==ch.profile_id and p.version==ch.profile_version
    from dataclasses import replace
    for bad in (replace(ch,profile_id=None),replace(ch,profile_version='2'),replace(ch,canonical_unit='K'),replace(ch,measurement_type='pressure')):
        with pytest.raises(MeasurementRejected):c.resolve_binding(bad,now=NOW,sensor_model='BME280',input_stage='decoded')


def test_typed_switches_fault_never_authorizes_pump():
    from iot.sensor_math_reference import SwitchReading, interpret_switches
    low=SwitchReading(True,'low','ok',True,True,NOW)
    high=SwitchReading(True,'high','fault',False,True,NOW)
    result=interpret_switches(low,high)
    assert result.state=='fault_or_unknown' and result.pump_authorized is False and result.high==high
    from dataclasses import replace
    assert interpret_switches(low,replace(high,quality='ok')).state=='between_levels'
    assert interpret_switches(low,replace(high,commissioned=False)).state=='uncommissioned'


def test_dli_long_fall_dst_day_uses_actual_25_hours():
    tz=ZoneInfo('America/New_York');day=date(2026,11,1)
    start=datetime(2026,11,1,tzinfo=tz).astimezone(timezone.utc)
    q=Quantity('ppfd',100,'µmol/m²/s','decoded','reference',source_quality='ok')
    samples=[(start+timedelta(hours=i),q) for i in range(26)]
    r=integrate_ppfd_day(samples,local_date=day,timezone_info=tz,max_gap_seconds=3600)
    assert r['period_seconds']==90000 and r['coverage']==1 and r['complete']
    assert r['dli_mol']==pytest.approx(9)
