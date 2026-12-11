import sys, pathlib, tempfile, json
from datetime import datetime, timedelta, timezone
BACKEND = pathlib.Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/'
                       'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
sys.path[:0] = [str(BACKEND), str(BACKEND / 'tests')]
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation, _local_daypart_dt
from services.vent_simulation import evaluate_vent_decision
from tests.test_f03_cp03_connected import _vent_inputs, NOW, FARM, PLOT
NOW_DT = datetime.fromisoformat(NOW.replace('Z','+00:00'))
wall = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
for label, at in (('frozen 2026-12-06T00:00Z', NOW_DT), ('today noon', wall)):
    f = _vent_inputs('a', now=at)
    print('==', label, '| local daypart instants:', _local_daypart_dt(at, 'farm'), '| weather ts:', f['weather_safety']['timestamp'])
    d = evaluate_vent_decision(crop='tomato', stage='vegetative',
        local_dt=_local_daypart_dt(at, 'farm'), environment='greenhouse',
        air_t=f['air_t'], air_rh=f['air_rh'], outside_t=f['outside_t'], outside_rh=f['outside_rh'],
        reported_state={'state': 'closed', 'quality': 'ok'}, weather_safety=f['weather_safety'],
        farm=FARM, plot=PLOT, window='a', reference_now=at)
    print('   status =', d.get('status'), '| reason =', str(d.get('reason') or d.get('reasons'))[:160])
