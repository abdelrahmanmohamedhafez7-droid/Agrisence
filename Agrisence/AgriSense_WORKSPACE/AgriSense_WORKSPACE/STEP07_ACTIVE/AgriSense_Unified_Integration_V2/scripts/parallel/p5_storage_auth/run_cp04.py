"""CP04 bounded executable runner (backup, restore, history and audit).

Runs, against disposable private ``p5-*`` /tmp subjects only:

  * the CP04 backup/restore/revocation controls (representative nonempty
    subjects across all four CP03 families pre/post migration; real WAL
    snapshot linearization with committed-uncheckpointed rows, a competing
    writer and an excluded uncommitted transaction; managed-F02 lease-boundary
    refusal; 15 corruption/wrong-subject refusals; 8 restore-target/source
    admissibility refusals; 6 semantic corruption refusals; revocation/restore
    trust conservation cases A-E);
  * the CP04 history, audit and pagination controls (8 controls);
  * the A6 strict-adoption reconciliation of the ACTUAL CP04 control records
    (same seven A6_INT_01 predicates as CP02/CP03);
  * unless ``--skip-causal``, the CP04 causal mutation campaign (7 mutants,
    each detected and restored on a disposable copy of the committed subject).

Classification: PROPOSED_BOUNDED_CANDIDATE /
NOT_PRODUCTION_BACKUP_RESTORE_POLICY / NOT_SHARED_API_IMPLEMENTATION /
NOT_LANE_ACCEPTANCE. Writes a machine-readable result JSON and prints it.

Usage (from the backend root, after the executable is committed):

    python -B scripts/parallel/p5_storage_auth/run_cp04.py \\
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

    from scripts.parallel.p5_storage_auth import cp04_a6_adoption as a6_adoption
    from scripts.parallel.p5_storage_auth import cp04_backup_controls as backup_controls
    from scripts.parallel.p5_storage_auth import cp04_causal as causal
    from scripts.parallel.p5_storage_auth import cp04_history as history
    from scripts.parallel.p5_storage_auth import cp04_interface as iface

    result = {
        'checkpoint': 'P5_CP04_BACKUP_RESTORE_HISTORY_AND_AUDIT',
        'classification': iface.CLASSIFICATION,
        'not_production_authentication': iface.NOT_PRODUCTION_AUTHENTICATION,
        'not_shared_api_implementation': iface.NOT_SHARED_API_IMPLEMENTATION,
        'not_production_migration': iface.NOT_PRODUCTION_MIGRATION,
        'not_production_backup_restore_policy': iface.NOT_PRODUCTION_BACKUP_RESTORE_POLICY,
        'not_lane_acceptance': iface.NOT_LANE_ACCEPTANCE,
        'interface_version': iface.INTERFACE_VERSION,
        'manifest_schema': iface.MANIFEST_SCHEMA,
        'not_claimed': [
            'PRODUCTION_BACKUP_RESTORE_POLICY', 'PRODUCTION_AUTHENTICATION',
            'PRODUCTION_REVOCATION_RECOVERY_PROTOCOL', 'OWNER_DATABASE_BACKUP',
            'INTEGRATED_WORKER_SAFETY', 'G01_INTEGRATED_ACCEPTANCE',
            'LANE_ACCEPTANCE', 'A5_A6_CLOSURE',
        ],
        'runtime': _runtime_identity(),
        'backup_restore_controls': {},
        'history_controls': {},
        'a6_adoption': {},
        'causal': None,
        'ok': True,
    }

    backup_result = None
    history_result = None
    try:
        backup_result = backup_controls.run_backup_controls()
        result['backup_restore_controls'] = {
            'passed': backup_result['passed'],
            'control_count': backup_result['control_count'],
            'summary': backup_result['summary'],
            'controls': backup_result['controls'],
        }
        if not backup_result.get('passed'):
            result['ok'] = False
    except Exception as exc:  # record the failure, never hide it
        result['ok'] = False
        result['backup_restore_controls'] = {
            'passed': False, 'error': f'{type(exc).__name__}: {exc}'}

    try:
        history_result = history.run_history_controls()
        result['history_controls'] = history_result
        if not history_result.get('passed'):
            result['ok'] = False
    except Exception as exc:
        result['ok'] = False
        result['history_controls'] = {
            'passed': False, 'error': f'{type(exc).__name__}: {exc}'}

    try:
        reconciliation = a6_adoption.reconcile_actual_cp04_artifacts(
            run_controls=False, backup_result=backup_result,
            history_result=history_result)
        result['a6_adoption'] = {
            'a6_int_01_status': reconciliation['a6_int_01_status'],
            'b23_specific_negative_cause': reconciliation['b23_specific_negative_cause'],
            'global_closure_claimed': False,
            'applicability_summary': a6_adoption.applicability_summary(),
            'actual_cp04_artifact_reconciliation': reconciliation,
        }
        if not (reconciliation['backup_result_all_passed']
                and reconciliation['history_result_all_passed']
                and reconciliation['attestation_reconciliation']['all_passed']):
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
