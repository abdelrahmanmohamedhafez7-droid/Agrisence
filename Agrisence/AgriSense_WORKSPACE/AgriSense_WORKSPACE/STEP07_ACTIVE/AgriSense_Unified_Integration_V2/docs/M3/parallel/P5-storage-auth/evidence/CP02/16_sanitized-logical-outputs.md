# CP02 sanitized logical outputs (bounded synthetic)

All records are compact summaries of disposable-fixture runs at tested executable
`97954ad38b77f19abf336ec458cab128b3e49405`. No production data or credentials.

## Case outcomes (75)

| case | expected | actual | allowed | domain_unchanged | public_reason |
|---|---|---|---|---|---|
| aux_ambiguous_scope | DENY_AMBIGUOUS_SCOPE | DENY_AMBIGUOUS_SCOPE | False | True | invalid_request |
| aux_history_empty_for_scope_cross | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| aux_missing_correlation_id | DENY_MALFORMED_REQUEST | DENY_MALFORMED_REQUEST | False | True | invalid_request |
| aux_pagination_bad_limit | DENY_MALFORMED_REQUEST | DENY_MALFORMED_REQUEST | False | True | invalid_request |
| aux_pagination_default | ALLOW | ALLOW | True | True | allowed |
| aux_pagination_scope_key_denied | DENY_PAGINATION_SCOPE | DENY_PAGINATION_SCOPE | False | True | forbidden |
| t01_operator_write | ALLOW | ALLOW | True | False | allowed |
| t01_owner_delete_disposable | ALLOW | ALLOW | True | False | allowed |
| t01_owner_download | ALLOW | ALLOW | True | True | allowed |
| t01_owner_export | ALLOW | ALLOW | True | True | allowed |
| t01_owner_history | ALLOW | ALLOW | True | True | allowed |
| t01_owner_list | ALLOW | ALLOW | True | True | allowed |
| t01_owner_nested_lookup | ALLOW | ALLOW | True | True | allowed |
| t01_owner_read_detail | ALLOW | ALLOW | True | True | allowed |
| t01_owner_update | ALLOW | ALLOW | True | False | allowed |
| t01_viewer_read | ALLOW | ALLOW | True | True | allowed |
| t02_actor_claim_refused | DENY_REQUEST_AUTHORITY_FIELD | DENY_REQUEST_AUTHORITY_FIELD | False | True | forbidden |
| t02_disabled_user | DENY_ACCOUNT_INACTIVE | DENY_ACCOUNT_INACTIVE | False | True | unauthenticated |
| t02_disallowed_device_action | DENY_UNSUPPORTED_ACTION | DENY_UNSUPPORTED_ACTION | False | True | invalid_request |
| t02_empty_context | DENY_CONTEXT_MISSING | DENY_CONTEXT_MISSING | False | True | unauthenticated |
| t02_expired_fixture_session | DENY_CONTEXT_EXPIRED_FIXTURE | DENY_CONTEXT_EXPIRED_FIXTURE | False | True | unauthenticated |
| t02_inactive_auth_session | DENY_CONTEXT_INACTIVE | DENY_CONTEXT_INACTIVE | False | True | unauthenticated |
| t02_malformed_claim_type | DENY_MALFORMED_CLAIM | DENY_MALFORMED_CLAIM | False | True | invalid_request |
| t02_malformed_context | DENY_CONTEXT_MALFORMED | DENY_CONTEXT_MALFORMED | False | True | unauthenticated |
| t02_missing_context | DENY_CONTEXT_MISSING | DENY_CONTEXT_MISSING | False | True | unauthenticated |
| t02_missing_record_id | DENY_MALFORMED_REQUEST | DENY_MALFORMED_REQUEST | False | True | invalid_request |
| t02_no_provider | DENY_AUTHORITY_UNAVAILABLE | DENY_AUTHORITY_UNAVAILABLE | False | True | unauthenticated |
| t02_permission_claim_refused | DENY_REQUEST_AUTHORITY_FIELD | DENY_REQUEST_AUTHORITY_FIELD | False | True | forbidden |
| t02_revoked_auth_session | DENY_CONTEXT_REVOKED | DENY_CONTEXT_REVOKED | False | True | unauthenticated |
| t02_role_claim_refused | DENY_REQUEST_AUTHORITY_FIELD | DENY_REQUEST_AUTHORITY_FIELD | False | True | forbidden |
| t02_scope_claim_refused | DENY_REQUEST_AUTHORITY_FIELD | DENY_REQUEST_AUTHORITY_FIELD | False | True | forbidden |
| t02_unknown_action | DENY_UNKNOWN_ACTION | DENY_UNKNOWN_ACTION | False | True | invalid_request |
| t02_unknown_context | DENY_CONTEXT_UNKNOWN | DENY_CONTEXT_UNKNOWN | False | True | unauthenticated |
| t02_unsupported_provider | DENY_PRINCIPAL_PROVIDER_UNSUPPORTED | DENY_PRINCIPAL_PROVIDER_UNSUPPORTED | False | True | unauthenticated |
| t02_user_id_claim_refused | DENY_REQUEST_AUTHORITY_FIELD | DENY_REQUEST_AUTHORITY_FIELD | False | True | forbidden |
| t02_wrong_type_context | DENY_CONTEXT_MISSING | DENY_CONTEXT_MISSING | False | True | unauthenticated |
| t03_cross_tenant_claim_by_tenant_a_user | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| t03_cross_tenant_delete | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| t03_cross_tenant_detail | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| t03_cross_tenant_download | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| t03_cross_tenant_export | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| t03_cross_tenant_list | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| t03_cross_tenant_update | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| t03_overlapping_local_ids_tenant_a_list | ALLOW | ALLOW | True | True | allowed |
| t03_overlapping_local_ids_tenant_b_list | ALLOW | ALLOW | True | True | allowed |
| t03_record_from_other_tenant | DENY_NESTED_MISMATCH | DENY_NESTED_MISMATCH | False | True | forbidden |
| t03_tenant_b_owner_own_scope | ALLOW | ALLOW | True | True | allowed |
| t04_archived_record_delete_refused | DENY_RESOURCE_INACTIVE | DENY_RESOURCE_INACTIVE | False | True | forbidden |
| t04_archived_record_detail_allowed | ALLOW | ALLOW | True | True | allowed |
| t04_archived_record_update_refused | DENY_RESOURCE_INACTIVE | DENY_RESOURCE_INACTIVE | False | True | forbidden |
| t04_crop_under_wrong_plot | DENY_NESTED_MISMATCH | DENY_NESTED_MISMATCH | False | True | forbidden |
| t04_device_under_wrong_plot | DENY_NESTED_MISMATCH | DENY_NESTED_MISMATCH | False | True | forbidden |
| t04_farm_plot_mismatch | DENY_UNRESOLVED_RESOURCE | DENY_UNRESOLVED_RESOURCE | False | True | forbidden |
| t04_inactive_farm | DENY_RESOURCE_INACTIVE | DENY_RESOURCE_INACTIVE | False | True | forbidden |
| t04_inactive_plot | DENY_RESOURCE_INACTIVE | DENY_RESOURCE_INACTIVE | False | True | forbidden |
| t04_plot_under_other_farm | DENY_SCOPE_SUBSTITUTION | DENY_SCOPE_SUBSTITUTION | False | True | forbidden |
| t04_record_under_wrong_crop | DENY_NESTED_MISMATCH | DENY_NESTED_MISMATCH | False | True | forbidden |
| t04_record_under_wrong_plot | DENY_NESTED_MISMATCH | DENY_NESTED_MISMATCH | False | True | forbidden |
| t04_unresolved_crop | DENY_UNRESOLVED_RESOURCE | DENY_UNRESOLVED_RESOURCE | False | True | forbidden |
| t04_unresolved_farm | DENY_UNRESOLVED_RESOURCE | DENY_UNRESOLVED_RESOURCE | False | True | forbidden |
| t05_inactive_membership_detail | DENY_MEMBERSHIP_INACTIVE | DENY_MEMBERSHIP_INACTIVE | False | True | forbidden |
| t05_no_membership_detail | DENY_MEMBERSHIP_ABSENT | DENY_MEMBERSHIP_ABSENT | False | True | forbidden |
| t05_revoked_device_grant | DENY_DEVICE_GRANT_REVOKED | DENY_DEVICE_GRANT_REVOKED | False | True | forbidden |
| t05_revoked_membership_detail | DENY_MEMBERSHIP_REVOKED | DENY_MEMBERSHIP_REVOKED | False | True | forbidden |
| t06_forged_actor_field_refused | DENY_REQUEST_AUTHORITY_FIELD | DENY_REQUEST_AUTHORITY_FIELD | False | True | forbidden |
| t06_operator_delete_refused | DENY_ROLE_LACKS_PERMISSION | DENY_ROLE_LACKS_PERMISSION | False | True | forbidden |
| t06_unknown_role_refused | DENY_ROLE_UNKNOWN | DENY_ROLE_UNKNOWN | False | True | forbidden |
| t06_viewer_delete_refused | DENY_ROLE_LACKS_PERMISSION | DENY_ROLE_LACKS_PERMISSION | False | True | forbidden |
| t06_viewer_update_refused | DENY_ROLE_LACKS_PERMISSION | DENY_ROLE_LACKS_PERMISSION | False | True | forbidden |
| t07_device_session_refused_as_human | DENY_PRINCIPAL_DOMAIN_WRONG | DENY_PRINCIPAL_DOMAIN_WRONG | False | True | unauthenticated |
| t07_human_cannot_use_device_id_as_authority | DENY_PRINCIPAL_DOMAIN_WRONG | DENY_PRINCIPAL_DOMAIN_WRONG | False | True | unauthenticated |
| t07_human_claiming_device_requires_grant_active | ALLOW | ALLOW | True | True | allowed |
| t07_human_claiming_device_without_grant | DENY_DEVICE_GRANT_ABSENT | DENY_DEVICE_GRANT_ABSENT | False | True | forbidden |
| t07_human_claiming_second_device_without_grant | DENY_DEVICE_GRANT_ABSENT | DENY_DEVICE_GRANT_ABSENT | False | True | forbidden |
| t07_viewer_with_device_grant_still_read_only | ALLOW | ALLOW | True | True | allowed |

