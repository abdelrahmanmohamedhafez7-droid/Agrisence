"""S3-R1 independent consumer oracle and real boundary probes.

This covers finite declared roots only. It is not physical certification.
"""
import copy
import inspect
import re
from datetime import timedelta
import pytest
from iot.sensor_math_reference import source_result, Quantity, DailyIntegral
from preprocessing import feature_compatibility as compat
from rules.common import Reading, Result
from services.rule4_simulation import simulation_irrigation_decision
from services.vent_controller import evaluate_vent_decision
from services.water_source import resolve_water_source
from test_f02_b3_2_feature_compatibility import sample, NOW
from test_f02_b3_2_continuation import wrapped

SIM_PARAMS=('crop','stage','medium','moisture','water_level','dose','state','method','now','profile_file','max_age_s','tank_max_age_s','tank_unit','low_tank_pct','actual_flow_ml','flow_tolerance_pct','require_flow_feedback','simulation_profiles','environment','water_source')
VENT_PARAMS=('crop','stage','local_dt','air_t','air_rh','environment','outside_t','outside_rh','forecast','weather_safety','reported_state','policy','farm','plot','window','reference_now','rule3_result','co2','ppfd_series','soil_result','light_conversion_info','ppfd_log','profile_data','profile_file')
DOSE=('dose_ml','wait_s','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min','min_response_pct')
STATE=('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct','cycle_active')
WEATHER=('provenance','hazard_state','quality','timestamp','scope.farm','scope.plot','wind_speed_m_s','rain_mm')
POSITION=('reported_state','reported_quality','last_transition_at','initialization_confirmed','last_command_attempt_at','awaiting_reconciliation','active_command_stale','active_ventilation_reasons','active_command','active_operations','position_trusted','last_confirmed_reported_state','legacy_reconciliation_pending')
POLICY=('version','acknowledgment_deadline_s','movement_deadline_s','result_deadline_s','min_open_dwell_s','min_closed_dwell_s','min_transition_interval_s','anti_chatter_interval_s','hysteresis_band_c','open_temperature_c','close_temperature_c','states_supported','control_enabled','simulation','simulation_confirmed','status_allowed')
WATER={'tank.level_pct':('value','unit','timestamp','quality','source'),
       'tank.float_switch':('state','polarity','timestamp','quality','source'),
       'network':('availability','timestamp','quality','source'),
       'alternative':('name','availability','timestamp','quality','source')}


