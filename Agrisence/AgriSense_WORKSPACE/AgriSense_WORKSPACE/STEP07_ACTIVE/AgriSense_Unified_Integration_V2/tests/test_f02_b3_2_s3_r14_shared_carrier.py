"""Actual Rule4 simulation shared-container traversal regression."""
import pytest
from iot.sensor_math_reference import Quantity
from rules.common import Result
from preprocessing.feature_compatibility import EvidenceNotEligible
from test_f02_b3_2_s3_r11_simulation import decide


def test_shared_result_cannot_hide_evidence_from_profile_provenance():
    e=Quantity('soil_vwc',30,'%VWC','decoded','synthetic')
    shared=Result('r',e)
    profile={'media':'peat_perlite','method':'capacitive_calibrated','unit':'%VWC','start':35,'target':45,'stop':50,'key':'declared','source':shared}
    # Water guard is never reached because the moisture is missing. The outer
    # simulation guard must nevertheless assess both path-dependent Result rules.
    with pytest.raises(EvidenceNotEligible) as exc:
        decide(moisture=None,water_source={'type':'network','network':{'source':shared}},simulation_profiles={42:profile})
    assert exc.value.path=='simulation_profiles[42].source.status'
    assert exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('result_field',['rule','status','reasons','missing','references','data_sources'])
def test_shared_result_profile_metadata_checks_each_evidence_class(kind,result_field):
    from test_f02_b3_2_s2_r1 import all_wrappers
    e=all_wrappers()[kind];shared=Result('r','ok');setattr(shared,result_field,e)
    profile={'media':'peat_perlite','method':'capacitive_calibrated','unit':'%VWC','start':35,'target':45,'stop':50,'key':'declared','source':shared}
    with pytest.raises(EvidenceNotEligible) as exc:
        decide(moisture=None,water_source={'type':'network','network':{'source':shared}},simulation_profiles={42:profile})
    assert exc.value.path==f'simulation_profiles[42].source.{result_field}'
    assert exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized


def test_shared_profile_carrier_fix_omission_is_detected(monkeypatch):
    import inspect
    from preprocessing import feature_compatibility as c
    source=inspect.getsource(c.guard_consumer_evidence)
    old="""            visit_key = ((identity, path == 'simulation_profiles' or
                          path.startswith('simulation_profiles.') or
                          path.startswith('simulation_profiles['))
                         if consumer == 'rule4_simulation' else identity)
"""
    assert old in source
    namespace=dict(c.__dict__);exec(compile(source.replace(old,'            visit_key = identity\n',1),'<omit-context-sensitive-visitation>','exec'),namespace)
    monkeypatch.setattr(c,'guard_consumer_evidence',namespace['guard_consumer_evidence'])
    e=Quantity('soil_vwc',30,'%VWC','decoded','synthetic');shared=Result('r',e)
    profile={'media':'peat_perlite','method':'capacitive_calibrated','unit':'%VWC','start':35,'target':45,'stop':50,'key':'declared','source':shared}
    out=decide(moisture=None,water_source={'type':'network','network':{'source':shared}},simulation_profiles={42:profile})
    assert out.details['decision']=='blocked_sensor' and out.details['simulation_source'] is shared and shared.status is e
    assert out.details['pump_on'] is False


def test_cyclic_irrelevant_container_is_handled_without_recursion():
    profile={'media':'peat_perlite','method':'capacitive_calibrated','unit':'%VWC','start':35,'target':45,'stop':50,'key':'declared','source':'fixture'}
    loop={};loop['self']=loop;profile['unused']=loop
    r=decide(simulation_profiles={42:profile})
    assert r.details['decision']=='irrigate_recommended' and r.details['pump_on'] is False
