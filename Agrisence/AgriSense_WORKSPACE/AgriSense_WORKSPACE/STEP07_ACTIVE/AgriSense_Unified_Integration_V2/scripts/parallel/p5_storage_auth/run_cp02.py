"""CP02 bounded executable runner for the P5 G01 authorization core.

Runs the CP02 permission/denial cases, the revocation/concurrency controls, the
audit/non-disclosure controls, the A6_INT_01 applicability controls and (unless
``--skip-causal``) the ≥3 causal authorization mutation campaign against a
disposable copy of the tested subject. Writes a machine-readable result JSON.

Classification: PROPOSED_BOUNDED_CANDIDATE / NOT_PRODUCTION_AUTHENTICATION.

Usage (from the backend root, after the executable is committed):

    python -B scripts/parallel/p5_storage_auth/run_cp02.py \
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

    from scripts.parallel.p5_storage_auth import cp02_a6_adoption as adoption
    from scripts.parallel.p5_storage_auth import cp02_audit as audit
    from scripts.parallel.p5_storage_auth import cp02_causal as causal
    from scripts.parallel.p5_storage_auth import cp02_cases as cases
    from scripts.parallel.p5_storage_auth import cp02_interface as iface
    from scripts.parallel.p5_storage_auth import cp02_revocation as revocation

    result = {
        'checkpoint': 'P5_CP02_AUTHORIZATION_AND_MEMBERSHIP_CORE',
        'classification': iface.CLASSIFICATION,
        'not_production_authentication': iface.NOT_PRODUCTION_AUTHENTICATION,
        'not_shared_api_implementation': iface.NOT_SHARED_API_IMPLEMENTATION,
        'interface_version': iface.INTERFACE_VERSION,
        'not_claimed': [
            'PRODUCTION_AUTHENTICATION', 'PRODUCTION_AUTHORIZATION',
            'PRODUCTION_IDENTITY_STORE', 'PRODUCTION_MIGRATION',
            'G01_INTEGRATED_ACCEPTANCE', 'A6_INT_01_CLOSURE',
        ],
        'runtime': _runtime_identity(),
        'cases': {},
        'revocation': {},
        'audit': {},
        'a6_adoption': {},
        'causal': None,
        'ok': True,
    }

    try:
        for name in cases.ALL_CASE_NAMES:
            rec = cases.run_case_full(name)
            ok = (rec['reason_class'] == rec['expected_reason']
                  and rec['audit_rows_added'] == 1
                  and rec['audit_matches_decision'] is True)
            if rec['expected_reason'] != 'ALLOW':
                ok = ok and rec['domain_unchanged'] and rec['allowed'] is False
            result['cases'][name] = {
                'expected_reason': rec['expected_reason'],
                'reason_class': rec['reason_class'],
                'public_reason': rec['public_reason'],
                'allowed': rec['allowed'],
                'domain_unchanged': rec['domain_unchanged'],
                'audit_rows_added': rec['audit_rows_added'],
                'audit_matches_decision': rec['audit_matches_decision'],
                'ok': ok,
            }
            if not ok:
                result['ok'] = False
    except Exception as exc:  # record the failure, do not hide it
        result['ok'] = False
        result['cases_error'] = f'{type(exc).__name__}: {exc}'

    try:
        result['revocation'] = {
            'persists_across_restart': revocation.control_revocation_persists_across_restart(),
            'before_linearization': revocation.control_revocation_before_linearization(),
            'in_flight_after_linearization': revocation.control_in_flight_revocation_after_linearization(),
            'role_downgrade': revocation.control_role_downgrade(),
            'unrelated_tenant_unaffected': revocation.control_unrelated_tenant_unaffected(),
            'device_grant_revocation': revocation.control_device_grant_revocation(),
        }
        rev = result['revocation']
        if not (rev['persists_across_restart']['revoked_after_restart_allowed'] is False
                and rev['before_linearization']['operation_allowed'] is False
                and rev['in_flight_after_linearization']['in_flight_operation_allowed'] is True
                and rev['in_flight_after_linearization']['next_operation_allowed'] is False
                and rev['role_downgrade']['after_allowed'] is False
                and rev['unrelated_tenant_unaffected']['other_tenant_user_allowed'] is True
                and rev['device_grant_revocation']['after_allowed'] is False):
            result['ok'] = False
    except Exception as exc:
        result['ok'] = False
        result['revocation_error'] = f'{type(exc).__name__}: {exc}'

    try:
        result['audit'] = {
            'completeness_and_immutability': audit.control_audit_completeness_and_immutability(),
            'non_disclosure': audit.control_non_disclosure(),
            'refused_mutation_no_state_change': audit.control_refused_mutation_leaves_state_and_audit_consistent(),
        }
        au = result['audit']
        if not (au['completeness_and_immutability']['missing_audit_fields'] == []
                and au['completeness_and_immutability']['update_refused_by_trigger']
                and au['completeness_and_immutability']['delete_refused_by_trigger']
                and au['non_disclosure']['public_views_identical_existing_vs_nonexistent']
                and au['refused_mutation_no_state_change']['domain_unchanged']):
            result['ok'] = False
    except Exception as exc:
        result['ok'] = False
        result['audit_error'] = f'{type(exc).__name__}: {exc}'

    try:
        enforcement = adoption.run_enforcement_controls()
        actual_records = [cases.run_case_full(name) for name in cases.ALL_CASE_NAMES]
        actual_reconcile = adoption.reconcile_actual_cp02_case_records(actual_records)
        result['a6_adoption'] = {
            'a6_int_01_status': adoption.A6_INT_01_STATUS,
            'b23_specific_negative_cause': adoption.B23_SPECIFIC_NEGATIVE_CAUSE,
            'global_closure_claimed': False,
            'predicate_enforcement': {
                'positive_passed': enforcement['positive_passed'],
                'all_negative_controls_fail': enforcement['all_negative_controls_fail'],
                'results': enforcement['results'],
            },
            'applicability_summary': adoption.applicability_summary(),
            'actual_cp02_case_reconciliation': actual_reconcile,
        }
        if not (enforcement['positive_passed'] and enforcement['all_negative_controls_fail']
                and actual_reconcile['passed']):
            result['ok'] = False
    except Exception as exc:
        result['ok'] = False
        result['a6_adoption_error'] = f'{type(exc).__name__}: {exc}'

    if not args.skip_causal:
        try:
            result['causal'] = causal.run_campaign(git_root)
            if not (result['causal']['all_detected'] and result['causal']['all_restored']):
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