def expected():
    for consumer,prefix in [('rule4_simulation',''),('irrigation','args[0].'),('pump_create','irrigation.')]:
        for root in ('moisture','water_level'):
            yield consumer,prefix+root+'.value', 'rule4.soil_moisture' if root=='moisture' else 'rule4.water_level','measurement'
            for field in ('unit','timestamp','method','quality','source'):
                yield consumer,prefix+root+'.'+field,'rule4.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'
        yield consumer,prefix+'actual_flow_ml','rule4.actual_flow_ml','measurement'
        for root,fields in [('dose',DOSE),('state',STATE)]:
            for field in fields:
                yield consumer,prefix+root+'.'+field,'rule4.'+root+'_'+field,'timestamp' if field=='last_dose_time' else ('dose_configuration' if root=='dose' else 'irrigation_state')
    for consumer,prefix in [('rule4_simulation','water_source.'),('irrigation','args[0].water_source.'),('pump_create','irrigation.water_source.'),('pump_transition','evidence.water_source.'),('water_source','water_source.')]:
        for root,fields in WATER.items():
            for field in fields:
                cat='measurement' if root=='tank.level_pct' and field=='value' else ('timestamp' if field=='timestamp' else ('reading_metadata' if field in ('unit','quality','source') else 'device_declaration'))
                feature='rule4.water_level' if cat=='measurement' else 's3.water_'+root.replace('.','_')+'_'+field
                yield consumer,prefix+root+'.'+field,feature,cat
    for root,feature in [('soil_moisture','rule4.soil_moisture'),('water_level','rule4.water_level')]:
        yield 'greenhouse_request','args[0].readings.'+root,feature,'measurement'
        yield 'greenhouse_request','args[0].readings.'+root+'.value',feature,'measurement'
        for field in ('unit','timestamp','method','quality','source'):
            yield 'greenhouse_request','args[0].readings.'+root+'.'+field,'rule4.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'
    for root,fields in [('dose',DOSE),('state',STATE[:-1])]:
        for field in fields:
            yield 'greenhouse_request','args[0].config.irrigation.'+root+'.'+field,'rule4.'+root+'_'+field,'timestamp' if field=='last_dose_time' else ('dose_configuration' if root=='dose' else 'irrigation_state')
    yield 'pump_transition','evidence.delivered_ml','rule4.actual_flow_ml','measurement'
    yield 'pump_transition','evidence.flow_ml_per_min','rule4.flow','measurement'
    # Additional roots are transcribed from the actual callers, not the matrix.
    simroots={'crop':'applicability_context','stage':'applicability_context','medium':'applicability_context','method':'applicability_context','now':'timestamp','profile_file':'scientific_configuration','max_age_s':'safety_configuration','tank_max_age_s':'safety_configuration','tank_unit':'safety_configuration','low_tank_pct':'safety_configuration','flow_tolerance_pct':'safety_configuration','require_flow_feedback':'safety_configuration','simulation_profiles':'scientific_configuration','environment':'applicability_context'}
    wfroots={'medium':'applicability_context','moisture_method':'applicability_context','farm':'scope_metadata','plot':'scope_metadata','tank_unit':'safety_configuration','low_tank_pct':'safety_configuration','tank_max_age_s':'safety_configuration','require_flow_feedback':'safety_configuration','simulation':'advisory_context','simulation_confirmed':'advisory_context'}
    for consumer,prefix,roots in [('rule4_simulation','',simroots),('irrigation','args[0].',wfroots),('pump_create','irrigation.',{k:wfroots[k] for k in ('medium','moisture_method','tank_unit','require_flow_feedback')})]:
        for field,category in roots.items():yield consumer,prefix+field,'s3.'+consumer+('_irrigation_' if consumer=='pump_create' else '_')+field,category
        for field,feature in [('moisture','rule4.soil_moisture'),('water_level','rule4.water_level')]:yield consumer,prefix+field,feature,'measurement'
        for field in ('dose','state'):yield consumer,prefix+field,'rule4.context_'+field,'dose_configuration' if field=='dose' else 'irrigation_state'
    for consumer,prefix in [('rule4_simulation','water_source'),('irrigation','args[0].water_source'),('pump_create','irrigation.water_source'),('pump_transition','evidence.water_source'),('water_source','water_source')]:
        for suffix in ('','type','tank','tank.level_pct','tank.float_switch','network','alternative'):
            name='water_source' if not suffix else 'water_source.'+suffix
            yield consumer,prefix+('.'+suffix if suffix else ''),'s3.water_'+name.replace('.','_'),'advisory_context'
    for name in ('now','tank_max_age_s','low_tank_pct'):
        yield 'water_source',name,'s3.water_arg_'+name,'timestamp' if name=='now' else 'safety_configuration'
    for name in ('medium','moisture_method'):
        yield 'greenhouse_request','args[0].context.'+name,'s3.backend_'+name,'applicability_context'
    for name in ('tank_unit','low_tank_pct','flow_tolerance_pct','require_flow_feedback'):
        yield 'greenhouse_request','args[0].config.irrigation.'+name,'s3.backend_'+name,'safety_configuration'
    yield 'greenhouse_request','args[0].config.irrigation','s3.backend_irrigation','advisory_context'
    yield 'greenhouse_request','args[0].config.irrigation.actual_flow_ml','rule4.actual_flow_ml','measurement'
    for name in ('dose','state'):
        yield 'greenhouse_request','args[0].config.irrigation.'+name,'rule4.context_'+name,'dose_configuration' if name=='dose' else 'irrigation_state'
    for name,category in [('event_id','device_declaration'),('farm','scope_metadata'),('plot','scope_metadata'),('crop','applicability_context'),('stage','applicability_context'),('environment','applicability_context'),('simulation','safety_configuration'),('simulation_confirmed','safety_configuration'),('now','timestamp'),('payload','advisory_context')]:
        yield 'pump_create',name,'s3.pump_create_'+name,category
    yield 'pump_create','irrigation','s3.pump_irrigation','advisory_context'
    for name,category in [('operation_id','device_declaration'),('event_type','device_declaration'),('event_id','device_declaration'),('expected_version','device_declaration'),('now','timestamp'),('farm','scope_metadata'),('plot','scope_metadata'),('simulation','safety_configuration'),('simulation_confirmed','safety_configuration'),('evidence','advisory_context')]:
        yield 'pump_transition',name,'s3.pump_transition_'+name,category
    for name,category in [('quality','reading_metadata'),('timestamp','timestamp'),('calibration_provenance','reading_metadata'),('synthetic','advisory_context'),('execution_duration_s','advisory_context'),('reason','advisory_context'),('water_level','advisory_context')]:
        yield 'pump_transition','evidence.'+name,'s3.pump_evidence_'+name,category
    for name in ('value','unit','quality','timestamp','source'):
        yield 'pump_transition','evidence.water_level.'+name,('rule4.water_level' if name=='value' else 'rule4.reading_'+name),'measurement' if name=='value' else ('timestamp' if name=='timestamp' else 'reading_metadata')
    vent_roots={'crop':'applicability_context','stage':'applicability_context','local_dt':'timestamp','environment':'applicability_context','forecast':'derived_prediction','weather_safety':'advisory_context','reported_state':'device_declaration','policy':'safety_configuration','farm':'scope_metadata','plot':'scope_metadata','window':'scope_metadata','reference_now':'timestamp','rule3_result':'advisory_context','soil_result':'advisory_context','light_conversion_info':'scientific_configuration','ppfd_log':'scientific_configuration','profile_data':'scientific_configuration','profile_file':'scientific_configuration'}
    for name,category in vent_roots.items():yield 'ventilation',name,'s3.vent_'+name,category
    for name,feature in [('air_t','rule3.air_temperature'),('air_rh','rule3.air_humidity'),('outside_t','rule3.outside_temperature'),('outside_rh','rule3.outside_humidity'),('co2','rule3.co2'),('ppfd_series','rule3.ppfd')]:
        yield 'ventilation',name,feature,'measurement'
        yield 'ventilation',name+('[0][1].value' if name=='ppfd_series' else '.value'),feature,'measurement'
    yield 'ventilation','ppfd_series[0][0]','rule3.ppfd_sample_time','timestamp'
    for field in ('unit','timestamp','method','quality','source'):
        yield 'ventilation','ppfd_series[0][1].'+field,'rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'
    for field in ('temp_10m','rh_10m'):
        yield 'ventilation','forecast.'+field,'rule3.forecast_'+field,'derived_prediction'
        yield 'ventilation','rule3_result.details.forecast.'+field,'rule3.forecast_'+field,'derived_prediction'
    yield 'ventilation','weather_safety.scope','s3.weather_scope','scope_metadata'
    for root in ('active_command','active_operations[0]'):
        for field in ('command_id','event_id','version','status'):
            yield 'ventilation','reported_state.'+root+'.'+field,'s3.position_operation_'+field,'device_declaration'
    yield 'ventilation','reported_state.active_ventilation_reasons[0]','s3.position_reason','device_declaration'
    yield 'ventilation','policy.states_supported[0]','s3.vent_policy_states_supported','safety_configuration'
    for field in ('input_unit','output_unit','conversion','lux_to_ppfd_factor','spectrum_profile','status','calibration_reference','warning','samples_converted'):
        yield 'ventilation','light_conversion_info.'+field,'rule3.light_info_'+field,'scientific_configuration'
    for field in ('rule','status','missing','reasons','references','data_sources','details','details.targets','details.factors','details.forecast'):
        yield 'ventilation','rule3_result.'+field,'s3.vent_rule3_'+field.replace('.','_'),'advisory_context'
    for field in ('missing','reasons','references','data_sources'):
        yield 'ventilation','rule3_result.'+field+'[0]','s3.vent_rule3_'+field,'advisory_context'
    for field in ('t','rh'):
        yield 'ventilation','rule3_result.details.targets.'+field+'[0]','s3.vent_rule3_target_'+field,'advisory_context'
    for field in ('temp','rh'):
        yield 'ventilation','rule3_result.details.factors.'+field,'s3.vent_rule3_factor_'+field,'advisory_context'
    # Same documented input families at lifecycle create/start boundaries.
    for name,feature in [('air_t','rule3.air_temperature'),('air_rh','rule3.air_humidity'),('outside_t','rule3.outside_temperature'),('outside_rh','rule3.outside_humidity')]:
        yield 'vent_lifecycle',name,feature,'measurement'
        for field in ('unit','timestamp','method','quality','source'):
            yield 'vent_lifecycle',name+'.'+field,'rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'
    yield 'vent_lifecycle','weather_safety','s3.vent_weather_safety','advisory_context'
    yield 'vent_lifecycle','weather_safety.scope','s3.weather_scope','scope_metadata'
    for name,cat in [('state','device_declaration'),('quality','reading_metadata'),('initialization_evidence','advisory_context'),('requested_position','device_declaration'),('operator','device_declaration'),('reason','advisory_context'),('duration_s','safety_configuration'),('override_id','device_declaration'),('evidence','advisory_context')]:
        yield 'vent_lifecycle',name,'s3.vent_lifecycle_'+name,cat
    for name,cat in [('provenance','reading_metadata'),('synthetic','advisory_context'),('synthetic_fixture','advisory_context')]:
        yield 'vent_lifecycle','initialization_evidence.'+name,'s3.vent_initialization_'+name,cat
    for name,cat in [('event_id','device_declaration'),('farm','scope_metadata'),('plot','scope_metadata'),('max_daily_ml','safety_configuration'),('max_cycle_ml','safety_configuration'),('max_run_s','safety_configuration'),('nominal_flow_ml_per_min','safety_configuration'),('tolerance_pct','safety_configuration'),('reason','advisory_context'),('now','timestamp')]:
        yield 'pump_policy',name,'s3.pump_policy_'+name,cat
    for field in WEATHER:
        cat='timestamp' if field=='timestamp' else ('scope_metadata' if field.startswith('scope.') else ('reading_metadata' if field in ('quality','provenance') else ('measurement' if field in ('wind_speed_m_s','rain_mm') else 'device_declaration')))
        yield 'vent_lifecycle','weather_safety.'+field,'s3.weather_'+field.replace('.','_'),cat
    for name,cat in [('event_id','device_declaration'),('operation_id','device_declaration'),('expected_version','device_declaration'),('farm','scope_metadata'),('plot','scope_metadata'),('window','scope_metadata'),('crop','applicability_context'),('stage','applicability_context'),('environment','applicability_context'),('desired_state','device_declaration'),('manual_override_id','device_declaration'),('simulation','safety_configuration'),('simulation_confirmed','safety_configuration'),('now','timestamp'),('reported_state','device_declaration'),('reported_quality','reading_metadata'),('evidence_timestamp','timestamp'),('provenance','reading_metadata')]:
        yield 'vent_lifecycle',name,'s3.vent_lifecycle_'+name,cat
    for field in WEATHER:
        cat='timestamp' if field=='timestamp' else ('scope_metadata' if field.startswith('scope.') else ('reading_metadata' if field in ('quality','provenance') else ('measurement' if field in ('wind_speed_m_s','rain_mm') else 'device_declaration')))
        yield 'ventilation','weather_safety.'+field,'s3.weather_'+field.replace('.','_'),cat
    for field in POSITION:
        yield 'ventilation','reported_state.'+field,'s3.position_'+field,'timestamp' if field.endswith('_at') else ('reading_metadata' if field=='reported_quality' else 'device_declaration')
    for field in POLICY:
        yield 'ventilation','policy.'+field,'s3.vent_policy_'+field,'safety_configuration'
    for root in ('air_t','air_rh','outside_t','outside_rh','co2'):
        for field in ('unit','timestamp','method','quality','source'):
            yield 'ventilation',root+'.'+field,'rule3.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'


