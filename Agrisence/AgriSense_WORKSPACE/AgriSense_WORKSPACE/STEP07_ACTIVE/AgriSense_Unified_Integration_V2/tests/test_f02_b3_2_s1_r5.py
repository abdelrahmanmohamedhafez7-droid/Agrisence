"""Independent finite S1 family/boundary oracle, not a physical authority test.

Inventory is transcribed from Rule1 ranges, the active Rule2 signatures,
profile validator, weather/observation consumers, nutrition, texture and the
three actual entry points; it is deliberately not derived from matrix aliases.
R4 separately checks the complete finite dynamic profile grammar and corpus.
"""
import ast
import copy
import importlib
from pathlib import Path
import re

import pytest
from iot.sensor_math_reference import Quantity
from preprocessing import feature_compatibility as compat
from rules.rule1_soil_analysis import RANGES
from services.greenhouse_structural_context import CAPABILITY_FIELDS

EXPECTED_FAMILIES = {
 'rule1_value':'measurement','rule1_raw':'legacy_raw_register',
 'rule1_context':'source_metadata_or_context','rule1_protocol':'legacy_protocol_metadata',
 'rule2_reading':'measurement','rule2_auxiliary':'auxiliary_measurement',
 'rule2_reading_metadata':'reading_metadata','rule2_soil_context':'structural_context',
 'rule2_method':'measurement_method_declaration','rule2_conversion':'conversion_prerequisite',
 'rule2_result_metadata':'soil_result_metadata','rule2_selection':'selection_context',
 'rule2_season_region':'season_region_context','profile_method':'profile_measurement_method',
 'profile_media':'profile_applicability','profile_bounds':'profile_threshold',
 'profile_metadata':'profile_metadata','profile_descriptor':'profile_measurement_descriptor',
 'profile_measurement_media':'profile_measurement_applicability',
 'profile_provenance':'profile_measurement_provenance','profile_anchors':'profile_measurement_threshold',
 'profile_air':'profile_air_threshold','profile_environment':'profile_environmental_threshold',
 'profile_weather_bound':'profile_weather_threshold','profile_weather_metadata':'profile_weather_metadata',
 'profile_reference':'reference_metadata','weather_provenance':'weather_provenance',
 'weather_forecast':'external_forecast','weather_current_metadata':'weather_current_metadata',
 'weather_forecast_metadata':'weather_forecast_metadata','weather_aux':'external_weather_observation',
 'greenhouse_observation':'measurement','observation_metadata':'reading_metadata',
 'observation_context':'structural_context','nutrition':'structured_nutrient_evidence',
 'nutrition_metadata':'nutrient_metadata','texture':'soil_texture_evidence',
 'texture_provenance':'texture_provenance','texture_context':'structural_context',
 'preplanting_context':'structural_context','preplanting_capability':'structural_context',
 'preplanting_soil':'measurement','monitoring_soil':'measurement','greenhouse_soil':'measurement',
}
FIELDS = ('soil_moisture','soil_temperature','ec','ph','nitrogen','phosphorus','potassium','salinity','tds')
NPK = ('nitrogen','phosphorus','potassium')
META = ('unit','method','verification_status','timestamp','sample_reference','sample_depth',
        'lab_extraction_method','source','reported_as','measurement_basis','medium_context')


def covered(consumer, path, feature, category):
    actual=compat._consumer_feature(consumer,path)
    assert actual == feature, (consumer,path,actual,feature)
    assert compat._feature_matrix()['contracts'][actual]['category']==category, (consumer,path,actual)


