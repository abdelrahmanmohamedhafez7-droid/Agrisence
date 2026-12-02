"""Independent R8 finite acceptance probes; no device or execution authority."""
from __future__ import annotations
import copy
import json
from datetime import timedelta
import pytest

# Derived independently from selector, decision body, approval block and loader.
PROFILE_FIELDS = ('media','method','unit','start','target','stop','key','source')


def test_simulation_grammar_bidirectional_independent_of_generated_vocabulary(monkeypatch):
    from preprocessing import feature_compatibility as c
    from test_f02_b3_2_s3_r6 import check_simulation_profile_metadata_oracle
    matrix=copy.deepcopy(c._feature_matrix())
    assert check_simulation_profile_metadata_oracle(matrix)
    profile={42:{field:0 for field in PROFILE_FIELDS}};profile[42]['unconsumed']=0
    assert tuple(matrix['s3_simulation_profile_fields'])==PROFILE_FIELDS
    for field in PROFILE_FIELDS:
        path=f'simulation_profiles[42].{field}'
        assert c._consumer_feature('rule4_simulation',path,profile=profile,segments=(42,field))=='s3.sim_profile_'+field
    assert c._consumer_feature('rule4_simulation','simulation_profiles[42].unconsumed',profile=profile,segments=(42,'unconsumed'))=='rule4_simulation.unmapped_input'
    assert c._consumer_feature('rule4_simulation','simulation_profiles[42].start.x',profile=profile,segments=(42,'start','x'))=='rule4_simulation.unmapped_input'
    assert c._consumer_feature('rule4_simulation','simulation_profiles[43].start',profile=profile,segments=(43,'start'))=='rule4_simulation.unmapped_input'
    for mutation in ('missing','extra','wrong_binding'):
        changed=copy.deepcopy(matrix)
        if mutation=='missing':changed['s3_simulation_profile_fields'].remove('start')
        if mutation=='extra':changed['s3_simulation_profile_fields'].append('unconsumed')
        if mutation=='wrong_binding':changed['contracts']['s3.sim_profile_start']['unit']='mL'
        with pytest.raises((AssertionError,KeyError)):check_simulation_profile_metadata_oracle(changed)

    # Direct simulation accepts real dictionary tuple keys. A standard-library
    # reproduction showed JSON default=repr aliases (b'x',) with ("b'x'",);
    # check the fixed display at the actual guard boundary for both identities.
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services.rule4_simulation import simulation_irrigation_decision
    from test_f02_b3_2_s2_r1 import all_wrappers
    bytes_key=(b'x',);repr_string_key=("b'x'",)
    assert len({bytes_key:1,repr_string_key:2})==2
    bytes_path=c._path_child('simulation_profiles',bytes_key)
    string_path=c._path_child('simulation_profiles',repr_string_key)
    assert bytes_path != string_path
    assert c._path_child('simulation_profiles',('a','b'))=='simulation_profiles[["a", "b"]]'
    for key,expected_path in ((bytes_key,bytes_path),(repr_string_key,string_path)):
        evidence=all_wrappers()['MeasurementResult']
        with pytest.raises(EvidenceNotEligible) as exc:
            simulation_irrigation_decision(
                'tomato','vegetative','soil',None,None,{}, {},
                method='capacitive_calibrated',simulation_profiles={key:{'start':evidence}})
        assert exc.value.path==c._path_child(expected_path,'start')
        assert exc.value.decision.evidence is evidence
        assert exc.value.decision.consumer_feature=='s3.sim_profile_start'
        assert not exc.value.decision.actuator_authorized

    # A second default=repr collision occurs when a JSON-encoded tuple
    # contains complex: (1+2j,) and ('(1+2j)',) otherwise share a path.
    complex_key=(1+2j,);complex_repr_string_key=('(1+2j)',)
    assert len({complex_key:1,complex_repr_string_key:2})==2
    complex_path=c._path_child('simulation_profiles',complex_key)
    complex_string_path=c._path_child('simulation_profiles',complex_repr_string_key)
    assert complex_path != complex_string_path
    for key,expected_path in ((complex_key,complex_path),
                              (complex_repr_string_key,complex_string_path)):
        evidence=all_wrappers()['MeasurementResult']
        with pytest.raises(EvidenceNotEligible) as exc:
            simulation_irrigation_decision(
                'tomato','vegetative','soil',None,None,{}, {},
                method='capacitive_calibrated',simulation_profiles={key:{'start':evidence}})
        assert exc.value.path==c._path_child(expected_path,'start')
        assert exc.value.decision.evidence is evidence
        assert exc.value.decision.consumer_feature=='s3.sim_profile_start'
        assert not exc.value.decision.actuator_authorized

    # Exercise representative direct-dict key classes at the public guard,
    # separately: Python dict keys are hashable and equality-based, not limited
    # to the JSON loader's string IDs. The structured segments retain the key.
    for key in (0,42,False,None,1.5,('a','b'),'','42','id.with[brackets]'):
        candidate={key:{'start':evidence}}
        key_path=c._path_child(c._path_child('simulation_profiles',key),'start')
        assert c._consumer_feature('rule4_simulation',key_path,profile=candidate,
                                   segments=(key,'start'))=='s3.sim_profile_start'
        with pytest.raises(EvidenceNotEligible) as exc:
            simulation_irrigation_decision(
                'tomato','vegetative','soil',None,None,{}, {},
                method='capacitive_calibrated',simulation_profiles=candidate)
        assert exc.value.path==key_path and exc.value.decision.evidence is evidence
        assert exc.value.decision.consumer_feature=='s3.sim_profile_start'
        assert not exc.value.decision.actuator_authorized

    conflict=copy.deepcopy(matrix)
    conflict['path_aliases'].append({'consumer':'rule4_simulation','pattern':r'^simulation_profiles\[42\]\.start$', 'feature':'rule4.water_level'})
    monkeypatch.setattr(c,'_feature_matrix',lambda:conflict)
    with pytest.raises(ValueError,match='ambiguous compatibility'):
        c._consumer_feature('rule4_simulation','simulation_profiles[42].start',profile=profile,segments=(42,'start'))


