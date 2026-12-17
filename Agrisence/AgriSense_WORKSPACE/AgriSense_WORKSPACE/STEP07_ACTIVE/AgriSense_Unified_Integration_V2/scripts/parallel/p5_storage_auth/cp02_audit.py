"""CP02 immutable audit context and non-disclosure controls.

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` — disposable fixture only.

Controls:
  * audit completeness: every decision (allowed or denied) appends exactly ONE
    immutable audit row with the trusted actor, requested scope, resolved
    scope, action, outcome, authoritative membership/grant state, reason class,
    fixture clock and correlation id;
  * public/private separation: the PUBLIC denial is non-disclosing (one of
    ``unauthenticated`` / ``forbidden`` / ``invalid_request``) and never carries
    the internal reason class; an existing cross-scope object and a nonexistent
    object yield byte-identical public views for a non-member;
  * audit immutability: UPDATE/DELETE on the audit table is refused by trigger;
  * refused mutations do not mutate protected domain state, and the audit row's
    authoritative membership/grant state reflects the stored state at decision
    time.
"""
from __future__ import annotations

import sqlite3

from scripts.parallel.p5_storage_auth import cp02_authorization as az
from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider

PROVIDER = FixturePrincipalProvider()
C = it.RequestClaims

REQUIRED_AUDIT_FIELDS = (
    'audit_id', 'clock_source', 'clock_value', 'correlation_id', 'actor',
    'actor_domain', 'requested_scope', 'resolved_scope', 'action', 'outcome',
    'reason_class', 'public_reason', 'membership_state', 'grant_state',
    'auth_session_ref', 'principal_provenance',
)


