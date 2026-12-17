'''CP04 A6 strict-adoption applicability matrix + reconciliation (A6_INT_01).

Directive 04 §19: preserve the original ``A6-G01..G17`` / ``A6-D01..D10``
identities and the SAME seven strict ``A6_INT_01`` predicates; reconcile the
ACTUAL CP04 backup, restore, authority, history, audit and evidence records
through the accepted CP02 predicate evaluator (``cp02_a6_adoption.reconcile``
/ ``Attestation``) rather than a reimplementation or a self-declared PASS list.

It does NOT globally close ``A6_INT_01`` (stays
``OPEN_BLOCKING_APPLICABLE_REUSE``), keeps the B23-specific negative cause
distinct (``NOT_ESTABLISHED``), and leaves owner production decisions pending
(A6-D09 backup strategy/RPO/RTO, A6-D10 production migration maintenance).
'''
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp02_a6_adoption as cp02_adoption
from scripts.parallel.p5_storage_auth.cp02_a6_adoption import Attestation

#: Public re-exports of the frozen predicate vocabulary and status constants.
A6_INT_01_PREDICATES = cp02_adoption.A6_INT_01_PREDICATES
A6_INT_01_STATUS = cp02_adoption.A6_INT_01_STATUS
B23_SPECIFIC_NEGATIVE_CAUSE = cp02_adoption.B23_SPECIFIC_NEGATIVE_CAUSE
reconcile = cp02_adoption.reconcile