def validate_ledger():
    matrix=compat._feature_matrix(); rows=matrix['s1_contract_coverage']
    assert len(rows)==len(EXPECTED_FAMILIES)
    assert {r['family'] for r in rows} == set(EXPECTED_FAMILIES)
    assert len({r['family'] for r in rows})==len(rows)
    required={'family','consumer','entry_point','boundary_consumer','path','category','expected_type_unit',
              'required_optional_conditional','validation','missing_behavior','compatibility_disposition',
              'executable_test','final_disposition'}
    for row in rows:
        assert required == set(row) and all(row.values()), row
        assert row['category']==EXPECTED_FAMILIES[row['family']]
        assert row['final_disposition'] in {'IMPLEMENTED_AND_VERIFIED','EXPLICIT_UNAVAILABLE_HANDLING_VERIFIED'}
        module,name=row['consumer'].rsplit('.',1)
        assert callable(getattr(importlib.import_module(module),name))
        assert isinstance(row['entry_point'], str), row
        module,name=row['entry_point'].rsplit('.',1)
        assert callable(getattr(importlib.import_module(module),name)), row
        file,node=row['executable_test'].split('::',1)
        tree=ast.parse(Path(file).read_text())
        assert any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==node for n in ast.walk(tree)), row
        feature=compat._consumer_feature(row['boundary_consumer'],row['path'])
        assert feature != row['boundary_consumer']+'.unmapped_input', row
        assert matrix['contracts'][feature]['category']==row['category'], row


def test_independent_finite_ledger_and_test_nodes():
    validate_ledger()


def test_ledger_mutations_fail_missing_family_mapping_category_and_collision(monkeypatch):
    orig=compat._feature_matrix()
    changed=copy.deepcopy(orig);changed['s1_contract_coverage']=[r for r in changed['s1_contract_coverage'] if r['family']!='monitoring_soil']
    monkeypatch.setattr(compat,'_feature_matrix',lambda:changed)
    with pytest.raises(AssertionError):validate_ledger()
    changed=copy.deepcopy(orig); path='soil.measurements.ph'
    changed['path_aliases']=[a for a in changed['path_aliases'] if not (a['consumer']=='rule1' and re.search(a['pattern'],path))]
    monkeypatch.setattr(compat,'_feature_matrix',lambda:changed)
    with pytest.raises(AssertionError):validate_ledger()
    changed=copy.deepcopy(orig);changed['contracts']['rule1.ph']['category']='structural_context'
    monkeypatch.setattr(compat,'_feature_matrix',lambda:changed)
    with pytest.raises(AssertionError):validate_ledger()
    changed=copy.deepcopy(orig);changed['path_aliases'].append({'consumer':'rule1','pattern':'^soil\\.measurements\\.ph$','feature':'rule1.ec'})
    monkeypatch.setattr(compat,'_feature_matrix',lambda:changed)
    with pytest.raises(ValueError,match='ambiguous compatibility mapping'):validate_ledger()


def test_rule1_and_rule2_finite_mappings():
    assert tuple(RANGES)==FIELDS
    for i,name in enumerate(FIELDS):
        rule1='rule1.reported_'+name if name in NPK else 'rule1.'+name
        for root,consumer in (('args[0]','rule1'),('soil','rule1'),('payload','rule1'),('args[0].context.soil_analysis','greenhouse_request')):
            for suffix in ('','.value'):
                covered(consumer,f'{root}.measurements.{name}{suffix}',rule1,'measurement')
            covered(consumer,f'{root}.raw_registers.0x{i:04x}','rule1.raw_'+name,'legacy_raw_register')
        cat='auxiliary_measurement' if name in ('salinity','tds') else 'measurement'
        covered('rule2',f'soil_result.readings.{name}.value','rule2.'+name,cat)
        for field in ('unit','method','quality','source','timestamp','confidence'):
            covered('rule2',f'soil_result.readings.{name}.{field}',f'rule2.reading_{name}_{field}','reading_metadata')
    for field in ('timestamp','max_age_seconds','source','sensor_model','npk_mode','soil_type','growing_medium','environment','modbus'):
        covered('rule1','args[0].'+field,'rule1.context_'+field,'source_metadata_or_context')
    for field in ('protocol','baud','parity','data_bits','stop_bits','slave_id'):
        covered('rule1','args[0].modbus.'+field,'rule1.modbus_'+field,'legacy_protocol_metadata')
    for field in ('ph','ec','soil_moisture','soil_temperature'):
        covered('rule2','measurement_methods.'+field,'rule2.method_'+field,'measurement_method_declaration')
    for field in ('bulk_density_kg_m3','bulk_density_kg/m3','bulk_density_kg_per_m3','bulk_density_g_cm3','bulk_density_g/cm3','bulk_density_g_per_cm3','conversion_documented','conversion_basis'):
        covered('rule2','soil_result.readings.soil_moisture.'+field,'rule2.moisture_'+field.replace('/','__per__'),'conversion_prerequisite')
    for field in ('soil_type','growing_medium','environment'):
        covered('rule2','soil_result.soil_context.'+field,'rule2.soil_context_'+field,'structural_context')
    for field in ('environment','target_crop','stage','period'):
        covered('rule2',field,'rule2.selection_'+field,'selection_context')
    for field in ('stage','period'):
        covered('rule2','environmental_observations.'+field,'rule2.observation_'+field,'structural_context')
    covered('rule2','weather.unit_verified','rule2.weather_current_metadata','weather_current_metadata')
    covered('rule2','soil_result.npk_interpretation.mode','rule2.soil_result_metadata','soil_result_metadata')


