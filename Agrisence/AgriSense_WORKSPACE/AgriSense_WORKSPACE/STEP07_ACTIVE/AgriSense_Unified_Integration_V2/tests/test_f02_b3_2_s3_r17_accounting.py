"""R17 exact-accounting partitions using real persisted lifecycle histories."""
import pytest
from datetime import datetime,timedelta,timezone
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
import json
import pytest
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation,PumpSimulationError,resource_key
from test_f02_b3_2_s3_r2 import dump
from test_f02_b3_2_s3_r16_numerical import history, assert_persisted_accounting_exact
from test_m3_d_pump_simulation import (_irrigation_block,_create,_ack,_start,_stop,_confirm,_good_confirm_evidence)


def reverse_history(store,now):
    sim=PumpSimulation(store);t=now-timedelta(seconds=1600);block=_irrigation_block(t);block['dose'].update(dose_ml=0.1,flow_ml_per_min=1)
    op=_create(sim,now=t,irrigation=block);op=_ack(sim,op,now=t+timedelta(seconds=1));op=_start(sim,op,now=t+timedelta(seconds=2));op=_stop(sim,op,now=t+timedelta(seconds=8));tc=t+timedelta(seconds=9)
    first=_confirm(sim,op,now=tc,evidence=_good_confirm_evidence(tc,delivered_ml=0.1,flow_ml_per_min=1,execution_duration_s=6));assert first['status']=='confirmed'
    t+=timedelta(seconds=500);sim.set_policy(event_id='reverse-flow',farm=first['farm'],plot=first['plot'],max_daily_ml=400,max_cycle_ml=300,max_run_s=300,nominal_flow_ml_per_min=105,reason='synthetic fixture',now=t)
    block=_irrigation_block(t);block['moisture']['value']=21
    op=_create(sim,now=t,event_id='reverse-create',irrigation=block);op=_ack(sim,op,now=t+timedelta(seconds=1),event_id='reverse-ack');op=_start(sim,op,now=t+timedelta(seconds=2),event_id='reverse-start');op=_stop(sim,op,now=t+timedelta(seconds=86),event_id='reverse-stop');tc=t+timedelta(seconds=87)
    second=_confirm(sim,op,now=tc,event_id='reverse-confirm',evidence=_good_confirm_evidence(tc));assert second['status']=='confirmed'
    return sim,first,second


def test_real_persisted_confirmations_exact_sum_independent_of_operation_order(tmp_path):
    now=now_utc();forward,one,two=history(GreenhouseStore(tmp_path/'forward'),now);backward,small,large=reverse_history(GreenhouseStore(tmp_path/'backward'),now)
    s1=assert_persisted_accounting_exact(forward,one,now,forward._timezone(one['farm']))
    s2=assert_persisted_accounting_exact(backward,small,now,backward._timezone(small['farm']))
    assert s1['_exact_daily_used']==s2['_exact_daily_used']==Fraction(148.0)+Fraction(0.1)
    assert s1['_exact_cycle_used']==s2['_exact_cycle_used']==s1['_exact_daily_used']
    assert (one['delivered_ml'],two['delivered_ml'])==(148.0,0.1)
    assert (small['delivered_ml'],large['delivered_ml'])==(0.1,148.0)


@pytest.mark.parametrize('invalid',[-1.0,float('inf'),float('nan')])
def test_malformed_persisted_active_reservation_fails_closed_without_mutation(tmp_path,invalid):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now)
    with store._connect() as c:
        row=c.execute('SELECT payload FROM pump_simulation_operations WHERE operation_id=?',(op['operation_id'],)).fetchone();payload=json.loads(row[0]);payload['reservation_ml']=invalid
        c.execute('UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?',(json.dumps(payload),op['operation_id']))
    before=dump(store)
    with pytest.raises(PumpSimulationError,match='stored accounting value'):
        with store._connect() as c:sim._usage_today_and_lifetime(c,resource_key(op['farm'],op['plot']),now,sim._timezone(op['farm']),exact_authorization=True)
    assert dump(store)==before


