"""CP02 A6_INT_01 adoption applicability matrix + enforcement controls.

These controls verify that the seven A6_INT_01 predicates are actually ENFORCED
over the CP02 attestation set (positive + one negative control per predicate),
and reconcile the actual CP02 case records. A6_INT_01 is NOT globally closed
(remains OPEN_BLOCKING_APPLICABLE_REUSE) and B23 is kept distinct.
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp02_a6_adoption as adoption
from scripts.parallel.p5_storage_auth import cp02_cases as cases


def test_cp02_a6_int_01_predicate_enforcement_controls():
    record = adoption.run_enforcement_controls()
    assert record['positive_passed'] is True
    assert record['all_negative_controls_fail'] is True
    assert record['a6_int_01_status'] == 'OPEN_BLOCKING_APPLICABLE_REUSE'
    assert record['b23_specific_negative_cause'] == 'NOT_ESTABLISHED'
    assert record['global_closure_claimed'] is False
    results = record['results']
    assert results['p2_open_failure_fails']['passed'] is False
    assert 'P2' in results['p2_open_failure_fails']['failed']
    assert results['p3_missing_attestation_fails']['passed'] is False
    assert 'P3' in results['p3_missing_attestation_fails']['failed']
    assert results['p4_identity_outcome_fails']['passed'] is False
    assert 'P4' in results['p4_identity_outcome_fails']['failed']
    assert results['p5_duplicate_fails']['passed'] is False
    assert 'P5' in results['p5_duplicate_fails']['failed']
    assert results['p6_material_invalid_fails']['passed'] is False
    assert 'P6' in results['p6_material_invalid_fails']['failed']
    assert results['p7_population_conservation_fails']['passed'] is False
    assert 'P7' in results['p7_population_conservation_fails']['failed']
    assert results['p7_parent_attribution_fails']['passed'] is False
    assert 'P7' in results['p7_parent_attribution_fails']['failed']


def test_cp02_a6_applicability_matrix_covers_all_artifacts_and_predicates():
    matrix = adoption.APPLICABILITY_MATRIX
    assert set(matrix) == set(adoption.A6_INT_01_PREDICATES)
    for predicate, per_kind in matrix.items():
        # Every CP02 artifact kind has an explicit applicability decision.
        assert set(per_kind) == set(adoption.CP02_ARTIFACT_KINDS), predicate
        for kind, (status, reason) in per_kind.items():
            assert status in ('applicable', 'not_applicable')
            assert reason
    summary = adoption.applicability_summary()
    assert set(summary) == set(matrix)


def test_cp02_a6_reconcile_actual_case_records():
    recorded = [cases.run_case_full(name) for name in cases.ALL_CASE_NAMES]
    result = adoption.reconcile_actual_cp02_case_records(recorded)
    assert result['population'] == len(cases.ALL_CASE_NAMES)
    assert result['passed'] is True, result
    assert result['failed_predicates'] == []


def test_cp02_a6_reconcile_detects_a_tampered_actual_record():
    recorded = [cases.run_case_full(name) for name in cases.ALL_CASE_NAMES]
    # Tamper: flip one record's actual reason so it no longer matches expected.
    recorded[0] = dict(recorded[0])
    recorded[0]['reason_class'] = 'TAMPERED'
    result = adoption.reconcile_actual_cp02_case_records(recorded)
    assert result['passed'] is False
    assert 'P4' in result['failed_predicates']
