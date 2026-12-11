"""Causal controls for the R1 fixture correction (isolated, disposable store)."""
import sys, os, tempfile, pathlib, datetime as _dt
V2 = '/tmp/dateproof/AgriSense'
os.chdir(V2); sys.path.insert(0, V2); sys.path.insert(0, V2 + '/tests')
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation, VentSimulationError
import tests.test_f03_cp03_connected as T
from tests.test_f03_cp03_connected import _init_window, _vent_inputs, NOW, FARM, PLOT

def fresh():
    d = pathlib.Path(tempfile.mkdtemp()); return VentSimulation(GreenhouseStore(d/'v.sqlite'))

def dispatch(vent, when, window='a'):
    f = _vent_inputs(window, now=when)
    return vent.create_operation(event_id='ev', farm=FARM, plot=PLOT, crop='tomato',
        stage='vegetative', environment='greenhouse', weather_safety=f['weather_safety'],
        air_t=f['air_t'], air_rh=f['air_rh'], outside_t=f['outside_t'],
        outside_rh=f['outside_rh'], desired_state='open', window=window,
        now=when, simulation=True, simulation_confirmed=True)

NOW_DT = T._domain_time()

print('C1  default init == NOW-10min (unchanged lead)')
v = fresh(); _init_window(v, 'a')
with v.store._connect() as c:
    row = c.execute("SELECT initialization_timestamp, last_confirmed_transition_at FROM vent_simulation_states WHERE resource_key LIKE '%\"a\"]'").fetchone()
print("    persisted init ts =", row[0], "| last_confirmed =", row[1], "| expected init", (NOW_DT - _dt.timedelta(minutes=10)).isoformat())

print('C2  default init then dispatch at NOW -> AUTHORIZED (the corrected control)')
v = fresh(); _init_window(v, 'a')
r = dispatch(v, NOW_DT); print('    operation created:', r['operation_id'][:20], 'state:', r['status'] if 'status' in r else '(created)')

print('C3  new now= parameter is honoured (explicit instant)')
explicit = NOW_DT - _dt.timedelta(minutes=20)
v = fresh(); _init_window(v, 'a', now=explicit)
with v.store._connect() as c:
    row = c.execute("SELECT initialization_timestamp, last_confirmed_transition_at FROM vent_simulation_states WHERE resource_key LIKE '%\"a\"]'").fetchone()
print('    persisted init ts =', row[0], '| expected', explicit.isoformat(), '| match:', row[0] == explicit.isoformat())

print('C4  future init (NOW+10min) is still REFUSED -- the future-timestamp guard is intact')
v = fresh(); _init_window(v, 'a', now=NOW_DT + _dt.timedelta(minutes=10))
try:
    dispatch(v, NOW_DT); print('    UNEXPECTED: authorized')
except VentSimulationError as e:
    print('    REFUSED:', str(e)[:78])

print('C5  zero lead (init == NOW) violates min_closed_dwell_s=300 -> REFUSED')
v = fresh(); _init_window(v, 'a', now=NOW_DT)
try:
    dispatch(v, NOW_DT); print('    UNEXPECTED: authorized')
except VentSimulationError as e:
    print('    REFUSED:', str(e)[:78])

print('C6  night-time refusal preserved: dispatch at 23:00 local still refused')
night = NOW_DT.replace(hour=23, minute=0)
v = fresh(); _init_window(v, 'a', now=night - _dt.timedelta(minutes=10))
try:
    dispatch(v, night); print('    UNEXPECTED: authorized')
except VentSimulationError as e:
    print('    REFUSED:', str(e)[:78])
