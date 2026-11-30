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
