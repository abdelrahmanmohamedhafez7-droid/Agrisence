"""R17 known confirmation flow-conversion observation, not an acceptance proof.

Keep this historical discovery visible until the owner/reviewer disposes of
whether the existing independently defined consistency calculation must use
the original integer instead of its binary64 conversion. No cap is exceeded.
"""
from datetime import datetime,timedelta,timezone
from fractions import Fraction
import json
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from test_m3_d_pump_simulation import _irrigation_block,_create,_ack,_start,_stop,_confirm,_good_confirm_evidence


def run_confirmation(store,now,flow):
    sim=PumpSimulation(store);block=_irrigation_block(now);delivered=600479950316066.1
    block['dose'].update(dose_ml=delivered,max_daily_ml=10**15,max_cycle_ml=10**15,max_run_s=20,flow_ml_per_min=6e15)
    op=_create(sim,now=now,irrigation=block);op=_ack(sim,op,now=now+timedelta(seconds=1));op=_start(sim,op,now=now+timedelta(seconds=2));op=_stop(sim,op,now=now+timedelta(seconds=7));t=now+timedelta(seconds=8)
    out=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,delivered_ml=delivered,flow_ml_per_min=flow,execution_duration_s=5))
    return sim,op,out


def test_reproduce_original_integer_flow_crossing_existing_consistency_boundary(tmp_path):
    base=2**53;now=datetime.now(timezone.utc)
    sim,op,actual=run_confirmation(GreenhouseStore(tmp_path/'actual'),now,base+1)
    _,op0,control=run_confirmation(GreenhouseStore(tmp_path/'control'),now,base)
    assert actual['status']==control['status']=='confirmed'
    delivered=actual['delivered_ml'];threshold=Fraction(0.2)
    for original,inside in ((base,True),(base+1,False)):
        expected=Fraction(original)*5/60
        assert (abs(Fraction(delivered)-expected)<=expected*threshold)==inside
    assert float(base+1)==float(base) and delivered<=op['authorization']['decision_snapshot']['authorized_dose_ml']
    assert not actual['physical_pump_command']
    with sim.store._connect() as c:
        event=json.loads(c.execute("SELECT payload FROM pump_simulation_events WHERE event_id='evt-confirm-1'").fetchone()[0])
        assert event['evidence']['flow_ml_per_min']==base+1