@pytest.mark.parametrize('profiles',[None,{},[],1,'bad'])
def test_simulation_direct_invalid_root_container(profiles):
    from services.rule4_simulation import Rule4SimulationError
    from test_f02_b3_2_s3_r7 import simulation_decision
    with pytest.raises(Rule4SimulationError,match='explicit simulation_profiles'):simulation_decision(profiles)


@pytest.mark.parametrize('entry',[None,1,'bad',[],True])
def test_simulation_direct_malformed_entry_is_programming_error_not_valid_profile(entry):
    from test_f02_b3_2_s3_r7 import simulation_decision
    with pytest.raises(AttributeError):simulation_decision({42:entry})


@pytest.mark.parametrize('field,value',[(field,value) for field in ('start','target','stop') for value in (None,True,'40',float('nan'),float('inf'),-1,101)])
def test_simulation_direct_threshold_invalid_types_and_ranges(field,value):
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    entry=simulation_entry();entry[field]=value
    out=simulation_decision({42:entry})
    assert out.status=='insufficient_data' and out.details['pump_on'] is False
    assert out.details['simulated'] is True and out.details['approval_status']=='provisional_unverified_not_for_production'


@pytest.mark.parametrize('field',('media','method'))
def test_simulation_selector_missing_match_fields(field):
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    entry=simulation_entry();del entry[field];out=simulation_decision({42:entry})
    assert out.status=='insufficient_data' and 'simulation_threshold' in out.missing and out.details['pump_on'] is False


def test_simulation_approval_first_matching_profile_is_diagnostic_not_selection():
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    first=simulation_entry();second=dict(first,key='second',source='another')
    out=simulation_decision({42:first,'42':second})
    assert out.status=='insufficient_data' and 'simulation_threshold' in out.missing
    assert 'threshold_profile_id' not in out.details
    assert out.details['simulation_threshold_profile_id']=='declared' and out.details['simulation_source']=='fixture'
    assert out.details['pump_on'] is False
    del first['key'];del first['source'];out=simulation_decision({42:first})
    assert out.details['simulation_threshold_profile_id'] is None and out.details['simulation_source'] is None


