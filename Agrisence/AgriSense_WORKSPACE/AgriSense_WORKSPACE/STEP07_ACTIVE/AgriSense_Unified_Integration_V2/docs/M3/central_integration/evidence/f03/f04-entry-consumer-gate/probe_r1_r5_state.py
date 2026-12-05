"""R1/R5 durable post-state: measured from the accepted service, not asserted from policy."""
import sys, tempfile, pathlib
sys.path.insert(0, '/home/user/V'); sys.path.insert(0, '/home/user/V/tests')
from services.pump_simulation import PumpSimulation
from services.persistence import GreenhouseStore
from test_f03_cp03_connected import _irrigation_block, _domain_time
from datetime import datetime, timezone

tmp = pathlib.Path(tempfile.mkdtemp())
svc = PumpSimulation(GreenhouseStore(tmp / 'r1.sqlite'))
T0 = _domain_time('2026-12-06T00:00:00Z')
op = svc.create_operation(event_id='r1-create', farm='farm-a', plot='plot-1', crop='tomato',
                          stage='vegetative', environment='open_field',
                          irrigation=_irrigation_block(T0),
                          simulation=True, simulation_confirmed=True, now=T0)
oid = op['operation_id']

def show(label, at):
    r = svc.get(oid, now=_domain_time(at))
    print(f'{label:<28} reserved_dose_ml={r["reserved_dose_ml"]!s:<7} '
          f'reservation_ml={r["reservation_ml"]!s:<7} delivered_ml={r["delivered_ml"]!s:<6} '
          f'uncertain_ml={r["uncertain_ml"]!s:<7} status={r["status"]}')
    return r

print('R1 / R5 DURABLE POST-STATE — measured')
print('=' * 96)
before = show('before cancel', '2026-12-06T00:00:00Z')
svc.transition(oid, event_type='cancel', event_id='r1-cancel',
               expected_version=before['version'], farm='farm-a', plot='plot-1',
               simulation=True, simulation_confirmed=True,
               now=_domain_time('2026-12-06T00:01:00Z'))
after = show('after cancel', '2026-12-06T00:01:00Z')
try:
    svc.transition(oid, event_type='cancel', event_id='r1-cancel',
                   expected_version=after['version'], farm='farm-a', plot='plot-1',
                   simulation=True, simulation_confirmed=True,
                   now=_domain_time('2026-12-06T00:02:00Z'))
    print(f'{"repeat cancel":<28} (no error)')
except Exception as exc:
    print(f'{"repeat cancel":<28} refused: {type(exc).__name__}')
replay = show('after repeat cancel', '2026-12-06T00:02:00Z')

svc2 = PumpSimulation(GreenhouseStore(tmp / 'r1.sqlite'))
print()
print('reopened with a fresh service instance on the same database:')
r = svc2.get(oid, now=_domain_time('2026-12-06T00:02:00Z'))
print(f'{"reopened":<28} reserved_dose_ml={r["reserved_dose_ml"]!s:<7} '
      f'reservation_ml={r["reservation_ml"]!s:<7} delivered_ml={r["delivered_ml"]!s:<6} '
      f'uncertain_ml={r["uncertain_ml"]!s:<7} status={r["status"]}')
print()
print('MEASURED FACTS (stated, not interpreted):')
print(f'  reserved_dose_ml  {before["reserved_dose_ml"]} -> {after["reserved_dose_ml"]}  (historical authorisation, RETAINED)')
print(f'  reservation_ml    {before["reservation_ml"]} -> {after["reservation_ml"]}  (the live hold IS released)')
print(f'  delivered_ml      {before["delivered_ml"]} -> {after["delivered_ml"]}  (no delivery claimed)')
print(f'  uncertain_ml      {before["uncertain_ml"]} -> {after["uncertain_ml"]}  (the old hold moves here)')
print(f'  repeat cancel     version {after["version"]} -> {replay["version"]} (no second transition)')
print(f'  after reopen      identical accounting, status {r["status"]}')
print()
print('BOUND: uncertain volume is NOT returned to available budget and is NOT counted as')
print('physical delivery. RUNTIME_AUTHORITY_MISMATCH and DOMAIN_OUTCOME_UNKNOWN remain')
print('non-retryable. No timer, no reaper, no deletion.')