def verify_oracle():
    matrix=compat._feature_matrix()
    for consumer,path,feature,category in expected():
        assert compat._consumer_feature(consumer,path)==feature,(consumer,path)
        assert matrix['contracts'][feature]['category']==category,(consumer,path)
        rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']==consumer and re.search(r['path_pattern'],path)]
        assert len(rows)==1 and rows[0]['feature']==feature and rows[0]['category']==category,(consumer,path,rows)
    expected_paths=list(expected())
    for row in matrix['s3_contract_coverage']:
        assert any(c==row['consumer'] and f==row['feature'] and category==row['category'] and re.search(row['path_pattern'],p)
                   for c,p,f,category in expected_paths), row
    for c,p in [('irrigation','args[0].other.moisture.value'),('rule4_simulation','dose.other'),('water_source','water_source.other.state'),('ventilation','weather_safety.other'),('ventilation','reported_state.other'),('ventilation','policy.other')]:
        assert compat._consumer_feature(c,p)==c+'.unmapped_input',(c,p)


def test_independent_paths_and_real_signatures():
    assert tuple(inspect.signature(simulation_irrigation_decision).parameters)==SIM_PARAMS
    assert tuple(inspect.signature(evaluate_vent_decision).parameters)==VENT_PARAMS
    verify_oracle()


