"""Standalone reproduction of the single F03 population failure observed on the
qualified runtime. Reads only; no repository file is modified."""
import sys, pathlib, tempfile
from datetime import datetime, timedelta, timezone
BACKEND = pathlib.Path('/home/user/Agrisence/Agrisence/AgriSense_WORKSPACE/'
                       'AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2')
sys.path[:0] = [str(BACKEND), str(BACKEND / 'tests')]
from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation
import iot.f03_domain as domain, iot.f03_outbox as outbox, iot.f03_ledger as ledger
import iot.f03_schema as schema
from tests.test_f03_cp03_connected import (_init_window, _vent_inputs, _vent_clock,
                                           _window_command, _owned_root_for, _links,
                                           NOW, FARM, PLOT)
from tests.test_f03_cp03_entry import scope

print('dispatch NOW (frozen in the fixture) :', NOW)
print('_vent_clock()  (wall clock, today)  :', _vent_clock().isoformat())
skew = datetime.fromisoformat(NOW.replace('Z','+00:00')) - _vent_clock()
print('reading instant - dispatch instant   :', skew)
print()
tmp = pathlib.Path(tempfile.mkdtemp()); vent = VentSimulation(GreenhouseStore(tmp / 'vent.sqlite'))
root = tmp / 'ledger'; root.mkdir(); root.chmod(0o700)
with schema.admit_owned(_owned_root_for(root, environment='sim')) as conn:
    _init_window(vent, 'a'); links = _links(conn)
    _window_command(conn, window='a', request_id='req-a')
    claim = outbox.claim_next(conn, owner_token='w-a', now_utc=NOW)
    adapter = domain.ConnectedWindowAdapter(vent=vent, links=links, farm=FARM, plot=PLOT,
                                            window='a',
                                            inputs=lambda when: _vent_inputs('a', now=when))
    outcome = outbox.dispatch(conn, claim, adapter, now_utc=NOW)
    print('WINDOW A OUTCOME  :', outcome.outcome)
    print('WINDOW A REASON   :', getattr(outcome, 'reason', None))
    print('WINDOW A DETAIL   :', str(getattr(outcome, 'detail', ''))[:400])
