"""Known safety blocker, not an acceptance oracle for upward representation.

These tests deliberately record the currently observed defect. A correction
must replace this reproduction with a fail-closed invariant and update the
mandatory manifest; no physical actuation is performed here.
"""
import math
from datetime import datetime, timezone
from test_f02_b3_2_s3_r11_simulation import decide


def test_reproduce_simulation_binary_scale_overshoots_existing_volume_limit():
    x=math.nextafter(0.9,0.0)
    assert x<0.9 and x*10==9.0
    dose={'dose_ml':x,'wait_s':0,'max_cycle_ml':x,'max_daily_ml':x,'max_run_s':600,'flow_ml_per_min':6}
    result=decide(dose=dose,state={'daily_used_ml':0,'cycle_used_ml':0,'irrigating':False})
    assert result.details['decision']=='irrigate_recommended'
    assert result.details['dose_ml']==0.9 and result.details['dose_ml']>x
    assert result.details['pump_on'] is False and result.details['simulated'] is True


def test_reproduce_pump_binary_scale_overshoots_existing_reservation_limit(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _irrigation_block
    now=datetime.now(timezone.utc);x=math.nextafter(0.9,0.0);block=_irrigation_block(now)
    block['dose'].update(dose_ml=x,max_cycle_ml=x,max_daily_ml=x,flow_ml_per_min=6)
    op=PumpSimulation(GreenhouseStore(tmp_path/'db')).create_operation(event_id='float-boundary',farm='f',plot='p',crop='tomato',stage='vegetative',environment='open_field',irrigation=block,simulation=True,simulation_confirmed=True,now=now)
    assert op['status']=='command_created' and op['reserved_dose_ml']==0.9 and op['reserved_dose_ml']>x
    assert op['delivered_ml']==0
