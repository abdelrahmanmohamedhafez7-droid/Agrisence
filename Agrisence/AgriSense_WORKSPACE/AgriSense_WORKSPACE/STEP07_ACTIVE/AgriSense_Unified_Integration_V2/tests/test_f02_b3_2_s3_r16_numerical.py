"""R16 authority checks: real SQLite lifecycle, workflow, and HTTP.

Decimal.from_float supplies an independent exact binary64 oracle.
"""
import pytest
from datetime import datetime, timedelta, timezone
from _deterministic_clock import FIXTURE_NOW_UTC, install as _install_deterministic_clock


@pytest.fixture(autouse=True)
def _deterministic_decision_clock(monkeypatch):
    """Bind the production decision clocks to the same instant the fixtures use.

    Scope: this module only. Tests that deliberately exercise a midnight boundary
    keep their own explicit instants and are unaffected because they never read
    ``now_utc()``. The patch is applied through ``monkeypatch`` and is restored at
    teardown; production source is not modified and the system clock is untouched.
    """
    return _install_deterministic_clock(monkeypatch)


def now_utc():
    """The single evaluation instant, pinned by the deterministic clock fixture."""
    return FIXTURE_NOW_UTC


from decimal import Decimal, localcontext
from fractions import Fraction
import inspect
import json
import math
import textwrap

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as app
from api.unified_workflow import WorkflowRequest, _independent_rule4
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation, PumpSimulationError, resource_key
from test_f02_b3_2_s3_r2 import dump
from test_m3_d_pump_simulation import (_irrigation_block, _create, _ack, _start, _stop,
    _confirm, _full_run, _good_confirm_evidence)


def d(value):
    return Decimal(value) if isinstance(value,int) else Decimal.from_float(value)


def history(store, now, cycle_limit=300):
    sim=PumpSimulation(store);start=now-timedelta(seconds=1600)
    if cycle_limit == 300:
        first,_=_full_run(sim,now=start)
    else:
        block=_irrigation_block(start);block['dose']['max_cycle_ml']=cycle_limit
        first=_create(sim,now=start,irrigation=block)
        first=_ack(sim,first,now=start+timedelta(seconds=1))
        first=_start(sim,first,now=start+timedelta(seconds=2))
        first=_stop(sim,first,now=start+timedelta(seconds=86))
    t=start+timedelta(seconds=87)
    first=_confirm(sim,first,now=t,evidence=_good_confirm_evidence(t))
    assert first['status']=='confirmed' and first['delivered_ml']==148.0
    t=start+timedelta(seconds=500)
    sim.set_policy(event_id='r16-flow',farm=first['farm'],plot=first['plot'],max_daily_ml=400,max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=1,reason='synthetic fixture',now=t)
    block=_irrigation_block(t);block['dose']['dose_ml']=0.1;block['moisture']['value']=21
    second=_create(sim,now=t,event_id='r16-create2',irrigation=block)
    second=_ack(sim,second,now=t+timedelta(seconds=1),event_id='r16-ack2')
    second=_start(sim,second,now=t+timedelta(seconds=2),event_id='r16-start2')
    second=_stop(sim,second,now=t+timedelta(seconds=8),event_id='r16-stop2')
    t+=timedelta(seconds=9)
    second=_confirm(sim,second,now=t,event_id='r16-confirm2',evidence=_good_confirm_evidence(t,delivered_ml=0.1,flow_ml_per_min=1,execution_duration_s=6))
    assert second['status']=='confirmed' and second['delivered_ml']==0.1
    return sim, first, second


def set_limit(sim,op,now,limit):
    return sim.set_policy(event_id='limit-'+repr(limit),farm=op['farm'],plot=op['plot'],max_daily_ml=limit,max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=6,reason='synthetic fixture',now=now)


def request(op,now):
    block=_irrigation_block(now);block['dose']['dose_ml']=0.9;block['moisture']['value']=22
    block.update(simulation=True,simulation_confirmed=True)
    return WorkflowRequest(environment='open_field',scenario='monitor_existing_crop',crop='tomato',stage='vegetative',farm=op['farm'],plot=op['plot'],irrigation=block)


