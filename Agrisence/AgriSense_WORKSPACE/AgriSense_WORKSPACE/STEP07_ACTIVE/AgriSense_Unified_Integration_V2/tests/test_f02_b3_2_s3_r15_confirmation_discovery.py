"""Mandatory invariant for the R15 confirmed-delivery hard-cap reproduction."""
import math
from datetime import datetime, timedelta, timezone


def test_reproduce_confirmation_accepts_synthetic_delivery_above_immutable_authorization(tmp_path):
    from services.persistence import GreenhouseStore
    from services.pump_simulation import PumpSimulation
    from test_m3_d_pump_simulation import _full_run,_confirm,_good_confirm_evidence
    sim=PumpSimulation(GreenhouseStore(tmp_path/'db'));now=datetime.now(timezone.utc)
    op,_=_full_run(sim,now=now);auth=op['authorization']['decision_snapshot']['authorized_dose_ml']
    delivered=math.nextafter(auth,math.inf);t=now+timedelta(seconds=87)
    result=_confirm(sim,op,now=t,evidence=_good_confirm_evidence(t,delivered_ml=delivered))
    assert result['status']=='failed' and result['delivered_ml']==0
    assert result['simulated'] and not result['physical_pump_command']
