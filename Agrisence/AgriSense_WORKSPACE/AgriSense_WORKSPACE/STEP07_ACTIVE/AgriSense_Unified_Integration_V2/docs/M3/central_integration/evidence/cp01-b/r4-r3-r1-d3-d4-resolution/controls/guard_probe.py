#!/usr/bin/env python3
"""Run the REAL frozen A3 guard under suppressed startup, after launcher-style
site activation, and print its verdict.

Mirrors a3_launch.main() up to and including the gate:
    assert suppression -> verify .pth bytes -> site.addsitedir -> gate
Nothing is faked: the guard module is imported read-only and its real
preimport_gate() is executed.
"""
import importlib.util, json, os, sys
from pathlib import Path

guard_path, root, assignment, target, site_packages, pth_baseline = sys.argv[1:7]
if not (sys.flags.no_site and sys.flags.ignore_environment and sys.flags.no_user_site):
    print(json.dumps({'verdict': 'PROBE_NOT_SUPPRESSED'})); raise SystemExit(0)

# verify the pinned .pth bytes before letting site touch them (as the launcher does)
baseline = json.loads(Path(pth_baseline).read_text())
import hashlib
verified = {}
for name, meta in (baseline.get('files') or {}).items():
    p = Path(site_packages) / name
    if not p.is_file():
        print(json.dumps({'verdict': 'PROBE_PTH_MISSING', 'name': name})); raise SystemExit(0)
    verified[name] = hashlib.sha256(p.read_bytes()).hexdigest() == meta['sha256']
if not all(verified.values()):
    print(json.dumps({'verdict': 'PROBE_PTH_DRIFT', 'verified': verified})); raise SystemExit(0)

import site
site.ENABLE_USER_SITE = False
site.addsitedir(site_packages)
os.environ['PYTHONNOUSERSITE'] = '1'

spec = importlib.util.spec_from_file_location('a3_db_guard_probe', guard_path)
mod = importlib.util.module_from_spec(spec); sys.modules['a3_db_guard_probe'] = mod
spec.loader.exec_module(mod)
env = {'A3_ROOT': root + '/a3', 'A3_DB_ASSIGNMENT_ROOT': root + '/a3/db-assignments',
       'A3_LANE_PROCESS_DIR': assignment, 'AGRISENSE_DB_PATH': target,
       'A3_RUN_ID': 'causal-control', 'TMPDIR': root + '/a3/tmp',
       'PATH': '/usr/bin:/bin', 'A3_REQUIRE_SUPPRESSED_LAUNCH': '1',
       'PYTHONNOUSERSITE': '1'}
try:
    report = mod.preimport_gate(backend_root=None, env=env, exit_code=3)
    print(json.dumps({'verdict': report.get('A3_DB_GUARD'), 'reason': report.get('REASON'),
                      'pth_verified': report.get('startup', {}).get('pth_verified')}))
except SystemExit as exc:
    print(json.dumps({'verdict': 'REJECTED', 'reason': f'SystemExit({exc.code})'}))
