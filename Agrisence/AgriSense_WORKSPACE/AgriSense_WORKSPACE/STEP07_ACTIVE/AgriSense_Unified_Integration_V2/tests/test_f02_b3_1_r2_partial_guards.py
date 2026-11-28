"""Adversarial offline regressions; these records are not authority tokens."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import pytest
from iot import sensor_math_reference as m
from iot.sensor_profile_catalog import _profile, canonical_digest

T = datetime(2026, 1, 1, tzinfo=timezone.utc)
P = m.ProfileIdentity('p', '1', 'a' * 64)
P2 = m.ProfileIdentity('p', '2', 'b' * 64)

def src(kind, value, unit, *, node='n', channel='c', location='plot', sensor='sensor', method='test', at=T, profile=None):
    return m.SourceEvidence('sim',node,channel,location,sensor,kind,method,value,unit,'decoded','ok',at,profile)

def test_linear_rejects_different_quantity_location_and_history():
    points=tuple(m.CalibrationPoint(src('air_temperature',x,'°C',at=T+timedelta(seconds=i)),src('air_temperature',x*2,'°C',node='ref',channel='r',at=T+timedelta(seconds=i))) for i,x in enumerate((1,2,3)))
    def fit(ps):return m.fit_referenced_linear(ps,profile=P,instrument_reference='offline',max_pair_skew_seconds=0)
    assert fit(points).fit.slope==pytest.approx(2)
    for mutate in (lambda r:replace(r,kind='pressure',unit='kPa'), lambda r:replace(r,location='other'),lambda r:replace(r,profile=P)):
        bad=(points[0],replace(points[1],reference=mutate(points[1].reference)),points[2])
        with pytest.raises(m.MeasurementRejected):fit(bad)
    bad=tuple(replace(p,reference=replace(p.reference,kind='pressure',unit='kPa')) for p in points)
    with pytest.raises(m.MeasurementRejected):fit(bad)

def test_counter_rejects_changed_profile_identity():
    a=src('flow_pulses',1,'count',profile=P)
    b=replace(a,value=2,profile=P2,observed_at=T+timedelta(seconds=1))
    with pytest.raises(m.MeasurementRejected):m.counter_delta(m.CounterObservation(a,'boot'),m.CounterObservation(b,'boot'),modulus=100,classification='no_wrap',classification_evidence='offline')

def test_flow_run_scope_and_interval():
    a=src('flow_pulses',100,'count',channel='pulse'); b=src('water_volume',1,'L',node='ref',channel='vol')
    run=m.FlowCalibrationRun('test','sim','plot','n','pulse','ref','vol',T-timedelta(seconds=1),T+timedelta(seconds=1),0)
    def fit(a,b):return m.fit_flow_reference(a,b,profile=P,reference_instrument='offline',run=run)
    assert fit(a,b).pulses_per_litre==100
    for bad in (replace(b,location='other'),replace(b,observed_at=T+timedelta(seconds=2)),replace(b,profile=P,quality='stale')):
        with pytest.raises(m.MeasurementRejected):fit(a,bad)

def test_gas_rejects_arbitrary_decoded_resistance():
    resistance=m.source_result(src('resistance',10000,'ohm',sensor='unrelated'))
    temp=m.source_result(src('air_temperature',20,'°C',channel='t',method='driver_compensated'))
    humidity=m.source_result(src('relative_humidity',50,'%RH',channel='h',method='driver_compensated'))
    fit=m.GasFit(P,'ammonia',10000,-.5,1,.5,2,1,1000,0,40,0,100,'offline','experimental')
    with pytest.raises(m.MeasurementRejected):m.mq135_experimental_gas(resistance,temp,humidity,fit=fit,policy=m.PairingPolicy(5,'plot',('driver_compensated',),('driver_compensated',)))

@pytest.mark.parametrize('kind,value,unit,stage,status', [('bogus','bad','silly','not-stage','supported'),('air_temperature','bad','°C','decoded','supported'),('air_temperature',20,'°C','raw','supported'),('air_temperature',None,'°C','decoded','unsupported')])
def test_result_invariants(kind,value,unit,stage,status):
    with pytest.raises(m.MeasurementRejected):m.MeasurementResult(kind,value,unit,stage,status,(src('air_temperature',20,'°C'),),())

def test_catalog_rejects_physical_and_inconsistent_status():
    raw=json.loads(Path('config/sensor_reference_profiles/f02-b3-1-candidate-v1.json').read_text())['profiles'][0]
    for verification,commissioning in [('physical_calibration','physically_commissioned'),('documented_uncommissioned','synthetic'),('synthetic','uncommissioned')]:
        p=dict(raw,verification_status=verification,commissioning_status=commissioning,calibration_evidence='untrusted')
        p['digest']=canonical_digest(p)
        with pytest.raises(m.MeasurementRejected):_profile(p)