@pytest.mark.parametrize('mutation',['family','removed','category','ambiguous'])
def test_oracle_detects_mutations(monkeypatch,mutation):
    matrix=copy.deepcopy(compat._feature_matrix()); path='weather_safety.hazard_state'
    if mutation=='family': matrix['s3_contract_coverage']=[r for r in matrix['s3_contract_coverage'] if not(r['consumer']=='ventilation' and re.search(r['path_pattern'],path))]
    elif mutation=='removed': matrix['path_aliases']=[a for a in matrix['path_aliases'] if not(a['consumer']=='ventilation' and re.search(a['pattern'],path))]
    elif mutation=='category': matrix['contracts']['s3.weather_hazard_state']['category']='measurement'
    else: matrix['path_aliases'].append({'consumer':'ventilation','pattern':r'^weather_safety\.hazard_state$','feature':'rule3.air_temperature'})
    monkeypatch.setattr(compat,'_feature_matrix',lambda:matrix)
    with pytest.raises((AssertionError,ValueError)):verify_oracle()


@pytest.mark.parametrize('field',SIM_PARAMS)
def test_simulation_all_real_signature_arguments_reject_typed_before_processing(field):
    e=source_result(sample()); kw=dict(crop='tomato',stage='vegetative',medium='soil',moisture=None,water_level=None,dose={},state={},method='capacitive_calibrated')
    kw[field]=e
    with pytest.raises(compat.EvidenceNotEligible) as ex:simulation_irrigation_decision(**kw)
    assert ex.value.path==field and ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature!='rule4_simulation.unmapped_input'
    assert not ex.value.decision.actuator_authorized


