"""CP02 executable control cases — bounded synthetic fixture only.

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` / ``NOT_PRODUCTION_AUTHENTICATION``.

Every case builds a FRESH disposable SQLite fixture (``cp02_fixture_db``), runs
one authorization/operation control against the CP02 candidate, and returns a
compact, JSON-serialisable record:

  * ``decision`` (allowed, internal reason class) and the non-disclosing
    ``public_view``;
  * the appended audit row (clock, correlation id, actor, scopes, outcome,
    reason class, membership/grant state, provenance);
  * ``domain_unchanged`` — the protected-domain digest before/after the call
    (must be True for every refusal, and for every pure read);
  * for protected reads that allocate, the value summary.

Cases are grouped by the restored control IDs they support (T01..T07, T12
preparation) plus auxiliary CP02 checks. Nothing here is production evidence.
"""
from __future__ import annotations

from typing import Any

from scripts.parallel.p5_storage_auth import cp02_authorization as az
from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth.cp02_principal import (
    FixturePrincipalProvider,
    UnsupportedTrustedProvider,
)

PROVIDER = FixturePrincipalProvider()
C = it.RequestClaims

#: Common in-scope claims for tenant A owner alice (tenant-a / f1 / p1 / crop c1).
TA_CLAIMS = dict(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1')
TB_CLAIMS = dict(tenant_id='p5-tb', farm_id='f1', plot_id='p1', crop_session_id='c1')

_OPS = {
    'list': az.op_list,
    'detail': az.op_detail,
    'nested_lookup': az.op_nested_lookup,
    'download': az.op_download,
    'export': az.op_export,
    'history': az.op_history,
    'paginate': az.op_paginate,
    'update': az.op_update,
    'delete': az.op_delete,
}


def _summary(value: Any) -> Any:
    """Compact JSON-safe summary of an operation value."""
    if value is None:
        return None
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in ('records', 'items', 'export'):
                out[key] = [r.get('record_id') for r in item]
                out[key + '_count'] = len(item)
            else:
                out[key] = item
        return out
    return value


def _audit_matches(audit_dict: Any, result: Any) -> bool:
    """The persisted audit row must be the truthful final decision."""
    if audit_dict is None:
        return False
    outcome = 'allowed' if result.allowed else 'denied'
    return (audit_dict.get('outcome') == outcome
            and audit_dict.get('reason_class') == result.decision.reason_class
            and audit_dict.get('action') == result.audit.action)


def run_case(name: str) -> dict:
    """Execute one named CP02 control and return its evidence record."""
    spec = CASES[name]
    fixture = fx.create_fixture()
    try:
        db_path = fixture['db_path']
        conn = fx.open_connection(db_path)
        try:
            before = fx.domain_digest(conn)
            before_audit = fx.audit_count(conn)
            op_name = spec['op']
            kwargs: dict = dict(
                provider=spec.get('provider', PROVIDER),
                context_ref=spec['context_ref'],
                claims=spec['claims'],
                now_tick=spec.get('now_tick', 50),
                correlation_id=spec.get('correlation_id', f'corr-{name}'),
            )
            if 'extra' in spec:
                kwargs.update(spec['extra'])
            if 'provider' in spec and spec['provider'] is None:
                kwargs['provider'] = None
            result = _OPS[op_name](conn, **kwargs)
            after = fx.domain_digest(conn)
            after_audit = fx.audit_count(conn)
            audit_row = conn.execute(
                'SELECT * FROM c02_auth_audit ORDER BY audit_seq DESC LIMIT 1').fetchone()
        finally:
            conn.close()
        audit_dict = dict(audit_row) if audit_row is not None else None
        record = {
            'case': name,
            'op': op_name,
            'expected_reason': spec['expected_reason'],
            'allowed': result.allowed,
            'reason_class': result.decision.reason_class,
            'public_view': result.public_view(),
            'public_reason': result.decision.public_reason,
            'value_summary': _summary(result.value),
            'domain_unchanged': before['digest'] == after['digest'],
            'audit_rows_added': after_audit - before_audit,
            'audit_row': audit_dict,
            'audit_matches_decision': _audit_matches(audit_dict, result),
        }
        return record
    finally:
        fx.dispose_fixture_root(fixture['root'])


# --------------------------------------------------------------------------- #
# Case table. ``expected_reason`` is the internal diagnostic class asserted by
# the tests (the public view is asserted separately to be non-disclosing).
# --------------------------------------------------------------------------- #

CASES: dict[str, dict] = {
    # ---- T01: authenticated permitted user (trusted fixture human principal) --
    't01_owner_read_detail': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.ALLOW},
    't01_owner_list': {
        'op': 'list', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'expected_reason': it.ALLOW},
    't01_owner_export': {
        'op': 'export', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'expected_reason': it.ALLOW},
    't01_owner_download': {
        'op': 'download', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.ALLOW},
    't01_owner_nested_lookup': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, device_id='d1'), 'expected_reason': it.ALLOW},
    't01_owner_history': {
        'op': 'history', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.ALLOW},
    't01_owner_update': {
        'op': 'update', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-2'), 'extra': {'new_value': 'moisture=0.31'},
        'expected_reason': it.ALLOW},
    't01_owner_delete_disposable': {
        'op': 'delete', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-3'), 'expected_reason': it.ALLOW},
    't01_operator_write': {
        'op': 'update', 'context_ref': fx.CTX_BOB,
        'claims': C(**TA_CLAIMS, record_id='rec-2'), 'extra': {'new_value': 'moisture=0.32'},
        'expected_reason': it.ALLOW},
    't01_viewer_read': {
        'op': 'detail', 'context_ref': fx.CTX_CAROL,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.ALLOW},
    # ---- T02: unauthenticated and default deny --------------------------------
    't02_missing_context': {
        'op': 'detail', 'context_ref': None,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_CONTEXT_MISSING},
    't02_empty_context': {
        'op': 'detail', 'context_ref': '',
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_CONTEXT_MISSING},
    't02_unknown_context': {
        'op': 'detail', 'context_ref': 'p5-fsess-nobody',
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_CONTEXT_UNKNOWN},
    't02_wrong_type_context': {
        'op': 'detail', 'context_ref': 12345,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_CONTEXT_MISSING},
    't02_malformed_context': {
        'op': 'detail', 'context_ref': 'bad\x00ref',
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_CONTEXT_MALFORMED},
    't02_unknown_action': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'extra': {'action': 'frobnicate'},
        'expected_reason': it.DENY_UNKNOWN_ACTION, 'action_override': True},
    't02_disallowed_device_action': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'extra': {'action': 'device_command'},
        'expected_reason': it.DENY_UNSUPPORTED_ACTION, 'action_override': True},
    't02_role_claim_refused': {
        'op': 'detail', 'context_ref': fx.CTX_CAROL,
        'claims': C(**TA_CLAIMS, record_id='rec-1', role='owner'),
        'expected_reason': it.DENY_REQUEST_AUTHORITY_FIELD},
    't02_permission_claim_refused': {
        'op': 'detail', 'context_ref': fx.CTX_CAROL,
        'claims': C(**TA_CLAIMS, record_id='rec-1', permission='admin'),
        'expected_reason': it.DENY_REQUEST_AUTHORITY_FIELD},
    't02_actor_claim_refused': {
        'op': 'detail', 'context_ref': fx.CTX_CAROL,
        'claims': C(**TA_CLAIMS, record_id='rec-1', actor='alice'),
        'expected_reason': it.DENY_REQUEST_AUTHORITY_FIELD},
    't02_user_id_claim_refused': {
        'op': 'detail', 'context_ref': fx.CTX_IVAN,
        'claims': C(**TA_CLAIMS, record_id='rec-1', user_id='alice'),
        'expected_reason': it.DENY_REQUEST_AUTHORITY_FIELD},
    't02_scope_claim_refused': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1', scope='p5-tb/f1/p1'),
        'expected_reason': it.DENY_REQUEST_AUTHORITY_FIELD},
    't02_malformed_claim_type': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(tenant_id=42, farm_id='f1', plot_id='p1', record_id='rec-1'),
        'expected_reason': it.DENY_MALFORMED_CLAIM},
    't02_missing_record_id': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'expected_reason': it.DENY_MALFORMED_REQUEST},
    't02_unsupported_provider': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'),
        'provider': UnsupportedTrustedProvider(),
        'expected_reason': it.DENY_PRINCIPAL_PROVIDER_UNSUPPORTED},
    't02_no_provider': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'provider': None,
        'expected_reason': it.DENY_AUTHORITY_UNAVAILABLE},
    't02_expired_fixture_session': {
        'op': 'detail', 'context_ref': fx.CTX_EXPIRED,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_CONTEXT_EXPIRED_FIXTURE},
    't02_revoked_auth_session': {
        'op': 'detail', 'context_ref': fx.CTX_REVOKED_SESSION,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_CONTEXT_REVOKED},
    't02_inactive_auth_session': {
        'op': 'detail', 'context_ref': fx.CTX_INACTIVE_SESSION,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_CONTEXT_INACTIVE},
    't02_disabled_user': {
        'op': 'detail', 'context_ref': fx.CTX_FRANK,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_ACCOUNT_INACTIVE},
    # ---- T03: cross-tenant object and list isolation --------------------------
    't03_cross_tenant_detail': {
        'op': 'detail', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    't03_cross_tenant_list': {
        'op': 'list', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TA_CLAIMS), 'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    't03_cross_tenant_export': {
        'op': 'export', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TA_CLAIMS), 'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    't03_cross_tenant_download': {
        'op': 'download', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    't03_cross_tenant_update': {
        'op': 'update', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TA_CLAIMS, record_id='rec-2'), 'extra': {'new_value': 'moisture=0.99'},
        'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    't03_cross_tenant_delete': {
        'op': 'delete', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TA_CLAIMS, record_id='rec-2'), 'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    't03_cross_tenant_claim_by_tenant_a_user': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TB_CLAIMS, record_id='rec-6'),
        'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    't03_tenant_b_owner_own_scope': {
        'op': 'detail', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TB_CLAIMS, record_id='rec-6'), 'expected_reason': it.ALLOW},
    't03_overlapping_local_ids_tenant_b_list': {
        'op': 'list', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TB_CLAIMS), 'expected_reason': it.ALLOW},
    't03_overlapping_local_ids_tenant_a_list': {
        'op': 'list', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'expected_reason': it.ALLOW},
    't03_record_from_other_tenant': {
        'op': 'detail', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TB_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_NESTED_MISMATCH},
    # ---- T04: nested farm/plot/crop/device mismatch ---------------------------
    't04_crop_under_wrong_plot': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_ALICE,
        'claims': C(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c4'),
        'expected_reason': it.DENY_NESTED_MISMATCH},
    't04_device_under_wrong_plot': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_ALICE,
        'claims': C(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1', device_id='d3'),
        'expected_reason': it.DENY_NESTED_MISMATCH},
    't04_record_under_wrong_plot': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-5'),
        'expected_reason': it.DENY_NESTED_MISMATCH},
    't04_record_under_wrong_crop': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-4'),
        'expected_reason': it.DENY_NESTED_MISMATCH},
    't04_farm_plot_mismatch': {
        'op': 'list', 'context_ref': fx.CTX_ALICE,
        'claims': C(tenant_id='p5-ta', farm_id='f2', plot_id='p1', crop_session_id='c1'),
        'expected_reason': it.DENY_UNRESOLVED_RESOURCE},
    't04_plot_under_other_farm': {
        'op': 'list', 'context_ref': fx.CTX_HEIDI,
        'claims': C(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1'),
        'expected_reason': it.DENY_SCOPE_SUBSTITUTION},
    't04_unresolved_farm': {
        'op': 'list', 'context_ref': fx.CTX_ALICE,
        'claims': C(tenant_id='p5-ta', farm_id='f9', plot_id='p1', crop_session_id='c1'),
        'expected_reason': it.DENY_UNRESOLVED_RESOURCE},
    't04_unresolved_crop': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_ALICE,
        'claims': C(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c99'),
        'expected_reason': it.DENY_UNRESOLVED_RESOURCE},
    't04_inactive_farm': {
        'op': 'list', 'context_ref': fx.CTX_ALICE,
        'claims': C(tenant_id='p5-ta', farm_id='f3', plot_id='p4', crop_session_id='c5'),
        'expected_reason': it.DENY_RESOURCE_INACTIVE},
    't04_inactive_plot': {
        'op': 'list', 'context_ref': fx.CTX_ALICE,
        'claims': C(tenant_id='p5-ta', farm_id='f4', plot_id='p5', crop_session_id='c6'),
        'expected_reason': it.DENY_RESOURCE_INACTIVE},
    't04_archived_record_detail_allowed': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-7'), 'expected_reason': it.ALLOW},
    't04_archived_record_update_refused': {
        'op': 'update', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-7'), 'extra': {'new_value': 'moisture=0.11'},
        'expected_reason': it.DENY_RESOURCE_INACTIVE},
    't04_archived_record_delete_refused': {
        'op': 'delete', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-7'), 'expected_reason': it.DENY_RESOURCE_INACTIVE},
    # ---- T05: revocation (single-decision; concurrency in cp02_revocation) -----
    't05_revoked_membership_detail': {
        'op': 'detail', 'context_ref': fx.CTX_ERIN,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_MEMBERSHIP_REVOKED},
    't05_inactive_membership_detail': {
        'op': 'detail', 'context_ref': fx.CTX_YUKI,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_MEMBERSHIP_INACTIVE},
    't05_no_membership_detail': {
        'op': 'detail', 'context_ref': fx.CTX_IVAN,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    't05_revoked_device_grant': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_GRACE,
        'claims': C(**TA_CLAIMS, device_id='d1'), 'expected_reason': it.DENY_DEVICE_GRANT_REVOKED},
    # ---- T06: role escalation and forged actor refusal ------------------------
    't06_viewer_update_refused': {
        'op': 'update', 'context_ref': fx.CTX_CAROL,
        'claims': C(**TA_CLAIMS, record_id='rec-2'), 'extra': {'new_value': 'moisture=0.77'},
        'expected_reason': it.DENY_ROLE_LACKS_PERMISSION},
    't06_viewer_delete_refused': {
        'op': 'delete', 'context_ref': fx.CTX_CAROL,
        'claims': C(**TA_CLAIMS, record_id='rec-2'),
        'expected_reason': it.DENY_ROLE_LACKS_PERMISSION},
    't06_operator_delete_refused': {
        'op': 'delete', 'context_ref': fx.CTX_BOB,
        'claims': C(**TA_CLAIMS, record_id='rec-2'),
        'expected_reason': it.DENY_ROLE_LACKS_PERMISSION},
    't06_unknown_role_refused': {
        'op': 'detail', 'context_ref': fx.CTX_ZOE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_ROLE_UNKNOWN},
    't06_forged_actor_field_refused': {
        'op': 'delete', 'context_ref': fx.CTX_CAROL,
        'claims': C(**TA_CLAIMS, record_id='rec-2', actor='alice', role='owner'),
        'expected_reason': it.DENY_REQUEST_AUTHORITY_FIELD},
    # ---- T07: device principal versus human principal confusion ---------------
    't07_device_session_refused_as_human': {
        'op': 'detail', 'context_ref': fx.CTX_DEVICE_SESSION,
        'claims': C(**TA_CLAIMS, record_id='rec-1'),
        'expected_reason': it.DENY_PRINCIPAL_DOMAIN_WRONG},
    't07_human_claiming_device_requires_grant_active': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, device_id='d1'), 'expected_reason': it.ALLOW},
    't07_human_claiming_device_without_grant': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_BOB,
        'claims': C(**TA_CLAIMS, device_id='d1'), 'expected_reason': it.DENY_DEVICE_GRANT_ABSENT},
    't07_human_claiming_second_device_without_grant': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, device_id='d2'), 'expected_reason': it.DENY_DEVICE_GRANT_ABSENT},
    't07_viewer_with_device_grant_still_read_only': {
        'op': 'nested_lookup', 'context_ref': fx.CTX_CAROL,
        'claims': C(**TA_CLAIMS, device_id='d1'), 'expected_reason': it.ALLOW},
    't07_human_cannot_use_device_id_as_authority': {
        'op': 'detail', 'context_ref': fx.CTX_DEVICE_SESSION,
        'claims': C(**TA_CLAIMS, device_id='d1', record_id='rec-1'),
        'expected_reason': it.DENY_PRINCIPAL_DOMAIN_WRONG},
    # ---- Auxiliary CP02 scope/pagination/ambiguity/audit ----------------------
    'aux_ambiguous_scope': {
        'op': 'detail', 'context_ref': fx.CTX_JUDY,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'expected_reason': it.DENY_AMBIGUOUS_SCOPE},
    'aux_pagination_default': {
        'op': 'paginate', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'expected_reason': it.ALLOW},
    'aux_pagination_scope_key_denied': {
        'op': 'paginate', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'extra': {'pagination': {'limit': 2, 'offset': 0, 'tenant_id': 'p5-tb'}},
        'expected_reason': it.DENY_PAGINATION_SCOPE},
    'aux_pagination_bad_limit': {
        'op': 'paginate', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'extra': {'pagination': {'limit': 0, 'offset': 0}},
        'expected_reason': it.DENY_MALFORMED_REQUEST},
    'aux_history_empty_for_scope_cross': {
        'op': 'history', 'context_ref': fx.CTX_DAVE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'),
        'expected_reason': it.DENY_MEMBERSHIP_ABSENT},
    'aux_missing_correlation_id': {
        'op': 'detail', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-1'), 'extra': {'correlation_id': ''},
        'expected_reason': it.DENY_MALFORMED_REQUEST},
    # ---- Directive 03 correction regressions (case-table surface) -------------
    'aux_pagination_wrong_type': {
        'op': 'paginate', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'extra': {'pagination': ['bad']},
        'expected_reason': it.DENY_MALFORMED_REQUEST},
    'aux_pagination_string_type': {
        'op': 'list', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'extra': {'pagination': {'limit': '2', 'offset': 0}},
        'expected_reason': it.DENY_MALFORMED_REQUEST},
    'aux_pagination_valid': {
        'op': 'paginate', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS), 'extra': {'pagination': {'limit': 2, 'offset': 0}},
        'expected_reason': it.ALLOW},
    'aux_invalid_update_empty_value': {
        'op': 'update', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-2'), 'extra': {'new_value': '   '},
        'expected_reason': it.DENY_MALFORMED_REQUEST},
    'aux_invalid_update_nonstring_value': {
        'op': 'update', 'context_ref': fx.CTX_ALICE,
        'claims': C(**TA_CLAIMS, record_id='rec-2'), 'extra': {'new_value': 42},
        'expected_reason': it.DENY_MALFORMED_REQUEST},
}


