"""S1 executable checks; explicit remaining coverage is not S1 acceptance."""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from iot.sensor_math_reference import Quantity, source_result, convert_measurement
from preprocessing.feature_compatibility import (assess_candidate, _consumer_feature,
    EvidenceNotEligible, guard_consumer_evidence, separate_optional_rule1_nutrients)
from rules.rule1_soil_analysis import RANGES
from rules.rule2_comprehensive import _normalize_ec
from test_f02_b3_2_feature_compatibility import sample
from test_six_journey_contracts import _req

ROOT = Path(__file__).resolve().parents[1]
M = json.loads((ROOT / 'config/f02_b3_2_feature_contracts.json').read_text())


def test_generated_rule1_fields_and_regression_code_ranges():
    subprocess.run([sys.executable, str(ROOT/'scripts/generate_f02_b3_2_partial_matrix.py'), '--check'], check=True)
    fields = M['s1_soil_and_suitability']['rule1_fields']
    assert set(fields) == set(RANGES) and M['status'].startswith('PARTIAL')
    for name, (lo, hi, unit) in RANGES.items():
        assert fields[name]['code_range'] == {'min':lo,'max':hi,'unit':unit}
        assert fields[name]['engineering_unit'] == (None if name in ('salinity','tds') else unit)
    assert {fields[x]['raw_register_path'] for x in fields} == {f'raw_registers.0x{i:04x}' for i in range(9)}


@pytest.mark.parametrize('field', list(RANGES))
def test_known_paths_are_anchored_and_raw_distinct(field):
    f = M['s1_soil_and_suitability']['rule1_fields'][field]
    target = 'rule1.reported_' + field if field in ('nitrogen','phosphorus','potassium') else 'rule1.'+field
    assert _consumer_feature('rule1','args[0].'+f['measurement_path']) == target
    assert _consumer_feature('rule1','args[0].'+f['measurement_path']+'.value') == target
    assert _consumer_feature('rule1','args[0].'+f['raw_register_path']) == 'rule1.raw_'+field
    assert _consumer_feature('rule1','args[0].unrelated.'+f['measurement_path']) == 'rule1.unmapped_input'
    assert _consumer_feature('rule1','args[0].unrelated.'+field) == 'rule1.unmapped_input'
    if field in ('ph','ec','soil_moisture','soil_temperature','nitrogen','phosphorus','potassium'):
        assert _consumer_feature('rule2','soil_result.readings.'+field+'.value') == 'rule2.'+field
        assert _consumer_feature('rule2','soil_result.unrelated.readings.'+field+'.value') == 'rule2.unmapped_input'


def test_actual_legacy_raw_map_and_decoded_override():
    from services.preplanting_service import analyze_soil
    raw = {'0x0000':450, '0x0001':235, '0x0002':1000, '0x0003':62,
           '0x0004':100, '0x0005':120, '0x0006':140, '0x0007':3, '0x0008':4}
    result = analyze_soil({'raw_registers':raw, 'measurements':{'ph':6.4}})
    expected = {'soil_moisture':45.,'soil_temperature':23.5,'ec':1000.,'ph':6.4,
                'nitrogen':100.,'phosphorus':120.,'potassium':140.,'salinity':3.,'tds':4.}
    assert {k:v['value'] for k,v in result['readings'].items()} == expected
    assert result['npk_interpretation']['independent_measurement'] is False
    assert result['readings']['salinity']['unit'] == 'sensor_unit'
    assert result['readings']['tds']['unit'] == 'sensor_unit'


def test_ec_exact_conversion_diagnostic_does_not_grant_execution():
    original = source_result(sample(kind='soil_ec', unit='µS/cm', value=1000, sensor='ZTS-3002', method='saturated_paste'))
    converted = convert_measurement(original,'dS/m')
    assert converted.value == 1 and original.value == 1000
    assert _normalize_ec(1000,'µS/cm','mS/cm') == (1.,None)
    for feature in ('rule1.ec','rule2.ec'):
        exact = assess_candidate(feature,original)
        compatible = assess_candidate(feature,converted)
        assert exact.dimensional_status == 'dimensionally_compatible'
        assert compatible.dimensional_match and compatible.dimensional_status == 'dimensionally_compatible_exact_conversion_required'
        assert compatible.evidence is converted and not compatible.physical_model_eligible
        wrong = Quantity('soil_ec',1,'W/m²','decoded','test')
        assert 'incompatible_unit' in assess_candidate(feature,wrong).reasons
        wrong_kind = source_result(sample(kind='soil_ph', unit='pH', value=6.2))
        assert 'incompatible_quantity' in assess_candidate(feature,wrong_kind).reasons
    with pytest.raises(EvidenceNotEligible) as exc:
        guard_consumer_evidence('rule1',{'measurements':{'ec':converted}})
    assert exc.value.decision.evidence is converted
    assert assess_candidate('rule2.ec',original).method_status == 'reported_comparable_unverified'
    bad_method = source_result(sample(kind='soil_ec', unit='µS/cm', value=1000, method='device', sensor='ZTS-3002'))
    assert assess_candidate('rule2.ec',bad_method).method_status == 'incompatible'


