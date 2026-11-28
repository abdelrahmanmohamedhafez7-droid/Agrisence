"""R3 contract coverage, mutation checks and applicable journey boundaries.

This independently enumerates checked-in profile leaves, and asserts their
semantic classes rather than using generated counts as a completeness proof.
"""
import copy
import inspect
import json
from pathlib import Path
import re

import pytest
from iot.sensor_math_reference import Quantity
from preprocessing import feature_compatibility as compat
from rules import profile_validator, rule2_comprehensive
from test_f02_b3_2_s1_r2 import evidence, valid_request
from test_six_journey_contracts import _req

PROFILE = json.loads(Path('config/profiles_dynamic_draft.json').read_text())


def profile_leaves(value, path):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from profile_leaves(child, path+'.'+key)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from profile_leaves(child, path+f'[{i}]')
    else:
        yield path


def expected_category(path):
    # An independent semantic oracle, grounded in validator and consumer reads.
    if '.metadata.' in path: return 'profile_metadata'
    if '.supported_environments[' in path or '.allowed_media[' in path: return 'profile_applicability'
    if '.measurements.' in path:
        field = path.rsplit('.',1)[-1].split('[')[0]
        if field in ('min','max'): return 'profile_threshold'
        if field in ('methods','methods_matric_potential'): return 'profile_measurement_method'
        if field == 'media': return 'profile_measurement_applicability'
        if field in ('reference_ids','review_status','status'): return 'profile_measurement_provenance'
        if field in ('value','tolerance','critical_min','critical_max','stress_min','stress_max','good_min','good_max'): return 'profile_measurement_threshold'
        return 'profile_measurement_descriptor'
    if '.weather.temperature_c.' in path:
        field=path.rsplit('.',1)[-1].split('[')[0]
        return 'profile_weather_threshold' if field in ('optimal','stress_min','stress_max') else 'profile_weather_metadata'
    if '.environmental_requirements.air.' in path: return 'profile_air_threshold'
    if '.environmental_requirements.' in path: return 'profile_environmental_threshold'
    raise AssertionError('Unreviewed profile leaf: '+path)


def inventory():
    for crop, item in PROFILE['crops'].items():
        for path in profile_leaves(item, 'args[0].crops.'+crop):
            yield path, expected_category(path)


def assert_covered(path, category):
    feature=compat._consumer_feature('rule2',path)
    assert feature != 'rule2.unmapped_input', path
    contract=compat._feature_matrix()['contracts'][feature]
    assert contract['category']==category, (path,feature,contract['category'],category)
    assert contract['compatibility_role']=='non_measurement', path
    assert contract['quantity'] is None and contract['unit'] is None


def test_profile_consumer_contract_inventory_against_generated_matrix():
    assert profile_validator.validate_profiles(PROFILE)['valid']
    assert {'profile_data','environment','soil_result'} <= set(inspect.signature(rule2_comprehensive.evaluate_crops).parameters)
    assert {'crop','soil_result','environment'} <= set(inspect.signature(rule2_comprehensive.assess_crop).parameters)
    seen=set()
    for path,category in inventory():
        assert_covered(path,category); seen.add(category)
    assert {'profile_threshold','profile_measurement_method','profile_measurement_applicability',
            'profile_measurement_descriptor','profile_measurement_provenance','profile_applicability',
            'profile_metadata','profile_weather_threshold','profile_air_threshold',
            'profile_environmental_threshold'} <= seen
    for path in ('args[0].crops.unknown.environments.open_field.allowed_media[0]',
                 'args[0].crops.tomato.environments.open_field.measurements.ph.not_a_field',
                 'weather.provenance.unrelated'):
        assert compat._consumer_feature('rule2',path)=='rule2.unmapped_input'


