"""Match the failing control exactly; vary ONLY the window-initialization instant."""
import sys, pathlib, tempfile, os
from datetime import datetime, timedelta, timezone
BACKEND = pathlib.Path(__file__).resolve()
V2 = pathlib.Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
sys.path[:0] = [str(V2), str(V2 / 'tests')]
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
import iot.f03_domain as domain
from tests.test_f03_cp03_connected import _vent_inputs, _vent_clock, NOW, FARM, PLOT
NOW_DT = datetime.fromisoformat(NOW.replace('Z', '+00:00'))
print('cwd =', os.getcwd())
def arm(label, init_now, dispatch_now):
    tmp = pathlib.Path(tempfile.mkdtemp()); vent = VentSimulation(GreenhouseStore(tmp/'v.sqlite'))
    vent.initialize_state(farm=FARM, plot=PLOT, window='a', state='closed', quality='ok',
        initialization_evidence={'provenance':'synthetic_fixture','synthetic':True}, event_id='init-a',
        simulation=True, simulation_confirmed=True, now=init_now)
    f = _vent_inputs('a', now=_vent_clock())
    try:
        vent.create_operation(event_id='ev', farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
            environment='greenhouse', weather_safety=f['weather_safety'], air_t=f['air_t'],
            air_rh=f['air_rh'], outside_t=f['outside_t'], outside_rh=f['outside_rh'],
            desired_state='open', window='a', now=dispatch_now, simulation=True, simulation_confirmed=True)
        print(f'{label:<58} -> AUTHORIZED')
    except Exception as exc:
        print(f'{label:<58} -> REFUSED ({str(exc)[:60]})')
arm('init=_vent_clock()-10min (as the fixture), dispatch=NOW', _vent_clock()-timedelta(minutes=10), NOW_DT)
arm('init=NOW-10min (same date as dispatch), dispatch=NOW',      NOW_DT-timedelta(minutes=10),        NOW_DT)