@pytest.mark.parametrize('name,reg',[('nitrogen','0x0004'),('phosphorus','0x0005'),('potassium','0x0006')])
def test_all_optional_nutrients_preserve_identity_and_block_fallback(name,reg):
    evidence = source_result(sample(kind='device_'+name, unit='mg/kg', value=100, sensor='ZTS-3002', method='unverified'))
    soil = {'measurements':{'ph':6.2,name:evidence}}
    clean, decisions = separate_optional_rule1_nutrients(soil)
    assert soil['measurements'][name] is evidence and name not in clean['measurements']
    assert decisions[0][1].evidence is evidence and not decisions[0][1].physical_model_eligible
    soil['raw_registers'] = {reg:111}
    clean, decisions = separate_optional_rule1_nutrients(soil)
    assert not decisions and clean is soil
    with pytest.raises(EvidenceNotEligible) as exc:
        guard_consumer_evidence('rule1',clean)
    assert exc.value.decision.evidence is evidence
    nested = {'measurements':{name:{'value':evidence}}}
    clean, decisions = separate_optional_rule1_nutrients(nested)
    assert not decisions
    with pytest.raises(EvidenceNotEligible) as exc:
        guard_consumer_evidence('rule1',clean)
    assert exc.value.decision.consumer_feature == 'rule1.reported_'+name
    assert exc.value.decision.evidence is evidence


def test_service_scope_and_future_are_diagnostic_not_authority():
    from services.preplanting_service import evaluate_preplanting
    future = datetime.now(timezone.utc) + timedelta(hours=1)
    evidence = source_result(sample(kind='soil_ph',unit='pH',value=6.2, sensor='ZTS-3002',farm='other',at=future))
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_preplanting({'environment':'open_field','farm':'f','plot':'p','soil':{'measurements':{'ph':evidence}}})
    decision = exc.value.decision
    assert decision.evidence is evidence and decision.scope_status == 'mismatch' and decision.time_status == 'invalid'
    assert not decision.physical_model_eligible and not decision.actuator_authorized


@pytest.mark.parametrize('environment',['open_field','greenhouse'])
@pytest.mark.parametrize('scenario',['recommend_crop','plant_selected_crop','monitor_existing_crop'])
def test_optional_nutrient_is_isolated_in_all_s1_journeys(environment,scenario):
    from api.unified_workflow import WorkflowRequest, _result
    request = _req(environment, scenario, None if scenario == 'recommend_crop' else 'tomato')
    evidence = source_result(sample(kind='device_potassium',unit='mg/kg',value=100,sensor='ZTS-3002',method='unverified'))
    request['soil']['measurements']['potassium'] = evidence
    out = _result(WorkflowRequest.model_validate(request))
    if scenario == 'monitor_existing_crop':
        result = out['soil_monitoring']; summary = result['input_compatibility']
        assert 'rule2_team_crop_suitability' not in out['executed_components']
    else:
        result = out['pre_planting']['results']['rule1']; summary = out['pre_planting']['input_compatibility']
        assert 'rule2_team_crop_suitability' in out['executed_components']
        assert 'rule4_team_irrigation' not in out['executed_components']
    assert result['readings']['ph']['value'] == 6.2 and 'potassium' not in result['readings']
    assert summary['excluded_optional_measurements'][0]['path'] == 'soil.measurements.potassium'
    assert not summary['excluded_optional_measurements'][0]['physical_model_eligible']
    assert not out['safety']['actuator_execution_performed']


@pytest.mark.parametrize('name', ['air_temperature','air_humidity','co2_ppm','dli_mol'])
def test_rule2_greenhouse_observation_paths(name):
    assert _consumer_feature('rule2','args[0].'+name+'.value') == 'rule2.unmapped_input'
    assert _consumer_feature('rule2','environmental_observations.'+name) == 'rule2.'+name
    assert _consumer_feature('rule2','weather.'+name) != 'rule2.'+name