@pytest.mark.parametrize('field',VENT_PARAMS)
def test_vent_all_real_signature_arguments_reject_typed_before_processing(field):
    e=source_result(sample()); kw=dict(crop='tomato',stage='vegetative',local_dt=NOW,air_t=None,air_rh=None);kw[field]=e
    with pytest.raises(compat.EvidenceNotEligible) as ex:evaluate_vent_decision(**kw)
    assert ex.value.path==field and ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature!='ventilation.unmapped_input'
    assert not ex.value.decision.actuator_authorized


@pytest.mark.parametrize('field',['unit','timestamp','method','quality','source'])
@pytest.mark.parametrize('consumer',['simulation','vent'])
def test_actual_reading_metadata_traversal(field,consumer):
    e=source_result(sample()); reading=Reading(20,'%VWC');setattr(reading,field,e)
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        if consumer=='simulation':simulation_irrigation_decision('tomato','vegetative','soil',reading,None,{}, {},method='capacitive_calibrated')
        else:evaluate_vent_decision(crop='tomato',stage='vegetative',local_dt=NOW,air_t=reading,air_rh=None)
    assert ex.value.path.endswith('.'+field) and ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature.endswith('reading_'+field)


def test_actual_water_source_and_vent_nested_and_result_fields():
    e=source_result(sample())
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        resolve_water_source({'type':'tank','tank':{'float_switch':{'state':e}}})
    assert ex.value.path=='water_source.tank.float_switch.state' and ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature=='s3.water_tank_float_switch_state'
    for key,value,path in [('weather_safety',{'hazard_state':e},'weather_safety.hazard_state'),('reported_state',{'reported_quality':e},'reported_state.reported_quality'),('policy',{'min_transition_interval_s':e},'policy.min_transition_interval_s'),('rule3_result',Result('3',e),'rule3_result.status')]:
        with pytest.raises(compat.EvidenceNotEligible) as ex:
            evaluate_vent_decision(crop='tomato',stage='vegetative',local_dt=NOW,air_t=None,air_rh=None,**{key:value})
        assert ex.value.path==path and ex.value.decision.evidence is e
        assert ex.value.decision.consumer_feature!='ventilation.unmapped_input'


