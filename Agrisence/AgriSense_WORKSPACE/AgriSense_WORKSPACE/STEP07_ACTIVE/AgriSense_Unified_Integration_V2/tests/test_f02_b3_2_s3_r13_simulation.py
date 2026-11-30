"""R13 actual Rule4 simulation finite arithmetic boundary regressions."""
import math
import pytest
from test_f02_b3_2_s3_r11_simulation import decide


@pytest.mark.parametrize('dose',[
 {'dose_ml':1e308,'wait_s':0,'max_cycle_ml':1e308,'max_daily_ml':1e308,'max_run_s':60,'flow_ml_per_min':1e308},
 pytest.param({'dose_ml':0.01,'wait_s':0,'max_cycle_ml':10,'max_daily_ml':10,'max_run_s':600,'flow_ml_per_min':20}, marks=pytest.mark.xfail(strict=True, reason='Pending owner compatibility decision: positive dose is reported as zero')),
 pytest.param({'dose_ml':1,'wait_s':0,'max_cycle_ml':10,'max_daily_ml':10,'max_run_s':600,'flow_ml_per_min':1e308}, marks=pytest.mark.xfail(strict=True, reason='Pending owner compatibility decision: positive run time is reported as zero')),
],ids=['rounding-overflow','dose-rounded-to-zero','runtime-rounded-to-zero'])
def test_calculated_recommendation_never_overflows_or_rounds_to_zero(dose):
    out=decide(dose=dose)
    assert out.details['pump_on'] is False
    if out.details['decision']=='irrigate_recommended':
        assert math.isfinite(out.details['dose_ml']) and out.details['dose_ml']>0
        assert math.isfinite(out.details['estimated_run_s']) and out.details['estimated_run_s']>0
    else:
        assert out.details['decision'] in ('insufficient_data','limit_reached')


DOSE={'dose_ml':150,'wait_s':300,'max_cycle_ml':300,'max_daily_ml':500,'max_run_s':600,'flow_ml_per_min':20}
REQUIRED=('dose_ml','wait_s','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min')


def checked(result,decision):
    assert result.details['decision']==decision
    assert result.details['pump_on'] is False
    assert result.details['simulated'] is True
    assert result.details['approval_status']=='provisional_unverified_not_for_production'


@pytest.mark.parametrize('field',REQUIRED)
def test_each_required_dose_field_missing_fails(field):
    dose=dict(DOSE);del dose[field];r=decide(dose=dose)
    checked(r,'insufficient_data');assert field in r.missing


@pytest.mark.parametrize('field',REQUIRED+('min_response_pct',))
def test_each_dose_field_rejects_boolean(field):
    checked(decide(dose={**DOSE,field:True}),'insufficient_data')


@pytest.mark.parametrize('field',['dose_ml','max_cycle_ml','max_daily_ml','max_run_s','flow_ml_per_min'])
def test_positive_dose_fields_reject_zero(field):
    checked(decide(dose={**DOSE,field:0}),'insufficient_data')


@pytest.mark.parametrize('field,value',[('wait_s',-1),('wait_s',float('nan')),('min_response_pct',-1),('min_response_pct',101),('min_response_pct',float('inf'))])
def test_dose_optional_and_wait_invalid_bounds(field,value):
    checked(decide(dose={**DOSE,field:value}),'insufficient_data')


@pytest.mark.parametrize('field,value',[('wait_s',0),('min_response_pct',0),('min_response_pct',100)])
def test_dose_boundary_values_remain_allowed(field,value):
    r=decide(dose={**DOSE,field:value});checked(r,'irrigate_recommended')
    assert (r.details['dose_ml'],r.details['estimated_run_s'])==(150,450)