def control_audit_completeness_and_immutability() -> dict:
    """One immutable audit row per decision, with complete immutable context."""
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            claims_allow = C(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                             crop_session_id='c1', record_id='rec-1')
            allow = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                 claims=claims_allow, now_tick=60,
                                 correlation_id='audit-allow-1')
            # Refused mutation: viewer tries to update (role lacks write).
            claims_deny = C(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                            crop_session_id='c1', record_id='rec-2')
            deny = az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_CAROL,
                                claims=claims_deny, now_tick=61,
                                correlation_id='audit-deny-1', new_value='moisture=0.88')
            rows = conn.execute('SELECT * FROM c02_auth_audit ORDER BY audit_seq').fetchall()
            missing_fields = []
            for row in rows:
                d = dict(row)
                for field_name in REQUIRED_AUDIT_FIELDS:
                    if not str(d.get(field_name, '')).strip():
                        missing_fields.append((d.get('audit_id'), field_name))
            allow_row = [dict(r) for r in rows if r['correlation_id'] == 'audit-allow-1'][0]
            deny_row = [dict(r) for r in rows if r['correlation_id'] == 'audit-deny-1'][0]

            # Immutability triggers.
            update_refused = False
            delete_refused = False
            try:
                conn.execute("UPDATE c02_auth_audit SET outcome='tampered'")
            except sqlite3.DatabaseError:
                update_refused = True
            try:
                conn.execute('DELETE FROM c02_auth_audit')
            except sqlite3.DatabaseError:
                delete_refused = True
        finally:
            conn.close()
        return {
            'control': 'audit_completeness_and_immutability',
            'audit_rows': len(rows),
            'missing_audit_fields': missing_fields,
            'allow_row': allow_row,
            'deny_row': deny_row,
            'allow_outcome': allow_row['outcome'],
            'allow_reason_class': allow_row['reason_class'],
            'deny_outcome': deny_row['outcome'],
            'deny_reason_class': deny_row['reason_class'],
            'deny_membership_state': deny_row['membership_state'],
            'deny_clock_value': deny_row['clock_value'],
            'deny_correlation_id': deny_row['correlation_id'],
            'update_refused_by_trigger': update_refused,
            'delete_refused_by_trigger': delete_refused,
            'deny_public_reason': deny_row['public_reason'],
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_non_disclosure() -> dict:
    """Existing-but-unauthorized vs nonexistent produce byte-identical public views."""
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            # Tenant-B owner (dave) probes an EXISTING tenant-A record id.
            existing = az.op_detail(
                conn, provider=PROVIDER, context_ref=fx.CTX_DAVE,
                claims=C(tenant_id='p5-ta', farm_id='f1', plot_id='p1', record_id='rec-1'),
                now_tick=50, correlation_id='nd-existing')
            # Same caller probes a NONEXISTENT record id in the same claim.
            nonexistent = az.op_detail(
                conn, provider=PROVIDER, context_ref=fx.CTX_DAVE,
                claims=C(tenant_id='p5-ta', farm_id='f1', plot_id='p1', record_id='rec-absent'),
                now_tick=50, correlation_id='nd-nonexistent')
            # An unknown/unauthenticated context probing an existing record.
            unauth = az.op_detail(
                conn, provider=PROVIDER, context_ref='p5-fsess-unknown',
                claims=C(tenant_id='p5-ta', farm_id='f1', plot_id='p1', record_id='rec-1'),
                now_tick=50, correlation_id='nd-unauth')
            # A caller with no membership probing an existing record.
            nonmember = az.op_detail(
                conn, provider=PROVIDER, context_ref=fx.CTX_IVAN,
                claims=C(tenant_id='p5-ta', farm_id='f1', plot_id='p1', record_id='rec-1'),
                now_tick=50, correlation_id='nd-nonmember')
        finally:
            conn.close()
        return {
            'control': 'non_disclosure',
            'existing_public': existing.decision.public_view(),
            'nonexistent_public': nonexistent.decision.public_view(),
            'existing_internal': existing.decision.reason_class,
            'nonexistent_internal': nonexistent.decision.reason_class,
            'public_views_identical_existing_vs_nonexistent': (
                existing.decision.public_view() == nonexistent.decision.public_view()),
            'unauth_public': unauth.decision.public_view(),
            'nonmember_public': nonmember.decision.public_view(),
            'cross_tenant_and_nonmember_same_public': (
                existing.decision.public_view() == nonmember.decision.public_view()),
            'public_view_has_no_internal_reason': (
                'reason_class' not in existing.decision.public_view()
                and 'tenant' not in str(existing.decision.public_view())),
            'values_never_returned': (
                existing.value is None and nonexistent.value is None
                and unauth.value is None and nonmember.value is None),
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_refused_mutation_leaves_state_and_audit_consistent() -> dict:
    """A refused update/delete changes no domain row and records the denial."""
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            claims = C(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                       crop_session_id='c1', record_id='rec-2')
            before = fx.domain_digest(conn)
            before_rows = conn.execute(
                "SELECT value, updated_tick FROM c02_record WHERE record_id='rec-2'").fetchone()
            before_hist = conn.execute(
                "SELECT COUNT(*) FROM c02_record_history WHERE record_id='rec-2'").fetchone()[0]
            refused_update = az.op_update(
                conn, provider=PROVIDER, context_ref=fx.CTX_CAROL, claims=claims,
                now_tick=70, correlation_id='refuse-update', new_value='tampered')
            refused_delete = az.op_delete(
                conn, provider=PROVIDER, context_ref=fx.CTX_BOB, claims=claims,
                now_tick=71, correlation_id='refuse-delete')
            after = fx.domain_digest(conn)
            after_rows = conn.execute(
                "SELECT value, updated_tick FROM c02_record WHERE record_id='rec-2'").fetchone()
            after_hist = conn.execute(
                "SELECT COUNT(*) FROM c02_record_history WHERE record_id='rec-2'").fetchone()[0]
            audit_rows = conn.execute(
                "SELECT correlation_id, outcome, reason_class FROM c02_auth_audit "
                "WHERE correlation_id IN ('refuse-update','refuse-delete') ORDER BY audit_seq"
            ).fetchall()
        finally:
            conn.close()
        return {
            'control': 'refused_mutation_no_state_change',
            'refused_update_allowed': refused_update.allowed,
            'refused_update_reason': refused_update.decision.reason_class,
            'refused_delete_allowed': refused_delete.allowed,
            'refused_delete_reason': refused_delete.decision.reason_class,
            'domain_unchanged': before['digest'] == after['digest'],
            'record_value_before': dict(before_rows),
            'record_value_after': dict(after_rows),
            'history_rows_before': before_hist,
            'history_rows_after': after_hist,
            'audit_rows': [dict(r) for r in audit_rows],
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


__all__ = [
    'REQUIRED_AUDIT_FIELDS', 'control_audit_completeness_and_immutability',
    'control_non_disclosure', 'control_refused_mutation_leaves_state_and_audit_consistent',
]
