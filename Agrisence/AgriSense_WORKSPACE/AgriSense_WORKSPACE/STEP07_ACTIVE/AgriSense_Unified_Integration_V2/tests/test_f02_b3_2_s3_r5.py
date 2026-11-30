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


# Independent transcription of the *service signature and implementation*,
# intentionally not imported from the generator or its family definitions.
POLICY_ORACLE = {
    'event_id': ('device_declaration', None, 'pump_policy_event_identity', 'nonblank string, stripped before audit', 'missing argument fails binding; blank or non-string rejects before reconciliation'),
    'farm': ('scope_metadata', None, 'pump_policy_resource_scope', 'nonblank string is stripped and lowercased; non-string or blank normalizes to absent', 'missing or blank selects absent component in structured resource key; no physical scope is authenticated'),
    'plot': ('scope_metadata', None, 'pump_policy_resource_scope', 'nonblank string is stripped and lowercased; non-string or blank normalizes to absent', 'missing or blank selects absent component in structured resource key; no physical scope is authenticated'),
    'max_daily_ml': ('safety_configuration','mL','pump_policy_positive_operational_limit','finite numeric value strictly greater than zero','missing argument fails binding; invalid value rejects before reconciliation'),
    'max_cycle_ml': ('safety_configuration','mL','pump_policy_positive_operational_limit','finite numeric value strictly greater than zero','missing argument fails binding; invalid value rejects before reconciliation'),
    'max_run_s': ('safety_configuration','s','pump_policy_positive_operational_limit','finite numeric value strictly greater than zero','missing argument fails binding; invalid value rejects before reconciliation'),
    'nominal_flow_ml_per_min': ('safety_configuration','mL/min','pump_policy_positive_operational_limit','finite numeric value strictly greater than zero','missing argument fails binding; invalid value rejects before reconciliation'),
    'tolerance_pct': ('safety_configuration','%','pump_policy_tolerance','finite numeric value in inclusive range 0 to 100','None selects existing default; invalid value rejects before reconciliation'),
    'reason': ('advisory_context',None,'pump_policy_change_reason','nonempty stripped reason is recorded in audit','missing or empty reason rejects before reconciliation'),
    'now': ('timestamp',None,'pump_policy_change_time','supplied timestamp must parse and include timezone','None uses server UTC clock; invalid or naive timestamp rejects before reconciliation'),
}


def check_policy_contract_oracle(matrix):
    import inspect, re
    from services.pump_simulation import PumpSimulation
    signature=inspect.signature(PumpSimulation.set_policy)
    assert set(signature.parameters)-{'self'} == set(POLICY_ORACLE)
    rows=[row for row in matrix['s3_contract_coverage'] if row['consumer']=='pump_policy']
    assert len(rows)==len(POLICY_ORACLE)
    for name,(category,unit,family,validation,missing) in POLICY_ORACLE.items():
        matched=[r for r in rows if re.fullmatch(r['path_pattern'], name)]
        assert len(matched)==1, name
        row=matched[0];feature='s3.pump_policy_'+name
        assert (row['feature'],row['category'],row['unit'],row.get('contract_family'),row['validation'],row['missing_behavior']) == (feature,category,unit,family,validation,missing)
        matches=[a for a in matrix['path_aliases'] if a['consumer']=='pump_policy' and re.fullmatch(a['pattern'],name)]
        assert len(matches)==1 and matches[0]['feature']==feature
    return True


def test_pump_policy_contract_oracle():
    from preprocessing.feature_compatibility import _consumer_feature, _feature_matrix
    assert check_policy_contract_oracle(_feature_matrix())
    assert _consumer_feature('pump_policy','other_scope')=='pump_policy.unmapped_input'


@pytest.mark.parametrize('mutation',['row_removed','family','category','unit','validation','missing','binding','alias_removed','competing_alias'])
def test_policy_oracle_detects_contract_mutations(mutation):
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix())
    row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='pump_policy' and r['path_pattern']=='^max_daily_ml$')
    if mutation=='row_removed':m['s3_contract_coverage'].remove(row)
    elif mutation in ('family','category','unit','validation','missing','binding'):
        field={'family':'contract_family','category':'category','unit':'unit','validation':'validation','missing':'missing_behavior','binding':'feature'}[mutation]
        row[field]='incorrect'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='pump_policy' and a['pattern']=='^max_daily_ml$')
        if mutation=='alias_removed':m['path_aliases'].remove(alias)
        else:m['path_aliases'].append({**alias,'feature':'s3.pump_policy_max_cycle_ml'})
    with pytest.raises(AssertionError):check_policy_contract_oracle(m)


@pytest.mark.parametrize('field,value',[(x,v) for x in ('max_daily_ml','max_cycle_ml','max_run_s','nominal_flow_ml_per_min') for v in (0,-1,float('inf'),True)]+[('tolerance_pct',-1),('tolerance_pct',101),('event_id',' '),('reason',' '),('now','2026-01-01T00:00:00')])
def test_policy_invalid_actual_boundary_precedes_reconciliation(tmp_path,field,value,monkeypatch):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation, PumpSimulationError
    from test_f02_b3_2_s3_r2 import dump
    store=GreenhouseStore(tmp_path/'store.sqlite');sim=PumpSimulation(store);before=dump(store)
    def forbidden(*args,**kwargs):raise AssertionError('invalid policy must not reach reconciliation')
    monkeypatch.setattr(sim,'_reconcile_resource',forbidden)
    args=dict(event_id='test',farm='f',plot='p',max_daily_ml=400,max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=105,reason='test')
    args[field]=value
    with pytest.raises(PumpSimulationError):sim.set_policy(**args)
    assert dump(store)==before


def test_policy_scope_and_time_are_actual_service_semantics():
    from datetime import datetime, timezone
    from services.pump_simulation import _norm_scope, PumpSimulation, PumpSimulationError
    assert _norm_scope(' F ', ' Plot ')==('f','plot')
    assert _norm_scope(None,' ')==(None,None)
    assert _norm_scope(7,None)==(None,None)
    assert PumpSimulation._now(None,'2026-01-01T00:00:00Z')==datetime(2026,1,1,tzinfo=timezone.utc)
    with pytest.raises(PumpSimulationError):PumpSimulation._now(None,'2026-01-01T00:00:00')