def test_rule2_weather_paths_are_not_soil_or_greenhouse_observations():
    assert _consumer_feature('rule2','args[1].air_temperature_c') == 'rule2.unmapped_input'
    assert _consumer_feature('rule2','weather.temperature.value') == 'rule2.weather_temperature'
    assert _consumer_feature('rule2','weather.unrelated.air_temperature_c') == 'rule2.unmapped_input'


@pytest.mark.parametrize('name,reg',[('nitrogen','0x0004'),('phosphorus','0x0005'),('potassium','0x0006')])
@pytest.mark.parametrize('environment',['open_field','greenhouse'])
@pytest.mark.parametrize('scenario',['recommend_crop','plant_selected_crop','monitor_existing_crop'])
def test_actual_journey_does_not_replace_rejected_nutrient_with_raw(name,reg,scenario,environment):
    from api.unified_workflow import WorkflowRequest, _result
    request = _req(environment, scenario, None if scenario == 'recommend_crop' else 'tomato')
    evidence = source_result(sample(kind='device_'+name,unit='mg/kg',value=100,sensor='ZTS-3002',method='unverified'))
    request['soil']['measurements'][name] = evidence
    request['soil']['raw_registers'] = {reg:123}
    out = _result(WorkflowRequest.model_validate(request))
    soil = out['soil_monitoring'] if scenario == 'monitor_existing_crop' else out['pre_planting']['results']['rule1']
    info = soil['input_compatibility'] if scenario == 'monitor_existing_crop' else out['pre_planting']['input_compatibility']
    assert name not in soil['readings'] and reg not in soil['raw_registers']
    assert soil['readings']['ph']['value']==6.2
    assert 'raw_register_fallback_suppressed' in info['excluded_optional_evidence'][0]['reasons']
    assert request['soil']['measurements'][name] is evidence
    assert not out['safety']['actuator_execution_performed']


@pytest.mark.parametrize('environment',['open_field','greenhouse'])
@pytest.mark.parametrize('scenario',['recommend_crop','plant_selected_crop','monitor_existing_crop'])
def test_missing_core_and_optional_remain_distinct_in_s1_journeys(environment,scenario):
    from api.unified_workflow import WorkflowRequest, _result
    req = _req(environment,scenario,None if scenario == 'recommend_crop' else 'tomato')
    del req['soil']['measurements']['ec']
    out = _result(WorkflowRequest.model_validate(req))
    result = out['soil_monitoring'] if scenario == 'monitor_existing_crop' else out['pre_planting']['results']['rule1']
    assert 'ec' in result['missing'] and 'nitrogen' in result['missing']
    assert result['readings']['ph']['value'] == 6.2 and 'ec' not in result['readings']
    if scenario != 'monitor_existing_crop':
        detail = out['pre_planting']['context']['completeness']
        assert 'ec' in detail['required_missing'] and 'nitrogen' in detail['optional_missing']
        assert detail['completeness'] == 'partial'
    assert not out['safety']['actuator_execution_performed']


@pytest.mark.parametrize('environment',['open_field','greenhouse'])
@pytest.mark.parametrize('scenario',['recommend_crop','plant_selected_crop','monitor_existing_crop'])
@pytest.mark.parametrize('kind,unit', [('soil_ph','pH'),('soil_vwc','%VWC'),('soil_ph','lux')])
def test_core_evidence_never_extracted_in_s1_journeys(environment,scenario,kind,unit):
    from api.unified_workflow import WorkflowRequest, _result
    req = _req(environment,scenario,None if scenario == 'recommend_crop' else 'tomato')
    evidence = Quantity(kind,6.2,unit,'decoded','synthetic')
    req['soil']['measurements']['ph'] = evidence
    if scenario == 'monitor_existing_crop':
        out = _result(WorkflowRequest.model_validate(req))
        decision = out['soil_monitoring']['input_compatibility']
        assert out['soil_monitoring']['status'] == 'input_evidence_unavailable'
        assert decision['feature'] == 'rule1.ph' and not decision['physical_model_eligible']
        assert 'rule2_team_crop_suitability' not in out['executed_components']
        assert not out['safety']['actuator_execution_performed']
    else:
        with pytest.raises(EvidenceNotEligible) as exc:
            _result(WorkflowRequest.model_validate(req))
        assert exc.value.decision.evidence is evidence and not exc.value.decision.physical_model_eligible
        if kind != 'soil_ph': assert 'incompatible_quantity' in exc.value.decision.reasons
        if unit != 'pH': assert 'incompatible_unit' in exc.value.decision.reasons
