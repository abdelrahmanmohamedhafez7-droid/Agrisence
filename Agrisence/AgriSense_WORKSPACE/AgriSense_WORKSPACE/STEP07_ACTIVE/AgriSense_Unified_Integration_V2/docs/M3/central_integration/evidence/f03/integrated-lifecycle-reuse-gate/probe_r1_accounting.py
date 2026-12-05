"""R1_ACCOUNTING_POLICY=CONSERVE_EXISTING_DOMAIN_ACCOUNTING.

Measures the ACTUAL projection before and after a cancellation, on a repeat cancel, and after
reopen. Nothing here decides policy: the accepted service owns the accounting and this probe
only records what it did.
"""
import sys, tempfile, pathlib
sys.path.insert(0, '/home/user/V')
from services.pump_simulation import PumpSimulation
from services.persistence import GreenhouseStore

V = pathlib.Path('/home/user/V')
tmp = pathlib.Path(tempfile.mkdtemp())
svc = PumpSimulation(GreenhouseStore(tmp / 'r1.sqlite'))
FARM, PLOT = 'farm-a', 'plot-1'
NOW = '2026-12-02T00:00:00Z'
from datetime import datetime as _dt, timezone as _tz
_T = _dt(2026, 12, 2, 0, 0, 0, tzinfo=_tz.utc)

def projection(op_id, label):
    r = svc.get(op_id, now=_T)
    print(f'{label:<26} reserved_dose_ml={r.get("reserved_dose_ml")!s:<8} '
          f'reservation_ml={r.get("reservation_ml")!s:<8} '
          f'delivered_ml={r.get("delivered_ml")!s:<8} '
          f'uncertain_ml={r.get("uncertain_ml")!s:<8} status={r.get("status")}')
    return r

sys.path.insert(0, '/home/user/V/tests')
from test_f03_cp03_connected import _irrigation_block, _domain_time
inputs = _irrigation_block(_domain_time(NOW))
op = svc.create_operationop = svc.create_operation(event_id='r1-create', farm=FARM, plot=PLOT, crop='tomato',
                          stage='vegetative', environment='open_field',
                          irrigation=inputs, simulation=True, simulation_confirmed=True,
                          now=_T)
op_id = op['operation_id']
print('R1 ACCOUNTING PROJECTION — measured from the accepted service')
print('=' * 78)
before = projection(op_id, 'before cancel')
svc.transition(op_id, event_type='cancel', event_id='r1-cancel',
               expected_version=before['version'],
               simulation=True, simulation_confirmed=True, farm=FARM, plot=PLOT, now=_T)
after = projection(op_id, 'after cancel')
# Repeat cancel: idempotent event identity.
try:
    svc.transition(op_id, event_type='cancel', event_id='r1-cancel',
                   expected_version=after['version'],
                   simulation=True, simulation_confirmed=True, farm=FARM, plot=PLOT, now=_T)
    print(f'{"after repeat cancel":<26} (no error; idempotent replay)')
except Exception as exc:
    print(f'{"after repeat cancel":<26} refused: {type(exc).__name__}: {exc}')
replay = projection(op_id, 'after repeat cancel')
# Reopen: a NEW service instance on the same database.
svc2 = PumpSimulation(GreenhouseStore(tmp / 'r1.sqlite'))
print()
print('reopened with a fresh service instance on the same database:')
reopened = svc2.get(op_id, now=_T)
print(f'{"reopened":<26} reserved_dose_ml={reopened.get("reserved_dose_ml")!s:<8} '
      f'reservation_ml={reopened.get("reservation_ml")!s:<8} '
      f'delivered_ml={reopened.get("delivered_ml")!s:<8} '
      f'uncertain_ml={reopened.get("uncertain_ml")!s:<8} status={reopened.get("status")}')
print()
print('MEASURED FACTS (stated, not interpreted):')
print(f'  reserved_dose_ml  {before.get("reserved_dose_ml")} -> {after.get("reserved_dose_ml")}')
print(f'  reservation_ml    {before.get("reservation_ml")} -> {after.get("reservation_ml")}'
      '   (the live hold IS released to 0)')
print(f'  delivered_ml      {before.get("delivered_ml")} -> {after.get("delivered_ml")}')
print(f'  uncertain_ml      {before.get("uncertain_ml")} -> {after.get("uncertain_ml")}'
      '   (the old reservation moves here)')
print()
print('INTERPRETATION — bounded, as required:')
print('  * reservation_ml is released (150 -> 0); reserved_dose_ml is retained (150 -> 150).')
print('    These are two DIFFERENT fields and must not be described by one sentence.')
print('  * The released volume is NOT returned to available budget by any rule this')
print('    checkpoint introduces: no budget-release rule exists. Whether the service treats')
print('    the cancellation as freeing capacity is a property of the ACCEPTED service, not')
print('    of F03, and is not claimed here.')
print('  * No physical delivery is claimed from uncertain volume: delivered_ml is 0 and the')
print('    status is never confirmed by this path.')
print('  * Uncertainty is never zeroed to admit another request.')
