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
