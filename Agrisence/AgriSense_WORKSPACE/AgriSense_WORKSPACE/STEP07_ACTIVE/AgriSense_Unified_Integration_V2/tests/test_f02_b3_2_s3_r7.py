"""R7 independent probes for actual S3 dynamic contracts; no physical authority."""
from __future__ import annotations
import copy
import json
import pytest

SIM_FIELDS = ('media','method','unit','start','target','stop','key','source')
KEY_CASES = (0,42,False,None,1.5,('a','b'),'', '42', 'id.with[brackets]')


@pytest.mark.parametrize('key',KEY_CASES)
@pytest.mark.parametrize('field',SIM_FIELDS)
def test_simulation_real_mapping_key_field_guard_and_selector(key,field):
    from preprocessing.feature_compatibility import EvidenceNotEligible,_consumer_feature,_path_child
    from services.rule4_simulation import simulation_profile_for,simulation_irrigation_decision
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    entry={'media':'soil','method':'capacitive_calibrated','unit':'%VWC','start':10,'target':20,'stop':25,'key':'declared','source':'fixture'}
    profiles={key:entry}; selected,profile=simulation_profile_for(profiles,'soil','capacitive_calibrated')
    assert selected is key and profile is entry
    evidence=source_result(sample());entry[field]=evidence
    path=_path_child(_path_child('simulation_profiles',key),field)
    assert _consumer_feature('rule4_simulation',path,profile=profiles,segments=(key,field))=='s3.sim_profile_'+field
    with pytest.raises(EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',simulation_profiles=profiles)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.sim_profile_'+field and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('key',KEY_CASES)
def test_simulation_real_mapping_key_entry_guard(key):
    from preprocessing.feature_compatibility import EvidenceNotEligible,_consumer_feature,_path_child
    from services.rule4_simulation import simulation_irrigation_decision
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());profiles={key:evidence};path=_path_child('simulation_profiles',key)
    assert _consumer_feature('rule4_simulation',path,profile=profiles,segments=(key,))=='s3.sim_profile_entry'
    with pytest.raises(EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='capacitive_calibrated',simulation_profiles=profiles)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.sim_profile_entry' and not exc.value.decision.actuator_authorized


def test_simulation_key_identity_and_structured_collision():
    from preprocessing.feature_compatibility import _consumer_feature,_path_child
    one={'start':10};two={'start':20};profiles={1:one,'1':two,('a','b'):{'start':30}}
    for key in (1,'1',('a','b')):
        path=_path_child(_path_child('simulation_profiles',key),'start')
        assert _consumer_feature('rule4_simulation',path,profile=profiles,segments=(key,'start'))=='s3.sim_profile_start'
    assert _path_child('simulation_profiles',1)!=_path_child('simulation_profiles','1')
    # Python dict defines equality-based key collisions, not two identities.
    assert len({1:'a',True:'b',1.0:'c'})==1
    with pytest.raises(ValueError,match='ambiguous structured'):
        _consumer_feature('rule4_simulation','simulation_profiles.1.start',profile=profiles,segments=(1,'start'))
    assert _consumer_feature('rule4_simulation','simulation_profiles[[1]].start',profile=profiles,segments=([1],'start'))=='rule4_simulation.unmapped_input'


def test_simulation_selector_no_match_duplicate_malformed_and_loader(tmp_path):
    from services.rule4_simulation import simulation_profile_for,load_simulation_thresholds,Rule4SimulationError
    good={'media':'peat_perlite','method':'capacitive_calibrated','unit':'%VWC','start':10,'target':20,'stop':30,'source':'fixture'}
    assert simulation_profile_for({42:good},'peat_perlite','wrong')==(None,None)
    assert simulation_profile_for({42:good,'42':dict(good)},'peat_perlite','capacitive_calibrated')==(None,None)
    with pytest.raises(AttributeError):simulation_profile_for({42:None},'peat_perlite','capacitive_calibrated')
    path=tmp_path/'profiles.json';path.write_text(json.dumps({'mode':'software_only_simulation','threshold_profiles':{'42':good}}))
    loaded=load_simulation_thresholds(path);assert list(loaded)==['42'] and loaded['42']['key']=='42'
    bad=dict(good,target=30);path.write_text(json.dumps({'mode':'software_only_simulation','threshold_profiles':{'42':bad}}))
    with pytest.raises(Rule4SimulationError):load_simulation_thresholds(path)


