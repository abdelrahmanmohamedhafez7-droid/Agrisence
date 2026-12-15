"""CP04 history, audit and pagination controls (Directive 04 §17, P5-T11).

Extends the corrected CP02 candidate history seam with executable controls:
current membership governs history access; revoked membership is refused;
cross-tenant historical IDOR is denied without foreign existence disclosure;
deleted-resource history survives; record-identifier reuse stays isolated by
immutable record UID; actor/tenant provenance comes from the trusted resolved
principal; role downgrade removes write authority while history remains a
read; paginated history is deterministic and revalidated on every page;
malformed/stale/cross-scope pagination is refused; denied reads never mutate
protected history and the audit row equals the final decision.

All subjects are disposable ``p5-cp02-*`` /tmp fixtures only.
Classification: PROPOSED_BOUNDED_CANDIDATE / NOT_PRODUCTION_AUTHENTICATION.
"""
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth import cp04_history as history
from scripts.parallel.p5_storage_auth import cp04_interface as iface


def test_cp04_history_controls_all_pass():
    record = history.run_history_controls()
    assert record['passed'] is True, record['summary']
    assert record['control_count'] == 8
    for name, passed in record['summary'].items():
        assert passed is True, name


def test_cp04_current_membership_controls_history_and_revoked_refused():
    record = history.run_history_controls()
    entry = record['controls']['current_membership_controls_history']
    assert entry['passed'] is True
    assert entry['allowed'] is True
    assert entry['items_total'] >= 1
    assert entry['audit_matches_decision'] is True
    assert entry['revoked_allowed'] is False
    assert entry['revoked_reason'] == it.DENY_MEMBERSHIP_REVOKED
    assert entry['revoked_value_is_none'] is True
    assert entry['revoked_audit_matches_decision'] is True
    assert entry['domain_unchanged_by_refusal'] is True


def test_cp04_cross_tenant_history_denied_no_existence_disclosure():
    record = history.run_history_controls()
    entry = record['controls']['cross_tenant_history_denied_no_disclosure']
    assert entry['passed'] is True
    assert entry['cross_allowed'] is False
    assert entry['cross_reason'] == it.DENY_NESTED_MISMATCH
    assert entry['cross_value_is_none'] is True
    assert entry['substitution_allowed'] is False
    assert entry['substitution_reason'] == it.DENY_MEMBERSHIP_ABSENT
    assert entry['substitution_value_is_none'] is True
    assert entry['absent_reason'] == it.DENY_UNRESOLVED_RESOURCE
    assert entry['absent_value_is_none'] is True
    # A foreign-tenant denial and a nonexistent-resource denial are
    # indistinguishable publicly (no existence disclosure).
    assert entry['public_views_identical_no_existence_disclosure'] is True
    assert entry['cross_public'] == {'allowed': False, 'error': 'forbidden'}
    assert 'reason_class' not in entry['cross_public']
    # Overlapping local identifiers stay isolated per tenant.
    assert entry['own_allowed'] is True
    assert entry['own_record_ids'] == ['rec-6']
    assert entry['own_events'] == ['created']


def test_cp04_deleted_history_survives_and_uid_reuse_isolated():
    record = history.run_history_controls()
    entry = record['controls']['deleted_history_survives_and_uid_reuse_isolated']
    assert entry['passed'] is True
    assert entry['delete_allowed'] is True
    assert entry['record_gone'] is True
    assert entry['history_rows_after_delete'] == ['created', 'deleted']
    assert entry['history_immutable_update_blocked'] is True
    assert entry['history_immutable_delete_blocked'] is True
    # Reusing the record id creates a NEW immutable record uid; the previous
    # instance's history is not exposed and remains preserved.
    assert entry['reuse_allowed'] is True
    assert entry['reuse_record_uid'] == 'ruid-rec-3-reused'
    assert entry['reuse_events'] == ['created']
    assert entry['original_uid_history_preserved'] == ['created', 'deleted']


