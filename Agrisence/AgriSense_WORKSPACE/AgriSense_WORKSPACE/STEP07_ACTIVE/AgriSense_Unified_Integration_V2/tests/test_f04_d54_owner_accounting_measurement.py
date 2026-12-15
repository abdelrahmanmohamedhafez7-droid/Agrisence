"""D54-C reproducible owner-accounting cost scaling measurement (read-only on production code).

Measures exact SQL statements, fetched rows, JSON decodes, wall-clock latency,
and exact Fraction conservation inside `PumpSimulation._usage_today_and_lifetime`
across growing historical operation counts (N = 10, 100, 1000, 5000) without
modifying `services/pump_simulation.py` or `iot/f01_contracts.py`.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from fractions import Fraction
import json
import sqlite3
import time

from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation
import services.pump_simulation as ps_mod


def _seed_owner_history(db_path, *, count: int, resource_key: str) -> PumpSimulation:
    store = GreenhouseStore(db_path)
    svc = PumpSimulation(store)
    base = datetime(2026, 12, 1, 8, 0, 0, tzinfo=timezone.utc)
    with sqlite3.connect(db_path) as conn:
        cols = [r[1] for r in conn.execute(
            'PRAGMA table_info(pump_simulation_operations)').fetchall()]
        placeholders = ','.join('?' for _ in cols)
        col_sql = ','.join(cols)
        conn.execute('BEGIN IMMEDIATE')
        for i in range(count):
            day = base + timedelta(days=(i // 5) % 10, minutes=(i % 5) * 10)
            day_iso = day.isoformat().replace('+00:00', 'Z')
            op_id = f'hist-op-{i:06d}'
            rec = {
                'operation_id': op_id,
                'resource_key': resource_key,
                'farm': 'farm-1',
                'plot': 'plot-1',
                'crop': 'tomato',
                'medium': 'soil',
                'method': 'drip',
                'environment': 'open_field',
                'status': 'confirmed',
                'version': 3,
                'proposed_dose_ml': 100.0,
                'nominal_flow_ml_per_min': 1200.0,
                'cycle_number': 1,
                'reservation_ml': 100.0,
                'delivered_ml': 100.0,
                'uncertain_ml': 0.0,
                'estimated_run_s': 5.0,
                'created_at': day_iso,
                'updated_at': day_iso,
                'created_by_event_id': f'ev-create-{i:06d}',
            }
            vals = dict(rec, payload=json.dumps(rec))
            conn.execute(
                f'INSERT INTO pump_simulation_operations ({col_sql}) VALUES ({placeholders})',
                tuple(vals.get(c) for c in cols),
            )
            conn.execute(
                """INSERT INTO pump_simulation_events (
                    event_id, operation_id, resource_key, event_type,
                    expected_version, timestamp_utc, outcome, cycle_number, payload)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                (f'ev-confirm-{i:06d}', op_id, resource_key, 'confirm', 2,
                 day_iso, 'confirmed', 1, '{}'),
            )
        # Active current cycle 2 with one today operation so exact_daily is nonzero too.
        today_iso = '2026-12-15T10:00:00Z'
        today_rec = {
            'operation_id': 'today-op-0',
            'resource_key': resource_key,
            'farm': 'farm-1',
            'plot': 'plot-1',
            'crop': 'tomato',
            'medium': 'soil',
            'method': 'drip',
            'environment': 'open_field',
            'status': 'confirmed',
            'version': 3,
            'proposed_dose_ml': 140.0,
            'nominal_flow_ml_per_min': 1200.0,
            'cycle_number': 2,
            'reservation_ml': 150.0,
            'delivered_ml': 140.0,
            'uncertain_ml': 0.0,
            'estimated_run_s': 7.0,
            'created_at': today_iso,
            'updated_at': today_iso,
            'created_by_event_id': 'ev-create-today',
        }
        vals = dict(today_rec, payload=json.dumps(today_rec))
        conn.execute(
            f'INSERT INTO pump_simulation_operations ({col_sql}) VALUES ({placeholders})',
            tuple(vals.get(c) for c in cols),
        )
        conn.execute(
            """INSERT INTO pump_simulation_events (
                event_id, operation_id, resource_key, event_type,
                expected_version, timestamp_utc, outcome, cycle_number, payload)
                VALUES (?,?,?,?,?,?,?,?,?)""",
            ('ev-confirm-today', 'today-op-0', resource_key, 'confirm', 2,
             today_iso, 'confirmed', 2, '{}'),
        )
        conn.execute(
            """INSERT OR REPLACE INTO pump_simulation_cycles (
                resource_key, cycle_number, status, budget_ml, wait_s, opened_at)
                VALUES (?, 2, 'active', 5000.0, 0, ?)""",
            (resource_key, '2026-12-15T00:00:00Z'),
        )
        conn.commit()
    return svc