def test_simulation_unselected_profile_typed_value_still_rejected_before_selection():
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services.rule4_simulation import simulation_irrigation_decision
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());profiles={'selected':{'media':'soil','method':'x'},42:{'media':'other','method':'x','start':evidence}}
    with pytest.raises(EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='x',simulation_profiles=profiles)
    assert exc.value.path=='simulation_profiles[42].start' and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.sim_profile_start'


def simulation_decision(profiles):
    from datetime import datetime,timezone
    from rules.common import Reading
    from services.rule4_simulation import simulation_irrigation_decision
    now=datetime(2026,11,23,12,tzinfo=timezone.utc)
    return simulation_irrigation_decision('tomato','vegetative','peat_perlite',
        Reading(value=30,unit='%VWC',timestamp=now,method='capacitive_calibrated'),
        Reading(value=80,unit='%',timestamp=now),
        {'dose_ml':150,'wait_s':300,'max_cycle_ml':300,'max_daily_ml':500,'max_run_s':600,'flow_ml_per_min':20},
        {'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False},
        method='capacitive_calibrated',now=now,tank_unit='%',simulation_profiles=profiles)


def simulation_entry():
    return {'media':'peat_perlite','method':'capacitive_calibrated','unit':'%VWC','start':35,'target':45,'stop':50,'key':'declared','source':'fixture'}


@pytest.mark.parametrize('key',KEY_CASES)
def test_simulation_direct_scalar_selector_keeps_original_key(key):
    result=simulation_decision({key:simulation_entry()})
    assert result.status=='needs_adjustment' and result.details['threshold_profile_id'] is key
    assert result.details['simulation_threshold_profile_id']=='declared'
    assert result.details['simulation_source']=='fixture' and result.details['pump_on'] is False


@pytest.mark.parametrize('mutation',['unit','start_missing','stop_missing','bad_order','no_match','duplicate'])
def test_simulation_direct_invalid_and_ambiguous_thresholds(mutation):
    entry=simulation_entry()
    if mutation=='unit':entry['unit']='bad'
    if mutation=='start_missing':del entry['start']
    if mutation=='stop_missing':del entry['stop']
    if mutation=='bad_order':entry['target']=entry['start']
    if mutation=='no_match':entry['method']='unmatched'
    profiles={42:entry}
    if mutation=='duplicate':profiles['42']=copy.deepcopy(entry)
    result=simulation_decision(profiles)
    assert result.status=='insufficient_data' and result.details['pump_on'] is False
    if mutation in ('no_match','duplicate'):assert 'simulation_threshold' in result.missing
    if mutation=='unit':assert 'threshold_unit' in result.missing


def test_simulation_direct_target_fallback_and_unselected_invalid_profile():
    entry=simulation_entry();del entry['target']
    unselected={'media':'coco','method':'other','start':'invalid'}
    result=simulation_decision({42:entry,'unused':unselected})
    assert result.status=='needs_adjustment' and result.details['thresholds_pct_vwc']['target']==entry['stop']
    assert result.details['pump_on'] is False


def test_simulation_unsupported_nested_values_and_competing_binding(monkeypatch):
    from preprocessing import feature_compatibility as c
    from services.rule4_simulation import simulation_irrigation_decision
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    evidence=source_result(sample());profiles={42:{'start':[evidence]}}
    with pytest.raises(c.EvidenceNotEligible) as exc:
        simulation_irrigation_decision('tomato','vegetative','soil',None,None,{}, {},method='x',simulation_profiles=profiles)
    assert exc.value.path=='simulation_profiles[42].start[0]' and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='rule4_simulation.unmapped_input'
    profiles={42:{'start':evidence}};path='simulation_profiles[42].start'
    matrix=copy.deepcopy(c._feature_matrix())
    matrix['path_aliases'].append({'consumer':'rule4_simulation','pattern':r'^simulation_profiles\[42\]\.start$', 'feature':'rule4.water_level'})
    monkeypatch.setattr(c,'_feature_matrix',lambda:matrix)
    with pytest.raises(ValueError,match='ambiguous compatibility'):
        c._consumer_feature('rule4_simulation',path,profile=profiles,segments=(42,'start'))


def vent_profile(stage='vegetative', modern_env=False, modern_air=False):
    air={stage:{'day':{'t':[20,30],'rh':[40,70]}, 'night':{'t':[18,25],'rh':[45,75]}}}
    env={'environmental_requirements':{'air':air}} if modern_air else {'air':air}
    crop={'environments':{'greenhouse':env}} if modern_env else {'greenhouse':env}
    return {'crops':{'tomato':crop}}


def vent_segments(stage, modern_env=False, modern_air=False, period='day', metric='t'):
    return ('crops','tomato') + (('environments','greenhouse') if modern_env else ('greenhouse',)) + (('environmental_requirements','air') if modern_air else ('air',)) + (stage,period,metric,0)


def vent_context(stage='vegetative', hour=12):
    from datetime import datetime,timezone
    return {'crop':'tomato','stage':stage,'environment':'greenhouse','local_dt':datetime(2026,1,1,hour,tzinfo=timezone.utc)}


@pytest.mark.parametrize('stage',('vegetative','', 'flower.day[0]', 1,False,None,1.5,('flower','day')))
@pytest.mark.parametrize('modern_env,modern_air',[(False,False),(False,True),(True,False),(True,True)])
def test_vent_actual_layout_stage_identity_and_context(stage,modern_env,modern_air):
    from services.vent_controller import _validate_crop_stage,_profile_targets_for_daypart,evaluate_vent_decision
    from preprocessing.feature_compatibility import _resolve_dynamic_profile,EvidenceNotEligible
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    p=vent_profile(stage,modern_env,modern_air);ctx=vent_context(stage);seg=vent_segments(stage,modern_env,modern_air)
    eligible,error=_validate_crop_stage(p,'tomato',stage,'greenhouse')
    assert error is None and _profile_targets_for_daypart(eligible['stage_air'],ctx['local_dt'])['t']==[20.,30.]
    assert _resolve_dynamic_profile(p,seg,boundary='ventilation',profile_context=ctx)=={'status':'mapped','feature':'rule2.profile_air_threshold'}
    e=source_result(sample());target=p
    for part in seg[:-1]:target=target[part]
    target[seg[-1]]=e
    with pytest.raises(EvidenceNotEligible) as exc:
        evaluate_vent_decision(**ctx,air_t=None,air_rh=None,profile_data=p)
    assert exc.value.decision.evidence is e and exc.value.decision.consumer_feature=='rule2.profile_air_threshold'
    assert 'profile_context_unassessed_typed_evidence' in exc.value.decision.reasons
    assert not exc.value.decision.actuator_authorized


def test_vent_rejects_rule2_only_fields_without_inheriting_feature():
    from preprocessing.feature_compatibility import _resolve_dynamic_profile,EvidenceNotEligible
    from services.vent_controller import evaluate_vent_decision
    from iot.sensor_math_reference import source_result
    from test_f02_b3_2_feature_compatibility import sample
    p=vent_profile(modern_env=True,modern_air=True);env=p['crops']['tomato']['environments']['greenhouse']
    e=source_result(sample());env['measurements']={'ph':{'min':e}}
    seg=('crops','tomato','environments','greenhouse','measurements','ph','min')
    assert _resolve_dynamic_profile(p,seg,boundary='ventilation',profile_context=vent_context())['status']=='unmapped'
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**vent_context(),air_t=None,air_rh=None,profile_data=p)
    assert exc.value.decision.evidence is e and exc.value.decision.consumer_feature=='ventilation.unmapped_input'
    assert 'profile_context_unmapped' in exc.value.decision.reasons