def test_nutrition_texture_and_preplanting_family_inventory():
    for name in NPK:
        for root,c in (('args[0].nutrients','rule1'),('soil.nutrients','rule1'),('args[0].context.soil_analysis.nutrients','greenhouse_request'),('structured_nutrients','nutrition')):
            covered(c,f'{root}.{name}.value','nutrition.structured_'+name,'structured_nutrient_evidence')
            for field in META:
                covered(c,f'{root}.{name}.{field}',f'nutrition.metadata_{name}_{field}','nutrient_metadata')
    for field in ('sand_pct','silt_pct','clay_pct'):
        covered('texture','args[0].particle_size.'+field,'texture.particle_size','soil_texture_evidence')
    covered('texture','args[0].particle_size.provenance','texture.provenance','texture_provenance')
    for field in ('soil_type','growing_medium'):
        covered('texture','args[0].'+field,'texture.context_'+field,'structural_context')
    for field in CAPABILITY_FIELDS:
        covered('preplanting','args[0].greenhouse_capability.'+field,'preplanting.capability_'+field,'structural_context')


@pytest.mark.parametrize('field',['soil_type','growing_medium'])
def test_texture_declared_context_is_not_measurement(field):
    q=Quantity('soil_ph',6,'pH','decoded','synthetic')
    with pytest.raises(compat.EvidenceNotEligible) as exc:
        compat.guard_consumer_evidence('texture',{field:q})
    assert exc.value.decision.consumer_feature=='texture.context_'+field
    assert exc.value.decision.evidence is q and exc.value.decision.dimensional_status=='non_measurement'
    assert not exc.value.decision.physical_model_eligible and not exc.value.decision.actuator_authorized


def test_six_journey_applicability_and_non_applicable_boundaries():
    matrix=compat._feature_matrix()
    journeys=matrix['s1_journey_applicability']
    assert {(j['environment'],j['scenario']) for j in journeys} == {
      (e,s) for e in ('open_field','greenhouse') for s in ('recommend_crop','plant_selected_crop','monitor_existing_crop')}
    assert len(journeys)==6
    for j in journeys:
        assert j['disposition']=='IMPLEMENTED_AND_VERIFIED'
        assert ('not applicable' in j['rule2']) == (j['scenario']=='monitor_existing_crop')
        assert j['nutrition']==j['texture']=='assessed optional'
        assert j['executable_test']=='tests/test_f02_b3_2_s1_r3.py::test_six_journeys_use_shared_optional_isolation'
    assert {(x['boundary'],x['component']) for x in matrix['s1_boundary_non_applicability']} == {
      ('monitoring','rule2'),('preplanting','control and disease'),('direct greenhouse backend','nutrition and texture')}
    assert all(x['disposition']=='NOT_APPLICABLE_WITH_REASON' and x['reason'] for x in matrix['s1_boundary_non_applicability'])


