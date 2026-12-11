import sys, os, pathlib, tempfile
from datetime import datetime, timezone
BACKEND = pathlib.Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/'
                       'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
sys.path[:0] = [str(BACKEND), str(BACKEND / 'tests')]
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
from tests.test_f03_cp03_connected import _vent_inputs, NOW, FARM, PLOT
at = datetime.fromisoformat(NOW.replace('Z','+00:00'))
tmp = pathlib.Path(tempfile.mkdtemp()); vent = VentSimulation(GreenhouseStore(tmp/'v.sqlite'))
vent.initialize_state(farm=FARM, plot=PLOT, window='a', state='closed', quality='ok',
     initialization_evidence={'provenance':'synthetic_fixture','synthetic':True}, event_id='i',
     simulation=True, simulation_confirmed=True, now=at)
f = _vent_inputs('a', now=at)
print('cwd      =', os.getcwd())
print('resolves to profile:', (pathlib.Path('config/profiles_dynamic_draft.json')).resolve(), 'exists=', pathlib.Path('config/profiles_dynamic_draft.json').exists())
try:
    vent.create_operation(event_id='ev', farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
        environment='greenhouse', weather_safety=f['weather_safety'], air_t=f['air_t'],
        air_rh=f['air_rh'], outside_t=f['outside_t'], outside_rh=f['outside_rh'],
        desired_state='open', window='a', now=at, simulation=True, simulation_confirmed=True)
    print('RESULT: AUTHORIZED from cwd', os.getcwd())
except Exception as exc:
    print('RESULT: REFUSED from cwd', os.getcwd(), '->', str(exc)[:120])
