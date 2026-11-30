#!/usr/bin/env python3
"""Interim fail-closed S3-R6/R7 audit; not a substitute for the missing oracle.

The bounded pytest outcome and descriptive historical ledger are real inputs.
The explicit unestablished checks must be replaced by executable independent
proofs before this audit can ever report completion. R5 audit stays untouched.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
MATRIX = ROOT / 'config/f02_b3_2_feature_contracts.json'
# These are bounded independent probes, not the complete nine-consumer proof.
PROOF_TESTS = (
    'tests/test_f02_b3_2_s3_r6.py',
    'tests/test_f02_b3_2_s3_r7.py',
)
UNESTABLISHED = (
    'ventilation_modern_and_legacy_dynamic_profile_grammar',
    'rule4_simulation_non_string_profile_key_disposition',
    'independent_all_nine_consumers_bidirectional_semantics_and_carriers',
    'independent_all_supported_paths_and_ambiguities',
)


def ledger_issues(matrix):
    rows = matrix.get('s3_contract_coverage')
    if not isinstance(rows, list) or not rows:
        return ['missing S3 ledger']
    issues = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            issues.append(f'row {index}: not an object')
            continue
        if not row.get('contract_family'):
            issues.append(f'row {index}: missing explicit family')
        if str(row.get('validation', '')).startswith('legacy input follows '):
            issues.append(f'row {index}: generic validation')
        for key in ('consumer', 'path_pattern', 'feature', 'category', 'representation',
                    'applicability', 'validation', 'missing_behavior',
                    'source_method_profile_time_quality_scope', 'authority_restriction', 'test'):
            if not row.get(key):
                issues.append(f'row {index}: missing {key}')
    return issues


def completion_status(issues, pytest_exit, unresolved):
    return not issues and pytest_exit == 0 and not unresolved


def main():
    try:
        matrix = json.loads(MATRIX.read_text(encoding='utf-8'))
        issues = ledger_issues(matrix)
    except (OSError, ValueError, TypeError) as exc:
        print(f'MATRIX=FAIL ({type(exc).__name__})')
        return 1
    print('HISTORICAL_S3_ROWS=', len(matrix.get('s3_contract_coverage', [])), flush=True)
    print('DESCRIPTIVE_LEDGER_ISSUES=', len(issues), flush=True)
    for issue in issues:
        print('LEDGER_ISSUE=', issue, flush=True)
    with tempfile.TemporaryDirectory(prefix='agrisence-r6-audit-') as directory:
        env = os.environ.copy()
        env['AGRISENCE_DB_PATH'] = str(Path(directory) / 'app.sqlite')
        cmd = [sys.executable, '-m', 'pytest', '-q', *PROOF_TESTS, '--tb=short']
        print('INDEPENDENT_BOUNDED_TEST_DB=', env['AGRISENCE_DB_PATH'], flush=True)
        print('INDEPENDENT_BOUNDED_TEST_COMMAND=', ' '.join(cmd), flush=True)
        try:
            code = subprocess.run(cmd, cwd=ROOT, env=env, check=False).returncode
        except OSError as exc:
            print('INDEPENDENT_BOUNDED_TEST_ERROR=', type(exc).__name__, flush=True)
            code = 1
    print('INDEPENDENT_BOUNDED_TEST_EXIT=', code, flush=True)
    for item in UNESTABLISHED:
        print('UNESTABLISHED=', item, flush=True)
    complete = completion_status(issues, code, UNESTABLISHED)
    print('STRICT_COMPLETION=' + ('PASS' if complete else 'FAIL'), flush=True)
    return 0 if complete else 1


if __name__ == '__main__':
    raise SystemExit(main())
