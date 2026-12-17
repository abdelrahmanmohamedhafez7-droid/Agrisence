"""CP03 bounded executable runner for the P5 G01 storage/migration candidate.

Runs, against disposable 0700 ``p5-cp03-*`` /tmp subjects only:

  * the per-family migration cases (greenhouse_store, f02_iot,
    f03_command_ledger, cp02_candidate_fixture) - migrate, conservation,
    idempotent re-invoke, destination validation, accepted-validator survival
    and (for greenhouse) the accepted GreenhouseStore reopen;
  * the database-constraint enforcement controls (real refused SQL writes per
    family, query-scope index usage and value containment, dangling-FK
    fail-closed);
  * the concurrency, competing-write and crash-rollback controls (threads with
    separate connections, real ``os._exit`` child processes);
  * unless ``--skip-causal``, the CP03 causal mutation campaign (>=4 mutants,
    each detected and restored on a disposable copy of the committed subject).

Classification: PROPOSED_BOUNDED_CANDIDATE / NOT_PRODUCTION_MIGRATION /
NOT_LANE_ACCEPTANCE. Writes a machine-readable result JSON and prints it.

Usage (from the backend root, after the executable is committed):

    python -B scripts/parallel/p5_storage_auth/run_cp03.py \
        --repo-root /path/to/repo --output /path/to/result.json
"""
from __future__ import annotations

import argparse
import json
import platform
import sqlite3
import subprocess
import sys
from pathlib import Path


def _runtime_identity() -> dict:
    return {
        'python_executable': sys.executable,
        'python_version': sys.version,
        'platform': platform.platform(),
        'machine': platform.machine(),
        'sqlite_version': sqlite3.sqlite_version,
    }


def _git_root(start: Path) -> Path:
    proc = subprocess.run(
        ['git', '-C', str(start), 'rev-parse', '--show-toplevel'],
        capture_output=True, text=True,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip()).resolve()
    current = start
    while current.parent != current:
        if (current / '.git').exists():
            return current
        current = current.parent
    raise RuntimeError('could not locate the git repository root')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo-root', default=None)
    parser.add_argument('--output', default=None)
    parser.add_argument('--skip-causal', action='store_true')
    args = parser.parse_args(argv)

    backend = Path(__file__).resolve().parents[3]
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    git_root = (Path(args.repo_root).resolve() if args.repo_root
                else _git_root(backend))

    from scripts.parallel.p5_storage_auth import cp03_a6_adoption as a6_adoption
    from scripts.parallel.p5_storage_auth import cp03_cases as cases
    from scripts.parallel.p5_storage_auth import cp03_causal as causal
    from scripts.parallel.p5_storage_auth import cp03_constraints as constraints
    from scripts.parallel.p5_storage_auth import cp03_controls as controls
    from scripts.parallel.p5_storage_auth import cp03_interface as iface

    result = {
        'checkpoint': 'P5_CP03_STORAGE_AND_MIGRATIONS',
        'classification': iface.CLASSIFICATION,
        'not_production_authentication': iface.NOT_PRODUCTION_AUTHENTICATION,
        'not_shared_api_implementation': iface.NOT_SHARED_API_IMPLEMENTATION,
        'not_production_migration': iface.NOT_PRODUCTION_MIGRATION,
        'not_lane_acceptance': iface.NOT_LANE_ACCEPTANCE,
        'interface_version': iface.INTERFACE_VERSION,
        'not_claimed': [
            'PRODUCTION_MIGRATION', 'PRODUCTION_BACKUP_RESTORE_POLICY',
            'INTEGRATED_WORKER_SAFETY', 'G01_INTEGRATED_ACCEPTANCE',
            'LANE_ACCEPTANCE',
        ],
        'runtime': _runtime_identity(),
        'family_cases': {},
        'constraints': {},
        'controls': {},
        'a6_adoption': {},
        'causal': None,
        'ok': True,
    }

    try:
        fam = cases.run_all_family_cases()
        result['family_cases'] = {
            'passed': fam['passed'],
            'summary': fam['summary'],
            'cases': {
                k: {
                    'label': v.get('label'),
                    'outcome': v.get('outcome'),
                    'wrote': v.get('wrote'),
                    'source': v.get('source'),
                    'plan_result': v.get('plan_result'),
                    'version_after': v.get('version_after'),
                    'checks': v.get('checks'),
                    'second_run': v.get('second_run'),
                    'describe_after': v.get('describe_after'),
                    'conservation_problems': v.get('conservation_problems'),
                    'conservation_summary': v.get('conservation_summary'),
                    'candidate_objects': v.get('candidate_objects'),
                    'marker_rows': v.get('marker_rows'),
                    'reopen_ok': v.get('reopen_ok'),
                    'before_row_total': v.get('before_row_total'),
                    'after_row_total': v.get('after_row_total'),
                    'passed': v.get('passed'),
                    'error': v.get('error'),
                }
                for k, v in fam['cases'].items()
            },
        }
        if not fam['passed']:
            result['ok'] = False
    except Exception as exc:  # record the failure, never hide it
        result['ok'] = False
        result['family_cases'] = {'passed': False,
                                  'error': f'{type(exc).__name__}: {exc}'}

    try:
        constraint_result = constraints.run_constraint_controls()
        result['constraints'] = constraint_result
        if not constraint_result.get('passed'):
            result['ok'] = False
    except Exception as exc:
        result['ok'] = False
        result['constraints'] = {'passed': False,
                                 'error': f'{type(exc).__name__}: {exc}'}

    try:
        control_result = controls.run_causal_controls()
        result['controls'] = control_result
        if not control_result.get('passed'):
            result['ok'] = False
    except Exception as exc:
        result['ok'] = False
        result['controls'] = {'passed': False,
                              'error': f'{type(exc).__name__}: {exc}'}

    try:
        reconciliation = a6_adoption.reconcile_actual_cp03_artifacts(run_controls=True)
        result['a6_adoption'] = {
            'a6_int_01_status': reconciliation['a6_int_01_status'],
            'b23_specific_negative_cause': reconciliation['b23_specific_negative_cause'],
            'global_closure_claimed': False,
            'applicability_summary': a6_adoption.applicability_summary(),
            'actual_cp03_artifact_reconciliation': reconciliation,
        }
        if not (reconciliation['family_passed']
                and reconciliation.get('constraint_passed')):
            result['ok'] = False
    except Exception as exc:
        result['ok'] = False
        result['a6_adoption'] = {'error': f'{type(exc).__name__}: {exc}'}

    if not args.skip_causal:
        try:
            result['causal'] = causal.run_campaign(git_root)
            if not (result['causal']['all_detected']
                    and result['causal']['all_restored']):
                result['ok'] = False
        except Exception as exc:
            result['ok'] = False
            result['causal'] = {'error': f'{type(exc).__name__}: {exc}'}

    payload = json.dumps(result, indent=2, sort_keys=True, default=str)
    if args.output:
        Path(args.output).write_text(payload + '\n', encoding='utf-8')
    print(payload)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
