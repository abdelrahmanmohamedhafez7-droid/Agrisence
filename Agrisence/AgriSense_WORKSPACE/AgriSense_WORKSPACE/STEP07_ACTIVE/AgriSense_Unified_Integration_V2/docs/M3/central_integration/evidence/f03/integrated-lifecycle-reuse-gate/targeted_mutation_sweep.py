"""Finite causal mutants for the I01/I02/I03/R2 guards added this checkpoint."""
import pathlib, subprocess, sys, shutil
V = pathlib.Path('/home/user/V')
PY_BIN = '/home/user/pr311/bin/python'
T = 'tests/test_f03_cp03_connected.py'

MUTANTS = [
    ('M1_release_before_record', 'iot/f03_schema.py',
     "                try:\n                    self.conn.close()\n                finally:\n                    # The lease is released only after the durable record is on disk.\n                    self._lock.close()",
     "                try:\n                    self.conn.close()\n                finally:\n                    self._lock.close()\n                    if not hasattr(self, '_d'):\n                        self._d = 1",
     'test_I01_release_publishes'),
    ('M2_absence_is_fresh', 'iot/f03_schema.py',
     "        record = _ownership_record(root, require_clean=True)\n        if record.get('state') == 'interrupted':",
     "        record = _ownership_record(root, require_clean=False)\n        if not record:\n            conn = _admit_open_and_verify(assignment, root)\n            _write_ownership_record(root, fingerprint=_ledger_fingerprint(conn), interrupted=False, state='active')\n            return AdmittedLedger(conn, Path(root), _acquire_lease(assignment, Path(root)))\n        if record.get('state') == 'interrupted':",
     'test_I01_missing_baseline'),
    ('M3_lookup_failure_falls_back', 'iot/f03_domain.py',
     "        except sqlite3.Error as exc:\n            raise _refusal_before_effect(",
     "        except sqlite3.Error as exc:\n            return None\n            raise _refusal_before_effect(",
     'test_I02_lookup_failure'),
    ('M4_command_link_ignored', 'iot/f03_prepare.py',
     "    if existing is not None and existing != command_id:",
     "    if False:",
     'test_I02_preparation_authorises'),
    ('M5_stop_selects_by_status', 'iot/f03_domain.py',
     "        if not target or target_version is None:",
     "        if not target:\n            rows = [o for o in (self.pump.list_operations(command.resource_key, now=domain._domain_now(now_utc)) or []) if o.get('status') == 'simulated_running']\n            target = rows[0]['operation_id'] if rows else None\n            target_version = rows[0].get('version') if rows else 1\n        if not target or target_version is None:",
     'test_I03'),
    ('M6_r2_disposes_linked', 'iot/f03_prepare.py',
     "    if state == 'linked':",
     "    if False:",
     'test_R5_linked_intent'),
    ('M7_r2_no_dispatch_proof', 'iot/f03_prepare.py',
     "    if consumed:",
     "    if False:",
     'test_R5_consumed'),
    ('M8_wire_body_not_verified', 'iot/f03_connected.py',
     "    _same('operation_id', durable[3], body.get('operation_id'))",
     "    pass",
     'test_I02_issued_wire_body'),
]

results = []
for name, rel, old, new, sel in MUTANTS:
    path = V / rel
    original = path.read_text()
    if original.count(old) != 1:
        results.append((name, 'NOT_APPLIED', f'pattern count={original.count(old)}'))
        print(f'  {name}: NOT_APPLIED (count={original.count(old)})')
        continue
    path.write_text(original.replace(old, new, 1))
    try:
        p = subprocess.run([PY_BIN, '-m', 'pytest', T, '-q', '-k', sel, '-x'],
                           cwd=V, capture_output=True, text=True, timeout=600)
        killed = p.returncode != 0
        results.append((name, 'KILLED' if killed else 'SURVIVED', ''))
        print(f'  {name}: {"KILLED" if killed else "SURVIVED"}  [{sel}]')
    except subprocess.TimeoutExpired:
        results.append((name, 'TIMEOUT', ''))
        print(f'  {name}: TIMEOUT')
    finally:
        path.write_text(original)

killed = sum(1 for r in results if r[1] == 'KILLED')
print(f'\n  {killed}/{len(results)} mutants killed')
sys.exit(0 if all(r[1] == 'KILLED' for r in results) else 1)
