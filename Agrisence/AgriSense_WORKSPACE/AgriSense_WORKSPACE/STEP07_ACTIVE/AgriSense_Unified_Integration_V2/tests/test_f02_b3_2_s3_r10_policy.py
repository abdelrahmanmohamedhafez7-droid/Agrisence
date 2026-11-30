"""Pump policy independent acceptance probes, R10."""
import pytest


def test_policy_result_status_in_scope_must_not_be_normalized_into_an_authorized_update(tmp_path):
    from rules.common import Result
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation, resource_key
    from test_f02_b3_2_s3_r3 import _valid_policy_row
    from test_f02_b3_2_s2_r1 import all_wrappers
    from test_f02_b3_2_s3_r2 import dump
    from preprocessing.feature_compatibility import EvidenceNotEligible
    store=GreenhouseStore(tmp_path/'policy.sqlite');sim=PumpSimulation(store)
    row=_valid_policy_row(resource_key(None,'plot'));columns=list(row)
    with store._connect() as conn:conn.execute('INSERT INTO pump_simulation_policies ('+','.join(columns)+') VALUES ('+','.join('?' for _ in columns)+')',tuple(row.values()))
    before=dump(store);e=all_wrappers()['MeasurementResult'];result=Result('rule',e)
    with pytest.raises(EvidenceNotEligible) as exc:
        sim.set_policy(event_id='x',farm=result,plot='plot',max_daily_ml=1200,max_cycle_ml=500,max_run_s=60,nominal_flow_ml_per_min=200,tolerance_pct=15,reason='test')
    assert exc.value.path=='farm.status' and exc.value.decision.evidence is e
    assert not exc.value.decision.actuator_authorized and dump(store)==before

# Independent set_policy signature domain: ten literal keyword names, not a
# generated inventory. No dynamic profile grammar applies to this consumer.
POLICY_FIELDS=('event_id','farm','plot','max_daily_ml','max_cycle_ml','max_run_s','nominal_flow_ml_per_min','tolerance_pct','reason','now')


def _baseline_policy(tmp_path, farm='farm', plot='plot'):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,resource_key
    from test_f02_b3_2_s3_r3 import _valid_policy_row
    store=GreenhouseStore(tmp_path/'policy.sqlite');sim=PumpSimulation(store)
    row=_valid_policy_row(resource_key(farm,plot));cols=list(row)
    with store._connect() as c:c.execute('INSERT INTO pump_simulation_policies ('+','.join(cols)+') VALUES ('+','.join('?' for _ in cols)+')',tuple(row.values()))
    return store,sim


def _args():
    return dict(event_id=' event ',farm=' Farm ',plot=' Plot ',max_daily_ml=1200,max_cycle_ml=500,max_run_s=60,nominal_flow_ml_per_min=200,tolerance_pct=15,reason=' test ',now='2025-01-02T00:00:00Z')


def check_policy_full_static_mapping(matrix):
    import inspect,re
    from services.pump_simulation import PumpSimulation
    from test_f02_b3_2_s3_r5 import POLICY_ORACLE,check_policy_contract_oracle
    assert tuple(inspect.signature(PumpSimulation.set_policy).parameters)[1:]==POLICY_FIELDS
    assert check_policy_contract_oracle(matrix)
    aliases=[x for x in matrix['path_aliases'] if x['consumer']=='pump_policy']
    rows=[x for x in matrix['s3_contract_coverage'] if x['consumer']=='pump_policy']
    expected={(f'^{field}$','s3.pump_policy_'+field) for field in POLICY_FIELDS}
    assert len(aliases)==len(rows)==len(expected)==10
    assert {(x['pattern'],x['feature']) for x in aliases}==expected
    assert {(x['path_pattern'],x['feature']) for x in rows}==expected
    representation={**{x:'finite int or float, excluding bool' for x in POLICY_FIELDS[3:8]},'event_id':'nonempty string','farm':'optional string or None','plot':'optional string or None','reason':'nonempty string','now':'aware datetime or ISO timestamp string'}
    applicability={**{x:'required keyword-only operational limit' for x in POLICY_FIELDS[3:7]},'event_id':'required keyword-only change event identity','farm':'optional resource-key component; independent farm/plot values','plot':'optional resource-key component; independent farm/plot values','tolerance_pct':'optional, defaults when None','reason':'required for a policy change despite default None','now':'optional trusted simulation service time'}
    for row in rows:
        field=row['path_pattern'][1:-1]
        assert row['entry_point']=='services.pump_simulation.PumpSimulation.set_policy'
        assert row['quantity'] is None and row['representation']==representation[field] and row['applicability']==applicability[field]
        assert row['source_method_profile_time_quality_scope']=='caller-declared simulation configuration, not a sensor or physical calibration; scope normalized per _norm_scope'
        assert row['authority_restriction']=='audited simulation policy change only; hard safety fields are server-governed, never physical authority'
        assert len([a for a in aliases if re.fullmatch(a['pattern'],field)])==1
    assert set(POLICY_ORACLE)==set(POLICY_FIELDS)
    return True