def test_d54c_owner_accounting_cost_scaling_and_exact_fraction_conservation(tmp_path):
    """Measure O(N) owner accounting scaling across N=10, 100, 1000, 5000 while proving exact Fraction."""
    rk = 'v1:["farm-1","plot-1"]'
    now = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
    measurements = {}

    for n in (10, 100, 1000, 5000):
        db = tmp_path / f'owner-{n}.sqlite'
        svc = _seed_owner_history(db, count=n, resource_key=rk)
        tz = svc._timezone('farm-1')
        counts = {'sql': 0, 'rows': 0, 'json': 0}
        orig_loads = ps_mod.json.loads

        def _counted_loads(*a, **kw):
            counts['json'] += 1
            return orig_loads(*a, **kw)

        with svc.store._connect() as conn:
            class _CountedConn:
                def __init__(self, c):
                    self._c = c

                def execute(self, sql, params=()):
                    counts['sql'] += 1
                    cur = self._c.execute(sql, params)

                    class _CountedCur:
                        def __init__(self, r):
                            self._r = r

                        def fetchall(self):
                            res = self._r.fetchall()
                            counts['rows'] += len(res)
                            return res

                        def fetchone(self):
                            res = self._r.fetchone()
                            if res is not None:
                                counts['rows'] += 1
                            return res

                    return _CountedCur(cur)

                def __getattr__(self, k):
                    return getattr(self._c, k)

            ps_mod.json.loads = _counted_loads
            try:
                t0 = time.perf_counter()
                snap = svc._usage_today_and_lifetime(
                    _CountedConn(conn), rk, now, tz, exact_authorization=True)
                dt_ms = (time.perf_counter() - t0) * 1000.0
            finally:
                ps_mod.json.loads = orig_loads

        # Exact Fraction arithmetic invariants must hold identically at every history size.
        assert snap['_exact_daily_used'] == Fraction(140)
        assert snap['_exact_cycle_used'] == Fraction(140)
        assert snap['daily_used_ml'] == 140.0
        assert snap['current_cycle_usage_ml'] == 140.0
        assert snap['lifetime_used_ml'] == n * 100.0 + 140.0

        # Demonstrate exact O(N) enumeration (2 * (n + 1) JSON decodes: _usage_today_and_lifetime
        # + nested _cycle_usage both calling _row_for_resource).
        assert counts['json'] == 2 * (n + 1)
        measurements[n] = {
            'sql_statements': counts['sql'],
            'rows_fetched': counts['rows'],
            'json_decodes': counts['json'],
            'elapsed_ms': round(dt_ms, 2),
        }

    print('D54C_OWNER_ACCOUNTING_SCALING', json.dumps(measurements, sort_keys=True))
    # Confirm linear growth with historical operations on the unmodified owner service.
    assert measurements[5000]['rows_fetched'] > 40 * measurements[100]['rows_fetched']
    assert measurements[5000]['json_decodes'] == 10002