def test_mutations_for_missing_alias_collision_and_category(monkeypatch):
    original=compat._feature_matrix()
    path='args[0].crops.tomato.environments.open_field.measurements.ph.methods[0]'
    matching=[a for a in original['path_aliases'] if a['consumer']=='rule2' and re.search(a['pattern'],path)]
    assert matching
    altered=copy.deepcopy(original)
    altered['path_aliases']=[a for a in altered['path_aliases'] if not (a['consumer']=='rule2' and re.search(a['pattern'],path))]
    monkeypatch.setattr(compat,'_feature_matrix',lambda:altered)
    with pytest.raises(AssertionError): assert_covered(path,'profile_measurement_method')
    altered=copy.deepcopy(original)
    altered['path_aliases'].append({'consumer':'rule2','pattern':'^'+re.escape(path)+'$','feature':'rule2.ph'})
    monkeypatch.setattr(compat,'_feature_matrix',lambda:altered)
    with pytest.raises(ValueError,match='ambiguous compatibility mapping'): assert_covered(path,'profile_measurement_method')
    altered=copy.deepcopy(original)
    altered['contracts']['rule2.profile_measurement_method']['category']='measurement'
    monkeypatch.setattr(compat,'_feature_matrix',lambda:altered)
    with pytest.raises(AssertionError): assert_covered(path,'profile_measurement_method')


@pytest.mark.parametrize('path,category',[
 ('weather.provenance.source','weather_provenance'),
 ('weather.provenance.provider','weather_provenance'),
 ('weather.hourly_forecast[0].wind_speed_ms_unit','weather_forecast_metadata'),
 ('environmental_observations.air_temperature.quality','reading_metadata'),
 ('context.planting_intent_validation.mismatch_reason','season_region_context'),
 ('args[0].crops.tomato.environments.open_field.measurements.ph.methods[0]','profile_measurement_method'),
 ('args[0].crops.tomato.environments.open_field.allowed_media[0]','profile_applicability'),
])
def test_non_measurement_disposition(path,category):
    assert_covered(path,category)
    feature=compat._consumer_feature('rule2',path)
    q=Quantity('soil_ph',6,'pH','decoded','synthetic')
    d=compat.assess_candidate(feature,q)
    assert d.evidence is q and d.outcome=='unavailable' and d.dimensional_status=='non_measurement'
    assert d.scientific_compatibility=='non_measurement' and not d.physical_model_eligible and not d.actuator_authorized


@pytest.mark.parametrize('environment',['open_field','greenhouse'])
@pytest.mark.parametrize('scenario',['recommend_crop','plant_selected_crop','monitor_existing_crop'])
@pytest.mark.parametrize('shape',['raw_only','auxiliary','mixed'])
def test_six_journeys_use_shared_optional_isolation(environment,scenario,shape):
    from api.unified_workflow import WorkflowRequest, _result
    req=_req(environment,scenario,None if scenario=='recommend_crop' else 'tomato')
    ev=evidence('phosphorus'); soil=req['soil']
    if shape=='raw_only': soil['raw_registers']={'0x0005':ev}
    if shape=='auxiliary': soil['measurements']['tds']=ev; soil['raw_registers']={'0x0008':99}
    if shape=='mixed':
        soil['measurements']['phosphorus']={'value':ev}; soil['raw_registers']={'0x0005':99}
        soil['nutrients']={'nitrogen':{'value':ev}}
        soil['particle_size']={'sand_pct':ev,'silt_pct':30,'clay_pct':20}
    original=copy.copy(soil)
    clean, direct = compat.separate_optional_rule1_nutrients(soil)
    clean, decisions, texture = compat.separate_optional_s1_evidence(clean)
    assert any(d.evidence is ev for _,d in decisions)
    result=_result(WorkflowRequest.model_validate(req))
    if scenario=='monitor_existing_crop':
        rule1=result['soil_monitoring']; assert 'rule2_team_crop_suitability' not in result['executed_components']
    else:
        rule1=result['pre_planting']['results']['rule1']
        assert 'rule2_team_crop_suitability' in result['executed_components']
        assert 'rule4_team_irrigation' not in result['executed_components']
        assert not any('disease' in component for component in result['executed_components'])
    assert rule1['readings']['ph']['value']==6.2
    assert ('tds' if shape=='auxiliary' else 'phosphorus') not in rule1['readings']
    assert not result['safety']['actuator_execution_performed']
    assert soil==original and any(d.evidence is ev for _,d in decisions)
    if shape=='mixed': assert texture[0][1].evidence is ev
    json.dumps(result)