def test_policy_full_static_domain_intersections_and_contract_metadata():
    from preprocessing.feature_compatibility import _feature_matrix,_consumer_feature
    assert check_policy_full_static_mapping(_feature_matrix())
    for field in POLICY_FIELDS:assert _consumer_feature('pump_policy',field)=='s3.pump_policy_'+field
    for unsupported in ('other','event_id.x','farm.status','max_run_s[0]','profile_data.crops.tomato'):
        assert _consumer_feature('pump_policy',unsupported)=='pump_policy.unmapped_input'


@pytest.mark.parametrize('mutation',['quantity','representation','applicability','source','authority','extra_alias','competing','missing'])
def test_policy_complete_mapping_and_semantics_mutations(mutation):
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    m=copy.deepcopy(_feature_matrix());row=next(x for x in m['s3_contract_coverage'] if x['consumer']=='pump_policy' and x['path_pattern']=='^max_run_s$')
    key={'quantity':'quantity','representation':'representation','applicability':'applicability','source':'source_method_profile_time_quality_scope','authority':'authority_restriction'}.get(mutation)
    if key:row[key]='incorrect'
    else:
        aliases=m['path_aliases'];a=next(x for x in aliases if x['consumer']=='pump_policy' and x['pattern']=='^max_run_s$')
        if mutation=='missing':aliases.remove(a)
        elif mutation=='competing':aliases.append({**a,'feature':'s3.pump_policy_max_daily_ml'})
        else:aliases.append({**a,'pattern':'^max_run_s.*$'})
    with pytest.raises(AssertionError):check_policy_full_static_mapping(m)


def test_policy_valid_update_preserves_scope_safety_and_audited_identity(tmp_path):
    from services.pump_simulation import resource_key,resolve_effective_policy
    store,sim=_baseline_policy(tmp_path);out=sim.set_policy(**_args())
    assert out['resource_key']==resource_key('farm','plot') and out['max_daily_ml']==1200
    assert out['max_cycle_ml']==500 and out['max_run_s']==60 and out['nominal_flow_ml_per_min']==200 and out['tolerance_pct']==15
    assert (out['low_tank_pct'],out['tank_max_age_s'],out['wait_s'],out['min_response_pct'])==(5,600,300,.5)
    assert out['configured_by_event_id']=='event' and out['changes_audit'][-1]['reason']=='test'
    assert out['changes_audit'][-1]['event_id']=='event'
    with store._connect() as c:
        policy,source=resolve_effective_policy(c,resource_key('farm','plot'),{'max_daily_ml':999999,'max_cycle_ml':999999,'max_run_s':999999,'flow_ml_per_min':999999})
    assert source=='persisted' and policy['max_daily_ml']==1200 and policy['wait_s']==300


@pytest.mark.parametrize('field',['event_id','max_daily_ml','max_cycle_ml','max_run_s','nominal_flow_ml_per_min'])
def test_policy_required_arguments_missing_fail_before_store(tmp_path,field,monkeypatch):
    store,sim=_baseline_policy(tmp_path);args=_args();del args[field]
    monkeypatch.setattr(store,'_connect',lambda:pytest.fail('store reached'))
    with pytest.raises(TypeError):sim.set_policy(**args)


@pytest.mark.parametrize('field,value',[(f,v) for f in ('max_daily_ml','max_cycle_ml','max_run_s','nominal_flow_ml_per_min') for v in (None,0,-1,True,'1',float('nan'),float('inf'))]+[( 'tolerance_pct',v) for v in (-1,101,True,'1',float('nan'))]+[('event_id',None),('event_id',3),('reason',None),('reason',' '),('now','bad'),('now','2025-01-01T00:00:00')])
def test_policy_invalid_scalar_and_absent_reason_no_mutation(tmp_path,field,value,monkeypatch):
    from test_f02_b3_2_s3_r2 import dump
    from services.pump_simulation import PumpSimulationError
    store,sim=_baseline_policy(tmp_path);before=dump(store);args=_args();args[field]=value
    monkeypatch.setattr(sim,'_reconcile_resource',lambda *a,**k:pytest.fail('reconciliation reached'))
    with pytest.raises(PumpSimulationError):sim.set_policy(**args)
    assert dump(store)==before


