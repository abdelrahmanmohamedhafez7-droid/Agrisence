"""R14 historical reproductions converted to R15 mandatory safety invariants.

Original inputs and node identities are preserved; historical defect output
remains in the committed R14 evidence. No physical actuation is performed.
"""
import math
import pytest
from datetime import datetime, timezone
from test_f02_b3_2_s3_r11_simulation import decide


def test_reproduce_simulation_binary_scale_overshoots_existing_volume_limit():
    x=math.nextafter(0.9,0.0)
    assert x<0.9 and x*10==9.0
    dose={'dose_ml':x,'wait_s':0,'max_cycle_ml':x,'max_daily_ml':x,'max_run_s':600,'flow_ml_per_min':6}
    result=decide(dose=dose,state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False})
    assert result.status=='insufficient_data' and result.details['decision']=='insufficient_data'
    assert result.details['pump_on'] is False and result.details['simulated'] is True
    assert result.details['irrigating_next'] is False and 'dose_ml' not in result.details


def test_reproduce_pump_binary_scale_overshoots_existing_reservation_limit(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation,PumpSimulationError
    from test_f02_b3_2_s3_r2 import dump
    from test_m3_d_pump_simulation import _irrigation_block
    now=datetime.now(timezone.utc);x=math.nextafter(0.9,0.0);block=_irrigation_block(now)
    block['dose'].update(dose_ml=x,max_cycle_ml=x,max_daily_ml=x,flow_ml_per_min=6)
    store=GreenhouseStore(tmp_path/'db');before=dump(store)
    with pytest.raises(PumpSimulationError,match='not a positive irrigation recommendation'):
        PumpSimulation(store).create_operation(event_id='float-boundary',farm='f',plot='p',crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    assert dump(store)==before