def test_direct_helper_then_s1_helper_does_not_duplicate_or_lose_identity():
    ev1=evidence('nitrogen'); ev2=evidence('phosphorus')
    soil={'measurements':{'nitrogen':ev1,'phosphorus':ev2},'raw_registers':{'0x0005':55}}
    first, direct=compat.separate_optional_rule1_nutrients(soil)
    clean, other, _=compat.separate_optional_s1_evidence(first)
    assert len(direct)==len(other)==1 and direct[0][1].evidence is ev1 and other[0][1].evidence is ev2
    assert 'raw_register_fallback_suppressed' in other[0][1].reasons
    assert 'nitrogen' not in clean['measurements'] and 'phosphorus' not in clean['measurements']
    assert soil['measurements']['nitrogen'] is ev1 and soil['raw_registers']['0x0005']==55


@pytest.mark.parametrize('method,unit,expected,reason',[
 ('capacitance_calibrated','%VWC','reported_comparable_unverified','moisture_method_claimed_comparable_unverified'),
 ('capacitance_generic','%VWC','provisional_non_comparable','moisture_generic_capacitance_not_calibrated'),
 ('gravimetric','g/g','provisional_non_comparable','moisture_gravimetric_without_documented_conversion_or_bulk_density'),
 ('tensiometer','kPa','provisional_non_comparable','moisture_tensiometer_not_a_water_content_method'),
 ('undocumented','%VWC','incompatible','moisture_method_not_comparable'),
])
def test_moisture_diagnostics_reuse_existing_comparability_without_value_extraction(method,unit,expected,reason):
    # A plain diagnostic Quantity permits testing mismatched units without
    # bypassing SourceEvidence's stricter kind/unit constructor validation.
    raw=Quantity('soil_vwc',0.3,unit,'decoded','synthetic',method=method)
    result=compat.assess_candidate('rule2.soil_moisture',raw)
    assert result.evidence is raw and result.method_status==expected and reason in result.reasons
    assert result.dimensional_match is (unit == '%VWC')
    assert result.outcome=='unavailable' and not result.physical_model_eligible


def test_documented_gravimetric_requirements_are_existing_engine_policy():
    f=rule2_comprehensive._moisture_method_compatibility
    spec={'unit':'%VWC'}
    assert f('gravimetric',spec,{'unit':'g/g'})[0]=='provisional_non_comparable'
    assert f('gravimetric',spec,{'unit':'g/g','bulk_density_kg_m3':1300,'conversion_documented':True})[0]=='verified_comparable_gravimetric'
    assert f('gravimetric',spec,{'unit':'g/g','bulk_density_kg_m3':6000,'conversion_documented':True})[0]=='provisional_non_comparable'
    assert f('tensiometer',spec,{'unit':'kPa'})[0]=='provisional_non_comparable'
    assert f('tensiometer',{'unit':'kPa'},{'unit':'kPa'})[0]=='verified_comparable'


def test_reference_validator_fields_and_dynamic_soil_contracts():
    reference_id=next(iter(PROFILE['reference_registry']))
    for field in profile_validator.EVIDENCE_FIELDS + ('verified',):
        assert_covered('args[0].reference_registry.'+reference_id+'.'+field,'reference_metadata')
    for name in ('ph','ec','soil_moisture','soil_temperature','nitrogen','phosphorus','potassium','salinity','tds'):
        assert_covered('soil_result.invalid.'+name,'soil_result_metadata')
    assert_covered('soil_result.npk_interpretation.independent_measurement','soil_result_metadata')
    assert_covered('environmental_observations.stage','structural_context')
    assert_covered('target_crop','selection_context')


def test_unknown_weather_quantity_does_not_invent_training_semantics():
    feature=compat._consumer_feature('rule2','weather.precipitation_mm')
    result=compat.assess_candidate(feature,Quantity('soil_ph',6,'pH','decoded','synthetic'))
    assert result.dimensional_status=='unknown_quantity_semantics'
    assert 'unknown_training_semantics' not in result.reasons
    assert result.outcome=='unavailable' and not result.physical_model_eligible


