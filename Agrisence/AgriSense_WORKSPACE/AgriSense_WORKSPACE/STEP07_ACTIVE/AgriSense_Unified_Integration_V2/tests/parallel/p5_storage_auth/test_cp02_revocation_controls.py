"""CP02 revocation, role-downgrade, concurrency and audit controls.

Deterministic in-flight controls use threading barriers + separate SQLite
connections (no sleep-only races). Mapped to restored P5-T05, P5-T06 (downgrade)
and the audit/non-disclosure requirement (P5-T11 partial; auxiliary CP02).
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp02_audit as audit
from scripts.parallel.p5_storage_auth import cp02_revocation as rev


def test_cp02_revocation_takes_effect_at_operation_time_and_survives_restart():
    record = rev.control_revocation_persists_across_restart()
    assert record['before_revocation_allowed'] is True
    assert record['revoked_immediate_allowed'] is False
    assert record['revoked_immediate_reason'] == 'DENY_MEMBERSHIP_REVOKED'
    assert record['revoked_after_restart_allowed'] is False
    assert record['revoked_after_restart_reason'] == 'DENY_MEMBERSHIP_REVOKED'


def test_cp02_revocation_committed_before_operation_denies_it():
    record = rev.control_revocation_before_linearization()
    assert record['writer_error'] == []
    assert record['writer_committed'] is True
    assert record['operation_allowed'] is False
    assert record['operation_reason'] == 'DENY_MEMBERSHIP_REVOKED'
    assert record['linearization'] == 'revocation_commit_before_operation_write_lock'


def test_cp02_in_flight_revocation_is_ordered_after_the_operation():
    record = rev.control_in_flight_revocation_after_linearization()
    assert record['revoker_errors'] == []
    assert record['revoker_completed'] is True
    assert record['in_flight_operation_allowed'] is True
    assert record['in_flight_operation_reason'] == 'ALLOW'
    assert record['in_flight_updated_value'] == 'moisture=0.36'
    assert record['next_operation_allowed'] is False
    assert record['next_operation_reason'] == 'DENY_MEMBERSHIP_REVOKED'
    assert record['linearization'] == 'operation_commit_before_revocation_commit'


def test_cp02_role_downgrade_invalidates_write():
    record = rev.control_role_downgrade()
    assert record['before_allowed'] is True
    assert record['after_allowed'] is False
    assert record['after_reason'] == 'DENY_ROLE_LACKS_PERMISSION'


def test_cp02_unrelated_tenant_unaffected_by_revocation():
    record = rev.control_unrelated_tenant_unaffected()
    assert record['revoked_user_tenant_a_allowed'] is False
    assert record['revoked_user_tenant_a_reason'] == 'DENY_MEMBERSHIP_REVOKED'
    assert record['other_tenant_user_allowed'] is True
    assert record['other_tenant_user_reason'] == 'ALLOW'


def test_cp02_device_grant_revocation():
    record = rev.control_device_grant_revocation()
    assert record['before_allowed'] is True
    assert record['after_allowed'] is False
    assert record['after_reason'] == 'DENY_DEVICE_GRANT_REVOKED'


def test_cp02_audit_completeness_and_immutability():
    record = audit.control_audit_completeness_and_immutability()
    assert record['audit_rows'] == 2
    assert record['missing_audit_fields'] == []
    assert record['allow_outcome'] == 'allowed'
    assert record['allow_reason_class'] == 'ALLOW'
    assert record['deny_outcome'] == 'denied'
    assert record['deny_reason_class'] == 'DENY_ROLE_LACKS_PERMISSION'
    assert record['deny_membership_state'] == 'active:viewer'
    assert record['deny_clock_value'] == 'fixture-tick:61'
    assert record['deny_correlation_id'] == 'audit-deny-1'
    assert record['update_refused_by_trigger'] is True
    assert record['delete_refused_by_trigger'] is True
    assert record['deny_public_reason'] not in ('DENY_ROLE_LACKS_PERMISSION',)


def test_cp02_non_disclosure_existing_vs_nonexistent_identical():
    record = audit.control_non_disclosure()
    assert record['public_views_identical_existing_vs_nonexistent'] is True
    assert record['cross_tenant_and_nonmember_same_public'] is True
    assert record['public_view_has_no_internal_reason'] is True
    assert record['values_never_returned'] is True
    assert record['existing_public'] == {'allowed': False, 'error': 'forbidden'}
    assert record['nonexistent_public'] == {'allowed': False, 'error': 'forbidden'}


def test_cp02_refused_mutation_leaves_state_and_history_unchanged():
    record = audit.control_refused_mutation_leaves_state_and_audit_consistent()
    assert record['refused_update_allowed'] is False
    assert record['refused_delete_allowed'] is False
    assert record['domain_unchanged'] is True
    assert record['record_value_before'] == record['record_value_after']
    assert record['history_rows_before'] == record['history_rows_after']
    assert len(record['audit_rows']) == 2
