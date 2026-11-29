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
    for consumer,prefix in [('rule4_simulation',''),('irrigation','args[0].')]:
        for root in ('moisture','water_level'):
            yield consumer,prefix+root+'.value', 'rule4.soil_moisture' if root=='moisture' else 'rule4.water_level','measurement'
            for field in ('unit','timestamp','method','quality','source'):
                yield consumer,prefix+root+'.'+field,'rule4.reading_'+field,'timestamp' if field=='timestamp' else 'reading_metadata'
        yield consumer,prefix+'actual_flow_ml','rule4.actual_flow_ml','measurement'
        for root,fields in [('dose',DOSE),('state',STATE)]:
            for field in fields:
                yield consumer,prefix+root+'.'+field,'rule4.'+root+'_'+field,'timestamp' if field=='last_dose_time' else ('dose_configuration' if root=='dose' else 'irrigation_state')
    for consumer,prefix in [('rule4_simulation','water_source.'),('irrigation','args[0].water_source.'),('water_source','water_source.')]:
        for root,fields in WATER.items():
            for field in fields:
                cat='measurement' if root=='tank.level_pct' and field=='value' else ('timestamp' if field=='timestamp' else 'device_declaration')
                feature='rule4.water_level' if cat=='measurement' else 's3.water_'+root.replace('.','_')+'_'+field
                yield consumer,prefix+root+'.'+field,feature,cat
    for field in WEATHER:
        cat='timestamp' if field=='timestamp' else ('scope_metadata' if field.startswith('scope.') else ('reading_metadata' if field=='quality' else ('advisory_context' if field in ('wind_speed_m_s','rain_mm') else 'device_declaration')))
        yield 'ventilation','weather_safety.'+field,'s3.weather_'+field.replace('.','_'),cat
    for field in POSITION:
        yield 'ventilation','reported_state.'+field,'s3.position_'+field,'timestamp' if field.endswith('_at') else 'device_declaration'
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
    for c,p in [('irrigation','args[0].other.moisture.value'),('rule4_simulation','dose.other'),('water_source','water_source.other.state'),('ventilation','weather_safety.other'),('ventilation','reported_state.other'),('ventilation','policy.other')]:
        assert compat._consumer_feature(c,p)==c+'.unmapped_input',(c,p)


def test_independent_paths_and_real_signatures():
    assert tuple(inspect.signature(simulation_irrigation_decision).parameters)==SIM_PARAMS
    assert tuple(inspect.signature(evaluate_vent_decision).parameters)==VENT_PARAMS
    verify_oracle()


@pytest.mark.parametrize('mutation',['removed','category','ambiguous'])
def test_oracle_detects_mutations(monkeypatch,mutation):
    matrix=copy.deepcopy(compat._feature_matrix()); path='weather_safety.hazard_state'
    if mutation=='removed': matrix['path_aliases']=[a for a in matrix['path_aliases'] if not(a['consumer']=='ventilation' and re.search(a['pattern'],path))]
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
    assert 'profile_context_invalid_profile' in ex.value.decision.reasons