def test_weather_consumer_field_families_against_actual_wind_contract():
    from services.weather_provider import _WIND_VALUE_KEYS, _WIND_DECLARATION_KEYS
    values=('air_temperature_c','air_temperature','temperature_2m','temperature','current',
            'relative_humidity_pct','relative_humidity_2m','precipitation_mm','precipitation',*_WIND_VALUE_KEYS)
    metadata=('status','unit_verified','unit_source','source','provider','fetched_at',*_WIND_DECLARATION_KEYS)
    for key in values+metadata:
        assert compat._consumer_feature('rule2','weather.'+key)!='rule2.unmapped_input',key
    forecast=('time','timestamp','temperature_2m','temperature','temperature_2m_unit','temperature_unit',
       'precipitation_mm','precipitation','precipitation_unit','precipitation_mm_unit','precipitation_amount_unit',
       'relative_humidity_pct','relative_humidity_2m','humidity','humidity_unit','relative_humidity_unit',
       'relative_humidity_2m_unit','humidity_2m_unit',*_WIND_VALUE_KEYS,*_WIND_DECLARATION_KEYS)
    for key in forecast:
        assert compat._consumer_feature('rule2',f'weather.hourly_forecast[0].{key}')!='rule2.unmapped_input',key
    for root in ('weather.effective_location','weather.provenance.effective_location'):
        for field in ('latitude','longitude','region','source'):
            assert_covered(root+'.'+field,'weather_provenance')


def test_family_ledger_checked_against_independent_semantic_oracle():
    import importlib
    expected={
      'rule1_value':'measurement', 'rule2_reading':'measurement', 'rule2_soil_context':'structural_context',
      'profile_method':'profile_measurement_method','profile_media':'profile_applicability',
      'profile_bounds':'profile_threshold','weather_provenance':'weather_provenance',
      'weather_forecast':'external_forecast','greenhouse_observation':'measurement',
      'nutrition':'structured_nutrient_evidence','texture':'soil_texture_evidence'}
    rows=compat._feature_matrix()['s1_contract_coverage']
    assert set(expected) <= {row['family'] for row in rows}
    for row in (row for row in rows if row['family'] in expected):
        module,name=row['consumer'].rsplit('.',1)
        assert callable(getattr(importlib.import_module(module),name))
        assert Path(row['executable_test'].split('::')[0]).is_file()
        assert all(row.values()) and row['category']==expected[row['family']]
        feature=compat._consumer_feature(row['boundary_consumer'],row['path'])
        assert feature != row['boundary_consumer']+'.unmapped_input'
        assert compat._feature_matrix()['contracts'][feature]['category']==expected[row['family']]


def test_contract_groups_do_not_label_profile_metadata_as_measurements():
    for path,group in (
        ('args[0].crops.tomato.environments.open_field.measurements.ph.min','D_scientific_configuration'),
        ('args[0].crops.tomato.environments.open_field.allowed_media[0]','E_applicability_context'),
        ('soil_result.soil_context.growing_medium','E_applicability_context'),
        ('weather.provenance.source','C_provenance_metadata'),
        ('args[0].crops.tomato.metadata.display_name','F_descriptive_advisory')):
        feature=compat._consumer_feature('rule2',path)
        assert compat._feature_matrix()['contracts'][feature]['contract_group']==group


def test_validator_supported_alternative_bounds_for_configured_criterion():
    # The checked-in EC spec is maximum-only; the validator also allows a
    # range in a valid profile without changing its crop/criterion identity.
    changed=copy.deepcopy(PROFILE)
    spec=changed['crops']['tomato']['environments']['open_field']['measurements']['ec']
    spec.update(interpretation='range', min=0.0)
    assert profile_validator.validate_profiles(changed)['valid']
    assert_covered('args[0].crops.tomato.environments.open_field.measurements.ec.min','profile_threshold')
