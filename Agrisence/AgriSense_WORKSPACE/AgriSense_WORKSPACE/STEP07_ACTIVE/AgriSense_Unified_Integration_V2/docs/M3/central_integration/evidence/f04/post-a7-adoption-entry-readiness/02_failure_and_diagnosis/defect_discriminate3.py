import sys, pathlib, tempfile
from datetime import datetime, timedelta, timezone
BACKEND = pathlib.Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/'
                       'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
sys.path[:0] = [str(BACKEND), str(BACKEND / 'tests')]
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
from tests.test_f03_cp03_connected import _vent_inputs, NOW, FARM, PLOT
import iot.f03_domain as domain

NOW_DT = datetime.fromisoformat(NOW.replace('Z', '+00:00'))
wall = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)

for label, at in (('frozen dispatch instant 2026-12-06T00:00Z', NOW_DT),
                  ('_vent_clock() today noon', wall)):
    tmp = pathlib.Path(tempfile.mkdtemp()); vent = VentSimulation(GreenhouseStore(tmp/'v.sqlite'))
    vent.initialize_state(farm=FARM, plot=PLOT, window='a', state='closed', quality='ok',
                          initialization_evidence={'provenance':'synthetic_fixture','synthetic':True},
                          event_id='init-a', simulation=True, simulation_confirmed=True,
                          now=at - timedelta(minutes=10))
    f = _vent_inputs('a', now=at)
    from services.vent_simulation import evaluate_vent_decision
    rep = vent._project_state_conn(vent.store.connect() if hasattr(vent,'store') else None, None, FARM, PLOT, now=at, window='a') if False else None
    d = evaluate_vent_decision(crop='tomato', stage='vegetative',
                               local_dt=datetime.fromisoformat(domain._local_daypart_dt(at,'farm')) if False else None,
                               environment='greenhouse', air_t=f['air_t'], air_rh=f['air_rh'],
                               outside_t=f['outside_t'], outside_rh=f['outside_rh'],
                               reported_state={'state':'closed','quality':'ok'}, weather_safety=f['weather_safety'],
                               farm=FARM, plot=PLOT, window='a', reference_now=at) if False else None
    print(label, '-> attempt create_operation')
    try:
        r = vent.create_operation(event_id='ev', farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
                                  environment='greenhouse', weather_safety=f['weather_safety'],
                                  air_t=f['air_t'], air_rh=f['air_rh'], outside_t=f['outside_t'],
                                  outside_rh=f['outside_rh'], desired_state='open', window='a',
                                  now=at, simulation=True, simulation_confirmed=True)
        print('   AUTHORIZED')
    except Exception as exc:
        print('   REFUSED:', str(exc)[:160].replace('\n',' '))