def test_vent_legacy_and_modern_precedence_is_selection_not_ambiguity():
    from preprocessing.feature_compatibility import _resolve_dynamic_profile
    from services.vent_controller import _validate_crop_stage,_profile_targets_for_daypart
    p=vent_profile();crop=p['crops']['tomato'];legacy=crop['greenhouse']
    modern=vent_profile(modern_env=True,modern_air=True)['crops']['tomato']['environments']['greenhouse']
    modern['air']={'vegetative':{'day':{'t':[1,2],'rh':[3,4]}}}
    crop['environments']={'greenhouse':modern};ctx=vent_context()
    selection,error=_validate_crop_stage(p,'tomato','vegetative','greenhouse')
    assert error is None and selection['env_def'] is modern
    assert _profile_targets_for_daypart(selection['stage_air'],ctx['local_dt'])['t']==[20,30]
    for seg in (vent_segments('vegetative',False,False),vent_segments('vegetative',True,False)):
        assert _resolve_dynamic_profile(p,seg,boundary='ventilation',profile_context=ctx)['status']=='not_selected'
    assert _resolve_dynamic_profile(p,vent_segments('vegetative',True,True),boundary='ventilation',profile_context=ctx)['status']=='mapped'
    crop['environments']['greenhouse']=None
    assert _validate_crop_stage(p,'tomato','vegetative','greenhouse')[0]['env_def'] is legacy
    assert _resolve_dynamic_profile(p,vent_segments('vegetative',False,False),boundary='ventilation',profile_context=ctx)['status']=='mapped'