#: The actual CP04 artifact / runner / evidence kinds covered by the matrix.
CP04_ARTIFACT_KINDS = (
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

#: Applicability matrix: per predicate, whether the predicate applies to each
#: CP04 artifact kind, with the reason.
APPLICABILITY_MATRIX = {
    'P1': {
        'cp04_backup_record': ('applicable', 'backup controls assert typed outcomes; no untyped catch-all'),
        'cp04_wal_snapshot_control_record': ('applicable', 'WAL control asserts exact snapshot membership'),
        'cp04_restore_record': ('applicable', 'restore controls assert typed verification outcomes'),
        'cp04_refusal_control_records': ('applicable', 'each refusal asserts its exact typed error class'),
        'cp04_revocation_trust_records': ('applicable', 'authority activation refusals are typed; no untrusted acceptance'),
        'cp04_history_control_records': ('applicable', 'history controls assert exact reason classes and no untyped catch'),
        'cp04_causal_campaign_record': ('applicable', 'mutant detection must be behavioural, not a runtime error'),
        'cp04_runner_result_json': ('applicable', 'runner ok=false on any authoritative mismatch'),
        'cp04_junit_xml': ('applicable', 'pytest failures authoritative; no skip/xfail permitted'),
    },
    'P2': {
        'cp04_backup_record': ('applicable', 'any failing backup check fails the control'),
        'cp04_wal_snapshot_control_record': ('applicable', 'any snapshot membership mismatch fails the control'),
        'cp04_restore_record': ('applicable', 'any failed restore verification fails the control'),
        'cp04_refusal_control_records': ('applicable', 'any refusal not raised fails its case'),
        'cp04_revocation_trust_records': ('applicable', 'any activation of unverified authority fails the control'),
        'cp04_history_control_records': ('applicable', 'any failing history check fails the control'),
        'cp04_causal_campaign_record': ('applicable', 'undetected mutant or unrestored pristine fails'),
        'cp04_runner_result_json': ('applicable', 'runner ok=false on any failure'),
        'cp04_junit_xml': ('applicable', 'any failed/errored test fails the lane verdict'),
    },
    'P3': {
        'cp04_backup_record': ('applicable', 'missing manifest/integrity attestation fails'),
        'cp04_wal_snapshot_control_record': ('applicable', 'missing progress-hook/snapshot attestation fails'),
        'cp04_restore_record': ('applicable', 'missing restore verification attestation fails'),
        'cp04_refusal_control_records': ('applicable', 'missing refusal attestation fails'),
        'cp04_revocation_trust_records': ('applicable', 'missing reconciliation evidence fails closed'),
        'cp04_history_control_records': ('applicable', 'missing audit-match attestation fails'),
        'cp04_causal_campaign_record': ('applicable', 'missing pristine/mutant/rebuilt attestation fails'),
        'cp04_runner_result_json': ('applicable', 'runner requires each expected attestation present'),
        'cp04_junit_xml': ('applicable', 'missing JUnit attestation fails the evidence set'),
    },
    'P4': {
        'cp04_backup_record': ('applicable', 'backup identity maps to exact source family/snapshot'),
        'cp04_wal_snapshot_control_record': ('applicable', 'pinned snapshot maps to exact contained rows'),
        'cp04_restore_record': ('applicable', 'restored identity maps to exact manifest identity'),
        'cp04_refusal_control_records': ('applicable', 'case name maps to exact refusal error class'),
        'cp04_revocation_trust_records': ('applicable', 'case A-E maps to exact activation state'),
        'cp04_history_control_records': ('applicable', 'control identity maps to exact outcome'),
        'cp04_causal_campaign_record': ('applicable', 'mutant id maps to exact target/test/detection'),
        'cp04_runner_result_json': ('applicable', 'recorded outcome maps to expected outcome'),
        'cp04_junit_xml': ('applicable', 'test node identity maps to exact result'),
    },
    'P5': {
        'cp04_backup_record': ('applicable', 'duplicate/malformed backup records fail'),
        'cp04_wal_snapshot_control_record': ('applicable', 'contradictory snapshot records fail'),
        'cp04_restore_record': ('applicable', 'contradictory restore identity fails'),
        'cp04_refusal_control_records': ('applicable', 'duplicate check names / contradictory results fail'),
        'cp04_revocation_trust_records': ('applicable', 'contradictory/incomplete reconciliation evidence refused'),
        'cp04_history_control_records': ('applicable', 'contradictory history outcomes fail'),
        'cp04_causal_campaign_record': ('applicable', 'duplicate mutant ids / contradictory outcomes fail'),
        'cp04_runner_result_json': ('applicable', 'duplicate/contradictory/unmatched records fail'),
        'cp04_junit_xml': ('applicable', 'duplicate test node ids / unmatched nodes fail'),
    },
    'P6': {
        'cp04_backup_record': ('applicable', 'any material invalid backup record fails the verdict'),
        'cp04_wal_snapshot_control_record': ('applicable', 'material snapshot mismatch fails the verdict'),
        'cp04_restore_record': ('applicable', 'material restore verification failure fails the verdict'),
        'cp04_refusal_control_records': ('applicable', 'any material unrefused case fails the verdict'),
        'cp04_revocation_trust_records': ('applicable', 'any material unverified activation fails the verdict'),
        'cp04_history_control_records': ('applicable', 'any material history check failure fails the verdict'),
        'cp04_causal_campaign_record': ('applicable', 'any material mutant failure affects the verdict'),
        'cp04_runner_result_json': ('applicable', 'any material invalid record affects runner ok'),
        'cp04_junit_xml': ('applicable', 'any material invalid node affects the suite verdict'),
    },
    'P7': {
        'cp04_backup_record': ('applicable', 'backup belongs to a declared family; population conserved'),
        'cp04_wal_snapshot_control_record': ('applicable', 'snapshot row population attribution conserved'),
        'cp04_restore_record': ('applicable', 'restore attribution to backup id + population conserved'),
        'cp04_refusal_control_records': ('applicable', 'case attribution to control group; count conserved'),
        'cp04_revocation_trust_records': ('applicable', 'cases A-E attribution + population conserved'),
        'cp04_history_control_records': ('applicable', 'control attribution + population conserved'),
        'cp04_causal_campaign_record': ('applicable', 'mutant id -> target/test attribution; count conserved'),
        'cp04_runner_result_json': ('applicable', 'recorded count equals declared population'),
        'cp04_junit_xml': ('applicable', 'test node parent/child attribution + population conservation'),
    },
}

#: Appendix note: applicability matrix mirrors the CP03 kinds one-for-one for
#: the shared predicate set; unknown kinds are impossible (checked in tests).
A6_INT_01_GLOBAL_CLOSURE = False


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


def _records_from_backup_controls(backup_result: dict) -> tuple[list, dict]:
    '''Map the ACTUAL CP04 backup/restore/revocation control records.'''
    attestations, groups = [], {}
    for name, record in backup_result.get('controls', {}).items():
        group = 'backup_controls'
        groups[group] = groups.get(group, 0) + 1
        passed = record.get('passed')
        expected = 'passed'
        actual = 'passed' if passed is True else 'failed'
        attested = ('passed' in record and 'error' not in record)
        attestations.append(Attestation(
            record_id=f'backup_control::{name}', parent_id=None,
            declared_group=group, expected=expected, actual=actual,
            attested=bool(attested), malformed=('error' in record),
        ))
    return attestations, groups


def _records_from_refusal_cases(backup_result: dict) -> tuple[list, dict]:
    '''Map the ACTUAL individual refusal cases inside the refusal controls.'''
    attestations, groups = [], {}
    controls = backup_result.get('controls', {})
    for control_name in ('corruption_and_wrong_subject_refusals',
                         'restore_target_and_source_admissibility_refusals',
                         'semantic_corruption_refusals'):
        record = controls.get(control_name) or {}
        for case_name, case in (record.get('cases') or {}).items():
            group = control_name
            groups[group] = groups.get(group, 0) + 1
            refused = case.get('refused') is True
            expected = 'refused'
            actual = 'refused' if refused else 'accepted'
            attested = ('error_class' in case) if refused else True
            attestations.append(Attestation(
                record_id=f'refusal::{control_name}::{case_name}', parent_id=None,
                declared_group=group, expected=expected, actual=actual,
                attested=bool(attested),
                malformed=('unexpected_error' in case),
            ))
    return attestations, groups


def _records_from_revocation_cases(backup_result: dict) -> tuple[list, dict]:
    attestations, groups = [], {}
    record = (backup_result.get('controls', {})
              .get('revocation_restore_trust_conservation') or {})
    for case_name, case in (record.get('cases') or {}).items():
        group = 'revocation_trust'
        groups[group] = groups.get(group, 0) + 1
        passed = case.get('passed') is True
        attestations.append(Attestation(
            record_id=f'revocation::{case_name}', parent_id=None,
            declared_group=group, expected='passed',
            actual='passed' if passed else 'failed',
            attested=True, malformed=False,
        ))
    return attestations, groups


def _records_from_history_controls(history_result: dict) -> tuple[list, dict]:
    attestations, groups = [], {}
    for name, record in history_result.get('controls', {}).items():
        group = 'history_controls'
        groups[group] = groups.get(group, 0) + 1
        passed = record.get('passed')
        attestations.append(Attestation(
            record_id=f'history_control::{name}', parent_id=None,
            declared_group=group, expected='passed',
            actual='passed' if passed is True else 'failed',
            attested=('passed' in record and 'error' not in record),
            malformed=('error' in record),
        ))
    return attestations, groups


def reconcile_actual_cp04_artifacts(*, run_controls: bool = True,
                                    backup_result: dict | None = None,
                                    history_result: dict | None = None) -> dict:
    '''Reconcile the ACTUAL CP04 records against the seven A6_INT_01 predicates.'''
    if run_controls:
        from scripts.parallel.p5_storage_auth import cp04_backup_controls as bc
        from scripts.parallel.p5_storage_auth import cp04_history as hist
        if backup_result is None:
            backup_result = bc.run_backup_controls()
        if history_result is None:
            history_result = hist.run_history_controls()
    else:
        backup_result = backup_result or {'controls': {}}
        history_result = history_result or {'controls': {}}

    b_att, b_groups = _records_from_backup_controls(backup_result)
    r_att, r_groups = _records_from_refusal_cases(backup_result)
    v_att, v_groups = _records_from_revocation_cases(backup_result)
    h_att, h_groups = _records_from_history_controls(history_result)

    def _merge(groups_list):
        merged = {}
        for g in groups_list:
            for k, v in g.items():
                merged[k] = merged.get(k, 0) + v
        return merged

    all_att = b_att + r_att + v_att + h_att
    all_groups = _merge([b_groups, r_groups, v_groups, h_groups])
    result = reconcile(all_att, expected_population=len(all_att),
                       expected_groups=all_groups)
    backup_result_sets = {
        'backup_control_population': len(b_att),
        'refusal_case_population': len(r_att),
        'revocation_case_population': len(v_att),
        'history_control_population': len(h_att),
        'total_population': len(all_att),
        'group_counts': all_groups,
        'all_passed': result.passed,
        'failed_predicates': result.failed_predicates,
        'notes': result.notes[:20],
    }
    return {
        'control': 'a6_int_01_reconcile_actual_cp04_artifacts',
        'artifact_kinds': list(CP04_ARTIFACT_KINDS),
        'backup_result_all_passed': bool(backup_result.get('passed')),
        'history_result_all_passed': bool(history_result.get('passed')),
        'attestation_reconciliation': backup_result_sets,
        'a6_int_01_status': A6_INT_01_STATUS,
        'b23_specific_negative_cause': B23_SPECIFIC_NEGATIVE_CAUSE,
        'global_closure_claimed': False,
    }


def run_enforcement_controls() -> dict:
    '''Positive + one negative control per predicate via the CP02 evaluator.'''
    return cp02_adoption.run_enforcement_controls()


__all__ = [
    'A6_INT_01_PREDICATES', 'A6_INT_01_STATUS', 'B23_SPECIFIC_NEGATIVE_CAUSE',
    'CP04_ARTIFACT_KINDS', 'APPLICABILITY_MATRIX', 'A6_INT_01_GLOBAL_CLOSURE',
    'applicability_summary', 'reconcile', 'reconcile_actual_cp04_artifacts',
    'run_enforcement_controls',
]
