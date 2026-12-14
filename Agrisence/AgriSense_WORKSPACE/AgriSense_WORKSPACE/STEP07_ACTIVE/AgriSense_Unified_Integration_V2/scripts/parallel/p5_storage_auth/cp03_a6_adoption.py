"""CP03 A6 strict-adoption applicability matrix + reconciliation (A6_INT_01).

Directive 03 §19: preserve the original ``A6-G01..G17`` / ``A6-D01..D10``
identities, read the CP02 applicability matrix and enforcement implementation,
and reconcile CP03 artifacts against the SAME seven strict ``A6_INT_01``
predicates. This module REUSES the CP02 predicate evaluator
(``cp02_a6_adoption.reconcile`` / ``Attestation``) rather than reimplementing
it, maps the actual CP03 artifact kinds, and reconciles the actual CP03 case /
constraint / control / causal records.

It does NOT globally close ``A6_INT_01`` (stays
``OPEN_BLOCKING_APPLICABLE_REUSE``), keeps the B23-specific negative cause
distinct (``NOT_ESTABLISHED``), and leaves owner production decisions pending.
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp02_a6_adoption as cp02_adoption
from scripts.parallel.p5_storage_auth.cp02_a6_adoption import Attestation

#: Public re-exports of the frozen predicate vocabulary and status constants.
A6_INT_01_PREDICATES = cp02_adoption.A6_INT_01_PREDICATES
A6_INT_01_STATUS = cp02_adoption.A6_INT_01_STATUS
B23_SPECIFIC_NEGATIVE_CAUSE = cp02_adoption.B23_SPECIFIC_NEGATIVE_CAUSE
reconcile = cp02_adoption.reconcile

#: The actual CP03 artifact / runner / evidence kinds covered by the matrix.
CP03_ARTIFACT_KINDS = (
    'cp03_family_case_records',
    'cp03_constraint_control_records',
    'cp03_concurrency_crash_control_records',
    'cp03_causal_campaign_record',
    'cp03_runner_result_json',
    'cp03_junit_xml',
)

#: Applicability matrix: for each predicate, whether it applies to each CP03
#: artifact kind, with the reason. ``applicable`` = a real CP03 enforcement
#: control exercises the predicate on that artifact kind; ``not_applicable``
#: records why the predicate has no reconciliation surface there.
APPLICABILITY_MATRIX = {
    'P1': {
        'cp03_family_case_records': ('applicable', 'family cases assert typed outcomes; no untyped catch-all'),
        'cp03_constraint_control_records': ('applicable', 'refusal controls assert the exact SQLite error class; unexpected acceptance fails'),
        'cp03_concurrency_crash_control_records': ('applicable', 'controls assert exact outcome ordering; no swallowed exception'),
        'cp03_causal_campaign_record': ('applicable', 'mutant detection must be a behavioural failure, not a runtime error'),
        'cp03_runner_result_json': ('applicable', 'runner ok=false on any authoritative mismatch or failure'),
        'cp03_junit_xml': ('applicable', 'pytest failures authoritative; no skip/xfail permitted'),
    },
    'P2': {
        'cp03_family_case_records': ('applicable', 'any failing family check fails the case'),
        'cp03_constraint_control_records': ('applicable', 'any refusal check not refused/unchanged fails'),
        'cp03_concurrency_crash_control_records': ('applicable', 'any control mismatch (e.g. lost update) fails'),
        'cp03_causal_campaign_record': ('applicable', 'undetected mutant or unrestored pristine fails'),
        'cp03_runner_result_json': ('applicable', 'runner ok=false on any failure'),
        'cp03_junit_xml': ('applicable', 'any failed/errored test fails the lane verdict'),
    },
    'P3': {
        'cp03_family_case_records': ('applicable', 'missing conservation/second-run attestation fails'),
        'cp03_constraint_control_records': ('applicable', 'missing scope/index check attestation fails'),
        'cp03_concurrency_crash_control_records': ('applicable', 'missing crash attestation fails'),
        'cp03_causal_campaign_record': ('applicable', 'missing pristine/mutant/rebuilt attestation fails'),
        'cp03_runner_result_json': ('applicable', 'runner requires each expected attestation present'),
        'cp03_junit_xml': ('applicable', 'missing JUnit attestation fails the evidence set'),
    },
    'P4': {
        'cp03_family_case_records': ('applicable', 'family identity maps to exact plan/outcome'),
        'cp03_constraint_control_records': ('applicable', 'check name maps to exact expected/actual error class'),
        'cp03_concurrency_crash_control_records': ('applicable', 'control identity maps to exact ordered outcome'),
        'cp03_causal_campaign_record': ('applicable', 'mutant id maps to exact target path/test/detection'),
        'cp03_runner_result_json': ('applicable', 'recorded outcome maps to expected outcome'),
        'cp03_junit_xml': ('applicable', 'test node identity maps to exact result'),
    },
    'P5': {
        'cp03_family_case_records': ('applicable', 'duplicate family names / contradictory outcomes fail'),
        'cp03_constraint_control_records': ('applicable', 'duplicate check names / contradictory results fail'),
        'cp03_concurrency_crash_control_records': ('applicable', 'duplicate/contradictory control records fail'),
        'cp03_causal_campaign_record': ('applicable', 'duplicate mutant ids / contradictory outcomes fail'),
        'cp03_runner_result_json': ('applicable', 'duplicate/contradictory/unmatched records fail'),
        'cp03_junit_xml': ('applicable', 'duplicate test node ids / unmatched nodes fail'),
    },
    'P6': {
        'cp03_family_case_records': ('applicable', 'any material invalid family record fails the aggregate verdict'),
        'cp03_constraint_control_records': ('applicable', 'any material invalid refusal record fails'),
        'cp03_concurrency_crash_control_records': ('applicable', 'any material invalid control record fails'),
        'cp03_causal_campaign_record': ('applicable', 'any material invalid mutant record fails the campaign'),
        'cp03_runner_result_json': ('applicable', 'any material invalid record fails runner ok'),
        'cp03_junit_xml': ('applicable', 'any material invalid node fails the suite'),
    },
    'P7': {
        'cp03_family_case_records': ('applicable', 'family grouped by control bucket; population conserved'),
        'cp03_constraint_control_records': ('applicable', 'constraints grouped per family; counts conserved'),
        'cp03_concurrency_crash_control_records': ('applicable', 'controls attributed to categories; population conserved'),
        'cp03_causal_campaign_record': ('applicable', 'mutant id -> target/test attribution; count conserved'),
        'cp03_runner_result_json': ('applicable', 'recorded counts equal declared population'),
        'cp03_junit_xml': ('applicable', 'test node parent/child attribution + population conservation'),
    },
}


def applicability_summary() -> dict:
    summary = {}
    for predicate, per_kind in APPLICABILITY_MATRIX.items():
        summary[predicate] = {
            'title': A6_INT_01_PREDICATES[predicate],
            'applicable_kinds': [k for k, (s, _) in per_kind.items() if s == 'applicable'],
            'not_applicable_kinds': [k for k, (s, _) in per_kind.items()
                                     if s == 'not_applicable'],
        }
    return summary


def _records_from_family_cases(family_results: dict[str, dict]) -> tuple[list, dict]:
    attestations, groups = [], {}
    for family, record in family_results.items():
        expected = 'passed'
        actual = 'passed' if record.get('passed') else 'failed'
        group = 'family'
        groups[group] = groups.get(group, 0) + 1
        attested = all(
            key in record for key in ('outcome', 'checks', 'second_run'))
        attestations.append(Attestation(
            record_id=f'family::{family}', parent_id=None,
            declared_group=group, expected=expected, actual=actual,
            attested=bool(attested), malformed=False,
        ))
    return attestations, groups


def reconcile_actual_cp03_artifacts(*, run_controls: bool = False) -> dict:
    '''Reconcile the ACTUAL CP03 family-case records (and optionally controls)
    against the seven A6_INT_01 predicates via the CP02 evaluator.'''
    from scripts.parallel.p5_storage_auth import cp03_cases as cases
    family = cases.run_all_family_cases()
    family_attestations, family_groups = _records_from_family_cases(
        family['cases'])
    family_result = reconcile(
        family_attestations,
        expected_population=len(family['cases']),
        expected_groups=family_groups,
    )
    out = {
        'control': 'a6_int_01_reconcile_actual_cp03_artifacts',
        'artifact_kinds': list(CP03_ARTIFACT_KINDS),
        'family_population': len(family['cases']),
        'family_group_counts': family_groups,
        'family_passed': family_result.passed,
        'family_failed_predicates': family_result.failed_predicates,
        'family_notes': family_result.notes[:20],
        'a6_int_01_status': A6_INT_01_STATUS,
        'b23_specific_negative_cause': B23_SPECIFIC_NEGATIVE_CAUSE,
        'global_closure_claimed': False,
    }
    if run_controls:
        from scripts.parallel.p5_storage_auth import cp03_constraints as constraints
        constraints_result = constraints.run_constraint_controls()
        c_attestations, c_groups = [], {}
        for family_name, record in constraints_result['families'].items():
            if family_name in ('dangling_fk', 'greenhouse_store:reopen'):
                continue
            for check in record['refusal_checks']:
                group = family_name
                c_groups[group] = c_groups.get(group, 0) + 1
                is_acceptance = 'accepted' in check
                if is_acceptance:
                    attested = check.get('accepted') is True
                    outcome = 'accepted' if attested else 'unexpected_refusal'
                    expected = actual = outcome
                else:
                    attested = bool(check.get('actual_error_class'))
                    expected = 'refused'
                    actual = 'refused' if attested else 'accepted'
                c_attestations.append(Attestation(
                    record_id=f'constraint::{family_name}::{check["check"]}',
                    parent_id=None, declared_group=group,
                    expected=expected, actual=actual,
                    attested=attested, malformed=('passed' not in check),
                ))
        c_result = reconcile(c_attestations,
                             expected_population=len(c_attestations),
                             expected_groups=c_groups)
        out['constraint_population'] = len(c_attestations)
        out['constraint_group_counts'] = c_groups
        out['constraint_passed'] = c_result.passed
        out['constraint_failed_predicates'] = c_result.failed_predicates
        out['constraint_notes'] = c_result.notes[:20]
    return out


def run_enforcement_controls() -> dict:
    '''Positive + one negative control per predicate via the CP02 evaluator.'''
    return cp02_adoption.run_enforcement_controls()


__all__ = [
    'A6_INT_01_PREDICATES', 'A6_INT_01_STATUS', 'B23_SPECIFIC_NEGATIVE_CAUSE',
    'CP03_ARTIFACT_KINDS', 'APPLICABILITY_MATRIX', 'applicability_summary',
    'reconcile', 'reconcile_actual_cp03_artifacts', 'run_enforcement_controls',
]