def test_actual_sqlite_history_direct_and_http_workflow_authority(tmp_path,monkeypatch):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now)
    monkeypatch.setattr(app,'store',store);monkeypatch.setattr(app,'pump_sim',sim)
    req=request(one,now);set_limit(sim,one,now-timedelta(seconds=10),149.1)
    before=dump(store);baseline=_independent_rule4(req)
    assert baseline['details']['decision']=='irrigate_recommended' and baseline['details']['dose_ml']==0.9 and dump(store)==before
    set_limit(sim,one,now-timedelta(seconds=5),149.0);before=dump(store)
    direct=_independent_rule4(req)
    with TestClient(app.app,raise_server_exceptions=False) as client:r=client.post('/api/v1/workflow/evaluate',json=req.model_dump(mode='json'))
    assert r.status_code==200,r.text
    for result in (direct,r.json()['rule4_independent']):
        assert result['details']['decision']=='irrigate_recommended' and result['details']['dose_ml']==0.8
        assert result['simulation_projection']['daily_used_ml']==148.1
        assert not result['pump_command_sent']
        with localcontext() as c:
            c.prec=1200
            assert d(one['delivered_ml'])+d(two['delivered_ml'])+d(result['details']['dose_ml'])<=d(149)
            assert d(one['delivered_ml'])+d(two['delivered_ml'])+d(0.9)>d(149)
    assert dump(store)==before


def test_actual_workflow_projection_guard_omission_recreates_reproduced_defect(tmp_path,monkeypatch):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now);set_limit(sim,one,now-timedelta(seconds=5),149.0)
    monkeypatch.setattr(app,'store',store)
    # Mutation replaces only the directed decision representation, not the
    # advisory or downstream guard; float conversion is R15's lossy projection.
    monkeypatch.setattr(PumpSimulation,'_decision_usage_ceiling',staticmethod(float))
    before=dump(store);out=_independent_rule4(request(one,now))
    assert out['details']['decision']=='irrigate_recommended' and out['details']['dose_ml']==0.9
    with localcontext() as c:
        c.prec=1200
        assert d(one['delivered_ml'])+d(two['delivered_ml'])+d(out['details']['dose_ml'])>d(149)
    assert dump(store)==before


def test_sqlite_policy_and_usage_are_read_in_same_snapshot(tmp_path,monkeypatch):
    import api.unified_workflow as workflow
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now);set_limit(sim,one,now-timedelta(seconds=10),149.0)
    monkeypatch.setattr(app,'store',store);original=workflow.resolve_effective_policy
    def concurrent_change(conn,key,dose=None):
        with store._connect() as other:
            other.execute('UPDATE pump_simulation_policies SET max_daily_ml=? WHERE resource_key=?',(149.1,key))
        return original(conn,key,dose)
    monkeypatch.setattr(workflow,'resolve_effective_policy',concurrent_change)
    out=_independent_rule4(request(one,now))
    assert out['effective_policy']['max_daily_ml']==149.0 and out['details']['dose_ml']==0.8
    with store._connect() as c:assert c.execute('SELECT max_daily_ml FROM pump_simulation_policies WHERE resource_key=?',(resource_key(one['farm'],one['plot']),)).fetchone()[0]==149.1


def huge_operation(store,now,a=2**53):
    sim=PumpSimulation(store);flow=6*a;b=_irrigation_block(now)
    b['dose'].update(dose_ml=a,max_daily_ml=a+100,max_cycle_ml=a+100,max_run_s=20,flow_ml_per_min=flow)
    op=_create(sim,now=now,irrigation=b);op=_ack(sim,op,now=now+timedelta(seconds=1));op=_start(sim,op,now=now+timedelta(seconds=2));op=_stop(sim,op,now=now+timedelta(seconds=12))
    return sim,op,a,flow


@pytest.mark.parametrize('route',['service','http'])
def test_original_integer_confirmation_is_not_rounded_below_hard_cap(tmp_path,monkeypatch,route):
    now=now_utc()-timedelta(seconds=20);store=GreenhouseStore(tmp_path/'db');sim,op,a,flow=huge_operation(store,now);t=now+timedelta(seconds=13)
    ev=_good_confirm_evidence(t,delivered_ml=a+1,flow_ml_per_min=flow,execution_duration_s=10)
    if route=='service':out=_confirm(sim,op,now=t,evidence=ev)
    else:
        monkeypatch.setattr(app,'pump_sim',sim);body={'event_type':'confirm','event_id':'evt-confirm-1','expected_version':op['version'],'farm':op['farm'],'plot':op['plot'],'simulation':True,'simulation_confirmed':True,'evidence':ev}
        with TestClient(app.app,raise_server_exceptions=False) as client:r=client.post(f"/api/v1/pump-simulation/operations/{op['operation_id']}/transitions",json=body)
        assert r.status_code==200,r.text;out=r.json()['operation']
    assert out['status']=='failed' and out['delivered_ml']==0 and d(out['uncertain_ml'])>=d(a+1)
    assert not out['physical_pump_command']
    with store._connect() as c:
        row=c.execute("SELECT payload FROM pump_simulation_events WHERE event_id='evt-confirm-1'").fetchone()
        assert json.loads(row[0])['evidence']['delivered_ml']==a+1