@pytest.mark.parametrize('value',[0,100,None])
def test_policy_tolerance_inclusive_and_default(value,tmp_path):
    from services.pump_simulation import DEFAULT_FLOW_TOLERANCE_PCT
    _,sim=_baseline_policy(tmp_path);args=_args();args['tolerance_pct']=value
    out=sim.set_policy(**args)
    assert out['tolerance_pct']==(DEFAULT_FLOW_TOLERANCE_PCT if value is None else value)


@pytest.mark.parametrize('field',POLICY_FIELDS)
@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
def test_policy_five_evidence_types_each_actual_parameter_is_rejected(field,kind,tmp_path,monkeypatch):
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    store,sim=_baseline_policy(tmp_path);args=_args();e=all_wrappers()[kind];args[field]=e
    monkeypatch.setattr(store,'_connect',lambda:pytest.fail('typed evidence reached persistence'))
    with pytest.raises(EvidenceNotEligible) as exc:sim.set_policy(**args)
    assert exc.value.path==field and exc.value.decision.evidence is e
    assert exc.value.decision.consumer_feature=='s3.pump_policy_'+field and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('field',['value','unit','timestamp','method','quality','source'])
def test_policy_actual_reading_fields_are_traversed(field,tmp_path,monkeypatch):
    from rules.common import Reading
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    store,sim=_baseline_policy(tmp_path);e=all_wrappers()['MeasurementResult'];r=Reading(1,'mL');setattr(r,field,e);args=_args();args['farm']=r
    monkeypatch.setattr(store,'_connect',lambda:pytest.fail('evidence reached persistence'))
    with pytest.raises(EvidenceNotEligible) as exc:sim.set_policy(**args)
    assert exc.value.path=='farm.'+field and exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('field',['rule','status','reasons','missing','references','details','data_sources'])
@pytest.mark.parametrize('scope',['farm','plot'])
def test_policy_actual_result_fields_are_traversed_before_scope_normalization(field,scope,tmp_path,monkeypatch):
    from rules.common import Result
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    store,sim=_baseline_policy(tmp_path);e=all_wrappers()['MeasurementResult'];r=Result('rule','ok');setattr(r,field,e);args=_args();args[scope]=r
    monkeypatch.setattr(store,'_connect',lambda:pytest.fail('evidence reached persistence'))
    with pytest.raises(EvidenceNotEligible) as exc:sim.set_policy(**args)
    assert exc.value.path==scope+'.'+field and exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized


@pytest.mark.parametrize('kind',['SourceEvidence','Quantity','MeasurementResult','SimulationEvidence','DailyIntegral'])
@pytest.mark.parametrize('carrier',['dict','list','tuple','reading','result'])
def test_policy_actual_nested_carrier_equivalence(kind,carrier,tmp_path,monkeypatch):
    from rules.common import Reading,Result
    from test_f02_b3_2_s2_r1 import all_wrappers
    from preprocessing.feature_compatibility import EvidenceNotEligible
    store,sim=_baseline_policy(tmp_path);e=all_wrappers()[kind];args=_args()
    wrappers={'dict':({'x':e},'farm.x'),'list':([e],'farm[0]'),'tuple':((e,),'farm[0]'),'reading':(Reading(e,'unit'),'farm.value'),'result':(Result('rule','ok',details={'x':e}),'farm.details.x')}
    args['farm'],path=wrappers[carrier];monkeypatch.setattr(store,'_connect',lambda:pytest.fail('evidence reached persistence'))
    with pytest.raises(EvidenceNotEligible) as exc:sim.set_policy(**args)
    assert exc.value.path==path and exc.value.decision.evidence is e and not exc.value.decision.actuator_authorized


def test_policy_missing_optional_scope_is_distinct_not_a_physical_scope_claim(tmp_path):
    from services.pump_simulation import resource_key
    store,sim=_baseline_policy(tmp_path,farm=None,plot='plot');args=_args();del args['farm'];del args['tolerance_pct'];del args['now']
    out=sim.set_policy(**args)
    assert out['resource_key']==resource_key(None,'plot') and out['tolerance_pct']==15
    assert out['configured_at'] and out['changes_audit'][-1]['reason']=='test'


