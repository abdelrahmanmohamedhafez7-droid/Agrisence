"""R10 simulation profile-provenance defect reproduction and regression."""
import pytest


@pytest.mark.parametrize('profile_field',['source','key'])
@pytest.mark.parametrize('result_field',['rule','status','reasons','missing','references','details','data_sources'])
def test_simulation_provenance_result_typed_evidence_rejected(profile_field,result_field):
    from rules.common import Result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    e=all_wrappers()['MeasurementResult'];r=Result('rule','ok');setattr(r,result_field,e)
    entry=simulation_entry();entry[profile_field]=r
    with pytest.raises(EvidenceNotEligible) as exc:simulation_decision({42:entry})
    assert exc.value.path==f'simulation_profiles[42].{profile_field}.{result_field}'
    assert exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized
    assert exc.value.decision.consumer_feature=='rule4_simulation.unmapped_input'


@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
def test_simulation_provenance_result_status_all_evidence_classes(kind):
    from rules.common import Result
    from preprocessing.feature_compatibility import EvidenceNotEligible
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    e=all_wrappers()[kind];entry=simulation_entry();entry['source']=Result('rule',e)
    with pytest.raises(EvidenceNotEligible) as exc:simulation_decision({42:entry})
    assert exc.value.path=='simulation_profiles[42].source.status' and exc.value.decision.evidence is e
    assert not exc.value.decision.actuator_authorized


def test_simulation_profile_status_guard_omission_mutation_detected(monkeypatch):
    import inspect
    from rules.common import Result
    from preprocessing import feature_compatibility as c
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r7 import simulation_decision,simulation_entry
    source=inspect.getsource(c.guard_consumer_evidence)
    old="                elif consumer == 'rule4_simulation' and (path == 'simulation_profiles' or path.startswith('simulation_profiles.') or path.startswith('simulation_profiles[')):\n                    # Profile values can be returned in simulation provenance;\n                    # do not let nested typed evidence bypass the guard there.\n                    pending.append((path + '.status', value.status, parts + ('status',)))\n"
    assert old in source
    namespace=dict(c.__dict__);exec(compile(source.replace(old,'',1),'<intentional profile status omission>','exec'),namespace)
    monkeypatch.setattr(c,'guard_consumer_evidence',namespace['guard_consumer_evidence'])
    entry=simulation_entry();entry['source']=Result('rule',all_wrappers()['MeasurementResult'])
    with pytest.raises(pytest.fail.Exception):
        with pytest.raises(c.EvidenceNotEligible):simulation_decision({42:entry})
