from datetime import datetime, timezone, timedelta
import math
import pytest
from iot.sensor_math_reference import (
    Coefficients, MeasurementRejected, Quantity, air_vpd_kpa, apply_linear,
    bh1750_lux, decode_register, dli_reference, estimate_irradiance,
    estimate_ppfd, exact_convert, fit_linear, flow_from_pulses, mq_estimate,
    mq_resistance, pulse_counter_delta, tank_float_state,
)

NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def profile(**kw):
    args=dict(profile_id='synthetic',version='1',quantity='soil_temp',input_unit='count',output_unit='°C',factor=.1,offset=0,factor_unit='°C/count',offset_unit='°C',valid_min=-32768,valid_max=32767,provenance='synthetic',status='synthetic',valid_from=NOW,valid_until=NOW+timedelta(days=1))
    args.update(kw);return Coefficients(**args)

def test_bme_conversions_and_vpd():
    assert exact_convert(Quantity('air_temperature',32,'°F','decoded','compensated'), '°C').value==0
    assert exact_convert(Quantity('pressure',100000,'Pa','decoded','compensated'), 'kPa').value==100
    assert exact_convert(Quantity('relative_humidity',0,'fraction','decoded','compensated'), '%RH').value==0
    assert air_vpd_kpa(20,50)==pytest.approx(1.1691406)
    assert air_vpd_kpa(20,100)==0
    with pytest.raises(MeasurementRejected): air_vpd_kpa(20,101)
    with pytest.raises(MeasurementRejected): exact_convert(Quantity('pressure',1000,'adc','raw','ADC'),'kPa')

@pytest.mark.parametrize('bad',[True,float('nan'),float('inf'),-float('inf'),'1'])
def test_reject_bad_numeric(bad):
    with pytest.raises(MeasurementRejected): Quantity('temperature',bad,'°C','decoded','test')
    with pytest.raises(MeasurementRejected): air_vpd_kpa(bad,50)

def test_register_signed_and_calibration():
    assert decode_register(65526,signed=True,profile=profile(),now=NOW).value==-1
    assert decode_register(0,signed=False,profile=profile(),now=NOW).value==0
    with pytest.raises(MeasurementRejected): decode_register(65535,signed=False,profile=profile(),now=NOW)
    with pytest.raises(MeasurementRejected): decode_register(1,signed=True,profile=profile(),now=NOW+timedelta(days=1))
    q=Quantity('soil_temp',2,'count','decoded','synthetic')
    result=apply_linear(q,profile(),NOW)
    assert result.value==pytest.approx(.2)
    with pytest.raises(MeasurementRejected): apply_linear(result,profile(),NOW)
    with pytest.raises(MeasurementRejected): profile(factor_unit='incorrect')
    assert fit_linear([(0,1),(1,3),(2,5)])==pytest.approx((2,1,0))
    with pytest.raises(MeasurementRejected): fit_linear([(1,2),(1,3)])

def test_bh1750_mode_and_light_estimates():
    q=bh1750_lux(120,mode='high',mtreg=69,driver_state='raw_counts')
    assert q.value==100
    assert bh1750_lux(120,mode='high2',mtreg=69,driver_state='raw_counts').value==50
    assert bh1750_lux(0,mode='low',mtreg=31,driver_state='raw_counts').value==0
    for kwargs in ({'mode':'high','mtreg':30,'driver_state':'raw_counts'},{'mode':'high','mtreg':69,'driver_state':'lux'},{'mode':'bad','mtreg':69,'driver_state':'raw_counts'}):
        with pytest.raises(MeasurementRejected): bh1750_lux(1,**kwargs)
    p=profile(quantity='illuminance',input_unit='lux',output_unit='µmol/m²/s',factor=.02,offset=0,factor_unit='µmol/m²/s/lux',offset_unit='µmol/m²/s',valid_min=0,valid_max=10000)
    ppfd=estimate_ppfd(q,p,NOW)
    assert ppfd.value==2 and not ppfd.model_eligible
    with pytest.raises(MeasurementRejected): estimate_ppfd(ppfd,p,NOW)
    assert estimate_irradiance(q,efficacy_lm_w=100,profile_id='x',version='1',provenance='synthetic').value==1

def test_dli_missing_coverage_and_gaps():
    q=Quantity('ppfd',100,'µmol/m²/s','decoded','synthetic')
    result=dli_reference([(NOW,q),(NOW+timedelta(seconds=300),q)],expected_seconds=600,max_gap_seconds=300)
    assert result['dli_mol']==pytest.approx(.03) and result['coverage']==.5 and not result['complete']
    result=dli_reference([(NOW,q),(NOW+timedelta(seconds=301),q)],expected_seconds=600,max_gap_seconds=300)
    assert result['rejected_intervals']==1 and result['dli_mol']==0

def test_mq_circuit_and_experimental_fit():
    assert mq_resistance(5,2.5,10000)==10000
    with pytest.raises(MeasurementRejected): mq_estimate(10000,10000,-.5,1)
    assert mq_estimate(10000,10000,-.5,1,experimental=True)==100
    with pytest.raises(MeasurementRejected): mq_resistance(5,0,10000)
    with pytest.raises(MeasurementRejected): mq_estimate(0,1,1,0,experimental=True)

def test_pulse_flow_reset_and_wrap():
    assert flow_from_pulses(0,1000,60)==(0,0)
    assert flow_from_pulses(100,1000,60)==pytest.approx((100,100))
    assert pulse_counter_delta(5,5,same_boot=True)==0
    assert pulse_counter_delta(98,2,same_boot=True,confirmed_wrap=True,modulus=100)==4
    with pytest.raises(MeasurementRejected): pulse_counter_delta(98,2,same_boot=True)
    with pytest.raises(MeasurementRejected): pulse_counter_delta(98,2,same_boot=False)

def test_float_polarity_and_contradiction():
    assert tank_float_state(False,False,active_high=True)=='below_low'
    assert tank_float_state(True,False,active_high=True)=='between_levels'
    assert tank_float_state(True,True,active_high=True)=='above_high'
    assert tank_float_state(False,True,active_high=True)=='contradictory_unknown'
    assert tank_float_state(None,True,active_high=True)=='missing_or_faulty'
    assert tank_float_state(False,False,active_high=False)=='above_high'
    with pytest.raises(MeasurementRejected): tank_float_state(1,0,active_high=True)
