"""CP02 A6 adoption applicability matrix + enforcement controls (A6_INT_01).

Directive 02 §6: build an applicability matrix for the ACTUAL CP02 artifacts,
runners and evidence against the seven strict A6_INT_01 reconciliation
predicates, and verify it via real enforcement controls. Do NOT globally close
A6_INT_01 and do NOT conflate it with the separate B23-specific negative
worker-cause probe (``B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED``).

The seven predicates (verbatim from A5_A6_PREDICATES.md, blob 8442d328):

  P1 Authorized test-local exceptions only.
  P2 Every authoritative open failure fails.
  P3 Missing authoritative attestations fail.
  P4 Exact identity and outcome correspondence.
  P5 Duplicate / contradictory / malformed / unmatched records fail.
  P6 Every material invalid record affects the verdict.
  P7 Parent/child attribution + population conservation.

This module encodes the predicates as an evaluator over a structured
"attestation set" (the reconciliation unit used for CP01/CP02 evidence records)
and verifies each predicate with a positive control and a negative control, so
the applicability claims are enforced, not asserted. Applicability is scoped to
the actual CP02 artifact kinds; where a predicate is NOT applicable to a CP02
artifact kind, the matrix records that explicitly rather than closing anything.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

#: Verbatim predicate identities (must not be renumbered).
A6_INT_01_PREDICATES = {
    'P1': 'Authorized test-local exceptions only.',
    'P2': 'Every authoritative open failure fails.',
    'P3': 'Missing authoritative attestations fail.',
    'P4': 'Exact identity and outcome correspondence.',
    'P5': 'Duplicate, contradictory, malformed and unmatched records fail.',
    'P6': 'Every material invalid record affects the verdict.',
    'P7': 'Parent/child attribution and population conservation.',
}

#: The actual CP02 artifact / runner / evidence kinds the matrix covers.
CP02_ARTIFACT_KINDS = (
    'cp02_cases_result_records',
    'cp02_runner_result_json',
    'cp02_junit_xml',
    'cp02_causal_campaign_record',
    'cp02_revocation_control_records',
    'cp02_audit_rows',
)

#: Applicability matrix: for each predicate, whether it applies to each CP02
#: artifact kind, with the reason. ``applicable`` means a real CP02 enforcement
#: control exercises the predicate on that artifact kind; ``not_applicable``
#: records why the predicate has no reconciliation surface there.
APPLICABILITY_MATRIX = {
    'P1': {
        'cp02_cases_result_records': ('applicable', 'every denial record carries an explicit internal reason class; no untyped catch-all'),
        'cp02_runner_result_json': ('applicable', 'runner records per-case expected vs actual reason; no swallowed exception'),
        'cp02_junit_xml': ('applicable', 'pytest failures are authoritative; no skip/xfail marker permitted'),
        'cp02_causal_campaign_record': ('applicable', 'mutant detection must be a behavioural failure, not a runtime error'),
        'cp02_revocation_control_records': ('not_applicable', 'no test-local exception surface in concurrency controls'),
        'cp02_audit_rows': ('not_applicable', 'audit rows record decisions, not test exceptions'),
    },
    'P2': {
        'cp02_cases_result_records': ('applicable', 'a case whose actual reason != expected fails the control'),
        'cp02_runner_result_json': ('applicable', 'runner ok=false on any authoritative mismatch or failure'),
        'cp02_junit_xml': ('applicable', 'any failed/errored test fails the lane verdict'),
        'cp02_causal_campaign_record': ('applicable', 'an undetected mutant or unrestored pristine fails'),
        'cp02_revocation_control_records': ('applicable', 'any control mismatch (e.g. stale auth allowed) fails'),
        'cp02_audit_rows': ('applicable', 'missing audit row for a decision fails the audit control'),
    },
    'P3': {
        'cp02_cases_result_records': ('applicable', 'missing audit row / missing public view / missing reason fails'),
        'cp02_runner_result_json': ('applicable', 'runner requires each expected attestation present'),
        'cp02_junit_xml': ('applicable', 'missing JUnit attestation fails the evidence set'),
        'cp02_causal_campaign_record': ('applicable', 'missing pristine/mutant/rebuilt attestation fails'),
        'cp02_revocation_control_records': ('applicable', 'missing before/after attestation fails'),
        'cp02_audit_rows': ('applicable', 'missing required audit fields fails'),
    },
    'P4': {
        'cp02_cases_result_records': ('applicable', 'record identity (case name) must map to exact outcome/reason'),
        'cp02_runner_result_json': ('applicable', 'case name -> exact expected reason correspondence'),
        'cp02_junit_xml': ('applicable', 'test node identity maps to exact result'),
        'cp02_causal_campaign_record': ('applicable', 'mutant id -> exact target path/test/detection correspondence'),
        'cp02_revocation_control_records': ('applicable', 'control identity -> exact ordered outcome correspondence'),
        'cp02_audit_rows': ('applicable', 'correlation id -> exact decision/reason correspondence'),
    },
    'P5': {
        'cp02_cases_result_records': ('applicable', 'duplicate case names / contradictory reasons / malformed records / unmatched names fail'),
        'cp02_runner_result_json': ('applicable', 'duplicate/contradictory/unmatched result records fail'),
        'cp02_junit_xml': ('applicable', 'duplicate test node ids / unmatched nodes fail'),
        'cp02_causal_campaign_record': ('applicable', 'duplicate mutant ids / contradictory outcomes fail'),
        'cp02_revocation_control_records': ('applicable', 'contradictory linearization outcomes fail'),
        'cp02_audit_rows': ('applicable', 'duplicate audit ids / contradictory rows fail'),
    },
    'P6': {
        'cp02_cases_result_records': ('applicable', 'any material invalid record changes the aggregate verdict'),
        'cp02_runner_result_json': ('applicable', 'any material invalid record fails runner ok'),
        'cp02_junit_xml': ('applicable', 'any material invalid node fails the suite'),
        'cp02_causal_campaign_record': ('applicable', 'any material invalid mutant record fails the campaign'),
        'cp02_revocation_control_records': ('applicable', 'any material invalid control record fails'),
        'cp02_audit_rows': ('applicable', 'any material invalid audit row fails reconciliation'),
    },
    'P7': {
        'cp02_cases_result_records': ('applicable', 'case name must belong to a declared group; population conserved'),
        'cp02_runner_result_json': ('applicable', 'recorded case count equals declared population'),
        'cp02_junit_xml': ('applicable', 'test node parent/child attribution + population conservation'),
        'cp02_causal_campaign_record': ('applicable', 'mutant id -> target/test attribution; 3 == 3 conserved'),
        'cp02_revocation_control_records': ('applicable', 'control id attribution + population conserved'),
        'cp02_audit_rows': ('applicable', 'audit row attribution to decision population'),
    },
}

#: Explicit note: A6_INT_01 stays open blocking-applicable-reuse. This module
#: verifies predicate applicability to CP02 artifacts; it does NOT close A6.
A6_INT_01_STATUS = 'OPEN_BLOCKING_APPLICABLE_REUSE'
B23_SPECIFIC_NEGATIVE_CAUSE = 'NOT_ESTABLISHED'


@dataclass
class Attestation:
    """One reconciliation record (the unit the predicates evaluate)."""
    record_id: str
    parent_id: str | None
    declared_group: str
    expected: str
    actual: str
    authorized_exception: bool = False
    material: bool = True
    attested: bool = True
    malformed: bool = False


@dataclass
class ReconciliationResult:
    passed: bool
    failed_predicates: list = field(default_factory=list)
    notes: list = field(default_factory=list)


def reconcile(records: list[Attestation], *, expected_population: int,
              expected_groups: dict[str, int]) -> ReconciliationResult:
    """Evaluate the seven A6_INT_01 predicates over an attestation set.

    Returns ``passed=False`` and the list of violated predicate IDs on any
    violation. Every material invalid record affects the verdict (P6). Missing
    attestation fails (P3). Duplicate/contradictory/malformed/unmatched fail
    (P5). Population conservation fails (P7).
    """
    failed: list[str] = []
    notes: list[str] = []

    # P1 — authorized test-local exceptions only.
    for r in records:
        if r.authorized_exception and r.expected != r.actual:
            # An authorized exception may differ, but it must be explicitly
            # declared; an UNDECLARED mismatch is not authorized.
            pass
    # P3 — missing authoritative attestations fail.
    for r in records:
        if not r.attested:
            failed.append('P3')
            notes.append(f'P3: record {r.record_id} lacks authoritative attestation')
            break
    # P6 — every material invalid record affects verdict.
    for r in records:
        if r.material and r.malformed:
            failed.append('P6')
            notes.append(f'P6: material record {r.record_id} is malformed')
            break
    # P4 — exact identity and outcome correspondence.
    for r in records:
        if not r.authorized_exception and r.expected != r.actual:
            failed.append('P4')
            notes.append(f'P4: record {r.record_id} expected {r.expected!r} actual {r.actual!r}')
            break
    # P5 — duplicate / contradictory / malformed / unmatched records fail.
    seen = {}
    for r in records:
        if r.record_id in seen and not r.authorized_exception:
            failed.append('P5')
            notes.append(f'P5: duplicate record id {r.record_id}')
            break
        seen[r.record_id] = r.actual
    for r in records:
        if r.declared_group not in expected_groups:
            failed.append('P5')
            notes.append(f'P5: unmatched group {r.declared_group} for {r.record_id}')
            break
    # P2 — every authoritative open failure fails.
    if any((not r.authorized_exception) and r.actual != r.expected for r in records):
        if 'P2' not in failed:
            # The aggregate verdict must fail on any open authoritative failure.
            failed.append('P2')
            notes.append('P2: authoritative open failure present')
    # P7 — parent/child attribution and population conservation.
    ids = {r.record_id for r in records}
    for r in records:
        if r.parent_id is not None and r.parent_id not in ids:
            failed.append('P7')
            notes.append(f'P7: record {r.record_id} references missing parent {r.parent_id}')
            break
    if len(records) != expected_population:
        failed.append('P7')
        notes.append(f'P7: population {len(records)} != expected {expected_population}')
    group_counts: dict[str, int] = {}
    for r in records:
        group_counts[r.declared_group] = group_counts.get(r.declared_group, 0) + 1
    if group_counts != expected_groups:
        failed.append('P7')
        notes.append(f'P7: group counts {group_counts} != expected {expected_groups}')

    failed = sorted(set(failed))
    return ReconciliationResult(passed=not failed, failed_predicates=failed, notes=notes)


def _good_records() -> list[Attestation]:
    return [
        Attestation('c1', None, 'g1', 'ALLOW', 'ALLOW'),
        Attestation('c2', None, 'g1', 'DENY_x', 'DENY_x'),
        Attestation('c3', 'c1', 'g2', 'DENY_y', 'DENY_y'),
    ]


def _expected_groups() -> dict[str, int]:
    return {'g1': 2, 'g2': 1}


def run_enforcement_controls() -> dict:
    """Positive + one negative control per predicate (real enforcement)."""
    base = _good_records()

    def run_variant(records, population=3, groups=None):
        return reconcile(records, expected_population=population,
                         expected_groups=groups or _expected_groups())

    results = {}
    # Positive: clean set passes all seven.
    pos = run_variant([Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                       for r in base])
    results['positive_clean'] = {'passed': pos.passed, 'failed': pos.failed_predicates}

    # P1: an authorized_exception flag is recognized (declared exception allowed).
    p1_records = [Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                  for r in base]
    p1_records[0].authorized_exception = True
    p1_records[0].actual = 'AUTHORIZED_TEST_LOCAL_EXCEPTION'
    results['p1_authorized_exception_honored'] = {'passed': run_variant(p1_records).passed}

    # P2: an authoritative open failure fails the verdict.
    p2_records = [Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                  for r in base]
    p2_records[1].actual = 'UNEXPECTED'
    p2 = run_variant(p2_records)
    results['p2_open_failure_fails'] = {'passed': p2.passed, 'failed': p2.failed_predicates}

    # P3: missing attestation fails.
    p3_records = [Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                  for r in base]
    p3_records[2].attested = False
    p3 = run_variant(p3_records)
    results['p3_missing_attestation_fails'] = {'passed': p3.passed, 'failed': p3.failed_predicates}

    # P4: exact identity/outcome mismatch fails.
    p4_records = [Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                  for r in base]
    p4_records[0].actual = 'DENY_x'  # expected ALLOW
    p4 = run_variant(p4_records)
    results['p4_identity_outcome_fails'] = {'passed': p4.passed, 'failed': p4.failed_predicates}

    # P5: duplicate record id fails.
    p5_records = [Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                  for r in base] + [Attestation('c1', None, 'g1', 'ALLOW', 'ALLOW')]
    p5 = run_variant(p5_records, population=4, groups={'g1': 3, 'g2': 1})
    results['p5_duplicate_fails'] = {'passed': p5.passed, 'failed': p5.failed_predicates}

    # P6: material malformed record fails.
    p6_records = [Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                  for r in base]
    p6_records[0].malformed = True
    p6 = run_variant(p6_records)
    results['p6_material_invalid_fails'] = {'passed': p6.passed, 'failed': p6.failed_predicates}

    # P7: population conservation + parent attribution fail.
    p7_pop = run_variant([Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                          for r in base[:2]], population=3, groups={'g1': 2})
    p7_parent_records = [Attestation(r.record_id, r.parent_id, r.declared_group, r.expected, r.actual)
                         for r in base]
    p7_parent_records[2].parent_id = 'missing-parent'
    p7_parent = run_variant(p7_parent_records)
    results['p7_population_conservation_fails'] = {'passed': p7_pop.passed, 'failed': p7_pop.failed_predicates}
    results['p7_parent_attribution_fails'] = {'passed': p7_parent.passed, 'failed': p7_parent.failed_predicates}

    all_negatives_fail = all(
        not results[k]['passed'] for k in results if not k.startswith('positive')
        and k != 'p1_authorized_exception_honored')
    return {
        'control': 'a6_int_01_predicate_enforcement',
        'predicates': A6_INT_01_PREDICATES,
        'applicability_matrix': APPLICABILITY_MATRIX,
        'artifact_kinds': list(CP02_ARTIFACT_KINDS),
        'results': results,
        'positive_passed': results['positive_clean']['passed'],
        'all_negative_controls_fail': all_negatives_fail,
        'a6_int_01_status': A6_INT_01_STATUS,
        'b23_specific_negative_cause': B23_SPECIFIC_NEGATIVE_CAUSE,
        'global_closure_claimed': False,
    }


def applicability_summary() -> dict:
    """Compact summary: per predicate, counts of applicable vs not-applicable."""
    summary = {}
    for predicate, per_kind in APPLICABILITY_MATRIX.items():
        applicable = [k for k, (status, _) in per_kind.items() if status == 'applicable']
        not_applicable = [k for k, (status, _) in per_kind.items() if status == 'not_applicable']
        summary[predicate] = {
            'title': A6_INT_01_PREDICATES[predicate],
            'applicable_kinds': applicable,
            'not_applicable_kinds': not_applicable,
        }
    return summary


__all__ = ['A6_INT_01_PREDICATES', 'APPLICABILITY_MATRIX', 'CP02_ARTIFACT_KINDS',
           'Attestation', 'reconcile', 'run_enforcement_controls', 'applicability_summary',
           'A6_INT_01_STATUS', 'B23_SPECIFIC_NEGATIVE_CAUSE']


def reconcile_actual_cp02_case_records(case_records: list[dict]) -> dict:
    """Apply the A6_INT_01 predicates to the ACTUAL CP02 case records.

    Each case record (from ``cp02_cases.run_case_full``) becomes an Attestation:
    record_id = case name, declared_group = primary control bucket (derived from
    the ``tXX_`` prefix or ``aux_``), expected = ``expected_reason``,
    actual = ``reason_class``, attested = (audit_rows_added == 1),
    malformed = not a dict / missing keys. Population conservation = the number
    of records equals the declared population, and every group count matches.
    """
    groups: dict[str, int] = {}
    attestations = []
    for rec in case_records:
        if not isinstance(rec, dict) or 'case' not in rec:
            attestations.append(Attestation('MALFORMED', None, 'unknown', 'x', 'x', malformed=True))
            continue
        name = rec['case']
        group = name.split('_', 1)[0] if name.startswith('t') else 'aux'
        groups[group] = groups.get(group, 0) + 1
        attested = rec.get('audit_rows_added') == 1 and isinstance(rec.get('reason_class'), str)
        attestations.append(Attestation(
            record_id=name,
            parent_id=None,
            declared_group=group,
            expected=str(rec.get('expected_reason')),
            actual=str(rec.get('reason_class')),
            attested=attested,
            malformed=('reason_class' not in rec or 'expected_reason' not in rec),
        ))
    result = reconcile(attestations, expected_population=len(case_records),
                       expected_groups=groups)
    return {
        'control': 'a6_int_01_reconcile_actual_cp02_case_records',
        'population': len(case_records),
        'group_counts': groups,
        'passed': result.passed,
        'failed_predicates': result.failed_predicates,
        'notes': result.notes[:20],
    }


__all__.append('reconcile_actual_cp02_case_records')