@pytest.mark.parametrize('changes,expected_volume,expected_seconds',[
 ({},150,450),({'max_run_s':60},20,60),
 ({'daily_used_ml':480},20,60),({'cycle_used_ml':280},20,60),
])
def test_recommendation_minimum_limits_and_rate_units(changes,expected_volume,expected_seconds):
    dose=dict(DOSE);state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False}
    if 'max_run_s' in changes:dose.update(changes)
    else:state.update(changes)
    r=decide(dose=dose,state=state);checked(r,'irrigate_recommended')
    assert r.details['dose_ml']==expected_volume and r.details['estimated_run_s']==expected_seconds
    assert r.details['dose_ml']<=dose['max_daily_ml']-state['daily_used_ml']
    assert r.details['dose_ml']<=dose['max_cycle_ml']-state['cycle_used_ml']


@pytest.mark.parametrize('state',[{'daily_used_ml':500},{'cycle_used_ml':300}])
def test_exhausted_limit_never_recommends(state):
    checked(decide(state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False,**state}),'limit_reached')


@pytest.mark.parametrize('state',[
 {'daily_used_ml':-1},{'daily_used_ml':True},{'cycle_used_ml':float('nan')},
 {'irrigating':'true'},{'cycle_active':'false'},
 {'last_dose_time':'2026-11-23T11:00:00+00:00'},
])
def test_invalid_state_is_blocked(state):
    checked(decide(state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False,**state}),'state_invalid')


