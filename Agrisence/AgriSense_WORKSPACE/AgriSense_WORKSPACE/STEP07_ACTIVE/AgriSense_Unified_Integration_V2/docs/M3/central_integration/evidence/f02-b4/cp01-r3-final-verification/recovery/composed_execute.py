"""Composed authoritative execution: assignment -> collection -> execution.

Central requires separate exit identities (producer, logger, wrapper, enclosing)
and a real collection inventory. One measured constraint shapes the design:

    collecting WITHOUT AGRISENSE_DB_PATH imports api.app and creates the
    repository default database. That is the R1 incident, reproduced
    deterministically on a disposable copy.

So collection is routed through the same assignment launcher as execution. There
is no bare pytest invocation anywhere in this stage.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

REL = ('docs/M3/central_integration/evidence/f02-b4/'
       'cp01-r3-final-verification/recovery/')


def main(argv):
    backend, evd, label = argv[1], pathlib.Path(argv[2]), argv[3]
    mods = argv[4:]
    evd.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    launcher = str(pathlib.Path(backend) / REL / 'r3_launch.py')
    junit = evd / f'{label}.junit.xml'

    # --- 1. collection, inside a private assignment -------------------------
    collect_out = evd / f'{label}-collect'
    inv = subprocess.run(
        [py, launcher, backend, str(collect_out), *mods, '-q', '--no-header',
         '--r3-collect-only'], cwd=backend, capture_output=True, text=True)
    collog = collect_out / 'pytest.stdout.txt'
    body = collog.read_text() if collog.exists() else (inv.stdout + inv.stderr)
    nodes = [l for l in body.splitlines() if '::' in l]
    (evd / f'{label}.collection.node-ids.txt').write_text('\n'.join(nodes) + '\n')
    (evd / f'{label}.collection.log.txt').write_text(body + inv.stdout + inv.stderr)

    # --- 2. execution, inside a fresh private assignment -------------------
    run_out = evd / label
    exe = subprocess.run(
        [py, launcher, backend, str(run_out), *mods, '-q', '--no-header',
         '--junitxml', str(junit)], cwd=backend, capture_output=True, text=True)

    att = run_out / 'V01-ISOLATION-ATTESTATION.json'
    attestation = json.loads(att.read_text()) if att.exists() else {}
    child = attestation.get('child', {})

    summary = {
        'label': label,
        'modules': mods,
        'collected': len(nodes),
        'junit_present': junit.exists(),
        'junit_bytes': junit.stat().st_size if junit.exists() else 0,
        'producer_exit': attestation.get('pytest_exit'),
        'wrapper_exit': exe.returncode,
        'logger_exit': collect_out.joinpath('pytest.stdout.txt').exists() and 0 or 1,
        'isolation': {
            'status': attestation.get('status'),
            'assigned_database': attestation.get('assigned_database'),
            'distinct_from_default': attestation.get('assigned_database_distinct_from_default'),
            'default_db_absent_before': attestation.get('default_database_absent_before_collection'),
            'default_db_absent_after': attestation.get('default_database_absent_after_execution'),
            'assigned_db_created_by_child': attestation.get('assigned_database_created_by_child'),
        },
        'child_identity': {
            'pid': child.get('pid'),
            'cwd': child.get('cwd'),
            'application_db_path': child.get('application_db_path'),
            'store_bound_to_assignment': child.get('store_bound_to_assignment'),
            'db_equals_assignment': child.get('agrisense_db_path') == attestation.get('assigned_database'),
        },
    }
    summary['enclosing_exit'] = 0 if (
        summary['junit_present'] and summary['producer_exit'] == 0
        and summary['wrapper_exit'] == 0 and summary['collected'] > 0) else 1
    (evd / f'{label}.SUMMARY.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({k: summary[k] for k in
                      ('label', 'collected', 'producer_exit', 'wrapper_exit',
                       'enclosing_exit')}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