@pytest.mark.parametrize('value,expected',[(150.0,'confirmed'),(148.0,'confirmed'),(math.nextafter(150.0,math.inf),'failed')])
def test_confirmation_exact_lower_and_adjacent_with_raw_event_and_replay(tmp_path,value,expected):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op,_=_full_run(sim,now=now);t=now+timedelta(seconds=87);ev=_good_confirm_evidence(t,delivered_ml=value)
    out=_confirm(sim,op,now=t,evidence=ev);assert out['status']==expected
    assert out['delivered_ml']==(value if expected=='confirmed' else 0)
    with store._connect() as c:
        row=c.execute("SELECT payload FROM pump_simulation_events WHERE event_id='evt-confirm-1'").fetchone()
        assert json.loads(row[0])['evidence']['delivered_ml']==value
    if expected=='failed':assert out['uncertain_ml']>=value
    before=dump(store);replay=_confirm(sim,op,now=t,evidence=ev)
    assert replay['duplicate'] and dump(store)==before


def test_confirmation_hardcap_guard_omission_accepts_adjacent_overshoot(tmp_path,monkeypatch):
    source=textwrap.dedent(inspect.getsource(PumpSimulation._validate_confirm_evidence))
    old='''    if original_delivered > Fraction(authorized_dose_ml):
        return {"delivered_ml": self._decision_usage_ceiling(original_delivered), "flow_ml_per_min": flow}, (
            f"hard_cap_fault: delivered_ml={delivered:.1f} exceeds the immutable authorized dose "
            f"{authorized_dose_ml:.1f}ml"
        )
'''
    assert source.count(old)==1
    import services.pump_simulation as module
    ns=dict(module.__dict__);exec(compile(source.replace(old,'',1),'<omit-confirm-hardcap>','exec'),ns)
    monkeypatch.setattr(PumpSimulation,'_validate_confirm_evidence',ns['_validate_confirm_evidence'])
    now=now_utc();sim=PumpSimulation(GreenhouseStore(tmp_path/'db'));op,_=_full_run(sim,now=now);t=now+timedelta(seconds=87);v=math.nextafter(150.0,math.inf)
    out=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,delivered_ml=v))
    assert out['status']=='confirmed' and out['delivered_ml']>150.0


def test_decision_ceiling_is_exact_or_smallest_higher_float():
    from services.pump_simulation import PumpSimulation
    samples=[Fraction(0),Fraction.from_float(0.1)+Fraction.from_float(148.0),Fraction(1,2**1074),Fraction(2**53+1),Fraction.from_float(1e-300)*3]
    for x in samples:
        actual=PumpSimulation._decision_usage_ceiling(x)
        assert math.isfinite(actual) and Fraction(actual)>=x
        if actual>0:assert Fraction(math.nextafter(actual,-math.inf))<x
    with pytest.raises(PumpSimulationError):PumpSimulation._decision_usage_ceiling(Fraction(10)**400)


