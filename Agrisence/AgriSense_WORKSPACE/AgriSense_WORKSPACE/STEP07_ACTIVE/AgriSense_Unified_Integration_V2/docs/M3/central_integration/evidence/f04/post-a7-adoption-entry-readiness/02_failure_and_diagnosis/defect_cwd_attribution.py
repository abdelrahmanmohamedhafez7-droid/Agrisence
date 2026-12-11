import sys, os, pathlib, tempfile, json
from datetime import datetime, timedelta
V2 = pathlib.Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
sys.path[:0] = [str(V2), str(V2 / 'tests')]
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
import services.vent_simulation as _vs
_orig=_vs.evaluate_vent_decision
def _traced(**kw):
    d=_orig(**kw)
    print('      decision:', json.dumps({k:d.get(k) for k in ('status','reasons','rule3_status')}, default=str)[:400])
    return d
_vs.evaluate_vent_decision=_traced
from tests.test_f03_cp03_connected import _vent_inputs, _vent_clock, NOW, FARM, PLOT
NOW_DT = datetime.fromisoformat(NOW.replace('Z','+00:00'))
init_at = _vent_clock() - timedelta(minutes=10)     # exactly what the failing control's fixture does
ev = _vent_inputs('a', now=_vent_clock())           # readings at the wall clock, as the fixture does
def run():
    tmp = pathlib.Path(tempfile.mkdtemp()); vent = VentSimulation(GreenhouseStore(tmp/'v.sqlite'))
    vent.initialize_state(farm=FARM, plot=PLOT, window='a', state='closed', quality='ok',
        initialization_evidence={'provenance':'synthetic_fixture','synthetic':True}, event_id='init-a',
        simulation=True, simulation_confirmed=True, now=init_at)
    try:
        r = vent.create_operation(event_id='ev', farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
            environment='greenhouse', weather_safety=ev['weather_safety'], air_t=ev['air_t'], air_rh=ev['air_rh'],
            outside_t=ev['outside_t'], outside_rh=ev['outside_rh'], desired_state='open', window='a',
            now=NOW_DT, simulation=True, simulation_confirmed=True)
        return 'AUTHORIZED  ' + r['operation_id'][:16]
    except Exception as exc:
        return 'REFUSED     ' + str(exc)[:95]
for cwd in ('/tmp', str(V2)):
    os.chdir(cwd)
    print(f'cwd={cwd}\n   -> {run()}')