def prior(seconds=301,**overrides):
    from datetime import timedelta
    from test_f02_b3_2_s3_r11_simulation import NOW
    return {'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False,'cycle_active':False,'last_dose_time':NOW-timedelta(seconds=seconds),'last_dose_ml':150,'prev_moisture_vwc_pct':30,**overrides}


def moisture(value=40,**kwargs):
    from rules.common import Reading
    from test_f02_b3_2_s3_r11_simulation import NOW
    return Reading(value,'%VWC',timestamp=NOW,method='capacitive_calibrated',**kwargs)


@pytest.mark.parametrize('state',[
 prior(last_dose_ml=None),prior(last_dose_ml=0),prior(prev_moisture_vwc_pct=None),
 prior(prev_moisture_vwc_pct=101),prior(seconds=-1),
])
def test_previous_dose_state_conditional_fields_and_order(state):
    checked(decide(state=state,moisture=moisture()),'state_invalid')


def test_wait_interval_and_strict_post_dose_measurement():
    from rules.common import Reading
    from test_f02_b3_2_s3_r11_simulation import NOW
    from datetime import timedelta
    r=decide(state=prior(seconds=299),moisture=moisture());checked(r,'waiting');assert r.details['wait_remaining_s']==1
    equal=Reading(40,'%VWC',timestamp=NOW-timedelta(seconds=301),method='capacitive_calibrated')
    r=decide(state=prior(),moisture=equal);checked(r,'blocked_sensor');assert 'post_dose_moisture' in r.missing
    checked(decide(state=prior(prev_moisture_vwc_pct=40),moisture=moisture()),'flow_fault')


@pytest.mark.parametrize('value,decision',[(34.9,'irrigate_recommended'),(35,'no_action'),(45,'target_reached'),(50,'stop_target_reached')])
def test_profile_threshold_branches_with_fresh_reading(value,decision):
    checked(decide(moisture=moisture(value)),decision)


@pytest.mark.parametrize('active,decision',[(False,'no_action'),(True,'irrigate_recommended')])
def test_completed_and_active_cycles_differ_only_by_state_claim(active,decision):
    checked(decide(state=prior(cycle_active=active),moisture=moisture()),decision)


@pytest.mark.parametrize('actual,expected',[(135,'no_action'),(165,'no_action'),(134.9,'flow_fault'),(165.1,'flow_fault'),(None,'flow_fault'),(-1,'flow_fault')])
def test_reported_flow_volume_and_tolerance_boundaries(actual,expected):
    r=decide(state=prior(),moisture=moisture(),require_flow_feedback=True,actual_flow_ml=actual,flow_tolerance_pct=10)
    checked(r,expected)
    if actual in (135,165):assert r.details['flow_feedback']=='ok'


@pytest.mark.parametrize('field,value,missing',[
 ('crop','not-a-crop','crop'),('stage','','stage'),('medium','','medium'),('method','','method'),('environment','unsupported','crop'),
 ('medium','not-a-medium','medium'),('method','tensiometer','simulation_threshold'),
])
def test_context_gates_report_unavailability(field,value,missing):
    r=decide(**{field:value});checked(r,'insufficient_data');assert missing in r.missing


@pytest.mark.parametrize('field,value',[
 ('value',True),('value',-1),('value',101),('unit','kPa'),('unit',None),('method','tensiometer'),('quality','fault'),('timestamp',None),
])
def test_moisture_reading_fields_independently_block(field,value):
    from rules.common import Reading
    from test_f02_b3_2_s3_r11_simulation import NOW
    values={'value':30,'unit':'%VWC','timestamp':NOW,'method':'capacitive_calibrated','quality':'ok','source':'synthetic'};values[field]=value
    r=decide(moisture=Reading(**values));checked(r,'blocked_sensor');assert 'moisture' in r.missing


@pytest.mark.parametrize('field,value',[
 ('value',True),('value',-1),('value',101),('unit','cm'),('quality','fault'),('timestamp',None),
])
def test_legacy_tank_reading_fields_independently_block(field,value):
    from rules.common import Reading
    from test_f02_b3_2_s3_r11_simulation import NOW
    values={'value':80,'unit':'%','timestamp':NOW,'quality':'ok','source':'synthetic'};values[field]=value
    r=decide(water_level=Reading(**values));checked(r,'blocked_tank');assert 'water_level' in r.missing


def test_declared_reading_sources_remain_advisory_and_unauthenticated():
    from rules.common import Reading
    from test_f02_b3_2_s3_r11_simulation import NOW
    r=decide(moisture=Reading(30,'%VWC',timestamp=NOW,method='capacitive_calibrated',source='declared-soil'),water_level=Reading(80,'%',timestamp=NOW,source='declared-tank'))
    checked(r,'irrigate_recommended');assert r.data_sources==['declared-soil','declared-tank']
    assert r.details['requires_external_safety_interlocks'] and r.details['automatic_actuation'] is False


SIM_ROOTS={
 'crop':'s3.rule4_simulation_crop','stage':'s3.rule4_simulation_stage','medium':'s3.rule4_simulation_medium',
 'moisture':'rule4.soil_moisture','water_level':'rule4.water_level','dose':'rule4.context_dose','state':'rule4.context_state',
 'method':'s3.rule4_simulation_method','now':'s3.rule4_simulation_now','profile_file':'s3.rule4_simulation_profile_file',
 'max_age_s':'s3.rule4_simulation_max_age_s','tank_max_age_s':'s3.rule4_simulation_tank_max_age_s',
 'tank_unit':'s3.rule4_simulation_tank_unit','low_tank_pct':'s3.rule4_simulation_low_tank_pct',
 'actual_flow_ml':'rule4.actual_flow_ml','flow_tolerance_pct':'s3.rule4_simulation_flow_tolerance_pct',
 'require_flow_feedback':'s3.rule4_simulation_require_flow_feedback','simulation_profiles':'s3.rule4_simulation_simulation_profiles',
 'environment':'s3.rule4_simulation_environment','water_source':'s3.water_water_source',
}


@pytest.mark.parametrize('field,feature',list(SIM_ROOTS.items()))
def test_each_direct_simulation_root_rejects_original_typed_evidence(field,feature):
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    e=all_wrappers()['MeasurementResult']
    with pytest.raises(EvidenceNotEligible) as exc:decide(**{field:e})
    assert exc.value.path==field and exc.value.decision.evidence is e
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('root,field',[(root,field) for root,fields in {'dose':REQUIRED+('min_response_pct',),'state':('daily_used_ml','cycle_used_ml','irrigating','cycle_active','last_dose_time','last_dose_ml','prev_moisture_vwc_pct')}.items() for field in fields])
def test_each_actual_dose_state_path_rejects_original_evidence(root,field):
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    e=all_wrappers()['MeasurementResult'];nested={field:e}
    with pytest.raises(EvidenceNotEligible) as exc:decide(**{root:nested})
    assert exc.value.path==root+'.'+field and exc.value.decision.evidence is e
    assert exc.value.decision.consumer_feature=='rule4.'+root+'_'+field and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('carrier',['direct','dict','list','tuple','reading','result_details'])
def test_simulation_actual_dose_nested_carriers_preserve_typed_diagnostic(kind,carrier):
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from rules.common import Reading,Result
    e=all_wrappers()[kind]
    wrapped={'direct':e,'dict':{'nested':e},'list':[e],'tuple':(e,), 'reading':Reading(e,'unit'), 'result_details':Result('r','ok',details={'nested':e})}[carrier]
    with pytest.raises(EvidenceNotEligible) as exc:decide(dose={'dose_ml':wrapped})
    assert exc.value.path.startswith('dose.dose_ml') and exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized


WATER_FIELDS={
 'tank.level_pct':('value','unit','timestamp','quality','source'),
 'tank.float_switch':('state','polarity','timestamp','quality','source'),
 'network':('availability','timestamp','quality','source'),
 'alternative':('name','availability','timestamp','quality','source'),
}


def simulation_literal_domain():
    expected=dict(SIM_ROOTS)
    for root in ('moisture','water_level'):
        expected[root+'.value']=expected[root]
        for field in ('unit','timestamp','method','quality','source'):expected[root+'.'+field]='rule4.reading_'+field
    for field in REQUIRED+('min_response_pct',):expected['dose.'+field]='rule4.dose_'+field
    for field in ('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct','cycle_active'):expected['state.'+field]='rule4.state_'+field
    for suffix in ('type','tank','tank.level_pct','tank.float_switch','network','alternative'):expected['water_source.'+suffix]='s3.water_water_source_'+suffix.replace('.','_')
    for branch,fields in WATER_FIELDS.items():
        for field in fields:expected['water_source.'+branch+'.'+field]='rule4.water_level' if (branch,field)==('tank.level_pct','value') else 's3.water_'+branch.replace('.','_')+'_'+field
    return expected


def check_simulation_literal_languages(matrix):
    """Finite static languages independently expanded; dynamic profiles separate."""
    import re
    expected=simulation_literal_domain();patterns={}
    for path,feature in expected.items():
        if path in ('moisture.value','water_level.value'):continue
        pattern='^'+re.escape(path)+'$'
        if path in ('moisture','water_level'):pattern='^'+path+r'(?:\.value)?$'
        patterns[pattern]=feature
    patterns[r'^args\[3\](?:\.value)?$']='rule4.soil_moisture'
    patterns[r'^args\[4\](?:\.value)?$']='rule4.water_level'
    aliases=[a for a in matrix['path_aliases'] if a['consumer']=='rule4_simulation']
    assert len(aliases)==len(patterns)==71
    assert {(a['pattern'],a['feature']) for a in aliases}==set(patterns.items())
    paths={**expected,'args[3]':'rule4.soil_moisture','args[3].value':'rule4.soil_moisture','args[4]':'rule4.water_level','args[4].value':'rule4.water_level'}
    for path,feature in paths.items():
        matches=[a for a in aliases if re.fullmatch(a['pattern'],path)]
        assert len(matches)==1 and matches[0]['feature']==feature,path
    # All static languages are finite exact literals (with four explicit
    # optional .value suffixes). Dynamic profile children begin with a dot or
    # bracket after simulation_profiles, and cannot equal its static root.
    assert not any(path.startswith(('simulation_profiles.','simulation_profiles[')) for path in paths)
    return True


def test_simulation_static_and_dynamic_language_partition():
    from preprocessing.feature_compatibility import _feature_matrix
    from test_f02_b3_2_s3_r5 import check_simulation_contract_oracle
    assert check_simulation_contract_oracle(_feature_matrix())
    assert check_simulation_literal_languages(_feature_matrix())


@pytest.mark.parametrize('mutation',['missing','extra','competing','wrong_feature'])
def test_simulation_static_language_mutations_fail(mutation):
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix());aliases=m['path_aliases'];a=next(a for a in aliases if a['consumer']=='rule4_simulation' and a['pattern']=='^dose\\.dose_ml$')
    if mutation=='missing':aliases.remove(a)
    elif mutation=='extra':aliases.append({**a,'pattern':'^invented$'})
    elif mutation=='competing':aliases.append({**a,'feature':'rule4.water_level'})
    else:a['feature']='rule4.water_level'
    with pytest.raises(AssertionError):check_simulation_literal_languages(m)