def test_typed_flow_and_float_evidence_never_becomes_volume_or_percentage():
    objects=[sample(), source_result(sample()), wrapped(source_result(sample())),
        Quantity('water_flow',2,'mL/min','decoded','sim'),
        DailyIntegral(source_result(sample()),NOW,NOW+timedelta(days=1),1,86400,1/86400,1,False,False)]
    for e in objects:
        with pytest.raises(compat.EvidenceNotEligible) as ex:
            simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',actual_flow_ml=e)
        assert ex.value.decision.evidence is e and ex.value.decision.consumer_feature=='rule4.actual_flow_ml'
        assert not ex.value.decision.actuator_authorized


def test_real_workflow_block_rejection_preserves_original_identity():
    from api.unified_workflow import WorkflowRequest, _independent_rule4
    e=source_result(sample())
    req=WorkflowRequest(environment='greenhouse',scenario='monitor_existing_crop',crop='tomato',
                        irrigation={'dose':{'flow_ml_per_min':e}})
    with pytest.raises(compat.EvidenceNotEligible) as ex:_independent_rule4(req)
    assert ex.value.path=='args[0].dose.flow_ml_per_min'
    assert ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature=='rule4.dose_flow_ml_per_min'
    assert ex.value.decision.dimensional_status=='non_measurement'


def test_dynamic_simulation_profile_resolves_real_structured_identity():
    e=source_result(sample()); profiles={'key.with[delimiters]':{'media':'soil','method':'capacitive_calibrated','start':e}}
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',simulation_profiles=profiles)
    assert ex.value.path=='simulation_profiles["key.with[delimiters]"].start'
    assert ex.value.decision.evidence is e and ex.value.decision.consumer_feature=='s3.sim_profile_start'
    profiles={'x':{'unknown_field':e}}
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',simulation_profiles=profiles)
    assert ex.value.decision.consumer_feature=='rule4_simulation.unmapped_input'


def test_vent_profile_uses_existing_structured_grammar():
    from test_f02_b3_2_s1_r4 import dynamic_profile, spath, set_path
    p=dynamic_profile(crop='tomato.review[0]',stage='flower.day[0]');e=source_result(sample());set_path(p,spath('tomato.review[0]','flower.day[0]'),e)
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        evaluate_vent_decision(crop='tomato',stage='vegetative',local_dt=NOW,air_t=None,air_rh=None,profile_data=p)
    assert ex.value.decision.evidence is e and ex.value.decision.consumer_feature=='rule2.profile_air_threshold'
    assert '["tomato.review[0]"]' in ex.value.path and '["flower.day[0]"]' in ex.value.path
    # The evidence is in a different crop from the selected tomato profile.
    # It remains rejected, but that unrelated entry is not the selected profile.
    assert 'profile_context_not_selected' in ex.value.decision.reasons


