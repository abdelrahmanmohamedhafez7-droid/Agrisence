"""Finite causal mutants for the P1/P2/P3 guards added at F04_ENTRY_CONSUMER_GATE."""
import pathlib, subprocess, sys
V = pathlib.Path('/tmp/cand/Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2'); PY_BIN='/home/user/agrisence-a3/runtime/venv/bin/python'
T='tests/test_f03_cp03_connected.py'
M = [
 ('M1_no_live_lease_probe','iot/f03_schema.py',
  "        try:\n            _fcntl.flock(fd, _fcntl.LOCK_EX | _fcntl.LOCK_NB)\n        except BlockingIOError:",
  "        try:\n            pass\n        except BlockingIOError:",
  'test_P1_'),
 ('M2_raw_conn_accepted','iot/f03_schema.py',
  "        holder = _LIVE_HANDLES.get(id(conn))\n        if holder is None or holder.conn is not conn:",
  "        holder = _LIVE_HANDLES.get(id(conn))\n        if False:",
  'test_P1_raw_connection'),
 ('M3_stop_trusts_caller_target','iot/f03_domain.py',
  "        if origin.operation_id != target:",
  "        if False:",
  'test_P2_same_scope'),
 ('M4_stop_skips_run_link','iot/f03_domain.py',
  "        origin = self.links.get(run_command_id)\n        if origin is None:",
  "        origin = self.links.get(run_command_id)\n        if origin is None and False:",
  'test_P2_stop_naming_a_run'),
 ('M5_version_veto_before_replay','iot/f03_domain.py',
  "        # Replay reconciliation comes BEFORE the version veto",
  "        if expected_version is not None and int(record.get('version') or 0) != int(expected_version):\n            raise _refusal_before_effect('stale')\n        # Replay reconciliation comes BEFORE the version veto",
  'test_P2_stop_replay'),
 ('M6_no_abandonment_gate','iot/f03_prepare.py',
  "    if abandoned_at is None and not expired:",
  "    if False:",
  'test_P3_fresh'),
]
res=[]
for name, rel, old, new, sel in M:
    path = V/rel; orig = path.read_text()
    if orig.count(old) != 1:
        res.append((name,'NOT_APPLIED',orig.count(old))); print(f'  {name}: NOT_APPLIED (count={orig.count(old)})'); continue
    path.write_text(orig.replace(old,new,1))
    try:
        p = subprocess.run([PY_BIN,'-m','pytest',T,'-q','-k',sel,'-x'], cwd=V, capture_output=True, text=True, timeout=600)
        k = p.returncode != 0
        res.append((name,'KILLED' if k else 'SURVIVED',''))
        print(f'  {name}: {"KILLED" if k else "SURVIVED"}  [{sel}]')
    finally:
        path.write_text(orig)
killed=sum(1 for r in res if r[1]=='KILLED')
print(f'\n  {killed}/{len(res)} mutants killed')
sys.exit(0 if killed==len(res) else 1)