@pytest.mark.parametrize('case',('root','mode','verified_root','profiles','entry','disabled_reason','media','method','unit','verified','start_bool','target_missing','equal_target_stop','source'))
def test_simulation_loader_invalid_contract_classes(tmp_path,case):
    from services.rule4_simulation import load_simulation_thresholds,Rule4SimulationError
    from test_f02_b3_2_s3_r7 import simulation_entry
    entry=simulation_entry();config={'mode':'software_only_simulation','threshold_profiles':{'42':entry}}
    if case=='root':config=[]
    elif case=='mode':config['mode']='physical'
    elif case=='verified_root':config['verified']=True
    elif case=='profiles':config['threshold_profiles']={}
    elif case=='entry':config['threshold_profiles']['42']=None
    elif case=='disabled_reason':entry.update(enabled=False)
    elif case=='media':del entry['media']
    elif case=='method':del entry['method']
    elif case=='unit':entry['unit']='kPa'
    elif case=='verified':entry['status']='verified'
    elif case=='start_bool':entry['start']=True
    elif case=='target_missing':del entry['target']
    elif case=='equal_target_stop':entry['target']=entry['stop']
    elif case=='source':del entry['source']
    path=tmp_path/'profiles.json';path.write_text(json.dumps(config))
    with pytest.raises(Rule4SimulationError):load_simulation_thresholds(path)


def test_simulation_loader_media_alias_disabled_entry_and_normalization(tmp_path):
    from services.rule4_simulation import load_simulation_thresholds, simulation_profile_for
    from test_f02_b3_2_s3_r7 import simulation_entry
    e=simulation_entry();del e['media'];e['media_id']=' peat_perlite ';e['method']=' capacitive_calibrated ';e['source']=' fixture '
    path=tmp_path/'profiles.json';path.write_text(json.dumps({'mode':'software_only_simulation','threshold_profiles':{'enabled':e,'off':{'enabled':False,'disabled_reason':'not enabled'}}}))
    out=load_simulation_thresholds(path);assert list(out)==['enabled']
    assert out['enabled']['media']=='peat_perlite' and out['enabled']['method']=='capacitive_calibrated' and out['enabled']['source']=='fixture'
    assert out['enabled']['verified'] is False and out['enabled']['status']=='provisional_unverified'
    assert simulation_profile_for(out,'peat_perlite','capacitive_calibrated')[0]=='enabled'