@pytest.mark.parametrize('path,feature',[(p,f) for p,f in simulation_literal_domain().items() if p.startswith('water_source.')])
def test_each_structured_water_path_at_actual_simulation_guard(path,feature):
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    e=all_wrappers()['MeasurementResult'];keys=path.split('.')[1:];source={};node=source
    for key in keys[:-1]:node=node.setdefault(key,{})
    node[keys[-1]]=e
    with pytest.raises(EvidenceNotEligible) as exc:decide(water_source=source)
    assert exc.value.path==path and exc.value.decision.evidence is e
    assert exc.value.decision.consumer_feature==feature and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('field',['value','unit','timestamp','method','quality','source'])
def test_reading_fields_at_actual_simulation_guard_preserve_evidence(field):
    from rules.common import Reading
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r11_simulation import NOW
    from preprocessing.feature_compatibility import EvidenceNotEligible
    e=all_wrappers()['MeasurementResult'];values={'value':30,'unit':'%VWC','timestamp':NOW,'method':'capacitive_calibrated','quality':'ok','source':'synthetic'};values[field]=e
    with pytest.raises(EvidenceNotEligible) as exc:decide(moisture=Reading(**values))
    assert exc.value.path=='moisture.'+field and exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized


def test_non_profile_result_status_is_not_promoted_to_measurement_or_provenance():
    from rules.common import Reading,Result
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r11_simulation import NOW
    e=all_wrappers()['MeasurementResult'];r=Result('test',e)
    out=decide(moisture=Reading(30,'%VWC',timestamp=NOW,method='capacitive_calibrated',source=r))
    checked(out,'irrigate_recommended');assert r not in out.data_sources and e not in out.data_sources
    out=decide(moisture=Reading(r,'%VWC',timestamp=NOW,method='capacitive_calibrated'))
    checked(out,'blocked_sensor')


