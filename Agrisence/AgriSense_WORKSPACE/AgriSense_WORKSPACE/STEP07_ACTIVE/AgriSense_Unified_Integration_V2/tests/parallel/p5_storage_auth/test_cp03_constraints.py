"""P5 CP03 database-constraint enforcement and concurrency/crash controls.

Constraint controls exercise REAL SQL writes that SQLite must refuse
(composite/nested foreign keys, unique + partial-unique indexes, NOT NULL,
CHECK, trigger RAISE(ABORT) immutability) and prove the logical state is
unchanged after each refusal. Concurrency controls use real threads with
separate SQLite connections; crash-rollback controls fork real child processes
that exit via ``os._exit`` mid-transaction. Every subject is a disposable 0700
``p5-cp03-*`` directory in the OS temp directory.

Classification: PROPOSED_BOUNDED_CANDIDATE / NOT_PRODUCTION_MIGRATION.
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp03_constraints as constraints
from scripts.parallel.p5_storage_auth import cp03_controls as controls
from scripts.parallel.p5_storage_auth import cp03_interface as iface


def test_cp03_constraint_controls_all_pass_on_migrated_subjects():
    record = constraints.run_constraint_controls()
    assert record['passed'] is True, record['summary']
    for family in (iface.SCHEMA_CP02_FIXTURE, iface.SCHEMA_F02_IOT,
                   iface.SCHEMA_F03_LEDGER, iface.SCHEMA_GREENHOUSE_STORE):
        family_record = record['families'][family]
        assert family_record['migrated'] is True
        assert family_record['passed'] is True, family
        assert family_record['scope_passed'] is True, family
        for check in family_record['refusal_checks']:
            assert check['passed'] is True, check
    assert record['dangling_fk']['passed'] is True
    assert record['families']['greenhouse_store:reopen']['passed'] is True


def test_cp03_refusal_checks_leave_logical_state_unchanged():
    record = constraints.run_constraint_controls()
    for family, family_record in record['families'].items():
        if family == 'dangling_fk':
            continue
        for check in family_record['refusal_checks']:
            if 'state_unchanged' in check:
                assert check['state_unchanged'] is True, (family, check['check'])


def test_cp03_cp02_nested_crop_fk_and_active_uniqueness():
    with constraints.migrated_subject(iface.SCHEMA_CP02_FIXTURE) as (conn, _):
        result = constraints.cp02_controls(conn)
    by_name = {c['check']: c for c in result['refusal_checks']}
    assert result['passed'] is True, [c for c in result['refusal_checks']
                                      if not c['passed']]
    assert by_name['nested_membership_wrong_plot_crop_refused']['actual_error_class'] \
        == 'IntegrityError'
    assert by_name['cross_tenant_membership_crop_refused']['actual_error_class'] \
        == 'IntegrityError'
    assert by_name['duplicate_active_membership_same_level_refused']['actual_error_class'] \
        == 'IntegrityError'
    assert by_name['audit_update_refused_by_trigger']['actual_error_class'] \
        == 'IntegrityError'
    assert by_name['record_reparent_refused_by_trigger']['actual_error_class'] \
        == 'IntegrityError'
    assert result['scope_passed'] is True
    assert all(result['index_checks'].values())


def test_cp03_f02_constraints_and_accepted_validators_survive():
    with constraints.migrated_subject(iface.SCHEMA_F02_IOT) as (conn, record):
        assert record['outcome'] == 'migrated'
        result = constraints.f02_controls(conn)
    assert result['passed'] is True, [c for c in result['refusal_checks']
                                      if not c['passed']]
    assert result['accepted_validators_envelope']['ok'] is True
    by_name = {c['check']: c for c in result['refusal_checks']}
    assert by_name['cross_tenant_composite_binding_refused']['actual_error_class'] \
        == 'IntegrityError'
    assert by_name['duplicate_tenancy_identity_refused']['expected_message_fragment'] \
        == 'identity reuse forbidden'
    assert result['scope_passed'] is True


def test_cp03_f03_constraints_and_validator_envelope():
    with constraints.migrated_subject(iface.SCHEMA_F03_LEDGER) as (conn, record):
        assert record['outcome'] == 'migrated'
        result = constraints.f03_controls(conn)
    assert result['passed'] is True, [c for c in result['refusal_checks']
                                      if not c['passed']]
    assert result['accepted_validator_envelope']['ok'] is True
    assert result['scope_passed'] is True
    # SOURCE FACT preserved: f03_current_authority_live is a non-unique partial
    # index, so a second live authority row is structurally accepted; CP03 does
    # not claim storage enforcement the pinned source does not provide.
    by_name = {c['check']: c for c in result['refusal_checks']}
    assert by_name[
        'second_live_authority_structurally_accepted_scope_fact']['accepted'] is True


def test_cp03_greenhouse_legacy_reconciliation_preserved():
    with constraints.migrated_subject(
            iface.SCHEMA_GREENHOUSE_STORE, which='moving', legacy_light=True
    ) as (conn, _):
        result = constraints.greenhouse_controls(conn)
    assert result['passed'] is True
    legacy = result['legacy_reconciliation']
    assert legacy['blocked_all_reconciled'] is True
    assert legacy['status_preserved'] is True
    assert legacy['blocked_operation_ids'] == ['vent-op-fx-c3']
    assert legacy['reconciled_operation_ids'] == ['vent-op-fx-c3']
    assert legacy['user_version'] == iface.GREENHOUSE_VENT_SCHEMA_VERSION


def test_cp03_greenhouse_reopen_current_shape_and_stop_evidence_immutability():
    result = constraints.greenhouse_reopen_controls()
    assert result['passed'] is True, result
    projection = result['projection']
    assert projection['objects']['table'] == 21
    assert projection['objects']['trigger'] == 18
    assert projection['user_version'] == iface.GREENHOUSE_VENT_SCHEMA_VERSION
    assert projection['reconciliation_rows'] == 1
    assert projection['reopen_completed_current_shape'] is True
    assert projection['second_reopen_idempotent'] is True


def test_cp03_dangling_fk_fails_closed():
    record = constraints.dangling_fk_fails_closed()
    assert record['passed'] is True
    assert record['foreign_key_check_violations']
    assert record['validator_refused'] is True


def test_cp03_competing_writer_holds_lock_then_migration_conserves_row():
    record = controls.competing_writer_control()
    assert record['passed'] is True, record
    assert record['blocked_on_writer_lock'] is True
    assert record['outcome'] == 'migrated'
    assert record['competing_row_conserved'] is True
    assert record['candidate_objects_present'] is True


def test_cp03_competing_migrators_produce_one_migrated_and_one_already_applied():
    record = controls.competing_migrators_control()
    assert record['passed'] is True, record
    assert record['outcomes'] == ['already_applied', 'migrated']
    assert record['wrote_flags'] == [False, True]
    assert record['errors'] == []
    assert record['migration_needed'] is False


def test_cp03_competing_writer_rollback_leaves_no_ghost_row():
    record = controls.competing_writer_rollback_control()
    assert record['passed'] is True, record
    assert record['outcome'] == 'migrated'
    assert record['rolled_back_row_absent'] is True


def test_cp03_crash_rollback_all_families_byte_identical_and_reopenable():
    record = controls.run_causal_controls()
    assert record['passed'] is True, record['summary']
    for name, control in record['controls'].items():
        assert control['passed'] is True, name
    for name in ('crash_rollback_greenhouse', 'crash_rollback_f02',
                 'crash_rollback_f03', 'crash_rollback_cp02'):
        control = record['controls'][name]
        assert control['injected_fault_observed'] is True
        assert control['bytes_identical_after_recovery'] is True
        assert control['logical_state_identical'] is True
        assert control['integrity_ok_after_crash'] is True
        assert control['stayed_unmigrated'] is True
        assert control['post_crash_migrate_outcome'] == 'migrated'


def test_cp03_competing_identity_insertions_allow_exactly_one():
    record = controls.competing_identity_insertions_control()
    assert record['passed'] is True, record
    assert record['committed_count'] == 1
    assert record['integrity_refused_count'] == 1
    assert len(record['final_active_rows']) == 1


def test_cp03_concurrent_conflicting_updates_no_lost_update():
    record = controls.concurrent_conflicting_updates_control()
    assert record['passed'] is True, record
    assert record['lost_update'] is False
    assert record['final'] == record['initial'] + 2


def test_cp03_constraint_failure_rolls_back_earlier_valid_writes():
    record = controls.constraint_failure_rollback_control()
    assert record['passed'] is True, record
    assert record['state_unchanged'] is True
    assert record['earlier_valid_write_rolled_back'] is True
    assert 'FOREIGN KEY' in record['constraint_error']