@pytest.mark.parametrize('carrier',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('selected',[True,False])
def test_simulation_dynamic_profile_supported_evidence_types(carrier,selected):
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    from preprocessing.feature_compatibility import EvidenceNotEligible
    evidence=all_wrappers()[carrier];entry=simulation_entry()
    if selected:entry['start']=evidence; profiles={42:entry};path='simulation_profiles[42].start'
    else:profiles={42:entry,'unselected':{'media':'other','method':'other','start':evidence}};path='simulation_profiles.unselected.start'
    with pytest.raises(EvidenceNotEligible) as exc:simulation_decision(profiles)
    assert exc.value.path==path and exc.value.decision.evidence is evidence
    assert exc.value.decision.consumer_feature=='s3.sim_profile_start' and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('carrier',['Reading','Result','list','tuple','dict'])
def test_simulation_nested_carrier_remains_unmapped_and_identity_retained(carrier):
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from rules.common import Reading,Result
    e=all_wrappers()['MeasurementResult'];entry=simulation_entry()
    containers={'Reading':Reading(e,'%VWC'),'Result':Result('fixture','ok',details={'x':e}),'list':[e],'tuple':(e,),'dict':{'x':e}}
    entry['start']=containers[carrier]
    with pytest.raises(EvidenceNotEligible) as exc:simulation_decision({42:entry})
    assert exc.value.decision.evidence is e and exc.value.decision.consumer_feature=='rule4_simulation.unmapped_input'
    assert not exc.value.decision.actuator_authorized


def test_simulation_direct_finite_bounds_and_ignored_claims():
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    for start,target,stop in ((0,1,100),(0,100,100),(35,50,50)):
        entry=simulation_entry();entry.update(start=start,target=target,stop=stop,enabled=False,verified=True,status='verified',unconsumed='ignored')
        out=simulation_decision({42:entry})
        assert out.status in ('needs_adjustment','suitable_per_available')
        assert out.details['thresholds_pct_vwc']=={'start':start,'target':target,'stop':stop}
        assert out.details['approval_status']=='provisional_unverified_not_for_production' and out.details['pump_on'] is False


@pytest.mark.parametrize('metric,bad',[(m,x) for m in ('t','rh') for x in (None,[],[1],[1,2,3],(1,2),['bad',2],[2,1],[1,1],[1,float('nan')],[1,float('inf')])]+[('rh',[-1,10]),('rh',[10,101])])
def test_vent_target_actual_pair_validation_and_context(metric,bad):
    from test_f02_b3_2_s3_r7 import vent_profile,vent_context,vent_segments
    from services.vent_controller import _validate_crop_stage,_profile_targets_for_daypart
    from preprocessing.feature_compatibility import _resolve_dynamic_profile
    p=vent_profile();p['crops']['tomato']['greenhouse']['air']['vegetative']['day'][metric]=bad
    ctx=vent_context();sel,error=_validate_crop_stage(p,'tomato','vegetative','greenhouse')
    assert error is None and _profile_targets_for_daypart(sel['stage_air'],ctx['local_dt']) is None
    seg=vent_segments('vegetative')[:-2]+(metric,)
    assert _resolve_dynamic_profile(p,seg,boundary='ventilation',profile_context=ctx)['status']=='invalid_profile'


@pytest.mark.parametrize('hour,part',[(5,'night'),(6,'day'),(17,'day'),(18,'night')])
def test_vent_daypart_actual_boundary_and_unselected_diagnostic(hour,part):
    from test_f02_b3_2_s3_r7 import vent_profile,vent_context,vent_segments
    from services.vent_controller import _validate_crop_stage,_profile_targets_for_daypart
    from preprocessing.feature_compatibility import _resolve_dynamic_profile
    p=vent_profile();ctx=vent_context(hour=hour);selected,_=_validate_crop_stage(p,'tomato','vegetative','greenhouse')
    assert _profile_targets_for_daypart(selected['stage_air'],ctx['local_dt'])['daypart']==part
    other='night' if part=='day' else 'day'
    assert _resolve_dynamic_profile(p,vent_segments('vegetative',period=part),boundary='ventilation',profile_context=ctx)['status']=='mapped'
    assert _resolve_dynamic_profile(p,vent_segments('vegetative',period=other),boundary='ventilation',profile_context=ctx)['status']=='not_selected'


def test_vent_index_context_and_unknown_paths_remain_fail_closed():
    from test_f02_b3_2_s3_r7 import vent_profile,vent_context,vent_segments
    from preprocessing.feature_compatibility import _resolve_dynamic_profile
    p=vent_profile();ctx=vent_context();base=vent_segments('vegetative')[:-1]
    for index in (0,1):assert _resolve_dynamic_profile(p,base+(index,),boundary='ventilation',profile_context=ctx)['status']=='mapped'
    assert _resolve_dynamic_profile(p,base+(2,),boundary='ventilation',profile_context=ctx)['status']=='missing_context'
    for index in (-1,True,'0'):
        assert _resolve_dynamic_profile(p,base+(index,),boundary='ventilation',profile_context=ctx)['status']=='unmapped'
    assert _resolve_dynamic_profile(p,base+('arbitrary',),boundary='ventilation',profile_context=ctx)['status']=='unmapped'


def test_vent_environment_and_air_fallback_only_for_none_not_invalid():
    from test_f02_b3_2_s3_r7 import vent_profile
    from services.vent_controller import _validate_crop_stage
    p=vent_profile();crop=p['crops']['tomato'];legacy=crop['greenhouse']
    for invalid in ({},[],False,'bad'):
        crop['environments']={'greenhouse':invalid}
        try:resolved,error=_validate_crop_stage(p,'tomato','vegetative','greenhouse')
        except (AttributeError,TypeError):continue
        assert resolved is None and error
    crop['environments']={'greenhouse':None};assert _validate_crop_stage(p,'tomato','vegetative','greenhouse')[0]['env_def'] is legacy
    crop['environments']={'greenhouse':{'air':legacy['air'],'environmental_requirements':{'air':{}}}}
    resolved,error=_validate_crop_stage(p,'tomato','vegetative','greenhouse');assert resolved is None and error
    crop['environments']['greenhouse']['environmental_requirements']['air']=None
    assert _validate_crop_stage(p,'tomato','vegetative','greenhouse')[0]['air_profile'] is legacy['air']


def test_vent_profile_aggregate_grammar_has_no_extra_or_conflicting_entries():
    from preprocessing.feature_compatibility import _feature_matrix
    from test_f02_b3_2_s3_r6 import (check_vent_profile_settings_oracle,check_vent_target_grammar_oracle,
        check_vent_profile_containers_oracle,vent_profile_settings_expected,vent_target_grammar_expected,vent_profile_containers_expected)
    matrix=_feature_matrix();assert check_vent_profile_settings_oracle(matrix)
    assert check_vent_target_grammar_oracle(matrix) and check_vent_profile_containers_oracle(matrix)
    expected=set(vent_profile_settings_expected())|set(vent_target_grammar_expected())|set(vent_profile_containers_expected())
    actual=[tuple(x['segments']) for x in matrix['dynamic_profile_grammar'] if x['boundary']=='ventilation']
    assert len(actual)==len(set(actual))==len(expected) and set(actual)==expected
    for mutation in ('missing','extra','duplicate','binding'):
        changed=copy.deepcopy(matrix);entries=changed['dynamic_profile_grammar']
        row=next(x for x in entries if x['boundary']=='ventilation' and x['segments']==['crops','$crop','greenhouse','air','$vent_stage','day','t','$index'])
        if mutation=='missing':entries.remove(row)
        if mutation=='extra':entries.append({**row,'segments':['crops','$crop','unknown']})
        if mutation=='duplicate':entries.append(copy.deepcopy(row))
        if mutation=='binding':row['feature']='s3.vent_profile_rule3'
        with pytest.raises(AssertionError):
            if mutation=='extra':
                actual2=[tuple(x['segments']) for x in entries if x['boundary']=='ventilation'];assert set(actual2)==expected
            else:check_vent_target_grammar_oracle(changed)


@pytest.mark.parametrize('carrier',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('period',['day','night'])
def test_vent_target_selected_and_unselected_evidence_types(carrier,period):
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r7 import vent_profile,vent_context
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from services.vent_controller import evaluate_vent_decision
    evidence=all_wrappers()[carrier];p=vent_profile()
    p['crops']['tomato']['greenhouse']['air']['vegetative'][period]['t'][0]=evidence
    with pytest.raises(EvidenceNotEligible) as exc:evaluate_vent_decision(**vent_context(),air_t=None,air_rh=None,profile_data=p)
    assert exc.value.decision.evidence is evidence and exc.value.decision.consumer_feature=='rule2.profile_air_threshold'
    assert ('profile_context_unassessed_typed_evidence' if period=='day' else 'profile_context_not_selected') in exc.value.decision.reasons
    assert not exc.value.decision.actuator_authorized


def test_audit_proof_report_rejects_removed_changed_failed_and_skipped(tmp_path):
    import hashlib,runpy
    from pathlib import Path
    audit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))
    report=audit['proof_report'];path=tmp_path/'result.xml'
    manifest={'required':(1,hashlib.sha256(b'test_expected\n').hexdigest())}
    def check(name='test_expected',extra=''):
        path.write_text(f'<testsuites><testsuite><testcase classname="tests.required" name="{name}">{extra}</testcase></testsuite></testsuites>')
        return report(path,manifest)
    assert check()==[]
    assert check('test_removed')
    assert check(extra='<failure/>') and check(extra='<error/>') and check(extra='<skipped/>')
    assert report(tmp_path/'missing.xml',manifest)
    assert report(path,{})