def test_cp04_actor_and_tenant_provenance_preserved_and_forged_refused():
    record = history.run_history_controls()
    entry = record['controls']['actor_and_tenant_provenance_preserved']
    assert entry['passed'] is True
    assert entry['update_allowed'] is True
    assert entry['history_event_sequence'] == ['created', 'updated']
    assert entry['latest_event'] == 'updated'
    assert entry['latest_actor'] == 'alice'
    assert entry['latest_actor_domain'] == 'human_fixture'
    assert entry['latest_tenant'] == 'p5-ta'
    assert entry['latest_correlation_id'] == 'cp04-prov-update'
    # A caller-supplied actor field is refused as an authority-field claim.
    assert entry['forged_actor_allowed'] is False
    assert entry['forged_actor_reason'] == it.DENY_REQUEST_AUTHORITY_FIELD
    assert entry['forged_value_is_none'] is True
    assert entry['forged_audit_matches'] is True


def test_cp04_role_downgrade_keeps_history_read_refuses_write():
    record = history.run_history_controls()
    entry = record['controls']['role_downgrade_keeps_history_read_refuses_write']
    assert entry['passed'] is True
    assert entry['update_allowed'] is False
    assert entry['update_reason'] == it.DENY_ROLE_LACKS_PERMISSION
    assert entry['history_unchanged_by_refused_update'] is True
    assert entry['history_read_allowed'] is True
    assert entry['history_items_total'] >= 1


def test_cp04_pagination_consistent_and_revalidated_every_page():
    record = history.run_history_controls()
    entry = record['controls']['pagination_consistent_and_revalidated']
    assert entry['passed'] is True
    assert entry['combined_ids_sorted_unique'] is True
    assert entry['combined_item_count'] >= 4
    assert len(set(entry['totals'])) == 1
    assert entry['stale_offset_empty_items'] is True
    assert entry['limit_zero_reason'] == it.DENY_MALFORMED_REQUEST
    assert entry['limit_type_reason'] == it.DENY_MALFORMED_REQUEST
    assert entry['cross_scope_reason'] == it.DENY_PAGINATION_SCOPE
    # A new event between pages: earlier pages stay stable, total grows by 1.
    assert entry['page1_stable_after_new_event'] is True
    assert entry['total_grew_by'] == 1
    assert 'updated' in entry['late_page_events']
    # Authorization is revalidated on every page: revocation refuses page 2.
    assert entry['page_before_revocation_allowed'] is True
    assert entry['page_after_revocation_allowed'] is False
    assert entry['page_after_revocation_reason'] == it.DENY_MEMBERSHIP_REVOKED
    assert entry['page_after_revocation_value_is_none'] is True
    assert 'not claimed' in entry['new_event_behavior'].lower() or \
        'NOT claimed' in entry['new_event_behavior']


def test_cp04_history_after_isolated_backup_restore():
    record = history.run_history_controls()
    entry = record['controls']['history_after_isolated_backup_restore']
    assert entry['passed'] is True
    assert entry['manifest_sha256_verified'] is True
    assert entry['pre_restore_events'] == ['created', 'updated']
    assert entry['post_restore_events'] == entry['pre_restore_events']
    assert entry['events_identical'] is True
    assert entry['restored_read_allowed'] is True
    assert entry['restored_revoked_refused'] is True
    assert entry['restored_candidate_state']['state'] == 'complete'
    assert entry['restored_authority_activation'] in (
        iface.ACTIVATION_PENDING, iface.ACTIVATION_VERIFIED_EQUALS_CURRENT)


def test_cp04_denied_history_read_no_domain_change_single_audit():
    record = history.run_history_controls()
    entry = record['controls']['denied_history_read_leaves_domain_unchanged_single_audit']
    assert entry['passed'] is True
    assert entry['denied'] is True
    assert entry['denied_reason'] == it.DENY_MEMBERSHIP_ABSENT
    assert entry['value_is_none'] is True
    assert entry['domain_unchanged'] is True
    assert entry['exactly_one_audit_row'] is True
    assert entry['audit_matches_denied_decision'] is True
    assert entry['allowed_audit_matches_decision'] is True


def test_cp04_history_interface_policy_vocabulary():
    assert iface.HISTORY_POLICY == (
        'immutable_uid_scoped_provenance_history_paginated_and_revalidated')
    assert iface.PAGINATION_POLICY == (
        'untrusted_bounded_limit_offset_bound_to_resolved_scope_no_snapshot_export_claim')
    assert iface.FAMILY_HISTORY_TABLES['cp02_candidate_fixture'] == (
        'c02_record_history', 'c02_auth_audit')