## Revocation controls

```json
{
  "before_linearization": {
    "control": "revocation_before_linearization",
    "linearization": "revocation_commit_before_operation_write_lock",
    "operation_allowed": false,
    "operation_reason": "DENY_MEMBERSHIP_REVOKED",
    "writer_committed": true,
    "writer_error": []
  },
  "device_grant_revocation": {
    "after_allowed": false,
    "after_reason": "DENY_DEVICE_GRANT_REVOKED",
    "before_allowed": true,
    "control": "device_grant_revocation"
  },
  "in_flight_after_linearization": {
    "control": "in_flight_revocation_after_linearization",
    "in_flight_operation_allowed": true,
    "in_flight_operation_reason": "ALLOW",
    "in_flight_updated_value": "moisture=0.36",
    "linearization": "operation_commit_before_revocation_commit",
    "next_operation_allowed": false,
    "next_operation_reason": "DENY_MEMBERSHIP_REVOKED",
    "revoker_completed": true,
    "revoker_errors": []
  },
  "persists_across_restart": {
    "audit_rows_after_before": 1,
    "before_revocation_allowed": true,
    "before_revocation_reason": "ALLOW",
    "control": "revocation_at_operation_time_and_restart",
    "revoked_after_restart_allowed": false,
    "revoked_after_restart_reason": "DENY_MEMBERSHIP_REVOKED",
    "revoked_immediate_allowed": false,
    "revoked_immediate_reason": "DENY_MEMBERSHIP_REVOKED"
  },
  "role_downgrade": {
    "after_allowed": false,
    "after_reason": "DENY_ROLE_LACKS_PERMISSION",
    "before_allowed": true,
    "control": "role_downgrade_invalidates"
  },
  "unrelated_tenant_unaffected": {
    "control": "unrelated_tenant_unaffected",
    "other_tenant_user_allowed": true,
    "other_tenant_user_reason": "ALLOW",
    "revoked_user_tenant_a_allowed": false,
    "revoked_user_tenant_a_reason": "DENY_MEMBERSHIP_REVOKED"
  }
}
```

