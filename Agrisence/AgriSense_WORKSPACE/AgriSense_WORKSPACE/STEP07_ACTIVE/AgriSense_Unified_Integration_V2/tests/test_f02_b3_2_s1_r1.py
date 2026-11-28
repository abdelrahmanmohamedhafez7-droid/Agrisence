"""S1-R1 real consumer safety/independence; not full S1 closure."""
import json
from datetime import datetime, timezone, timedelta
import pytest
from iot.sensor_math_reference import source_result, Quantity
from preprocessing.feature_compatibility import (_consumer_feature, separate_optional_s1_evidence,
    EvidenceNotEligible)
from test_f02_b3_2_feature_compatibility import sample
from test_six_journey_contracts import _req

NAMES = ('nitrogen','phosphorus','potassium')
REGS = dict(zip(NAMES, ('0x0004','0x0005','0x0006')))


def nutrient(name):
    return source_result(sample(kind='device_'+name, unit='mg/kg', value=100,
                                sensor='ZTS-3002', method='unverified'))


@pytest.mark.parametrize('name', NAMES)
@pytest.mark.parametrize('environment', ['open_field','greenhouse'])
@pytest.mark.parametrize('scenario', ['recommend_crop','plant_selected_crop','monitor_existing_crop'])
def test_structured_rejection_preserves_precedence_with_bare_and_raw(name,environment,scenario):
    from api.unified_workflow import WorkflowRequest, _result
    request = _req(environment, scenario, None if scenario == 'recommend_crop' else 'tomato')
    evidence = nutrient(name)
    request['soil']['measurements'][name] = 17
    request['soil']['raw_registers'] = {REGS[name]: 44}
    request['soil']['nutrients'] = {name: {'value': evidence, 'unit':'mg/kg', 'method':'device_register'}}
    clean, decisions, texture = separate_optional_s1_evidence(request['soil'])
    assert not texture and decisions[0][1].evidence is evidence
    assert request['soil']['nutrients'][name]['value'] is evidence
    assert clean['nutrients'][name] == {'value':None}
    result = _result(WorkflowRequest.model_validate(request))
    if scenario == 'monitor_existing_crop':
        soil = result['soil_monitoring']; compatibility = soil['input_compatibility']
        assert 'rule2_team_crop_suitability' not in result['executed_components']
        nutrition = result['nutrition_assessment']
    else:
        pre = result['pre_planting']; soil = pre['results']['rule1']; compatibility = pre['input_compatibility']
        nutrition = pre['nutrition_assessment']
        assert 'rule2_team_crop_suitability' in result['executed_components']
        assert 'rule4_team_irrigation' not in result['executed_components']
    assert soil['readings']['ph']['value'] == 6.2
    assert soil['readings'][name]['value'] == 17 # bare input stays distinct, never a substitute
    record = next(row for row in nutrition['ineligible'] if row['nutrient']==name)
    assert record['eligibility']=='input_evidence_unavailable' and record['value'] is None
    assert record['conflict_status']=='not_assessable_rejected_evidence'
    assert not any(row['nutrient']==name for row in nutrition['eligible'])
    assert compatibility['excluded_optional_evidence'][0]['path']=='soil.nutrients.'+name+'.value'
    assert not result['safety']['actuator_execution_performed']
    json.dumps(result)  # no evidence object reaches public output


def test_all_structured_nutrients_and_metadata_are_isolated_individually():
    from services.preplanting_service import evaluate_preplanting
    values = {name:nutrient(name) for name in NAMES}
    soil = {'measurements':{'ph':6.2}, 'nutrients':{name:{'value':val} for name,val in values.items()}}
    clean, decisions, _ = separate_optional_s1_evidence(soil)
    assert {path for path,_ in decisions} == {'soil.nutrients.'+name+'.value' for name in NAMES}
    assert all(next(d for path,d in decisions if path.endswith(name+'.value')).evidence is values[name] for name in NAMES)
    out = evaluate_preplanting({'environment':'open_field','soil':soil})
    assert len(out['input_compatibility']['excluded_optional_evidence']) == 3
    assert {x['nutrient'] for x in out['nutrition_assessment']['ineligible']} == set(NAMES)
    assert all(x['eligibility'] == 'input_evidence_unavailable' for x in out['nutrition_assessment']['ineligible'])
    assert out['results']['rule1']['readings']['ph']['value'] == 6.2