def test_audit_rejects_generic_missing_and_other_invalid_ledger_mutations():
    import runpy
    from pathlib import Path
    from preprocessing.feature_compatibility import _feature_matrix
    audit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))
    m=copy.deepcopy(_feature_matrix());assert not audit['ledger_issues'](m)
    m['s3_contract_coverage'][0]['missing_behavior']='existing consumer handles missing input'
    assert any('generic missing behavior' in x for x in audit['ledger_issues'](m))
    assert not audit['completion_status'](['bad'],0,())


def test_audit_simulation_obligation_requires_all_real_proof_inputs():
    import runpy
    from pathlib import Path
    audit=runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))
    proof=audit['proven_obligations']
    assert proof([],0,[])==('rule4_simulation_non_string_profile_key_disposition','ventilation_modern_and_legacy_dynamic_profile_grammar')
    assert proof(['bad matrix'],0,[])==() and proof([],1,[])==() and proof([],0,['missing/skipped'])==()
    unresolved=tuple(x for x in audit['UNESTABLISHED'] if x not in proof([],0,[]))
    assert len(unresolved)==2 and not audit['completion_status']([],0,unresolved)


def check_seven_historical_alias_bijections(matrix):
    """Check literal row/alias bindings; R1 supplies independent concrete paths.

    Excludes two known shared consumers: greenhouse_request also hosts S1/S2
    diagnostic aliases, and simulation has two legacy positional aliases. Those
    extras need explicit separate role proof, not deletion to force parity.
    """
    from collections import Counter
    consumers=('irrigation','water_source','pump_create','pump_transition','pump_policy','ventilation','vent_lifecycle')
    for consumer in consumers:
        rows=[r for r in matrix['s3_contract_coverage'] if r['consumer']==consumer]
        aliases=[a for a in matrix['path_aliases'] if a['consumer']==consumer]
        expected=Counter((r['path_pattern'],r['feature']) for r in rows)
        actual=Counter((a['pattern'],a['feature']) for a in aliases)
        if consumer=='irrigation':
            # Exact independently sourced workflow object root; historical
            # 65 row bindings remain intact, not silently widened to children.
            extra=(r'^args\[0\]$', 's3.irrigation_block')
            assert actual[extra]==1
            del actual[extra]
            contract=matrix['contracts'][extra[1]]
            assert contract['category']=='structural_context' and contract['compatibility_role']=='non_measurement'
        assert expected==actual,(consumer,expected-actual,actual-expected)
    return True