@pytest.mark.parametrize('mutation',['missing_crop','disabled','missing_stage','bad_target','bad_settings','missing_clock'])
def test_vent_local_profile_context_does_not_claim_invalid_or_unassessed_is_valid(mutation):
    from preprocessing.feature_compatibility import _resolve_dynamic_profile
    p=vent_profile();ctx=vent_context();seg=vent_segments('vegetative')
    if mutation=='missing_crop':ctx['crop']='cucumber'
    if mutation=='disabled':p['crops']['tomato']['metadata']={'enabled':False}
    if mutation=='missing_stage':ctx['stage']='other'
    if mutation=='bad_target':p['crops']['tomato']['greenhouse']['air']['vegetative']['day']['rh']=[-1,80]
    if mutation=='bad_settings':p['settings']={'rule3':{'min_cooling_delta_c':-1}}
    if mutation=='missing_clock':ctx['local_dt']=None
    resolved=_resolve_dynamic_profile(p,seg,boundary='ventilation',profile_context=ctx)
    assert resolved['status']==('context_unassessed' if mutation=='missing_clock' else 'invalid_profile')


def test_vent_profile_file_is_separate_rule3_input_and_never_local_fallback(tmp_path):
    from pathlib import Path
    from test_m3_e_vent_controller import _decide
    base=json.loads(Path('config/profiles_dynamic_draft.json').read_text())
    other=copy.deepcopy(base)
    other['crops']['tomato']['environments']['greenhouse']['environmental_requirements']['air']['vegetative']['day']['t']=[20,30]
    file=tmp_path/'rule3.json';file.write_text(json.dumps(other))
    conflict=_decide(profile_data=base,profile_file=file)
    assert conflict['status']=='blocked' and 'rule3_targets_inconsistent' in conflict['missing']
    assert conflict['rule3_assessment']=='frozen_registry_rule3' and conflict['safe_to_move'] is False
    consistent=_decide(profile_data=other,profile_file=file)
    assert consistent['rule3_assessment']=='frozen_registry_rule3' and 'rule3_targets_inconsistent' not in consistent['missing']
    absent=_decide(profile_data=other,profile_file=tmp_path/'missing.json')
    assert absent['status']=='blocked' and 'rule3_assessment' in absent['missing'] and absent['safe_to_move'] is False


def test_vent_dynamic_competing_feature_is_genuine_ambiguity(monkeypatch):
    from preprocessing import feature_compatibility as c
    p=vent_profile();seg=vent_segments('vegetative');ctx=vent_context()
    matrix=copy.deepcopy(c._feature_matrix())
    entry=next(x for x in matrix['dynamic_profile_grammar'] if x['boundary']=='ventilation' and x['segments']==['crops','$crop','greenhouse','air','$vent_stage','day','t','$index'])
    matrix['dynamic_profile_grammar'].append({**entry,'feature':'s3.vent_profile_rule3'})
    monkeypatch.setattr(c,'_feature_matrix',lambda:matrix)
    assert c._resolve_dynamic_profile(p,seg,boundary='ventilation',profile_context=ctx)['status']=='ambiguous'
    with pytest.raises(ValueError,match='ambiguous compatibility'):
        c._consumer_feature('ventilation','profile_data.crops.tomato.greenhouse.air.vegetative.day.t[0]',profile=p,segments=seg)


def test_strict_audit_executes_both_bounded_proofs_but_does_not_claim_completion():
    from pathlib import Path
    import runpy
    audit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))
    assert audit['PROOF_TESTS']==('tests/test_f02_b3_2_s3_r6.py','tests/test_f02_b3_2_s3_r7.py')
    assert len(audit['UNESTABLISHED'])==4
    assert not audit['completion_status']([],0,audit['UNESTABLISHED'])
    assert not audit['completion_status']([],1,())
    assert not audit['completion_status'](['bad'],0,())