@pytest.mark.parametrize('name', NAMES)
def test_nested_measurement_is_separate_only_when_no_raw_fallback(name):
    evidence=nutrient(name)
    original={'measurements':{'ph':6.2,name:{'value':evidence}}}
    clean, decisions, _ = separate_optional_s1_evidence(original)
    assert name not in clean['measurements'] and decisions[0][1].evidence is evidence
    assert original['measurements'][name]['value'] is evidence
    original['raw_registers'] = {REGS[name]:44}
    clean, decisions, _ = separate_optional_s1_evidence(original)
    assert name not in clean['measurements'] and REGS[name] not in clean['raw_registers']
    assert decisions[0][1].evidence is evidence and 'raw_register_fallback_suppressed' in decisions[0][1].reasons
    from services.preplanting_service import evaluate_preplanting
    out = evaluate_preplanting({'environment':'open_field','soil':original})
    assert name not in out['results']['rule1']['readings'] and REGS[name] not in out['results']['rule1']['raw_registers']
    assert out['results']['rule1']['readings']['ph']['value']==6.2
    assert original['measurements'][name]['value'] is evidence and original['raw_registers'][REGS[name]]==44


@pytest.mark.parametrize('scenario',['recommend_crop','monitor_existing_crop'])
def test_texture_typed_input_does_not_suppress_soil_or_nutrition(scenario):
    from api.unified_workflow import WorkflowRequest, _result
    request = _req('open_field',scenario,None if scenario == 'recommend_crop' else 'tomato')
    evidence = Quantity('air_temperature',10,'°C','decoded','synthetic')
    request['soil']['particle_size']={'sand_pct':evidence,'silt_pct':40,'clay_pct':20}
    out=_result(WorkflowRequest.model_validate(request))
    texture = out['soil_texture']
    assert texture['status']=='input_evidence_unavailable' and texture['classification'] is None
    assert texture['input_compatibility'][0]['path']=='soil.particle_size.sand_pct'
    soil=out['soil_monitoring'] if scenario=='monitor_existing_crop' else out['pre_planting']['results']['rule1']
    assert soil['readings']['ph']['value']==6.2
    assert out['nutrition_assessment'] is not None
    assert not out['safety']['actuator_execution_performed']


def test_specific_paths_and_argument_bindings():
    assert _consumer_feature('rule2','soil_result.readings.salinity.value')=='rule2.salinity'
    assert _consumer_feature('rule2','soil_result.readings.tds.value')=='rule2.tds'
    for name,reg in REGS.items():
        assert _consumer_feature('greenhouse_request','args[0].context.soil_analysis.measurements.'+name)=='rule1.reported_'+name
        assert _consumer_feature('greenhouse_request','args[0].context.soil_analysis.raw_registers.'+reg)=='rule1.raw_'+name
        assert _consumer_feature('rule1','args[0].nutrients.'+name+'.value')=='nutrition.structured_'+name
    assert _consumer_feature('greenhouse_request','args[0].context.soil_analysis.measurements.ph')=='rule1.ph'
    assert _consumer_feature('greenhouse_request','args[0].context.soil_analysis.measurements.soil_moisture')=='rule1.soil_moisture'
    assert _consumer_feature('greenhouse_request','args[0].readings.soil_moisture.value')=='rule4.soil_moisture'
    assert _consumer_feature('rule2','args[0].air_temperature.value')=='rule2.unmapped_input'
    assert _consumer_feature('rule2','environmental_observations.air_temperature.value')=='rule2.air_temperature'
    assert _consumer_feature('rule2','weather.air_temperature_c')=='rule2.weather_temperature'
    assert _consumer_feature('rule1','args[0].unrelated.measurements.ph')=='rule1.unmapped_input'


