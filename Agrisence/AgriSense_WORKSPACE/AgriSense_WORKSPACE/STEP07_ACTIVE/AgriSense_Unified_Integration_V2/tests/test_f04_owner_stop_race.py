"""Demonstrate the real owner-version race that prevents safely opening F04 stop."""
from datetime import datetime, timezone

import f04_lifecycle_support as L
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
from test_f04_pump_connected import _prepare


def test_owner_get_is_not_a_cross_instance_version_fence(tmp_path):
    """A second owner instance can advance the same domain after a preflight read."""
    ledger = L.admitted_ledger(tmp_path, name='race-owner-ledger')
    db_path = tmp_path / 'race-owner-pump.sqlite'
    first = PumpSimulation(GreenhouseStore(db_path))
    second = PumpSimulation(GreenhouseStore(db_path))
    assert first.store._lock is not second.store._lock
    now = datetime.now(timezone.utc)
    iso = now.isoformat().replace('+00:00', 'Z')
    authority = _prepare(ledger, first, 'race-owner-request', now=iso)
    operation_id = authority['operation_id']
    preflight = first.get(operation_id, now=now)
    assert preflight['status'] == 'command_created'
    changed = second.transition(operation_id, event_type='acknowledge',
        event_id='race-other-owner-ack', expected_version=preflight['version'],
        farm='farm-1', plot='plot-1', simulation=True, simulation_confirmed=True,
        now=now)
    assert changed['version'] > preflight['version']
    assert first.get(operation_id, now=now)['version'] == changed['version']