def assert_persisted_accounting_exact(sim,op,now,tz):
    """Independent SQL/event oracle for the documented existing attribution."""
    key=resource_key(op['farm'],op['plot'])
    with sim.store._connect() as c:
        rows=[json.loads(r[0]) for r in c.execute('SELECT payload FROM pump_simulation_operations WHERE resource_key=?',(key,))]
        events={r['operation_id']:[] for r in rows}
        for r in c.execute('SELECT operation_id,event_type,timestamp_utc,outcome FROM pump_simulation_events WHERE resource_key=? ORDER BY timestamp_utc,rowid',(key,)):
            events[r[0]].append(tuple(r))
        cycle=c.execute("SELECT cycle_number FROM pump_simulation_cycles WHERE resource_key=? AND status='active'",(key,)).fetchone()
        snap=sim._usage_today_and_lifetime(c,key,now,tz,exact_authorization=True)
    daily=Decimal(0);current=Decimal(0);day=now.astimezone(tz).date()
    with localcontext() as ctx:
        ctx.prec=1200
        for row in rows:
            status=row['status'];ev=events[row['operation_id']]
            if status in ('command_created','command_acknowledged','simulated_running','awaiting_confirmation'):
                value=row.get('reservation_ml') or 0;include=True
            elif status=='confirmed':
                value=row.get('delivered_ml') or 0
                dates=[datetime.fromisoformat(e[2].replace('Z','+00:00')).astimezone(tz).date() for e in ev if e[1]=='confirm' and e[3]=='confirmed']
                include=bool(dates) and dates[-1]==day
            else:
                value=row.get('uncertain_ml') or 0
                dates=[datetime.fromisoformat(e[2].replace('Z','+00:00')).astimezone(tz).date() for e in ev if e[1] in ('fail','cancel') or (e[1]=='confirm' and e[3]!='confirmed')]
                when=dates[-1] if dates else datetime.fromisoformat(row['created_at'].replace('Z','+00:00')).astimezone(tz).date()
                include=when==day
            if include:daily+=d(value)
            if cycle and row.get('cycle_number',1)==cycle[0]:current+=d(value)
        def frac_as_decimal(x):return Decimal(x.numerator)/Decimal(x.denominator)
        assert frac_as_decimal(snap['_exact_daily_used'])==daily
        assert frac_as_decimal(snap['_exact_cycle_used'])==current
    return snap


def test_persisted_exact_accounting_across_lifecycle_midnight_and_uncertainty(tmp_path):
    from zoneinfo import ZoneInfo
    store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);now=datetime(2026,6,1,23,59,0,tzinfo=timezone.utc)
    op=_create(sim,now=now);tz=sim._timezone(op['farm'])
    # Actual nonterminal reservation counts on either day across midnight.
    for delta in (0,61):
        snap=assert_persisted_accounting_exact(sim,op,now+timedelta(seconds=delta),tz)
        assert snap['_exact_daily_used']==Fraction(op['reservation_ml'])
    op=_ack(sim,op,now=now+timedelta(seconds=1));assert_persisted_accounting_exact(sim,op,now+timedelta(seconds=1),tz)
    op=_start(sim,op,now=now+timedelta(seconds=2));assert_persisted_accounting_exact(sim,op,now+timedelta(seconds=2),tz)
    op=_stop(sim,op,now=now+timedelta(seconds=86));assert_persisted_accounting_exact(sim,op,now+timedelta(seconds=86),tz)
    t=now+timedelta(seconds=87);op=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t))
    snap=assert_persisted_accounting_exact(sim,op,t,tz);assert snap['_exact_daily_used']==148 and snap['_exact_cycle_used']==148
    # The following day, the current cycle still includes prior-day delivery.
    later=t+timedelta(days=1);snap=assert_persisted_accounting_exact(sim,op,later,tz)
    assert snap['_exact_daily_used']==0 and snap['_exact_cycle_used']==148
    # Same persisted events under the trusted local-zone interpretation.
    assert_persisted_accounting_exact(sim,op,t,ZoneInfo('Africa/Cairo'))
    block=_irrigation_block(later);block['dose']['dose_ml']=10;block['moisture']['value']=21
    op2=_create(sim,now=later,event_id='second-create',irrigation=block)
    before=assert_persisted_accounting_exact(sim,op2,later,tz);assert before['_exact_daily_used']==10
    op2=sim.transition(op2['operation_id'],event_type='cancel',event_id='second-cancel',expected_version=op2['version'],farm=op2['farm'],plot=op2['plot'],simulation=True,simulation_confirmed=True,evidence={'reason':'synthetic'},now=later+timedelta(seconds=1))
    assert op2['status']=='cancelled' and op2['uncertain_ml']==10
    after=assert_persisted_accounting_exact(sim,op2,later+timedelta(seconds=1),tz)
    assert after['_exact_daily_used']==10 and after['_exact_cycle_used']==158
    block=_irrigation_block(later+timedelta(seconds=2));block['dose']['dose_ml']=10;block['moisture']['value']=21
    op3=_create(sim,now=later+timedelta(seconds=2),event_id='third-create',irrigation=block)
    op3=sim.transition(op3['operation_id'],event_type='fail',event_id='third-fail',expected_version=op3['version'],farm=op3['farm'],plot=op3['plot'],simulation=True,simulation_confirmed=True,evidence={'reason':'synthetic'},now=later+timedelta(seconds=3))
    assert op3['status']=='failed' and op3['uncertain_ml']==10
    after=assert_persisted_accounting_exact(sim,op3,later+timedelta(seconds=3),tz)
    assert after['_exact_daily_used']==20 and after['_exact_cycle_used']==168
    # Valid target-reached evidence closes the cycle and intentionally commits,
    # carrying uncertainty; daily usage remains attributed to fault day.
    end=later+timedelta(seconds=400);block=_irrigation_block(end);block['moisture']['value']=50
    with pytest.raises(PumpSimulationError,match='legitimately completed'):
        _create(sim,now=end,event_id='completion',irrigation=block)
    snap=assert_persisted_accounting_exact(sim,op,end,tz);assert snap['_exact_daily_used']==20 and snap['_exact_cycle_used']==0
    projection=sim.project_simulation_state(op['farm'],op['plot'],now=end)
    assert projection['closed_cycle_count']==1 and projection['carried_unresolved_uncertainty_ml']==20


