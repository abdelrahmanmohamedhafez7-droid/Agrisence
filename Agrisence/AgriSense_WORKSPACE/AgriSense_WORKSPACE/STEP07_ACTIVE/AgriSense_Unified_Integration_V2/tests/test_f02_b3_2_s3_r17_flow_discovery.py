"""R17 historical flow reproduction, converted under the R18 owner decision.

The identical inexact input now receives controlled validation rejection; its
representable control still confirms. Historical pre-correction evidence is
retained in the R17 report and checkpoint, not presented as a current result.
"""
from datetime import datetime,timedelta,timezone
from fractions import Fraction
import json
import pytest
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation,PumpSimulationError
from test_m3_d_pump_simulation import _irrigation_block,_create,_ack,_start,_stop,_confirm,_good_confirm_evidence
from test_f02_b3_2_s3_r2 import dump


def prepare_confirmation(store,now):
    sim=PumpSimulation(store);block=_irrigation_block(now);delivered=600479950316066.1
    block['dose'].update(dose_ml=delivered,max_daily_ml=10**15,max_cycle_ml=10**15,max_run_s=20,flow_ml_per_min=6e15)
    op=_create(sim,now=now,irrigation=block);op=_ack(sim,op,now=now+timedelta(seconds=1));op=_start(sim,op,now=now+timedelta(seconds=2));op=_stop(sim,op,now=now+timedelta(seconds=7));t=now+timedelta(seconds=8)
    return sim,op,t,delivered


def run_confirmation(store,now,flow):
    sim,op,t,delivered=prepare_confirmation(store,now)
    out=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,delivered_ml=delivered,flow_ml_per_min=flow,execution_duration_s=5))
    return sim,op,out


def test_reproduce_original_integer_flow_crossing_existing_consistency_boundary(tmp_path):
    base=2**53;now=datetime.now(timezone.utc)
    store=GreenhouseStore(tmp_path/'actual');sim,op,t,delivered=prepare_confirmation(store,now);before=dump(store)
    with pytest.raises(PumpSimulationError,match='flow_ml_per_min.*exactly representable'):
        _confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,delivered_ml=delivered,flow_ml_per_min=base+1,execution_duration_s=5))
    assert dump(store)==before
    _,op0,control=run_confirmation(GreenhouseStore(tmp_path/'control'),now,base)
    assert control['status']=='confirmed' and not control['physical_pump_command']
    threshold=Fraction(0.2)
    for original,inside in ((base,True),(base+1,False)):
        expected=Fraction(original)*5/60
        assert (abs(Fraction(delivered)-expected)<=expected*threshold)==inside
    assert float(base+1)==float(base) and delivered<=op['authorization']['decision_snapshot']['authorized_dose_ml']
    with store._connect() as c:
        assert c.execute("SELECT count(*) FROM pump_simulation_events WHERE event_id='evt-confirm-1'").fetchone()[0]==0
