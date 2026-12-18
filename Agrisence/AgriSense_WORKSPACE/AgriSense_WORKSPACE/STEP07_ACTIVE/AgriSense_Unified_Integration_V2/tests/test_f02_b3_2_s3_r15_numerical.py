"""Actual R15 numerical boundaries; Decimal is an independent exact oracle."""
import inspect
import math
import textwrap
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
import pytest
from test_f02_b3_2_s3_r11_simulation import decide


BASE={'dose_ml':150,'wait_s':0,'max_cycle_ml':300,'max_daily_ml':500,'max_run_s':600,'flow_ml_per_min':20}
STATE={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False}


def D(n):
    return Decimal(n) if isinstance(n,int) else Decimal.from_float(n)


def assert_safe_recommendation(result,dose,state):
    if result.details['decision']!='irrigate_recommended':
        assert result.details['pump_on'] is False and result.details['irrigating_next'] is False
        return False
    amount=result.details['dose_ml'];runtime=result.details['estimated_run_s']
    assert math.isfinite(amount) and amount>0 and math.isfinite(runtime) and runtime>0
    assert result.details['pump_on'] is False
    with localcontext() as c:
        c.prec=1200
        amount=D(amount);runtime=D(runtime);flow=D(dose['flow_ml_per_min'])
        remaining=min(D(dose['dose_ml']),D(dose['max_daily_ml'])-D(state.get('daily_used_ml',0)),D(dose['max_cycle_ml'])-D(state.get('cycle_used_ml',0)))
        assert amount<=remaining
        assert amount*60<=D(dose['max_run_s'])*flow
        assert runtime<=D(dose['max_run_s']) and runtime*flow<=remaining*60
    return True


@pytest.mark.parametrize('limiter',['requested','daily','cycle'])
@pytest.mark.parametrize('base',[0.1,0.3,0.9,1.0,12.3,128.0,1000.0])
def test_simulation_neighboring_binary_boundaries_use_exact_original_limits(limiter,base):
    outcomes=[]
    for value in (math.nextafter(base,0),base,math.nextafter(base,math.inf)):
        dose={**BASE,'dose_ml':2000,'max_daily_ml':3000,'max_cycle_ml':3000,'max_run_s':10000,'flow_ml_per_min':60}
        state=dict(STATE)
        if limiter=='requested':dose['dose_ml']=value
        elif limiter=='daily':dose['max_daily_ml']=value
        else:dose['max_cycle_ml']=value
        outcomes.append(assert_safe_recommendation(decide(dose=dose,state=state),dose,state))
    assert any(outcomes) or base==0.1  # very small exact float bounds may all fail closed


@pytest.mark.parametrize('which',['daily','cycle'])
def test_simulation_exact_original_remainder_with_nonzero_usage(which):
    dose={**BASE,'dose_ml':10,'max_daily_ml':1000,'max_cycle_ml':1000,'flow_ml_per_min':60}
    state={**STATE,which+'_used_ml':148.0};dose['max_'+which+'_ml']=math.nextafter(148.9,0)
    out=decide(dose=dose,state=state)
    assert assert_safe_recommendation(out,dose,state) and out.details['dose_ml']==0.8


@pytest.mark.parametrize('rate,cap',[(6,0.9999999999999999),(6,1.0),(20,60),(100,0.1),(100,0.18),(105,300)])
def test_simulation_runtime_cap_and_nominal_rate_do_not_widen_limits(rate,cap):
    dose={**BASE,'flow_ml_per_min':rate,'max_run_s':cap}
    assert_safe_recommendation(decide(dose=dose,state=STATE),dose,STATE)


@pytest.mark.parametrize('dose',[
 {**BASE,'dose_ml':5e-324,'flow_ml_per_min':1e308},
 {**BASE,'dose_ml':-0.0},
 {**BASE,'dose_ml':1e308,'max_daily_ml':1e308,'max_cycle_ml':1e308,'flow_ml_per_min':1e308,'max_run_s':60},
 {**BASE,'max_run_s':float('inf')},
])
def test_simulation_underflow_overflow_nonfinite_fail_closed(dose):
    assert not assert_safe_recommendation(decide(dose=dose,state=STATE),dose,STATE)