## Audit / non-disclosure controls (summary)

```json
{
  "completeness_and_immutability": {
    "allow_outcome": "allowed",
    "allow_reason_class": "ALLOW",
    "allow_row": {
      "action": "detail",
      "actor": "alice",
      "actor_domain": "human_fixture",
      "audit_id": "a265b6f66abd4cd2b9d441c494a88084",
      "audit_seq": 1,
      "auth_session_ref": "p5-fsess-alice",
      "clock_source": "fixture_tick",
      "clock_value": "fixture-tick:60",
      "correlation_id": "audit-allow-1",
      "extra_json": "{}",
      "grant_state": "none",
      "membership_state": "active:owner",
      "outcome": "allowed",
      "principal_provenance": "cp02_fixture_auth_session",
      "public_reason": "allowed",
      "reason_class": "ALLOW",
      "requested_scope": "p5-ta/f1/p1/c1/None/rec-1",
      "resolved_scope": "p5-ta/f1/p1/crop:c1/record:rec-1"
    },
    "audit_rows": 2,
    "control": "audit_completeness_and_immutability",
    "delete_refused_by_trigger": true,
    "deny_clock_value": "fixture-tick:61",
    "deny_correlation_id": "audit-deny-1",
    "deny_membership_state": "active:viewer",
    "deny_outcome": "denied",
    "deny_public_reason": "forbidden",
    "deny_reason_class": "DENY_ROLE_LACKS_PERMISSION",
    "deny_row": {
      "action": "update",
      "actor": "carol",
      "actor_domain": "human_fixture",
      "audit_id": "5b129b6bf6da4ad085f2e3ae5a060733",
      "audit_seq": 2,
      "auth_session_ref": "p5-fsess-carol",
      "clock_source": "fixture_tick",
      "clock_value": "fixture-tick:61",
      "correlation_id": "audit-deny-1",
      "extra_json": "{}",
      "grant_state": "not_evaluated",
      "membership_state": "active:viewer",
      "outcome": "denied",
      "principal_provenance": "cp02_fixture_auth_session",
      "public_reason": "forbidden",
      "reason_class": "DENY_ROLE_LACKS_PERMISSION",
      "requested_scope": "p5-ta/f1/p1/c1/None/rec-2",
      "resolved_scope": "p5-ta/f1/p1/crop:c1/record:rec-2"
    },
    "missing_audit_fields": [],
    "update_refused_by_trigger": true
  },
  "non_disclosure": {
    "control": "non_disclosure",
    "cross_tenant_and_nonmember_same_public": true,
    "existing_internal": "DENY_MEMBERSHIP_ABSENT",
    "existing_public": {
      "allowed": false,
      "error": "forbidden"
    },
    "nonexistent_internal": "DENY_UNRESOLVED_RESOURCE",
    "nonexistent_public": {
      "allowed": false,
      "error": "forbidden"
    },
    "nonmember_public": {
      "allowed": false,
      "error": "forbidden"
    },
    "public_view_has
```