def _apply_action_override(name: str) -> dict:
    """Special-case: call evaluate_decision with a raw override action string."""
    spec = CASES[name]
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            before = fx.domain_digest(conn)
            before_audit = fx.audit_count(conn)
            result = az.evaluate_decision(
                conn, provider=PROVIDER, context_ref=spec['context_ref'],
                claims=spec['claims'], action=spec['extra']['action'], now_tick=50,
                correlation_id=f'corr-{name}')
            after = fx.domain_digest(conn)
            after_audit = fx.audit_count(conn)
            audit_row = conn.execute(
                'SELECT * FROM c02_auth_audit ORDER BY audit_seq DESC LIMIT 1').fetchone()
        finally:
            conn.close()
        return {
            'case': name,
            'op': 'evaluate_decision',
            'expected_reason': spec['expected_reason'],
            'allowed': result.decision.allowed,
            'reason_class': result.decision.reason_class,
            'public_view': result.decision.public_view(),
            'public_reason': result.decision.public_reason,
            'value_summary': None,
            'domain_unchanged': before['digest'] == after['digest'],
            'audit_rows_added': after_audit - before_audit,
            'audit_row': dict(audit_row) if audit_row is not None else None,
            'audit_matches_decision': _audit_matches(
                dict(audit_row) if audit_row is not None else None, result),
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


def run_case_full(name: str) -> dict:
    spec = CASES[name]
    if spec.get('action_override'):
        return _apply_action_override(name)
    return run_case(name)


ALL_CASE_NAMES = tuple(CASES)
DENIAL_CASES = tuple(n for n, s in CASES.items() if s['expected_reason'] != it.ALLOW)
ALLOW_CASES = tuple(n for n, s in CASES.items() if s['expected_reason'] == it.ALLOW)

__all__ = ['CASES', 'ALL_CASE_NAMES', 'DENIAL_CASES', 'ALLOW_CASES', 'run_case',
           'run_case_full', 'PROVIDER']