def test_direct_backend_and_pump_boundaries_reject_before_conversion(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from rules.backend_adapter import evaluate_request
    e=source_result(sample())
    req={'mode':'greenhouse_monitoring','config':{'irrigation':{'dose':{'flow_ml_per_min':e}}}}
    with pytest.raises(compat.EvidenceNotEligible) as ex:evaluate_request(req)
    assert ex.value.path=='args[0].config.irrigation.dose.flow_ml_per_min'
    assert ex.value.decision.consumer_feature=='rule4.dose_flow_ml_per_min' and ex.value.decision.evidence is e
    sim=PumpSimulation(GreenhouseStore(tmp_path/'pump.sqlite'))
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        sim.create_operation(event_id='x',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',irrigation={'dose':{'flow_ml_per_min':e}},simulation=True,simulation_confirmed=True)
    assert ex.value.path=='irrigation.dose.flow_ml_per_min' and ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature=='rule4.dose_flow_ml_per_min'
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        sim.transition('not-created',event_type='confirm',event_id='x',expected_version=1,evidence={'delivered_ml':e},simulation=True,simulation_confirmed=True)
    assert ex.value.path=='evidence.delivered_ml' and ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature=='rule4.actual_flow_ml'
    assert sim.list_operations()==[]


def test_rule4_wrong_positional_binding_is_detected():
    from services import core_component_registry as core
    from test_f02_b3_2_s3_rule4 import PARAMS
    key,entry=core.selected('rule4'); sig=inspect.signature(core._load_callable('rule4',key,entry))
    parameters=list(sig.parameters.values());parameters[3],parameters[4]=parameters[4],parameters[3]
    bad=sig.replace(parameters=parameters)
    assert compat._consumer_feature('rule4','args[3].value',rule4_signature=sig)=='rule4.soil_moisture'
    assert compat._consumer_feature('rule4','args[3].value',rule4_signature=bad)=='rule4.water_level'
    assert tuple(sig.parameters)==PARAMS and tuple(bad.parameters)!=PARAMS


def test_simulation_vwc_fraction_and_percentage_match_without_pump_mutation():
    from services.rule4_simulation import load_simulation_thresholds
    profiles=load_simulation_thresholds()
    dose={'dose_ml':150,'wait_s':300,'max_cycle_ml':300,'max_daily_ml':400,'max_run_s':300,'flow_ml_per_min':105}
    state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False}
    before=copy.deepcopy(state)
    tank=Reading(80,'%',timestamp=NOW,quality='ok',source='synthetic_fixture')
    def run(value,unit):
        moisture=Reading(value,unit,timestamp=NOW,method='capacitive_calibrated',quality='ok',source='synthetic_fixture')
        return simulation_irrigation_decision('tomato','vegetative','mineral_soil',moisture,tank,dose,state,
          method='capacitive_calibrated',now=NOW,tank_unit='%',simulation_profiles=profiles,environment='open_field')
    percent=run(20,'%VWC');fraction=run(.20,'fraction')
    assert percent.details['decision']==fraction.details['decision']
    assert percent.details['moisture_vwc_pct']==fraction.details['moisture_vwc_pct']==20
    assert percent.details['pump_on'] is False and fraction.details['pump_on'] is False and state==before


@pytest.mark.parametrize('kind,unit,value', [('flow_pulses','count',120),('water_flow','mL/min',100),('water_volume','mL',100)])
def test_real_consumer_rejects_pulses_rate_and_unqualified_volume(kind,unit,value):
    e=source_result(sample(kind=kind,unit=unit,value=value,sensor='YF-S401',method='uncommissioned'))
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',actual_flow_ml=e)
    assert ex.value.decision.evidence is e and ex.value.decision.consumer_feature=='rule4.actual_flow_ml'
    assert not ex.value.decision.actuator_authorized
    if kind!='water_volume':assert 'incompatible_quantity' in ex.value.decision.reasons


@pytest.mark.parametrize('low,high,quality,expected',[(False,False,'ok','below_low'),(True,False,'ok','between_levels'),(True,True,'ok','above_high'),(False,True,'ok','contradiction'),(None,False,'ok','missing'),(True,True,'fault','fault_or_unknown')])
def test_two_switch_reference_never_implies_percentage_or_authority(low,high,quality,expected):
    from iot.sensor_math_reference import SwitchReading, interpret_switches
    from rules.rule4_dynamic import _tank_state
    a=SwitchReading(low,'low',quality,True,True,NOW);b=SwitchReading(high,'high','ok',True,True,NOW)
    result=interpret_switches(a,b)
    assert result.state==expected and result.pump_authorized is False
    assert _tank_state(result,NOW,600,'%')[0]=='unknown'


def test_vent_lifecycle_rejects_before_reconciliation_or_replay(tmp_path,monkeypatch):
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation
    sim=VentSimulation(GreenhouseStore(tmp_path/'vent.sqlite'))
    def fail(*args,**kwargs):raise AssertionError('must not reconcile before rejecting typed evidence')
    monkeypatch.setattr(sim,'_reconcile_persisted',fail)
    e=source_result(sample()); base=dict(event_id='evt',farm='f',plot='p',crop='tomato',stage='vegetative',environment='greenhouse',air_t=None,air_rh=None,weather_safety={'hazard_state':e},window='a',simulation=True,simulation_confirmed=True)
    with pytest.raises(compat.EvidenceNotEligible) as ex:sim.create_operation(**base)
    assert ex.value.path=='weather_safety.hazard_state' and ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature=='s3.weather_hazard_state'
    with pytest.raises(compat.EvidenceNotEligible) as ex:
        sim.confirm_result(event_id='evt',operation_id='missing',expected_version=1,reported_state='open',reported_quality=e,evidence_timestamp=NOW,provenance='synthetic_fixture',window='b',simulation=True,simulation_confirmed=True)
    assert ex.value.path=='reported_quality' and ex.value.decision.evidence is e
    assert ex.value.decision.consumer_feature=='s3.vent_lifecycle_reported_quality'


def test_unexpected_irrigation_value_error_is_not_relabelled_as_absence(tmp_path,monkeypatch):
    import api.app as api_module
    import api.unified_workflow as workflow
    from services.persistence import GreenhouseStore
    monkeypatch.setattr(api_module,'store',GreenhouseStore(tmp_path/'journey.sqlite'))
    def defective(_item):raise ValueError('internal irrigation defect')
    monkeypatch.setattr(workflow,'_independent_rule4',defective)
    req=workflow.WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',irrigation={})
    with pytest.raises(workflow.IrrigationInternalError) as exc:workflow._result(req)
    assert isinstance(exc.value.__cause__,ValueError) and str(exc.value.__cause__)=='internal irrigation defect'


@pytest.mark.parametrize('environment,scenario',[('open_field','recommend_crop'),('open_field','plant_selected_crop'),('greenhouse','recommend_crop'),('greenhouse','plant_selected_crop')])
def test_preplanting_journeys_do_not_call_independent_irrigation_or_vent(tmp_path,monkeypatch,environment,scenario):
    import api.app as api_module
    import api.unified_workflow as workflow
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    from services.persistence import GreenhouseStore
    from test_six_journey_contracts import _req
    monkeypatch.setattr(api_module,'store',GreenhouseStore(tmp_path/'journey.sqlite'))
    def forbidden(*a,**k):raise AssertionError('preplanting attempted a monitoring actuator branch')
    monkeypatch.setattr(workflow,'_independent_rule4',forbidden)
    req=_req(environment,scenario,crop='tomato' if scenario=='plant_selected_crop' else None)
    with TestClient(api_module.app) as client:
        invalid={**req, 'run_climate_cycle': True, 'irrigation': {}}
        rejected=client.post('/api/v1/workflow/evaluate',json=invalid)
        assert rejected.status_code==422
        r=client.post('/api/v1/workflow/evaluate',json=req)
    assert r.status_code==200,r.text
    body=r.json()
    assert body['ventilation']['status']=='not_applicable'
    assert body['safety']['pump_command_sent'] is False and body['safety']['actuator_execution_performed'] is False
    assert 'rule4_team_irrigation' not in body['executed_components']