@pytest.mark.parametrize('method,status,reason',[
 ('saturated_paste','reported_comparable_unverified','ec_method_claimed_comparable_unverified'),
 ('soil_water_1:2','provisional_non_comparable','ec_method_provisional'),
 ('soil_water_1:1','provisional_non_comparable','ec_method_provisional'),
 ('substrate_pour_through','provisional_non_comparable','ec_method_provisional'),
 ('unverified','incompatible','ec_method_not_comparable'),
])
def test_ec_method_declarations_are_never_physical_authority(method,status,reason):
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample, NOW
    src=sample(kind='soil_ec',unit='µS/cm',value=1000,sensor='ZTS-3002',method=method)
    evidence=source_result(src)
    decision=compat.assess_candidate('rule2.ec',evidence,farm='f',plot='p',now=NOW)
    assert decision.evidence is evidence and decision.method_status==status and reason in decision.reasons
    assert decision.outcome=='unavailable' and not decision.physical_model_eligible and not decision.actuator_authorized


def test_soil_source_quality_time_scope_and_profile_history_are_claims_only():
    from datetime import timedelta
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample, NOW
    kwargs=dict(kind='soil_ph',unit='pH',value=6.2,sensor='ZTS-3002',method='soil_water_1:2')
    for opts,reason in [({'farm':'other'},'scope_mismatch'),({'plot':'other'},'scope_mismatch'),
                        ({'quality':'stale'},'invalid_quality'),({'profile':None},'missing_profile_identity'),
                        ({'at':NOW+timedelta(seconds=1)},'future_observation')]:
        evidence=source_result(sample(**kwargs,**opts))
        decision=compat.assess_candidate('rule1.ph',evidence,farm='f',plot='p',now=NOW)
        assert reason in decision.reasons and decision.evidence is evidence
        assert not decision.physical_model_eligible and not decision.actuator_authorized
    # Old age without an existing universal physical age policy is not called fresh.
    evidence=source_result(sample(**kwargs,at=NOW-timedelta(days=30)))
    decision=compat.assess_candidate('rule1.ph',evidence,farm='f',plot='p',now=NOW)
    assert decision.time_status=='freshness_not_established' and decision.outcome=='unavailable'


@pytest.mark.parametrize('field,feature,scalar,normalized',[
 ('humidity','rule2.weather_field_humidity',62,'relative_humidity_pct'),
 ('precipitation_amount','rule2.weather_field_precipitation',2,'precipitation_mm'),
])
def test_injected_weather_alternates_have_existing_consumer_semantics(field,feature,scalar,normalized):
    from services.weather_provider import _optional_weather_fields
    assert _optional_weather_fields({field:scalar})[normalized]==scalar
    covered('rule2','weather.'+field,feature,'external_weather_observation')
    q=Quantity('soil_ph',6,'pH','decoded','synthetic')
    with pytest.raises(compat.EvidenceNotEligible) as exc:
        compat.guard_consumer_evidence('rule2',weather={field:q})
    assert exc.value.decision.consumer_feature==feature and exc.value.decision.evidence is q
    assert not exc.value.decision.physical_model_eligible


def test_observation_and_weather_consumers_have_finite_expected_families():
    for name in ('air_temperature','air_humidity','co2_ppm','dli_mol'):
        covered('rule2',f'environmental_observations.{name}.value','rule2.'+name,'measurement')
        for field in ('quality','unit'):
            covered('rule2',f'environmental_observations.{name}.{field}','rule2.observation_metadata','reading_metadata')
    for name in ('air_temperature_c','air_temperature','temperature_2m','temperature','current_temperature','current'):
        covered('rule2','weather.'+name,'rule2.weather_temperature','measurement')
    for name in ('relative_humidity_pct','relative_humidity_2m','humidity'):
        covered('rule2','weather.'+name,'rule2.weather_field_humidity','external_weather_observation')
    for name in ('precipitation_mm','precipitation','precipitation_amount'):
        covered('rule2','weather.'+name,'rule2.weather_field_precipitation','external_weather_observation')
    for name in ('wind_speed_kmh','wind_speed_ms','wind_speed','wind_speed_10m'):
        covered('rule2','weather.'+name,'rule2.weather_field_wind','external_weather_observation')
    for field in ('environment','target_crop','soil_type','growing_medium','stage','period',
                  'farm','farm_name','plot','plot_name','weather_source','weather_region',
                  'weather_latitude','weather_longitude','month','farm_region','planting_date','planting_intent'):
        covered('preplanting','args[0].'+field,'preplanting.context_'+field,'structural_context')
