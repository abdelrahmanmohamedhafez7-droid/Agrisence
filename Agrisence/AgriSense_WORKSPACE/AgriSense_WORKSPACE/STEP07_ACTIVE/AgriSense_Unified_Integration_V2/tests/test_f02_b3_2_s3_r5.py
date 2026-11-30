"""S3-R5: managed profile and scope failures joined to accounting boundaries."""
from dataclasses import replace
from datetime import timedelta

import pytest
from test_f02_b3_1_r2a_authority import synthetic_registry_clock


@pytest.mark.parametrize('failure', ['policy_pin', 'source_binding', 'farm_scope'])
def test_rejected_managed_binding_never_becomes_irrigation_or_accounting(tmp_path, monkeypatch, failure):
    from iot import sensor_math_reference as math
    from iot.f02_managed_database import ManagedSimulation
    from iot.f02_measurement_context import SimulationMeasurementContext
    from iot.sensor_profile_catalog import CurrentSourceBinding
    from test_f02_b3_1_r2c_priority_b import provision_counter, auth, sessions, counter_context, counter_config, PRINCIPAL, T
    from test_f02_b3_2_s3_r2 import dump
    from test_confirmed_dose_trusted_adapter import _client, _payload, ADAPTER, _event_count
    from preprocessing.feature_compatibility import EvidenceNotEligible, assess_candidate
    from api.unified_workflow import WorkflowRequest, _independent_rule4
    from services.pump_simulation import PumpSimulation, PumpSimulationError

    client, store = _client(monkeypatch, tmp_path)
    # Existing trusted, independent accounting is established before the probe.
    payload = _payload(event_id='trusted-existing', farm='farm', plot='plot')
    first = client.post('/api/v1/irrigation/confirmed-dose', json=payload, headers=ADAPTER)
    assert first.status_code == 200 and first.json()['state']['daily_used_ml'] == 120
    before = dump(store)
    assert _event_count(store) == 1
    sim = PumpSimulation(store)
    (tmp_path/'managed').mkdir(); root = provision_counter(tmp_path/'managed')
    authority=auth(); clock=[T]
    with ManagedSimulation(root,environment='sim',require_b23=True) as lease:
        managed_before = tuple(lease._conn.iterdump())
        s=sessions(lease)
        with counter_context(authority,s,clock) as valid:
            previous=valid.capture({'counter':(98,'good')})['counter']
            clock[0]+=timedelta(seconds=60)
            current=valid.capture({'counter':(2,'good')})['counter']
            delta=valid.counter_delta(previous,current)
            actual=valid.evidence(valid.counter_flow(delta,quantity='volume'))
            assert actual.calculation.value==20 and actual.calculation.unit=='mL'
            assert actual.sources[0].authority.channel=='synthetic-counter'
            assert not actual.scientifically_supported_physical_measurement

            source=authority.historical_profile('r2c-synthetic-counter','1')
            binding=CurrentSourceBinding('counter',PRINCIPAL,'counter-session','n',5,'synthetic-counter',source.id,source.version,source.digest)
            policies=[]
            for alias,pid in (('counter_delta','r2bc-same_boot_counter_delta'),('volume','r2bc-pulse_volume'),('flow','r2bc-pulse_flow')):
                p=authority.historical_profile(pid,'1');policies.append((alias,p.id,p.version,p.digest))
            if failure=='policy_pin':
                old=policies[1];policies[1]=(*old[:3], '0'*64)
            elif failure=='source_binding': binding=replace(binding,channel='incorrect-counter')
            scope='other-farm' if failure=='farm_scope' else 'farm'
            with pytest.raises(math.MeasurementRejected,match='pinned policy|counter scope or source pin'):
                SimulationMeasurementContext(authority,s,tenant='t',farm=scope,plot='plot',bindings=(binding,),policies=tuple(policies),counter_config=counter_config(),clock=lambda:clock[0])
            # No result exists for a context that failed to construct: missing
            # evidence is passed as missing, not replaced by a fabricated value.
            req=WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',farm='other-farm',plot='plot',irrigation={'simulation':True,'simulation_confirmed':True})
            out=_independent_rule4(req)
            assert not out['evaluated'] and out['status']=='insufficient_data' and not out['pump_command_sent']
            assert 'moisture' in out['missing'] and 'dose' in out['missing']
            with pytest.raises(PumpSimulationError):
                sim.create_operation(event_id='missing-evidence',farm='other-farm',plot='plot',crop='tomato',stage='vegetative',environment='open_field',irrigation={},simulation=True,simulation_confirmed=True)
            # The previously produced reference is still the very same object,
            # but its original scope is not transferred to a different farm.
            decision=assess_candidate('rule4.actual_flow_ml',actual,farm='other-farm',plot='plot',now=clock[0])
            assert decision.evidence is actual and decision.scope_status=='mismatch'
            assert 'scope_mismatch' in decision.reasons and decision.outcome=='unavailable'
            req.irrigation={'actual_flow_ml':actual}
            with pytest.raises(EvidenceNotEligible) as err:_independent_rule4(req)
            assert err.value.path=='args[0].actual_flow_ml' and err.value.decision.evidence is actual
            assert not err.value.decision.actuator_authorized
            with pytest.raises(EvidenceNotEligible) as err:
                sim.create_operation(event_id='typed',farm='other-farm',plot='plot',crop='tomato',stage='vegetative',environment='open_field',irrigation={'actual_flow_ml':actual},simulation=True,simulation_confirmed=True)
            assert err.value.path=='irrigation.actual_flow_ml' and err.value.decision.evidence is actual
            assert dump(store)==before and sim.list_operations()==[] and _event_count(store)==1
        assert tuple(lease._conn.iterdump())==managed_before
    replay=client.post('/api/v1/irrigation/confirmed-dose',json=payload,headers=ADAPTER)
    assert replay.status_code==200 and replay.json()['state']['duplicate'] is True
    assert replay.json()['state']['daily_used_ml']==120 and dump(store)==before
