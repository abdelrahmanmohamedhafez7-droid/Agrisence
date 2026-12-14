"""CP01 bounded executable runner for the P5 G01 storage/auth harness.

Runs the CP01-POSITIVE, CP01-DENIAL, bounded revocation and causal-control
checks against the accepted source primitives and writes a machine-readable
result JSON. It is a development verification harness; it does not implement or
claim production authentication, authorization or migration.

Usage (from the backend root):

    python -B scripts/parallel/p5_storage_auth/run_cp01.py \
        --repo-root /path/to/repo \
        --output /path/to/result.json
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
    """Resolve the actual git repository root containing ``start``."""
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
    parser.add_argument('--repo-root', default=None,
                        help='Repository root (used for the causal subject extraction).')
    parser.add_argument('--output', default=None,
                        help='Path to write the CP01 result JSON.')
    parser.add_argument('--skip-causal', action='store_true',
                        help='Skip the causal control (it re-extracts the subject via git).')
    args = parser.parse_args(argv)

    backend = Path(__file__).resolve().parents[3]
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    git_root = (Path(args.repo_root).resolve() if args.repo_root
                else _git_root(backend))

    from scripts.parallel.p5_storage_auth import cp01_causal as causal
    from scripts.parallel.p5_storage_auth import cp01_f02_authority as f02
    from scripts.parallel.p5_storage_auth import cp01_f03_admission as f03

    result = {
        'checkpoint': 'P5_CP01',
        'classification': 'SYNTHETIC_BOUNDED_AUTHORITY_VERIFICATION',
        'not_claimed': [
            'P5_T01_AUTHENTICATED_PERMITTED_USER',
            'PRODUCTION_AUTHENTICATION',
            'PRODUCTION_AUTHORIZATION',
            'PRODUCTION_IDENTITY_STORE',
            'PRODUCTION_MIGRATION',
            'G01_INTEGRATED_ACCEPTANCE',
        ],
        'runtime': _runtime_identity(),
        'f02': {},
        'f03': {},
        'causal': None,
        'causal_unrelated_error_control': None,
        'causal_predicate_hardened': True,
        'expected_refusal': {
            'type': causal.EXPECTED_REFUSAL_TYPE,
            'reason': causal.EXPECTED_REFUSAL_REASON,
        },
        'ok': True,
    }

    try:
        result['f02']['positive'] = f02.run_positive()
        result['f02']['denials'] = f02.run_denials()
        result['f02']['revocation_bounded'] = f02.run_revocation_bounded()
        if not all(d['refused'] and d['state_unchanged'] for d in result['f02']['denials']):
            result['ok'] = False
    except Exception as exc:  # noqa: BLE001 - record the failure, do not hide it
        result['ok'] = False
        result['f02']['error'] = f'{type(exc).__name__}: {exc}'

    try:
        result['f03']['positive'] = f03.run_positive()
        result['f03']['denials'] = f03.run_denials()
        if not all(d['refused'] and d['state_unchanged'] for d in result['f03']['denials']):
            result['ok'] = False
    except Exception as exc:  # noqa: BLE001 - record the failure, do not hide it
        result['ok'] = False
        result['f03']['error'] = f'{type(exc).__name__}: {exc}'

    if not args.skip_causal:
        try:
            result['causal'] = causal.run_causal_control(git_root)
            result['causal_unrelated_error_control'] = causal.run_unrelated_error_control(git_root)
        except Exception as exc:  # noqa: BLE001 - record the failure, do not hide it
            result['ok'] = False
            result['causal'] = {'error': f'{type(exc).__name__}: {exc}'}

    payload = json.dumps(result, indent=2, sort_keys=True, default=str)
    if args.output:
        Path(args.output).write_text(payload + '\n', encoding='utf-8')
    print(payload)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
