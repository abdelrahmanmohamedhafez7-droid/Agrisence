"""CP04 A6 strict-adoption applicability matrix + reconciliation (A6_INT_01).

Verifies that the SAME seven A6_INT_01 predicates are enforced over CP04
backup/restore/revocation/history artifacts (reusing the accepted CP02
evaluator), that the CP04 applicability matrix covers every CP04 artifact kind
for every predicate, and that the ACTUAL CP04 control records reconcile.
A6_INT_01 is NOT closed (remains OPEN_BLOCKING_APPLICABLE_REUSE) and the
B23-specific negative cause stays distinct (NOT_ESTABLISHED).
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp04_a6_adoption as adoption


def test_cp04_a6_reuses_cp02_predicate_vocabulary_and_status():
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
    assert adoption.A6_INT_01_GLOBAL_CLOSURE is False


def test_cp04_a6_predicate_enforcement_controls_pass():
    record = adoption.run_enforcement_controls()
    assert record['positive_passed'] is True
    assert record['all_negative_controls_fail'] is True
    assert record['global_closure_claimed'] is False


def test_cp04_a6_applicability_matrix_covers_every_cp04_artifact_kind():
    matrix = adoption.APPLICABILITY_MATRIX
    assert set(matrix) == set(adoption.A6_INT_01_PREDICATES)
    assert len(adoption.CP04_ARTIFACT_KINDS) == 9
    for predicate, per_kind in matrix.items():
        assert set(per_kind) == set(adoption.CP04_ARTIFACT_KINDS), predicate
        for kind, (status, reason) in per_kind.items():
            assert status in ('applicable', 'not_applicable')
            assert reason
    summary = adoption.applicability_summary()
    assert set(summary) == set(matrix)
    for predicate, entry in summary.items():
        assert entry['title'] == adoption.A6_INT_01_PREDICATES[predicate]


def test_cp04_a6_reconcile_actual_cp04_artifact_records():
    result = adoption.reconcile_actual_cp04_artifacts(run_controls=True)
    assert result['backup_result_all_passed'] is True
    assert result['history_result_all_passed'] is True
    reconciliation = result['attestation_reconciliation']
    assert reconciliation['all_passed'] is True, reconciliation
    assert reconciliation['failed_predicates'] == []
    # Groups: 7 backup controls, 15 corruption/wrong-subject cases, 8 restore
    # target/source cases, 6 semantic corruption cases, 5 revocation cases,
    # 8 history controls = 49 actual attestations.
    groups = reconciliation['group_counts']
    assert groups == {
        'backup_controls': 7,
        'corruption_and_wrong_subject_refusals': 15,
        'restore_target_and_source_admissibility_refusals': 8,
        'semantic_corruption_refusals': 6,
        'revocation_trust': 5,
        'history_controls': 8,
    }
    assert reconciliation['backup_control_population'] == 7
    assert reconciliation['refusal_case_population'] == 29
    assert reconciliation['revocation_case_population'] == 5
    assert reconciliation['history_control_population'] == 8
    assert reconciliation['total_population'] == 49
    # A6 stays open; B23 negative cause stays distinct.
    assert result['a6_int_01_status'] == 'OPEN_BLOCKING_APPLICABLE_REUSE'
    assert result['b23_specific_negative_cause'] == 'NOT_ESTABLISHED'
    assert result['global_closure_claimed'] is False


def test_cp04_a6_reconcile_detects_a_tampered_cp04_record():
    # A tampered refusal outcome must flip P4 in the same evaluator.
    attestations = [
        adoption.Attestation('refusal::truncated_backup', None,
                             'corruption', 'refused', 'accepted'),
        adoption.Attestation('refusal::wrong_sha256', None,
                             'corruption', 'refused', 'refused'),
    ]
    result = adoption.reconcile(attestations, expected_population=2,
                                expected_groups={'corruption': 2})
    assert result.passed is False
    assert 'P4' in result.failed_predicates


def test_cp04_a6_reconcile_detects_missing_and_duplicate_records():
    from scripts.parallel.p5_storage_auth import cp02_a6_adoption as cp02_adoption
    one = [cp02_adoption.Attestation('history::a', None, 'history',
                                     'passed', 'passed')]
    # A record lacking its authoritative attestation must fail P3.
    unattested = [cp02_adoption.Attestation('history::a', None, 'history',
                                            'passed', 'passed', attested=False)]
    missing_attestation = adoption.reconcile(
        unattested, expected_population=1, expected_groups={'history': 1})
    assert missing_attestation.passed is False
    assert 'P3' in missing_attestation.failed_predicates
    # Population conservation (short population) must fail P7.
    short = adoption.reconcile(one, expected_population=2,
                               expected_groups={'history': 1})
    assert short.passed is False
    assert 'P7' in short.failed_predicates
    # Duplicate record id must fail P5.
    dup = adoption.reconcile(one + one, expected_population=2,
                             expected_groups={'history': 2})
    assert dup.passed is False
    assert 'P5' in dup.failed_predicates


def test_cp04_a6_artifact_kind_vocabulary_snapshot():
    assert adoption.CP04_ARTIFACT_KINDS == (
        'cp04_backup_record',
        'cp04_wal_snapshot_control_record',
        'cp04_restore_record',
        'cp04_refusal_control_records',
        'cp04_revocation_trust_records',
        'cp04_history_control_records',
        'cp04_causal_campaign_record',
        'cp04_runner_result_json',
        'cp04_junit_xml',
    )