@pytest.mark.parametrize('scenario',['recommend_crop','monitor_existing_crop'])
def test_actual_consumer_inputs_are_assessed_copies(scenario, monkeypatch):
    from api import unified_workflow as workflow
    from services import preplanting_service as preplant
    request = _req('open_field',scenario,None if scenario=='recommend_crop' else 'tomato')
    evidence=nutrient('phosphorus')
    request['soil']['nutrients']={'phosphorus':{'value':evidence}}
    request['soil']['particle_size']={'sand_pct':40,'silt_pct':40,'clay_pct':20}
    seen={}
    mod = workflow if scenario == 'monitor_existing_crop' else preplant
    actual_nutrition=mod.assess_nutrition
    actual_texture=mod.analyze_texture
    actual_rule1=mod.analyze_soil
    if scenario != 'monitor_existing_crop':
        actual_rule2 = mod.evaluate_crops
        def rule2_spy(*args, **kwargs):
            seen['rule2_soil'] = kwargs['soil_result']
            return actual_rule2(*args, **kwargs)
        monkeypatch.setattr(mod, 'evaluate_crops', rule2_spy)
    def rule1_spy(arg, *args, **kwargs):
        seen['rule1']=arg
        return actual_rule1(arg, *args, **kwargs)
    monkeypatch.setattr(mod,'analyze_soil',rule1_spy)
    def nutrition_spy(*args,**kwargs):
        seen['nutrients']=kwargs['structured_nutrients']
        return actual_nutrition(*args,**kwargs)
    def texture_spy(arg):
        seen['texture']=arg
        return actual_texture(arg)
    monkeypatch.setattr(mod,'assess_nutrition',nutrition_spy)
    monkeypatch.setattr(mod,'analyze_texture',texture_spy)
    out=workflow._result(workflow.WorkflowRequest.model_validate(request))
    assert 'nutrients' not in seen['rule1'] and 'particle_size' not in seen['rule1']
    if scenario != 'monitor_existing_crop':
        assert seen['rule2_soil']['readings']['ph']['value']==6.2
        assert all(not isinstance(v, type(evidence)) for reading in seen['rule2_soil']['readings'].values() for v in reading.values())
    assert seen['nutrients']['phosphorus']=={'value':None}
    assert seen['texture']['particle_size']=={'sand_pct':40,'silt_pct':40,'clay_pct':20}
    assert request['soil']['nutrients']['phosphorus']['value'] is evidence
    assert not out['safety']['actuator_execution_performed']


def test_s1_context_and_moisture_metadata_are_field_specific():
    for field in ('timestamp','max_age_seconds','source','sensor_model','npk_mode','soil_type','growing_medium','environment','modbus'):
        assert _consumer_feature('rule1','args[0].'+field)=='rule1.context_'+field
        assert _consumer_feature('greenhouse_request','args[0].context.soil_analysis.'+field)=='rule1.context_'+field
    for field in ('soil_moisture','ph','ec','salinity','tds'):
        for attr in ('unit','method','quality','source','timestamp','confidence'):
            assert _consumer_feature('rule2',f'soil_result.readings.{field}.{attr}')==f'rule2.reading_{field}_{attr}'
    for attr in ('bulk_density_kg_m3','bulk_density_kg/m3','bulk_density_g_cm3','conversion_documented','conversion_basis'):
        result = _consumer_feature('rule2','soil_result.readings.soil_moisture.'+attr)
        assert result=='rule2.moisture_'+attr.replace('/','__per__')
    assert _consumer_feature('rule2','soil_result.readings.ph.not_a_field')=='rule2.unmapped_input'


def test_actual_backend_soil_guard_uses_exact_soil_mapping():
    from rules.backend_adapter import evaluate_request
    evidence=source_result(sample(kind='soil_ph',unit='pH',value=6.2,sensor='ZTS-3002',method='unverified'))
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_request({'api_version':'1.0','mode':'greenhouse_monitoring',
                          'context':{'soil_analysis':{'measurements':{'ph':evidence}}}, 'readings':{},'config':{}})
    assert exc.value.path=='args[0].context.soil_analysis.measurements.ph'
    assert exc.value.decision.consumer_feature=='rule1.ph' and exc.value.decision.evidence is evidence


@pytest.mark.parametrize('environment',['open_field','greenhouse'])
@pytest.mark.parametrize('scenario',['recommend_crop','plant_selected_crop','monitor_existing_crop'])
def test_structured_source_scope_time_and_quality_remain_unverified(environment,scenario):
    from api.unified_workflow import WorkflowRequest, _result
    request=_req(environment,scenario,None if scenario=='recommend_crop' else 'tomato')
    request.update(farm='f',plot='p')
    evidence=source_result(sample(kind='device_nitrogen',unit='mg/kg',value=100, sensor='ZTS-3002',
                                  method='unverified',farm='other', quality='stale',
                                  at=datetime.now(timezone.utc)+timedelta(hours=1)))
    request['soil']['nutrients']={'nitrogen':{'value':evidence}}
    out=_result(WorkflowRequest.model_validate(request))
    comp=(out['soil_monitoring']['input_compatibility'] if scenario=='monitor_existing_crop'
          else out['pre_planting']['input_compatibility'])
    decision=comp['excluded_optional_evidence'][0]
    assert decision['scope_status']=='mismatch' and decision['time_status']=='invalid' and decision['quality_status']=='invalid'
    assert not decision['physical_model_eligible'] and not out['safety']['actuator_execution_performed']