def test_seven_consumer_historical_alias_bidirectional_bindings():
    from preprocessing.feature_compatibility import _feature_matrix
    from test_f02_b3_2_s3_r1 import verify_oracle
    verify_oracle()  # independent R1 expected concrete paths in both directions
    assert check_seven_historical_alias_bijections(_feature_matrix())


@pytest.mark.parametrize('mutation',['missing','extra','duplicate','feature'])
def test_seven_consumer_alias_bijection_rejects_mutation(mutation):
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix());a=next(x for x in m['path_aliases'] if x['consumer']=='water_source')
    if mutation=='missing':m['path_aliases'].remove(a)
    if mutation=='extra':m['path_aliases'].append({**a,'pattern':'^invented_path$'})
    if mutation=='duplicate':m['path_aliases'].append(copy.deepcopy(a))
    if mutation=='feature':a['feature']='rule3.air_temperature'
    with pytest.raises(AssertionError):check_seven_historical_alias_bijections(m)


# Behavioral expectations independently reviewed against _validate_crop_stage,
# _profile_targets_for_daypart and _rule3_settings. These describe controller
# behavior, not profile approval and not the separate registered Rule3 file.
VENT_CONTAINER_SEMANTICS = {
 'crops':('crop lookup uses .get on the crops mapping','missing/empty mapping cannot establish a crop; malformed truthy mapping blocks'),
 'crop':('crop entry must support metadata and greenhouse profile lookups','missing/falsey crop is unavailable; malformed truthy entry blocks'),
 'metadata':('metadata.enabled is read when present','missing/falsey metadata permits lookup; malformed truthy metadata blocks'),
 'enabled':('only literal False disables crop in controller eligibility','missing and non-False values do not disable crop; this is not profile approval'),
 'environments':('controller looks up greenhouse and falls back to legacy crop.greenhouse only when missing/None','missing/falsey container permits legacy fallback; malformed truthy container blocks'),
 'greenhouse':('controller requires a greenhouse mapping and can use modern or legacy layout','missing/None modern greenhouse may use legacy fallback; missing or nonmapping resolved greenhouse blocks'),
 'requirements':('controller tries environmental_requirements.air before legacy greenhouse.air','missing/falsey requirements may use legacy air; malformed truthy container blocks'),
 'air':('controller requires the requested stage as an air mapping member','missing/nonmapping air or missing stage blocks eligibility'),
 'stage':('controller requires a mapping for the exact requested stage','missing or nonmapping stage blocks eligibility'),
 'daypart':('selected day/night entry must contain t and rh pairs','missing/nonmapping selected daypart blocks usable targets'),
}


