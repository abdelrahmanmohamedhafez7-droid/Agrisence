"""Vary ONLY the window initialization instant; everything else held fixed."""
import sys, pathlib, tempfile
from datetime import datetime, timedelta, timezone
BACKEND = pathlib.Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/'
                       'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
sys.path[:0] = [str(BACKEND), str(BACKEND / 'tests')]
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
from tests.test_f03_cp03_connected import _vent_inputs, NOW, FARM, PLOT

NOW_DT = datetime.fromisoformat(NOW.replace('Z', '+00:00'))
wallclock_noon = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)

def arm(label, init_at):
    tmp = pathlib.Path(tempfile.mkdtemp()); vent = VentSimulation(GreenhouseStore(tmp/'v.sqlite'))
    vent.initialize_state(farm=FARM, plot=PLOT, window='a', state='closed', quality='ok',
                          initialization_evidence={'provenance':'synthetic_fixture','synthetic':True},
                          event_id='init-a', simulation=True, simulation_confirmed=True, now=init_at)
    f = _vent_inputs('a', now=NOW_DT)
    try:
        r = vent.create_operation(event_id='ev-1', farm=FARM, plot=PLOT, crop='tomato',
                                  stage='vegetative', environment='greenhouse',
                                  weather_safety=f['weather_safety'], air_t=f['air_t'],
                                  air_rh=f['air_rh'], outside_t=f['outside_t'],
                                  outside_rh=f['outside_rh'], desired_state='open', window='a',
                                  now=NOW_DT, simulation=True, simulation_confirmed=True)
        print(f'{label:<52} init={init_at.isoformat():<26} -> AUTHORIZED')
    except Exception as exc:
        print(f'{label:<52} init={init_at.isoformat():<26} -> REFUSED {type(exc).__name__}: {str(exc)[:90]}')

arm('init 10 min BEFORE the frozen dispatch instant', NOW_DT - timedelta(minutes=10))
arm('init 10 min before _vent_clock() (today noon)', wallclock_noon - timedelta(minutes=10))