def test_forecast_context_and_method_paths_are_explicit_and_distinct():
    assert _consumer_feature('rule2','weather.hourly_forecast[0].temperature_2m')=='rule2.forecast_temperature_2m'
    assert _consumer_feature('rule2','context.month')=='rule2.context_month'
    assert _consumer_feature('rule2','measurement_methods.ec')=='rule2.method_ec'
    assert _consumer_feature('rule1','args[0].modbus.baud')=='rule1.modbus_baud'
    assert _consumer_feature('rule2','weather.hourly_forecast[0].unknown')=='rule2.unmapped_input'


def test_unrelated_lab_nutrient_keeps_existing_eligibility_and_conflict_behavior():
    from services.preplanting_service import evaluate_preplanting
    evidence=nutrient('phosphorus')
    now=datetime.now(timezone.utc).isoformat()
    soil={'measurements':{'ph':6.2}, 'npk_mode':'lab_tested',
          'nutrients':{'phosphorus':{'value':evidence},
                       'nitrogen':{'value':12, 'unit':'mg/kg','method':'nitrate_extraction',
                                   'reported_as':'nitrate_n','verification_status':'verified',
                                   'timestamp':now,'sample_reference':'LAB-test'}}}
    out=evaluate_preplanting({'environment':'open_field','soil':soil})
    nutrition=out['nutrition_assessment']
    assert next(x for x in nutrition['ineligible'] if x['nutrient']=='phosphorus')['eligibility']=='input_evidence_unavailable'
    assert next(x for x in nutrition['eligible'] if x['nutrient']=='nitrogen')['value']==12
    # This is the existing caller-declared laboratory eligibility contract,
    # not physical provenance, authorization or fertilizer advice.
    assert out['input_compatibility']['physical_model_eligible'] is False


@pytest.mark.parametrize('name',NAMES)
def test_fallback_suppression_preserves_unrelated_raw_and_default_mode(name):
    from services.preplanting_service import evaluate_preplanting
    evidence=nutrient(name)
    soil={'measurements':{'ph':6.2,name:evidence},'raw_registers':{REGS[name]:500, '0x0000':420}}
    clean, decisions, _ = separate_optional_s1_evidence(soil)
    assert clean['raw_registers']=={'0x0000':420} and soil['raw_registers'][REGS[name]]==500
    assert decisions[0][1].evidence is evidence
    out=evaluate_preplanting({'environment':'open_field','soil':soil})
    assert out['results']['rule1']['readings']['soil_moisture']['value']==42
    assert name not in out['results']['rule1']['readings']
    assert out['results']['rule1']['npk_interpretation']['mode']=='ec_derived_placeholder'
    only={'measurements':{name:evidence},'raw_registers':{REGS[name]:500}}
    clean, _, _=separate_optional_s1_evidence(only)
    assert clean['raw_registers']=={} and clean['npk_mode']=='ec_derived_placeholder'


@pytest.mark.parametrize('name',NAMES)
def test_typed_raw_fallback_evidence_is_also_preserved(name):
    primary=nutrient(name)
    raw=Quantity('soil_ec',1,'dS/m','decoded','synthetic')
    soil={'measurements':{'ph':6.2,name:primary},'raw_registers':{REGS[name]:raw}}
    clean, decisions, _ = separate_optional_s1_evidence(soil)
    assert {path for path,_ in decisions}=={'soil.measurements.'+name,'soil.raw_registers.'+REGS[name]}
    assert next(d for path,d in decisions if path.startswith('soil.measurements')).evidence is primary
    assert next(d for path,d in decisions if path.startswith('soil.raw_registers')).evidence is raw
    assert name not in clean['measurements'] and REGS[name] not in clean['raw_registers']
    assert soil['measurements'][name] is primary and soil['raw_registers'][REGS[name]] is raw