def test_simulation_exact_guard_omission_recreates_r14_overshoot(monkeypatch):
    import services.rule4_simulation as m
    source=inspect.getsource(m._simulation_decision_body)
    old='''    if (Fraction(safe_amount) > permitted_volume or
            Fraction(safe_amount) * 60 > max_run * flow or
            Fraction(safe_run_s) > max_run or
            Fraction(safe_run_s) * flow > permitted_volume * 60):
        return _stop(result, "insufficient_data", "Calculated dose or run time exceeds an existing limit.")
'''
    assert source.count(old)==1
    ns=dict(m.__dict__);exec(compile(source.replace(old,'',1),'<omit-exact-advisory-guard>','exec'),ns)
    monkeypatch.setattr(m,'_simulation_decision_body',ns['_simulation_decision_body'])
    x=math.nextafter(0.9,0);dose={**BASE,'dose_ml':x,'max_daily_ml':x,'max_cycle_ml':x,'flow_ml_per_min':6}
    out=decide(dose=dose,state=STATE);assert out.details['decision']=='irrigate_recommended'
    with pytest.raises(AssertionError):assert_safe_recommendation(out,dose,STATE)


def pump_case(tmp_path,monkeypatch,*,daily=None,cycle=None,force_advisory=True):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _irrigation_block
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime.now(timezone.utc)
    x=math.nextafter(0.9,0);block=_irrigation_block(now)
    block['dose'].update(dose_ml=x,max_daily_ml=x if daily is None else daily,max_cycle_ml=x if cycle is None else cycle,flow_ml_per_min=6)
    if force_advisory:monkeypatch.setattr(sim,'_recompute_decision',lambda *a,**k:{'evaluated':True,'details':{'decision':'irrigate_recommended','dose_ml':0.9}})
    args=dict(event_id='r15',farm='f',plot='p',crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    return store,sim,args


def test_pump_independent_guard_rejects_unsafe_advisory_and_rolls_back(tmp_path,monkeypatch):
    from services.pump_simulation import PumpSimulationError
    from test_f02_b3_2_s3_r2 import dump
    store,sim,args=pump_case(tmp_path,monkeypatch);before=dump(store)
    with pytest.raises(PumpSimulationError,match='exceeds an existing limit'):sim.create_operation(**args)
    assert dump(store)==before


def test_pump_guard_omission_reproduces_overshoot_even_when_advisory_bypassed(tmp_path,monkeypatch):
    from services.pump_simulation import PumpSimulation
    source=textwrap.dedent(inspect.getsource(PumpSimulation.create_operation))
    old='''    if (exact_dose > Fraction(server_dose) or
            exact_dose + usage["_exact_daily_used"] > Fraction(policy["max_daily_ml"]) or
            exact_dose + usage["_exact_cycle_used"] > Fraction(current_cycle["budget_ml"]) or
            exact_dose * 60 > exact_max_run * exact_flow or
            exact_run > exact_max_run or
            exact_run * exact_flow > exact_dose * 60):
        raise PumpSimulationError("represented reservation or runtime exceeds an existing limit")
'''
    old=textwrap.indent(old,'    ')
    assert source.count(old)==1
    import services.pump_simulation as m
    ns=dict(m.__dict__);exec(compile(source.replace(old,'',1),'<omit-exact-reservation-guard>','exec'),ns)
    monkeypatch.setattr(PumpSimulation,'create_operation',ns['create_operation'])
    store,sim,args=pump_case(tmp_path,monkeypatch);out=sim.create_operation(**args)
    assert out['reserved_dose_ml']>math.nextafter(0.9,0) and out['delivered_ml']==0 and out['physical_pump_command'] is False


def test_exact_snapshot_addition_includes_existing_real_usage(tmp_path,monkeypatch):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_m3_d_pump_simulation import _full_run,_confirm,_good_confirm_evidence,_irrigation_block
    from test_f02_b3_2_s3_r2 import dump
    sim=PumpSimulation(GreenhouseStore(tmp_path/'db'));past=datetime.now(timezone.utc)-timedelta(seconds=500)
    op,_=_full_run(sim,now=past);t=past+timedelta(seconds=87);_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t))
    now=past+timedelta(seconds=500)
    sim.set_policy(event_id='new-policy',farm=op['farm'],plot=op['plot'],max_daily_ml=math.nextafter(148.9,0),max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=105,reason='test',now=now)
    monkeypatch.setattr(sim,'_recompute_decision',lambda *a,**k:{'evaluated':True,'details':{'decision':'irrigate_recommended','dose_ml':0.9}})
    block=_irrigation_block(now)
    second=sim.create_operation(event_id='another',farm=op['farm'],plot=op['plot'],crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    with localcontext() as c:
        c.prec=1200
        assert D(148.0)+D(second['reserved_dose_ml'])<=D(math.nextafter(148.9,0))
    assert second['reserved_dose_ml']==0.8 and second['delivered_ml']==0
    assert sim.project_simulation_state(op['farm'],op['plot'],now=now)['daily_used_ml'] >= 148


def test_normal_operation_exact_reservation_bounds(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _create
    sim=PumpSimulation(GreenhouseStore(tmp_path/'db'));op=_create(sim)
    with localcontext() as c:
        c.prec=1200
        assert D(op['reserved_dose_ml'])<=D(op['proposed_dose_ml'])
        assert D(op['reserved_dose_ml'])<=D(op['max_daily_ml']) and D(op['reserved_dose_ml'])<=D(op['max_cycle_ml'])
        assert D(op['authorized_runtime_s'])<=D(op['max_run_s'])
        assert D(op['authorized_runtime_s'])*D(op['nominal_flow_ml_per_min'])<=D(op['reserved_dose_ml'])*60
    assert op['delivered_ml']==0 and not op['physical_pump_command']


@pytest.mark.parametrize('route',['workflow','pump'])
def test_actual_http_limits_reject_binary_overshoot_without_writes(tmp_path,monkeypatch,route):
    import api.app as app
    from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_api_integration import _create_body
    from test_m3_d_pump_simulation import _irrigation_block
    from test_f02_b3_2_s3_r2 import dump
    now=datetime.now(timezone.utc);x=math.nextafter(0.9,0);block=_irrigation_block(now)
    block['dose'].update(dose_ml=x,max_daily_ml=x,max_cycle_ml=x,flow_ml_per_min=6)
    store=GreenhouseStore(tmp_path/'db');monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',PumpSimulation(store));before=dump(store)
    if route=='workflow':
        block.update(simulation=True,simulation_confirmed=True)
        body={'environment':'open_field','scenario':'monitor_existing_crop','crop':'tomato','stage':'vegetative','farm':'f','plot':'p','irrigation':block}
        path='/api/v1/workflow/evaluate'
    else:
        body=_create_body(now);body['dose']=block['dose'];path='/api/v1/pump-simulation/operations'
    with TestClient(app.app,raise_server_exceptions=False) as client:r=client.post(path,json=body)
    if route=='workflow':
        assert r.status_code==200,r.text
        out=r.json()['rule4_independent'];assert out['status']=='insufficient_data' and out['details']['irrigating_next'] is False and not out['pump_command_sent']
    else:assert r.status_code==422 and 'not a positive irrigation recommendation' in r.json()['detail'],r.text
    assert dump(store)==before


@pytest.mark.parametrize('base',[0.3,0.9,1.0,12.3,128.0])
@pytest.mark.parametrize('limiter',['daily','cycle'])
def test_pump_reservation_neighbors_independent_of_advisory(tmp_path,monkeypatch,base,limiter):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_m3_d_pump_simulation import _irrigation_block
    from test_f02_b3_2_s3_r2 import dump
    now=datetime.now(timezone.utc)
    for index,value in enumerate((math.nextafter(base,0),base,math.nextafter(base,math.inf))):
        store=GreenhouseStore(tmp_path/('db'+str(index)));sim=PumpSimulation(store);block=_irrigation_block(now)
        block['dose'].update(dose_ml=base,max_daily_ml=200,max_cycle_ml=200,flow_ml_per_min=60,max_run_s=600)
        block['dose']['max_'+limiter+'_ml']=value
        monkeypatch.setattr(sim,'_recompute_decision',lambda *a,**k:{'evaluated':True,'details':{'decision':'irrigate_recommended','dose_ml':base}})
        before=dump(store)
        try:
            op=sim.create_operation(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
        except PumpSimulationError:
            assert dump(store)==before
            continue
        with localcontext() as c:
            c.prec=1200
            assert D(op['reserved_dose_ml'])<=min(D(base),D(value))
            assert D(op['authorized_runtime_s'])*60<=D(op['reserved_dose_ml'])*60
            assert D(op['authorized_runtime_s'])<=D(600)
        assert op['delivered_ml']==0 and not op['physical_pump_command']


def test_exact_accounting_snapshot_avoids_rounded_sum_loss(tmp_path,monkeypatch):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,resource_key
    now=datetime.now(timezone.utc);sim=PumpSimulation(GreenhouseStore(tmp_path/'db'));key=resource_key('f','p')
    tiny=2.0**-60
    rows=[{'operation_id':'one','status':'confirmed','delivered_ml':0.9,'reservation_ml':0,'uncertain_ml':0,'created_at':now.isoformat(),'cycle_number':1},
          {'operation_id':'two','status':'confirmed','delivered_ml':tiny,'reservation_ml':0,'uncertain_ml':0,'created_at':now.isoformat(),'cycle_number':1}]
    events={r['operation_id']:[{'event_type':'confirm','outcome':'confirmed','timestamp_utc':now.isoformat()}] for r in rows}
    monkeypatch.setattr(sim,'_row_for_resource',lambda *a:rows)
    monkeypatch.setattr(sim,'_events_by_op',lambda *a:events)
    monkeypatch.setattr(sim,'_current_cycle',lambda *a:{'cycle_number':1,'status':'active','budget_ml':10})
    with sim.store._connect() as conn:s=sim._usage_today_and_lifetime(conn,key,now,timezone.utc,exact_authorization=True)
    # Float addition loses the tiny second row; exact sum must retain it.
    assert s['daily_used_ml']==0.9 and s['_exact_daily_used']>s['daily_used_ml']
    assert s['_exact_cycle_used']==s['_exact_daily_used']


@pytest.mark.parametrize('field',['max_daily_ml','max_cycle_ml','max_run_s','flow_ml_per_min'])
def test_first_operation_rejects_integer_policy_conversion_that_widens_or_changes_flow(tmp_path,field):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_m3_d_pump_simulation import _irrigation_block
    from test_f02_b3_2_s3_r2 import dump
    now=datetime.now(timezone.utc);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);b=_irrigation_block(now)
    b['dose'].update(dose_ml=2**53+10000,max_daily_ml=2**53+10000,max_cycle_ml=2**53+10000,max_run_s=10000,flow_ml_per_min=1e15)
    b['dose'][field]=2**53+3
    before=dump(store)
    with pytest.raises(PumpSimulationError,match='cannot be represented without widening'):sim.create_operation(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='open_field',irrigation=b,simulation=True,simulation_confirmed=True,now=now)
    assert dump(store)==before


def test_first_operation_retains_non_widening_integer_limit_conversion(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _irrigation_block
    now=datetime.now(timezone.utc);b=_irrigation_block(now);x=2**53+1
    b['dose'].update(max_daily_ml=x,max_cycle_ml=x)
    op=PumpSimulation(GreenhouseStore(tmp_path/'db')).create_operation(event_id='e',farm='f',plot='p',crop='tomato',stage='vegetative',environment='open_field',irrigation=b,simulation=True,simulation_confirmed=True,now=now)
    assert op['max_daily_ml']<=x and op['max_cycle_ml']<=x and op['reserved_dose_ml']>0


def test_policy_update_does_not_erase_adjacent_narrowing_or_widen_integer(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_m3_d_pump_simulation import _full_run,_confirm,_good_confirm_evidence
    from test_f02_b3_2_s3_r2 import dump
    sim=PumpSimulation(GreenhouseStore(tmp_path/'db'));now=datetime.now(timezone.utc);op,_=_full_run(sim,now=now);t=now+timedelta(seconds=87);_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t))
    args=dict(event_id='p',farm=op['farm'],plot=op['plot'],max_daily_ml=math.nextafter(400,0),max_cycle_ml=299,max_run_s=300,nominal_flow_ml_per_min=105,reason='test',now=t)
    p=sim.set_policy(**args);assert p['max_daily_ml']==args['max_daily_ml'] and p['max_cycle_ml']==299
    args.update(event_id='p2',max_daily_ml=2**53+3);before=dump(sim.store)
    with pytest.raises(PumpSimulationError,match='cannot be represented without widening'):sim.set_policy(**args)
    assert dump(sim.store)==before