def test_actual_persisted_cycle_budget_and_sqlite_history_bind_workflow(tmp_path,monkeypatch):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now,cycle_limit=149)
    set_limit(sim,one,now-timedelta(seconds=5),400);monkeypatch.setattr(app,'store',store)
    req=request(one,now);baseline=req.model_copy(deep=True);baseline.irrigation['dose']['dose_ml']=0.8
    before=dump(store);good=_independent_rule4(baseline)
    assert good['details']['decision']=='irrigate_recommended' and good['details']['dose_ml']==0.8
    out=_independent_rule4(req)
    with TestClient(app.app,raise_server_exceptions=False) as client:r=client.post('/api/v1/workflow/evaluate',json=req.model_dump(mode='json'))
    assert r.status_code==200
    for result in (out,r.json()['rule4_independent']):
        assert result['effective_policy']['active_cycle_budget_ml']==149
        assert result['details']['dose_ml']==0.8
        with localcontext() as c:
            c.prec=1200
            assert d(one['delivered_ml'])+d(two['delivered_ml'])+d(result['details']['dose_ml'])<=d(149)
            assert d(one['delivered_ml'])+d(two['delivered_ml'])+d(0.9)>d(149)
    assert dump(store)==before


def test_actual_http_adjacent_confirmation_is_fault_not_delivery_and_replay_safe(tmp_path,monkeypatch):
    now=now_utc()-timedelta(seconds=95);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op,_=_full_run(sim,now=now);t=now+timedelta(seconds=87);v=math.nextafter(150.0,math.inf)
    ev=_good_confirm_evidence(t,delivered_ml=v);body={'event_type':'confirm','event_id':'evt-confirm-1','expected_version':op['version'],'farm':op['farm'],'plot':op['plot'],'simulation':True,'simulation_confirmed':True,'evidence':ev}
    monkeypatch.setattr(app,'pump_sim',sim)
    with TestClient(app.app,raise_server_exceptions=False) as client:
        r=client.post(f"/api/v1/pump-simulation/operations/{op['operation_id']}/transitions",json=body)
        assert r.status_code==200,r.text;out=r.json()['operation'];after=dump(store)
        replay=client.post(f"/api/v1/pump-simulation/operations/{op['operation_id']}/transitions",json=body)
        assert replay.status_code==200 and replay.json()['status']=='duplicate' and dump(store)==after
    assert out['status']=='failed' and out['delivered_ml']==0 and out['uncertain_ml']>=v
    with store._connect() as c:assert json.loads(c.execute("SELECT payload FROM pump_simulation_events WHERE event_id='evt-confirm-1'").fetchone()[0])['evidence']['delivered_ml']==v


def test_confirmation_wrong_scope_does_not_change_either_resource(tmp_path):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op,_=_full_run(sim,now=now);t=now+timedelta(seconds=87)
    before=dump(store)
    with pytest.raises(PumpSimulationError,match='scope|resource|farm|match'):
        _confirm(sim,op,now=t,evidence=_good_confirm_evidence(t),farm='other')
    assert dump(store)==before


def test_inexact_integer_under_cap_does_not_become_fabricated_confirmed_delivery(tmp_path):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,op,a,flow=huge_operation(store,now,a=2**53+4);t=now+timedelta(seconds=13);raw=2**53+1
    out=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,delivered_ml=raw,flow_ml_per_min=flow,execution_duration_s=10))
    assert out['status']=='failed' and out['delivered_ml']==0 and d(out['uncertain_ml'])>=d(raw)
    with store._connect() as c:
        event=json.loads(c.execute("SELECT payload FROM pump_simulation_events WHERE event_id='evt-confirm-1'").fetchone()[0])
        assert event['evidence']['delivered_ml']==raw and event['reason'].startswith('insufficient_evidence:')