@pytest.mark.parametrize('field,value',[('max_daily_ml',0),('max_cycle_ml',0),('max_run_s',0),('nominal_flow_ml_per_min',0),('tolerance_pct',101),('low_tank_pct',-1),('tank_max_age_s',0),('wait_s',-1),('min_response_pct',101)])
def test_policy_invalid_persisted_limits_cannot_be_replaced_by_change(tmp_path,field,value):
    from services.pump_simulation import PumpSimulationError,resource_key,resolve_effective_policy
    from test_f02_b3_2_s3_r2 import dump
    store,sim=_baseline_policy(tmp_path);key=resource_key('farm','plot')
    with store._connect() as c:c.execute('UPDATE pump_simulation_policies SET '+field+'=? WHERE resource_key=?',(value,key))
    before=dump(store)
    with store._connect() as c:
        with pytest.raises(PumpSimulationError):resolve_effective_policy(c,key,{'max_daily_ml':99999,'max_cycle_ml':99999,'max_run_s':99999,'flow_ml_per_min':99999})
    with pytest.raises(PumpSimulationError):sim.set_policy(**_args())
    assert dump(store)==before


def test_policy_result_status_omission_mutation_is_detected(tmp_path,monkeypatch):
    import inspect
    from rules.common import Result
    from preprocessing import feature_compatibility as c
    from test_f02_b3_2_s2_r1 import all_wrappers
    source=inspect.getsource(c.guard_consumer_evidence)
    old="                elif consumer == 'pump_policy':\n                    pending.append((path + '.status', value.status, parts + ('status',)))\n"
    assert old in source
    namespace=dict(c.__dict__);exec(compile(source.replace(old,'',1),'<intentional policy status omission>','exec'),namespace)
    monkeypatch.setattr(c,'guard_consumer_evidence',namespace['guard_consumer_evidence'])
    store,sim=_baseline_policy(tmp_path);args=_args();args['farm']=Result('rule',all_wrappers()['MeasurementResult'])
    monkeypatch.setattr(store,'_connect',lambda:pytest.fail('mutated guard reached persistence'))
    # Guard omission violates the required EvidenceNotEligible identity. R11's
    # independent scope validation now blocks this particular mutation before
    # persistence; the original database sentinel remains a failure signal if
    # that validation is also absent.
    from services.pump_simulation import PumpSimulationError
    with pytest.raises((pytest.fail.Exception, PumpSimulationError)) as caught:
        with pytest.raises(c.EvidenceNotEligible):sim.set_policy(**args)
    assert 'mutated guard reached persistence' in str(caught.value) or 'farm must be' in str(caught.value)


@pytest.mark.parametrize('field,value',[('max_daily_ml',1300),('max_cycle_ml',600),('max_run_s',90),('nominal_flow_ml_per_min',250),('tolerance_pct',25)])
def test_policy_each_operational_quantity_changes_only_its_own_field(tmp_path,field,value):
    # Values are test fixtures, not approved physical quantities. The first two
    # are independent mL limits, max_run_s is seconds, flow is mL/min, and
    # tolerance is percent; none is measured delivery.
    _,sim=_baseline_policy(tmp_path);args=_args();args['max_daily_ml']=1000;args[field]=value
    out=sim.set_policy(**args)
    expected={'max_daily_ml':1000,'max_cycle_ml':500,'max_run_s':60,'nominal_flow_ml_per_min':200,'tolerance_pct':15};expected[field]=value
    assert all(out[name]==amount for name,amount in expected.items())
    assert [item['field'] for item in out['changes_audit'][-1]['changes']]==[field]


@pytest.mark.parametrize('field,value',[('reason',123),('max_daily_ml',10**400),('max_run_s',10**400),('tolerance_pct',10**400)])
def test_policy_malformed_reason_and_unrepresentable_numbers_fail_as_policy_errors(tmp_path,monkeypatch,field,value):
    from services.pump_simulation import PumpSimulationError
    store,sim=_baseline_policy(tmp_path);args=_args();args[field]=value
    monkeypatch.setattr(store,'_connect',lambda:pytest.fail('invalid value reached store'))
    with pytest.raises(PumpSimulationError):sim.set_policy(**args)
