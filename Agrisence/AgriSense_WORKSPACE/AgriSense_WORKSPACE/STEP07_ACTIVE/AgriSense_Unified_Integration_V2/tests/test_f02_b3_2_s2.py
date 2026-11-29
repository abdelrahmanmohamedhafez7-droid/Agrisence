"""Independent S2 inventory, mutation and real scalar-boundary probes.

Rule3 context and measurements remain distinct, unavailable, and non-authoritative.
"""
import ast
import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from config.settings import SELECTED_FEATURES
from data_collection.data_buffer import DataBuffer, ReadingIntervalRestarted
from preprocessing.data_validator import DataValidator
from preprocessing.feature_compatibility import (EvidenceNotEligible, _consumer_feature,
    assess_climate_window, guard_consumer_evidence)
from iot.sensor_math_reference import Quantity, source_result
from test_f02_b3_2_feature_compatibility import sample

ROOT = Path(__file__).resolve().parents[1]
M = json.loads((ROOT/'config/f02_b3_2_feature_contracts.json').read_text())
# Deliberately independent of the generator and its aliases.
RAW = ('Tair','Rhair','CO2air','VentLee','Ventwind','Tout','Rhout','Windsp','Rain','Iglob')
FAMILIES = {'raw_'+x for x in RAW} | {'history','tomato_engineering','tomato_output',
    'cucumber_engineering','cucumber_output','routing','rule3_air','rule3_outside',
    'rule3_co2','lux_ppfd','dli','vpd','rule3_forecast','rule3_context',
    'rule3_device','rule3_soil','workflow'}
FIELDS = {'consumer','entry_point','path','category','required_optional_conditional',
    'type_unit_shape','validation_transformation','source_method','time_location',
    'training_semantics','inventory_availability','missing_incompatible',
    'compatibility_decision','executable_test','final_disposition'}


def audit(rows):
    names = [r.get('family') for r in rows]
    assert len(names) == len(set(names))
    assert set(names) == FAMILIES
    for r in rows:
        assert all(isinstance(r.get(f),str) and r[f].strip() for f in FIELDS)
        assert r['final_disposition'] in {'IMPLEMENTED_AND_VERIFIED',
            'EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED','NOT_APPLICABLE_WITH_REASON','INCOMPLETE_WITH_REPRODUCTION'}
        file, sep, node = r['executable_test'].partition('::')
        assert sep and (ROOT/file).is_file(), r
        functions = {x.name for x in ast.walk(ast.parse((ROOT/file).read_text()))
                     if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))}
        assert node.split('[')[0] in functions, r


def test_independent_ledger_and_mutations():
    rows = M['s2_contract_coverage']; audit(rows)
    for mutate in ('missing','duplicate','test','empty'):
        altered = copy.deepcopy(rows)
        if mutate == 'missing': altered.pop()
        if mutate == 'duplicate': altered.append(copy.deepcopy(altered[0]))
        if mutate == 'test': altered[0]['executable_test'] = 'tests/test_f02_b3_2_s2.py::test_nonexistent'
        if mutate == 'empty': altered[0]['inventory_availability'] = ''
        with pytest.raises(AssertionError): audit(altered)
    journeys = M['s2_journey_applicability']
    assert {(x['environment'], x['scenario']) for x in journeys} == {
        (e,s) for e in ('open_field','greenhouse')
        for s in ('recommend_crop','plant_selected_crop','monitor_existing_crop')}
    assert sum(x['disposition']=='NOT_APPLICABLE_WITH_REASON' for x in journeys) == 5
    assert all(x['reason'] and x['executable_test'] for x in journeys)


def rows():
    base = datetime.now(timezone.utc)-timedelta(minutes=25)
    values = dict(zip(RAW, (23,50,435,0,0,18,60,2,0,100)))
    return [dict(values,timestamp=base+timedelta(minutes=5*i)) for i in range(6)]


def test_raw_contract_independent_of_matrix():
    assert tuple(SELECTED_FEATURES) == RAW == tuple(M['raw_climate_order'])
    assert DataValidator().validate(rows()) == [[23.,50.,435.,0.,0.,18.,60.,2.,0.,100.]] * 6
    for name in RAW:
        r=rows(); del r[3][name]
        with pytest.raises(ValueError, match='missing features'): DataValidator().validate(r)
    for name in ('VentLee','Ventwind','Windsp','Rain'):
        assert M['contracts'][name]['quantity'] is None and M['contracts'][name]['unit'] is None