## Causal campaign

| mutant | target | test | pristine | mutant | rebuilt | restored |
|---|---|---|---|---|---|---|
| M1_TENANT_BOUNDARY_REMOVED | scripts/parallel/p5_storage_auth/cp02_authorization.py | test_cross_tenant_scope_is_denied | 0 | 1 | 0 | True |
| M2_REVOKED_MEMBERSHIP_ACCEPTED | scripts/parallel/p5_storage_auth/cp02_authorization.py | test_revoked_membership_is_denied | 0 | 1 | 0 | True |
| M3_DEVICE_DOMAIN_ACCEPTED_AS_HUMAN | scripts/parallel/p5_storage_auth/cp02_principal.py | test_device_domain_cannot_act_as_human | 0 | 1 | 0 | True |

## A6 adoption

```json
{
  "a6_int_01_status": "OPEN_BLOCKING_APPLICABLE_REUSE",
  "actual_cp02_case_reconciliation": {
    "control": "a6_int_01_reconcile_actual_cp02_case_records",
    "failed_predicates": [],
    "group_counts": {
      "aux": 6,
      "t01": 10,
      "t02": 20,
      "t03": 11,
      "t04": 13,
      "t05": 4,
      "t06": 5,
      "t07": 6
    },
    "notes": [],
    "passed": true,
    "population": 75
  },
  "applicability_summary": {
    "P1": {
      "applicable_kinds": [
        "cp02_cases_result_records",
        "cp02_runner_result_json",
        "cp02_junit_xml",
        "cp02_causal_campaign_record"
      ],
      "not_applicable_kinds": [
        "cp02_revocation_control_records",
        "cp02_audit_rows"
      ],
      "title": "Authorized test-local exceptions only."
    },
    "P2": {
      "applicable_kinds": [
        "cp02_cases_result_records",
        "cp02_runner_result_json",
        "cp02_junit_xml",
        "cp02_causal_campaign_record",
        "cp02_revocation_control_records",
        "cp02_audit_rows"
      ],
      "not_applicable_kinds": [],
      "title": "Every authoritative open failure fails."
    },
    "P3": {
      "applicable_kinds": [
        "cp02_cases_result_records",
        "cp02_runner_result_json",
        "cp02_junit_xml",
        "cp02_causal_campaign_record",
        "cp02_revocation_control_records",
        "cp02_audit_rows"
      ],
      "not_applicable_kinds": [],
      "title": "Missing authoritative attestations fail."
    },
    "P4": {
      "applicable_kinds": [
        "cp02_cases_result_records",
        "cp02_runner_result_json",
        "cp02_junit_xml",
        "cp02_causal_campaign_record",
        "cp02_revocation_control_records",
        "cp02_audit_rows"
      ],
      "not_applicable_kinds": [],
      "title": "Exact identity and outcome correspondence."
    },
    "P5": {
      "applicable_kinds": [
        "cp02_cases_result_records",
        "cp02_runner_result_json",
        "cp02_junit_xml",
        "cp02_causal_campaign_record",
        "cp02_revocation_control_records",
        "cp02_audit_rows"
      ],
      "not_applicable_kinds": [],
      "title": "Duplicate, contradictory, malformed and unmatched records fail."
    },
    "P6": {
      "applicable_kinds": [
        "cp02_cases_result_records",
        "cp02_runner_result_json",
        "cp02_junit_xml",
        "cp02_causal_campaign_record",
        "cp02_revocation_control_records",
        "cp02_audit_rows"
      ],
      
```

