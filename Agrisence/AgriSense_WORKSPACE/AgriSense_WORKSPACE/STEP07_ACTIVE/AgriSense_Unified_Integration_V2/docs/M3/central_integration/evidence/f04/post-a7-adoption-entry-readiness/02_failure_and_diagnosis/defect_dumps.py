import sys, pathlib, tempfile, json
from datetime import datetime, timedelta
V2 = pathlib.Path('/home/user/Agrisence/Agrisense') # placeholder
V2 = pathlib.Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
sys.path[:0] = [str(V2), str(V2 / 'tests')]
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
import services.vent_simulation as vs
from tests.test_f03_cp03_connected import _vent_inputs, _vent_clock, NOW, FARM, PLOT
NOW_DT = datetime.fromisoformat(NOW.replace('Z','+00:00'))
orig = vs.evaluate_vent_decision
def traced(**kw):
    d = orig(**kw)
    print(json.dumps({k: d[k] for k in d if k in ('status','decision_code','reason','reasons','safety_blocked','safety_reasons','proposed_movement','conditions','blocked_reasons','rule3_status')}, default=str, indent=1)[:1200])
    return d
vs.evaluate_vent_decision = traced
tmp = pathlib.Path(tempfile.mkdtemp()); vent = VentSimulation(GreenhouseStore(tmp/'v.sqlite'))
vent.initialize_state(farm=FARM, plot=PLOT, window='a', state='closed', quality='ok',
    initialization_evidence={'provenance':'synthetic_fixture','synthetic':True}, event_id='init-a',
    simulation=True, simulation_confirmed=True, now=_vent_clock()-timedelta(minutes=10))
f = _vent_inputs('a', now=_vent_clock())
try:
    vent.create_operation(event_id='ev', farm=FARM, plot=PLOT, crop='tomato', stage='vegetative',
        environment='greenhouse', weather_safety=f['weather_safety'], air_t=f['air_t'], air_rh=f['air_rh'],
        outside_t=f['outside_t'], outside_rh=f['outside_rh'], desired_state='open', window='a',
        now=NOW_DT, simulation=True, simulation_confirmed=True)
    print('AUTHORIZED')
except Exception as exc:
    print('REFUSED', str(exc)[:100])
