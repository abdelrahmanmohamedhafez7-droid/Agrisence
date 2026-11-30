"""Finite Rule4 simulation path and conditional-branch continuation."""
import pytest
from preprocessing.feature_compatibility import EvidenceNotEligible
from test_f02_b3_2_s2_r1 import all_wrappers
from test_f02_b3_2_s3_r11_simulation import decide
from test_f02_b3_2_s3_r13_simulation import REQUIRED, prior, moisture
from test_f02_b3_2_s3_r7 import simulation_entry

DOSE_FIELDS=REQUIRED+('min_response_pct',)
STATE_FIELDS=('daily_used_ml','cycle_used_ml','irrigating','last_dose_time','last_dose_ml','prev_moisture_vwc_pct','cycle_active')
EVIDENCE=('SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral')


@pytest.mark.parametrize('kind',EVIDENCE)
@pytest.mark.parametrize('root,field',[(root,field) for root,fields in (('dose',DOSE_FIELDS),('state',STATE_FIELDS)) for field in fields])
def test_actual_simulation_each_dose_state_field_preserves_typed_identity(kind,root,field):
    e=all_wrappers()[kind]
    with pytest.raises(EvidenceNotEligible) as exc:decide(**{root:{field:e}})
    assert exc.value.path==root+'.'+field
    assert exc.value.decision.consumer_feature=='rule4.'+root+'_'+field
    assert exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('root',['dose','state'])
@pytest.mark.parametrize('carrier',['dict','list','tuple','reading','result_details'])
def test_actual_simulation_dose_and_state_nested_container_equivalence(root,carrier):
    from rules.common import Reading,Result
    e=all_wrappers()['MeasurementResult'];field='dose_ml' if root=='dose' else 'daily_used_ml'
    wrapped={'dict':{'nested':e},'list':[e],'tuple':(e,), 'reading':Reading(e,'unit'), 'result_details':Result('r','ok',details={'nested':e})}[carrier]
    suffix={'dict':'.nested','list':'[0]','tuple':'[0]','reading':'.value','result_details':'.details.nested'}[carrier]
    with pytest.raises(EvidenceNotEligible) as exc:decide(**{root:{field:wrapped}})
    assert exc.value.path==f'{root}.{field}{suffix}' and exc.value.decision.evidence is e
    assert not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('root',['moisture','water_level'])
@pytest.mark.parametrize('field',['value','unit','timestamp','method','quality','source'])
def test_actual_simulation_both_reading_roots_metadata_identity(root,field):
    from rules.common import Reading
    from test_f02_b3_2_s3_r11_simulation import NOW
    e=all_wrappers()['MeasurementResult'];kw={'value':30 if root=='moisture' else 80,'unit':'%VWC' if root=='moisture' else '%','timestamp':NOW,'method':'capacitive_calibrated' if root=='moisture' else None,'quality':'ok','source':'fixture'};kw[field]=e
    with pytest.raises(EvidenceNotEligible) as exc:decide(**{root:Reading(**kw)})
    assert exc.value.path==f'{root}.{field}' and exc.value.decision.evidence is e
    assert not exc.value.decision.actuator_authorized


def test_actual_profile_unique_selection_conflict_missing_unit_and_provenance():
    selected=simulation_entry();selected['source']='selected synthetic';other=simulation_entry();other.update(media='other',source='unselected synthetic')
    good=decide(simulation_profiles={'selected':selected,'other':other})
    assert good.details['decision']=='irrigate_recommended'
    assert good.details['threshold_profile_id']=='selected' and good.details['simulation_source']=='selected synthetic'
    assert good.details['pump_on'] is False and good.details['automatic_actuation'] is False
    dup=simulation_entry();dup['source']='competing';out=decide(simulation_profiles={'selected':selected,'duplicate':dup})
    assert out.details['decision']=='insufficient_data' and 'simulation_threshold' in out.missing
    assert out.details['pump_on'] is False
    no_match=decide(simulation_profiles={'other':other})
    assert no_match.details['decision']=='insufficient_data' and 'simulation_threshold' in no_match.missing
    wrong=dict(selected,unit='kPa');invalid=decide(simulation_profiles={'selected':wrong})
    assert invalid.details['decision']=='insufficient_data' and 'threshold_unit' in invalid.missing


@pytest.mark.parametrize('active,feedback,actual,expected',[
 (True,False,None,'irrigate_recommended'),(True,True,None,'flow_fault'),
 (True,True,150,'irrigate_recommended'),(True,False,135,'irrigate_recommended'),
 (True,False,100,'flow_fault'),(False,False,None,'no_action'),
])
def test_previous_dose_cycle_and_feedback_branch_intersections(active,feedback,actual,expected):
    # At 40 VWC, above start but below target, only an active cycle continues.
    out=decide(state=prior(cycle_active=active),moisture=moisture(),require_flow_feedback=feedback,actual_flow_ml=actual,flow_tolerance_pct=10)
    assert out.details['decision']==expected and out.details['pump_on'] is False
    assert out.details['approval_status']=='provisional_unverified_not_for_production'