def test_confirmation_replaces_only_own_reservation_preserving_prior_exact_usage(tmp_path):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now)
    t=now+timedelta(seconds=10);block=_irrigation_block(t);block['dose']['dose_ml']=10;block['moisture']['value']=22
    op=_create(sim,now=t,event_id='next-create',irrigation=block);op=_ack(sim,op,now=t+timedelta(seconds=1),event_id='next-ack');op=_start(sim,op,now=t+timedelta(seconds=2),event_id='next-start')
    # Nominal flow is 1 mL/min from the valid two-operation history; use a
    # 600-second authorization and a five-second observation within it.
    op=_stop(sim,op,now=t+timedelta(seconds=7),event_id='next-stop');tc=t+timedelta(seconds=8)
    # Under-delivery must fail without converting reservation to delivery.
    result=_confirm(sim,op,now=tc,event_id='next-confirm',evidence=_good_confirm_evidence(tc,delivered_ml=0.1,flow_ml_per_min=1,execution_duration_s=5))
    assert result['status']=='failed' and result['delivered_ml']==0
    snap=assert_persisted_accounting_exact(sim,one,tc,sim._timezone(one['farm']))
    assert snap['_exact_daily_used']==Fraction(148.0)+Fraction(0.1)+Fraction(result['uncertain_ml'])


def test_successful_confirmation_replaces_own_reservation_once(tmp_path):
    now=now_utc();store=GreenhouseStore(tmp_path/'db');sim,one,two=history(store,now);t=now+timedelta(seconds=10)
    block=_irrigation_block(t);block['dose']['dose_ml']=0.1;block['moisture']['value']=22
    op=_create(sim,now=t,event_id='replace-create',irrigation=block);op=_ack(sim,op,now=t+timedelta(seconds=1),event_id='replace-ack');op=_start(sim,op,now=t+timedelta(seconds=2),event_id='replace-start');op=_stop(sim,op,now=t+timedelta(seconds=8),event_id='replace-stop');tc=t+timedelta(seconds=9)
    before=assert_persisted_accounting_exact(sim,one,tc,sim._timezone(one['farm']))
    assert before['_exact_daily_used']==Fraction(148)+Fraction(0.1)+Fraction(op['reservation_ml'])
    result=_confirm(sim,op,now=tc,event_id='replace-confirm',evidence=_good_confirm_evidence(tc,delivered_ml=0.1,flow_ml_per_min=1,execution_duration_s=6))
    assert result['status']=='confirmed' and result['reservation_ml']==0 and result['delivered_ml']==0.1
    after=assert_persisted_accounting_exact(sim,one,tc,sim._timezone(one['farm']))
    assert after['_exact_daily_used']==Fraction(148)+2*Fraction(0.1)==before['_exact_daily_used']
    snapshot=dump(store);duplicate=_confirm(sim,op,now=tc,event_id='replace-confirm',evidence=_good_confirm_evidence(tc,delivered_ml=0.1,flow_ml_per_min=1,execution_duration_s=6))
    assert duplicate['duplicate'] and dump(store)==snapshot


def test_actual_configured_trusted_timezone_reservation_and_confirmation_day(tmp_path,monkeypatch):
    from zoneinfo import ZoneInfo
    locations=tmp_path/'farm-locations.json';locations.write_text(json.dumps({'farms':{'al_zahra':{'timezone':'Africa/Cairo'}}}))
    monkeypatch.setenv('AGRISENCE_FARM_LOCATIONS',str(locations))
    # June Cairo is UTC+3; actual local midnight occurs while the real
    # operation is active, not when the UTC calendar changes.
    now=datetime(2026,6,2,20,59,0,tzinfo=timezone.utc);store=GreenhouseStore(tmp_path/'db');sim=PumpSimulation(store);op=_create(sim,now=now)
    assert sim._timezone(op['farm'])==ZoneInfo('Africa/Cairo')
    for n in (0,61):
        snap=assert_persisted_accounting_exact(sim,op,now+timedelta(seconds=n),sim._timezone(op['farm']))
        assert snap['_exact_daily_used']==150
    op=_ack(sim,op,now=now+timedelta(seconds=1));op=_start(sim,op,now=now+timedelta(seconds=2));op=_stop(sim,op,now=now+timedelta(seconds=86));t=now+timedelta(seconds=87)
    out=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t));assert out['status']=='confirmed'
    snap=assert_persisted_accounting_exact(sim,op,t,sim._timezone(op['farm']))
    assert snap['today']=='2026-06-03' and snap['_exact_daily_used']==148
    assert snap['_exact_cycle_used']==148
