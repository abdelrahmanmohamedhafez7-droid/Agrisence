"""CP03 A6 strict-adoption applicability matrix + reconciliation (A6_INT_01).

Verifies that the SAME seven A6_INT_01 predicates are enforced over CP03
artifacts (reusing the CP02 evaluator), that the CP03 applicability matrix
covers every artifact kind for every predicate, and that the actual CP03
family-case and constraint-control records reconcile. A6_INT_01 is NOT closed
(remains OPEN_BLOCKING_APPLICABLE_REUSE) and B23 stays distinct.
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp03_a6_adoption as adoption
from scripts.parallel.p5_storage_auth import cp03_causal as causal
from scripts.parallel.p5_storage_auth import cp03_constraints as constraints


def test_cp03_a6_reuses_cp02_predicate_vocabulary_and_status():
    assert adoption.A6_INT_01_PREDICATES == {
        'P1': 'Authorized test-local exceptions only.',
        'P2': 'Every authoritative open failure fails.',
        'P3': 'Missing authoritative attestations fail.',
        'P4': 'Exact identity and outcome correspondence.',
        'P5': 'Duplicate, contradictory, malformed and unmatched records fail.',
        'P6': 'Every material invalid record affects the verdict.',
        'P7': 'Parent/child attribution and population conservation.',
    }
    assert adoption.A6_INT_01_STATUS == 'OPEN_BLOCKING_APPLICABLE_REUSE'
    assert adoption.B23_SPECIFIC_NEGATIVE_CAUSE == 'NOT_ESTABLISHED'


def test_cp03_a6_predicate_enforcement_controls_pass():
    record = adoption.run_enforcement_controls()
    assert record['positive_passed'] is True
    assert record['all_negative_controls_fail'] is True
    assert record['global_closure_claimed'] is False


def test_cp03_a6_applicability_matrix_covers_every_cp03_artifact_kind():
    matrix = adoption.APPLICABILITY_MATRIX
    assert set(matrix) == set(adoption.A6_INT_01_PREDICATES)
    assert len(adoption.CP03_ARTIFACT_KINDS) == 6
    for predicate, per_kind in matrix.items():
        assert set(per_kind) == set(adoption.CP03_ARTIFACT_KINDS), predicate
        for kind, (status, reason) in per_kind.items():
            assert status in ('applicable', 'not_applicable')
            assert reason
    summary = adoption.applicability_summary()
    assert set(summary) == set(matrix)


def test_cp03_a6_reconcile_actual_family_and_constraint_artifacts():
    result = adoption.reconcile_actual_cp03_artifacts(run_controls=True)
    assert result['family_population'] == 4
    assert result['family_passed'] is True, result
    assert result['family_failed_predicates'] == []
    assert result['constraint_passed'] is True, result
    assert result['constraint_failed_predicates'] == []
    # Constraint population = every refusal/acceptance check across the four
    # migrated source families. The greenhouse reopen projection and the
    # dangling-FK control are separate controls (no refusal_checks list) and
    # are excluded by exact key.
    recount = constraints.run_constraint_controls()
    expected = sum(
        len(recount['families'][family]['refusal_checks'])
        for family in ('cp02_candidate_fixture', 'f02_iot',
                       'f03_command_ledger', 'greenhouse_store')
    )
    assert result['constraint_population'] == expected
    assert set(result['constraint_group_counts']) == {
        'cp02_candidate_fixture', 'f02_iot', 'f03_command_ledger',
        'greenhouse_store'}
    assert result['global_closure_claimed'] is False
    assert result['a6_int_01_status'] == 'OPEN_BLOCKING_APPLICABLE_REUSE'


def test_cp03_a6_reconcile_detects_a_tampered_family_record():
    # A tampered family outcome must flip P4 in the same evaluator.
    from scripts.parallel.p5_storage_auth import cp03_a6_adoption as mod
    attestations = [
        mod.Attestation('family::greenhouse_store', None, 'family', 'passed', 'failed'),
        mod.Attestation('family::f02_iot', None, 'family', 'passed', 'passed'),
    ]
    result = mod.reconcile(attestations, expected_population=2,
                           expected_groups={'family': 2})
    assert result.passed is False
    assert 'P4' in result.failed_predicates


def test_cp03_a6_causal_campaign_structure_matches_predicates():
    # P7 population/attribution: mutant ids unique, each has one mutated path
    # and one discriminating test. This is structural (no campaign re-run).
    ids = [m['mutant_id'] for m in causal.MUTANTS]
    assert len(ids) == len(set(ids))
    for m in causal.MUTANTS:
        assert m['target_relative'].startswith('scripts/parallel/p5_storage_auth/')
        assert m['test_name'].startswith('test_cp03_')
        assert 'expected_detection' in m