@pytest.mark.parametrize('feature', RAW)
@pytest.mark.parametrize('kind', ['source','quantity'])
def test_typed_input_rejected_with_identity_at_real_climate_boundaries(feature, kind):
    evidence = source_result(sample()) if kind == 'source' else Quantity('air_temperature',23,'°C','decoded','fixture')
    r=rows(); r[0][feature]=evidence
    for call in (lambda: DataValidator().validate(r), lambda: DataBuffer().add_reading(r[0])):
        with pytest.raises(EvidenceNotEligible) as exc: call()
        assert exc.value.decision.evidence is evidence
        assert exc.value.decision.consumer_feature == feature
        assert not exc.value.decision.physical_model_eligible
    assert r[0][feature] is evidence


def test_cadence_and_buffer_mutations():
    for delta, valid in ((294,True),(306,True),(293,False),(307,False),(0,False)):
        r=rows()
        for i in range(1,6): r[i]['timestamp']=r[0]['timestamp']+timedelta(seconds=delta*i)
        if valid: assert len(DataValidator().validate(r))==6
        else:
            with pytest.raises(ValueError): DataValidator().validate(r)
    b=DataBuffer(); r=rows(); b.add_reading(r[0]); r[1]['timestamp']+=timedelta(seconds=7)
    with pytest.raises(ReadingIntervalRestarted): b.add_reading(r[1])
    assert len(b)==1 and list(b.buffer)[0]['timestamp']==r[1]['timestamp']


def test_climate_window_wrappers_and_time_profile_diagnostics():
    r=rows(); evidence=source_result(sample()); r[0]['Tair']=evidence
    decision=assess_climate_window(r,farm='f',plot='p')
    assert decision.outcome=='unavailable' and decision.evidence is r
    assert decision.feature_decisions[0][0].evidence is evidence
    assert not decision.physical_model_eligible
    r[1]['timestamp']+=timedelta(seconds=7)
    assert 'invalid_interval' in assess_climate_window(r,farm='f',plot='p').reasons


def test_engineered_feature_order_and_scaling_contract():
    from preprocessing.feature_engineering import FeatureEngineering
    import numpy as np
    x=np.arange(60,dtype=float).reshape(6,10)
    expected=[]
    for c in range(10):
        v=x[:,c]; expected += [v.mean(),v.std(),v.min(),v.max(),v[-1]-v[0],(v[-1]-v[0])/25]
    assert np.allclose(FeatureEngineering().transform(x), expected)
    assert len(M['tomato_catboost_code_order'])==120


@pytest.mark.parametrize('consumer,path,feature,kwargs', [
 ('rule3','args[0]','rule3.context_crop',None), ('rule3','args[1]','rule3.context_stage',None),
 ('rule3','args[2]','rule3.context_local_dt',None),
 ('rule3','forecast.temp_10m','rule3.forecast_temp_10m',{'forecast':{'temp_10m':None}}),
 ('rule3','devices.vent.healthy','rule3.device_healthy',{'devices':{'vent':{'healthy':None}}}),
 ('greenhouse_request','args[0].config.forecast.rh_10m','rule3.forecast_rh_10m',None),
])
def test_rule3_context_and_forecast_mappings(consumer,path,feature,kwargs):
    assert _consumer_feature(consumer,path)==feature
    evidence=source_result(sample())
    if kwargs:
        if 'forecast' in kwargs: kwargs['forecast']['temp_10m']=evidence
        else: kwargs['devices']['vent']['healthy']=evidence
        with pytest.raises(EvidenceNotEligible) as exc: guard_consumer_evidence(consumer,**kwargs)
        assert exc.value.decision.evidence is evidence
        assert exc.value.decision.consumer_feature==feature
        assert exc.value.decision.dimensional_status=='non_measurement'
        assert not exc.value.decision.physical_model_eligible


@pytest.mark.parametrize('position,expected_path,feature', [(5,'args[5][0][1].value','rule3.ppfd'),
    (6,'args[6].value','rule3.co2'), (8,'args[8].value','rule3.outside_temperature'), (12,'args[12].value','rule3.outside_humidity')])
def test_actual_rule3_positional_measurement_gap(position, expected_path, feature):
    from rules.backend_adapter import assess_greenhouse
    from rules.common import Reading
    evidence=source_result(sample())
    args=['tomato','vegetative',datetime.now(timezone.utc),None,None]
    args += [None] * (position+1-len(args))
    args[position] = [(datetime.now(timezone.utc),Reading(evidence,'°C'))] if position==5 else Reading(evidence,'°C')
    with pytest.raises(EvidenceNotEligible) as exc:
        assess_greenhouse(*args)
    assert exc.value.path==expected_path
    assert exc.value.decision.consumer_feature==feature
    assert exc.value.decision.evidence is evidence and not exc.value.decision.physical_model_eligible