def check_vent_container_and_settings_semantics(matrix):
    from test_f02_b3_2_s3_r6 import _VENT_PROFILE_SETTINGS
    for name,(validation,missing) in VENT_CONTAINER_SEMANTICS.items():
        contract=matrix['contracts']['s3.vent_profile_container_'+name]
        assert (contract['validation'],contract['missing_behavior'])==(validation,missing),name
    for name in ('settings','rule3',*_VENT_PROFILE_SETTINGS):
        c=matrix['contracts']['s3.vent_profile_'+name]
        if name in ('settings','rule3'):
            expected=('controller reads nested settings.rule3 mapping with falsey-container fallback', 'absent or falsey container uses existing defaults; malformed truthy container blocks evaluation')
        else:
            expected=('controller reads four effective numeric settings; each must be finite and nonnegative','absent setting uses existing controller default; invalid effective numeric setting blocks')
        assert (c['validation'],c['missing_behavior'])==expected,name
    return True


def test_vent_container_and_settings_all_semantic_contracts():
    from preprocessing.feature_compatibility import _feature_matrix
    assert check_vent_container_and_settings_semantics(_feature_matrix())


@pytest.mark.parametrize('field',tuple(VENT_CONTAINER_SEMANTICS))
@pytest.mark.parametrize('attribute',('validation','missing_behavior'))
def test_vent_container_semantic_mutations_detected(field,attribute):
    from preprocessing.feature_compatibility import _feature_matrix
    matrix=copy.deepcopy(_feature_matrix());matrix['contracts']['s3.vent_profile_container_'+field][attribute]='incorrect'
    with pytest.raises(AssertionError):check_vent_container_and_settings_semantics(matrix)


@pytest.mark.parametrize('field',('settings','rule3','min_cooling_delta_c','min_humidity_ratio_delta_gkg','rh_vent_max_outside_warmer_c','max_vent_cooling_below_target_c'))
@pytest.mark.parametrize('attribute',('validation','missing_behavior'))
def test_vent_settings_semantic_mutations_detected(field,attribute):
    from preprocessing.feature_compatibility import _feature_matrix
    matrix=copy.deepcopy(_feature_matrix());matrix['contracts']['s3.vent_profile_'+field][attribute]='incorrect'
    with pytest.raises(AssertionError):check_vent_container_and_settings_semantics(matrix)