@pytest.mark.parametrize('tolerance,actual,decision',[(0,150,'no_action'),(0,149.9,'flow_fault'),(100,0,'no_action'),(100,300,'no_action'),(101,150,'flow_fault'),(-1,150,'flow_fault')])
def test_feedback_tolerance_domain_and_inclusive_edges(tolerance,actual,decision):
    checked(decide(state=prior(),moisture=moisture(),actual_flow_ml=actual,flow_tolerance_pct=tolerance),decision)


def test_feedback_is_conditional_on_previous_dose():
    r=decide(actual_flow_ml=-1,flow_tolerance_pct=101,require_flow_feedback=True)
    checked(r,'irrigate_recommended');assert 'flow_feedback' not in r.details


def test_crop_profile_file_missing_never_yields_success(tmp_path):
    # The scientific loader's existing error is propagated; no replacement
    # crop profile or fallback threshold may be silently invented.
    with pytest.raises((OSError,ValueError)):
        decide(profile_file=tmp_path/'missing-profile.json')


def test_calculated_overflow_guard_omission_mutation(monkeypatch):
    import inspect
    import services.rule4_simulation as module
    source=inspect.getsource(module._simulation_decision_body)
    old='    if not math.isfinite(scaled_amount) or not math.isfinite(scaled_run_s):\n        return _stop(result, "insufficient_data", "Calculated dose or run time cannot be represented.")\n'
    dose={'dose_ml':1e308,'wait_s':0,'max_cycle_ml':1e308,'max_daily_ml':1e308,'max_run_s':60,'flow_ml_per_min':1e308}
    assert old in source
    ns=dict(module.__dict__);exec(compile(source.replace(old,'',1),'<omit-calculated-output-guard>','exec'),ns)
    monkeypatch.setattr(module,'_simulation_decision_body',ns['_simulation_decision_body'])
    with pytest.raises(OverflowError):decide(dose=dose)
