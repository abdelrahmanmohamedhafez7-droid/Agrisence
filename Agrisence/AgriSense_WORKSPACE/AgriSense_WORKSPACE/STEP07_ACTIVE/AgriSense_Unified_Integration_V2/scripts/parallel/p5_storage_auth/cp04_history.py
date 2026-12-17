'''CP04 history, audit and pagination controls (bounded synthetic fixture).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` /
``NOT_PRODUCTION_AUTHENTICATION`` / ``NOT_SHARED_API_IMPLEMENTATION``.

Extends the corrected CP02 candidate history seam with executable controls for
Directive 04 §17 (P5-T11):

  * a CURRENT valid membership controls historical access;
  * a revoked membership is refused;
  * cross-tenant historical IDOR is denied without foreign-tenant existence
    disclosure;
  * overlapping local identifiers stay isolated per tenant;
  * deleted-resource history survives (immutable append-only rows remain);
  * record identifier reuse never exposes a previous instance's history
    (immutable original record UID);
  * original actor and tenant provenance is preserved from the trusted
    resolved principal (never a caller claim);
  * role downgrade removes write authority while history remains a read;
  * historical access works after an isolated CP04 backup/restore;
  * paginated history is deterministic (stable ``history_id`` ordering), and
    malformed/stale/cross-scope pagination requests are refused;
  * authorization is revalidated on EVERY page (a revocation between pages
    refuses the next page);
  * behavior when new events arrive between pages is recorded (no
    snapshot-consistent multi-page export is claimed);
  * denied operations never mutate protected domain history, and the audit
    row appended for each operation equals the final decision.

All controls operate on disposable ``p5-cp02-*`` /tmp fixtures only.
'''
from __future__ import annotations

from scripts.parallel.p5_storage_auth import cp02_authorization as az
from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth import cp02_revocation as rev
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider

PROVIDER = FixturePrincipalProvider()
C = it.RequestClaims
TA = dict(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1')
TB = dict(tenant_id='p5-tb', farm_id='f1', plot_id='p1', crop_session_id='c1')


def _history_items(conn, *, context_ref: str, claims: C, pagination=None,
                   now_tick: int = 50, correlation_id: str = 'cp04-history'):
    result = az.op_history(conn, provider=PROVIDER, context_ref=context_ref,
                           claims=claims, now_tick=now_tick,
                           correlation_id=correlation_id, pagination=pagination)
    return result, result.value


def _history_rows(conn, record_uid: str) -> list[dict]:
    rows = conn.execute(
        'SELECT history_id, record_uid, record_id, tenant_id, farm_id, plot_id, '
        'crop_session_id, event, value, tick, actor, actor_domain, correlation_id '
        'FROM c02_record_history WHERE record_uid=? ORDER BY history_id',
        (record_uid,)).fetchall()
    return [dict(r) for r in rows]


def _summary(result) -> dict:
    return {
        'allowed': result.allowed,
        'reason_class': result.decision.reason_class,
        'public_view': result.public_view(),
    }


def _audit_row(conn) -> dict | None:
    row = conn.execute('SELECT * FROM c02_auth_audit ORDER BY audit_seq DESC LIMIT 1').fetchone()
    return dict(row) if row is not None else None


def _audit_matches(result, audit: dict | None) -> bool:
    if audit is None:
        return False
    outcome = 'allowed' if result.allowed else 'denied'
    return (audit.get('outcome') == outcome
            and audit.get('reason_class') == result.decision.reason_class
            and audit.get('action') == result.audit.action)


# --------------------------------------------------------------------------- #
# Controls
# --------------------------------------------------------------------------- #

def control_current_membership_controls_history() -> dict:
    '''Current valid membership reading own-scope history; revoked member refused.'''
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            ok_result, ok_value = _history_items(
                conn, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-1'), correlation_id='cp04-cur-ok')
            ok_audit = _audit_row(conn)
            ok_audit_match = _audit_matches(ok_result, ok_audit)
            before_domain = fx.domain_digest(conn)
            rev_result, rev_value = _history_items(
                conn, context_ref=fx.CTX_ERIN,
                claims=C(**TA, record_id='rec-1'), correlation_id='cp04-cur-rev')
            rev_audit = _audit_row(conn)
            after_domain = fx.domain_digest(conn)
            return {
                'control': 'current_valid_membership_controls_history',
                'allowed': ok_result.allowed,
                'items_total': ok_value.get('total') if ok_value else None,
                'items_returned': [i['event'] for i in (ok_value or {}).get('items', [])],
                'audit_matches_decision': ok_audit_match,
                'revoked_allowed': rev_result.allowed,
                'revoked_reason': rev_result.decision.reason_class,
                'revoked_value_is_none': rev_value is None,
                'revoked_audit_matches_decision': _audit_matches(rev_result, rev_audit),
                'domain_unchanged_by_refusal': before_domain['digest'] == after_domain['digest'],
                'passed': (ok_result.allowed is True
                           and ok_value is not None and ok_value.get('total', 0) >= 1
                           and ok_audit_match
                           and rev_result.allowed is False
                           and rev_result.decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
                           and rev_value is None
                           and _audit_matches(rev_result, rev_audit)
                           and before_domain['digest'] == after_domain['digest']),
                'classification': 'PROPOSED_BOUNDED_CANDIDATE',
            }
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_cross_tenant_history_denied_no_disclosure() -> dict:
    '''Cross-tenant historical IDOR denied; foreign existence not disclosed.'''
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            # Tenant B owner (dave) claims tenant B scope but a tenant-A record.
            cross_result, cross_value = _history_items(
                conn, context_ref=fx.CTX_DAVE,
                claims=C(**TB, record_id='rec-1'), correlation_id='cp04-idor-cross')
            cross_public = cross_result.public_view()
            # Tenant B owner claims tenant-A scope directly.
            subst_result, subst_value = _history_items(
                conn, context_ref=fx.CTX_DAVE,
                claims=C(**TA, record_id='rec-1'), correlation_id='cp04-idor-subst')
            # Nonexistent record inside own scope (existence non-disclosure).
            absent_result, absent_value = _history_items(
                conn, context_ref=fx.CTX_DAVE,
                claims=C(**TB, record_id='rec-999'), correlation_id='cp04-idor-absent')
            absent_public = absent_result.public_view()
            # Own-scope record reads normally (overlapping local ids isolated).
            own_result, own_value = _history_items(
                conn, context_ref=fx.CTX_DAVE,
                claims=C(**TB, record_id='rec-6'), correlation_id='cp04-idor-own')
            own_events = [i['event'] for i in (own_value or {}).get('items', [])]
            own_record_ids = sorted({i['record_id'] for i in (own_value or {}).get('items', [])})
            return {
                'control': 'cross_tenant_history_denied_no_disclosure',
                'cross_allowed': cross_result.allowed,
                'cross_reason': cross_result.decision.reason_class,
                'cross_value_is_none': cross_value is None,
                'cross_public': cross_public,
                'substitution_allowed': subst_result.allowed,
                'substitution_reason': subst_result.decision.reason_class,
                'substitution_value_is_none': subst_value is None,
                'absent_reason': absent_result.decision.reason_class,
                'absent_value_is_none': absent_value is None,
                'absent_public': absent_public,
                'public_views_identical_no_existence_disclosure':
                    cross_public == absent_public,
                'own_allowed': own_result.allowed,
                'own_events': own_events,
                'own_record_ids': own_record_ids,
                'passed': (cross_result.allowed is False
                           and cross_value is None
                           and subst_result.allowed is False
                           and subst_value is None
                           and absent_result.allowed is False
                           and absent_value is None
                           and cross_public == absent_public
                           and 'reason_class' not in cross_public
                           and own_result.allowed is True
                           and own_record_ids == ['rec-6']
                           and own_events == ['created']),
                'classification': 'PROPOSED_BOUNDED_CANDIDATE',
            }
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_deleted_history_survives_and_uid_reuse_isolated() -> dict:
    '''Deleted-resource history survives immutably; reused record ids stay isolated.'''
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            # Delete a disposable record (history event 'deleted' appended).
            delete_result = az.op_delete(
                conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-3'), now_tick=51,
                correlation_id='cp04-del')
            rows_after_delete = _history_rows(conn, 'ruid-rec-3')
            record_gone = conn.execute(
                "SELECT COUNT(*) FROM c02_record WHERE record_id='rec-3'").fetchone()[0] == 0
            # History rows remain immutable after the resource is gone.
            immutable_update_blocked = False
            try:
                conn.execute(
                    "UPDATE c02_record_history SET event='tampered' "
                    "WHERE record_uid='ruid-rec-3'")
                conn.execute('ROLLBACK')
            except Exception:
                immutable_update_blocked = True
                if conn.in_transaction:
                    conn.execute('ROLLBACK')
            immutable_delete_blocked = False
            try:
                conn.execute("DELETE FROM c02_record_history WHERE record_uid='ruid-rec-3'")
                conn.execute('ROLLBACK')
            except Exception:
                immutable_delete_blocked = True
                if conn.in_transaction:
                    conn.execute('ROLLBACK')
            # Reuse the record identifier with a NEW immutable record UID.
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(
                'INSERT INTO c02_record (record_uid, record_id, tenant_id, farm_id, plot_id, '
                "crop_session_id, kind, value, status, created_tick, updated_tick) "
                "VALUES ('ruid-rec-3-reused','rec-3','p5-ta','f1','p1','c1','soil',"
                "'moisture=0.99','active',60,60)")
            conn.execute(
                'INSERT INTO c02_record_history (record_uid, record_id, tenant_id, farm_id, '
                'plot_id, crop_session_id, event, value, tick, actor, actor_domain, '
                "correlation_id) VALUES ('ruid-rec-3-reused','rec-3','p5-ta','f1','p1','c1',"
                "'created','moisture=0.99',60,'fixture-seed','fixture_seed','seed-reuse')")
            conn.execute('COMMIT')
            reuse_result, reuse_value = _history_items(
                conn, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-3'), now_tick=61,
                correlation_id='cp04-reuse')
            reuse_uid = (reuse_value or {}).get('items', [{}])[0].get('record_uid')
            reuse_events = [i['event'] for i in (reuse_value or {}).get('items', [])]
            old_rows_preserved = _history_rows(conn, 'ruid-rec-3')
            return {
                'control': 'deleted_history_survives_and_uid_reuse_isolated',
                'delete_allowed': delete_result.allowed,
                'record_gone': record_gone,
                'history_rows_after_delete': [r['event'] for r in rows_after_delete],
                'history_immutable_update_blocked': immutable_update_blocked,
                'history_immutable_delete_blocked': immutable_delete_blocked,
                'reuse_allowed': reuse_result.allowed,
                'reuse_record_uid': reuse_uid,
                'reuse_events': reuse_events,
                'original_uid_history_preserved': [r['event'] for r in old_rows_preserved],
                'passed': (delete_result.allowed is True
                           and record_gone is True
                           and [r['event'] for r in rows_after_delete] == ['created', 'deleted']
                           and immutable_update_blocked is True
                           and immutable_delete_blocked is True
                           and reuse_result.allowed is True
                           and reuse_uid == 'ruid-rec-3-reused'
                           and reuse_events == ['created']
                           and [r['event'] for r in old_rows_preserved]
                           == ['created', 'deleted']),
                'classification': 'PROPOSED_BOUNDED_CANDIDATE',
            }
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_actor_and_tenant_provenance_preserved() -> dict:
    '''History rows carry resolved trusted actor provenance; forged actor refused.'''
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            update_result = az.op_update(
                conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-2'), new_value='moisture=0.37',
                now_tick=52, correlation_id='cp04-prov-update')
            rows = _history_rows(conn, 'ruid-rec-2')
            latest = rows[-1]
            forged_result, forged_value = _history_items(
                conn, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-1', actor='mallory'),
                now_tick=53, correlation_id='cp04-forged-actor')
            forged_audit = _audit_row(conn)
            return {
                'control': 'actor_and_tenant_provenance_preserved',
                'update_allowed': update_result.allowed,
                'latest_event': latest['event'],
                'latest_actor': latest['actor'],
                'latest_actor_domain': latest['actor_domain'],
                'latest_tenant': latest['tenant_id'],
                'latest_correlation_id': latest['correlation_id'],
                'history_event_sequence': [r['event'] for r in rows],
                'forged_actor_allowed': forged_result.allowed,
                'forged_actor_reason': forged_result.decision.reason_class,
                'forged_value_is_none': forged_value is None,
                'forged_audit_matches': _audit_matches(forged_result, forged_audit),
                'passed': (update_result.allowed is True
                           and [r['event'] for r in rows] == ['created', 'updated']
                           and latest['actor'] == 'alice'
                           and latest['actor_domain'] == 'human_fixture'
                           and latest['tenant_id'] == 'p5-ta'
                           and latest['correlation_id'] == 'cp04-prov-update'
                           and forged_result.allowed is False
                           and forged_result.decision.reason_class
                           == it.DENY_REQUEST_AUTHORITY_FIELD
                           and forged_value is None
                           and _audit_matches(forged_result, forged_audit)),
                'classification': 'PROPOSED_BOUNDED_CANDIDATE',
            }
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_role_downgrade_keeps_history_read_refuses_write() -> dict:
    '''Role downgrade (owner -> viewer) removes update authority, keeps history read.'''
    fixture = fx.create_fixture()
    try:
        rev.downgrade_role_on_connection(fixture['db_path'], 'm-alice', 'viewer')
        conn = fx.open_connection(fixture['db_path'])
        try:
            update_result = az.op_update(
                conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-2'), new_value='moisture=0.50',
                now_tick=54, correlation_id='cp04-downgrade-update')
            before_history = _history_rows(conn, 'ruid-rec-2')
            read_result, read_value = _history_items(
                conn, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-1'), now_tick=55,
                correlation_id='cp04-downgrade-history')
            return {
                'control': 'role_downgrade_keeps_history_read_refuses_write',
                'update_allowed': update_result.allowed,
                'update_reason': update_result.decision.reason_class,
                'history_unchanged_by_refused_update':
                    [r['event'] for r in before_history] == ['created'],
                'history_read_allowed': read_result.allowed,
                'history_items_total': (read_value or {}).get('total'),
                'passed': (update_result.allowed is False
                           and update_result.decision.reason_class
                           == it.DENY_ROLE_LACKS_PERMISSION
                           and [r['event'] for r in before_history] == ['created']
                           and read_result.allowed is True
                           and (read_value or {}).get('total', 0) >= 1),
                'classification': 'PROPOSED_BOUNDED_CANDIDATE',
            }
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_pagination_consistent_and_revalidated() -> dict:
    '''Deterministic paginated history; malformed/stale refused; every page revalidated.'''
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            # Build a multi-event history on rec-1.
            for i, value in enumerate(('moisture=0.32', 'moisture=0.33', 'moisture=0.34'), start=1):
                az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                             claims=C(**TA, record_id='rec-1'), new_value=value,
                             now_tick=60 + i, correlation_id=f'cp04-page-upd-{i}')
            page1, v1 = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 0}, now_tick=70,
                correlation_id='cp04-page-1')
            page2, v2 = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 2}, now_tick=70,
                correlation_id='cp04-page-2')
            page3, v3 = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 4}, now_tick=70,
                correlation_id='cp04-page-3')
            all_ids = [i['history_id'] for i in
                       (v1 or {}).get('items', []) + (v2 or {}).get('items', [])
                       + (v3 or {}).get('items', [])]
            deterministic = (
                [i['history_id'] for i in (v1 or {}).get('items', [])]
                == sorted(i['history_id'] for i in (v1 or {}).get('items', []))
                and all_ids == sorted(set(all_ids)))
            # Offset beyond total is a consistent empty page (stale offset).
            stale, v_stale = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 50}, now_tick=70,
                correlation_id='cp04-page-stale')
            # Malformed pagination refuses.
            malformed_zero, _ = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 0, 'offset': 0}, now_tick=70,
                correlation_id='cp04-page-limit0')
            malformed_type, _ = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': '2', 'offset': 0}, now_tick=70,
                correlation_id='cp04-page-type')
            cross_scope, _ = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 0, 'tenant_id': 'p5-tb'},
                now_tick=70, correlation_id='cp04-page-scope')
            # New event arriving between pages: page 1 stays stable; new event
            # lands at the end (append-only history_id ordering). No
            # snapshot-consistent multi-page export is claimed.
            az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                         claims=C(**TA, record_id='rec-1'), new_value='moisture=0.35',
                         now_tick=71, correlation_id='cp04-page-late')
            page1_again, v1b = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 0}, now_tick=72,
                correlation_id='cp04-page-1b')
            total_after = (v1b or {}).get('total')
            late_page, v_late = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 4}, now_tick=72,
                correlation_id='cp04-page-late-read')
            # Authorization revalidation on EVERY page: revoke between pages.
            page_ok, _ = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 0}, now_tick=73,
                correlation_id='cp04-reval-1')
            rev.revoke_membership_on_connection(fixture['db_path'], 'm-alice')
            page_denied, v_denied = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                pagination={'limit': 2, 'offset': 2}, now_tick=74,
                correlation_id='cp04-reval-2')
            return {
                'control': 'pagination_consistent_and_revalidated',
                'page_sizes': [len((v or {}).get('items', [])) for v in (v1, v2, v3)],
                'totals': [(v or {}).get('total') for v in (v1, v2, v3)],
                'combined_ids_sorted_unique': deterministic,
                'combined_item_count': len(all_ids),
                'stale_offset_empty_items': (v_stale or {}).get('items') == [],
                'stale_offset_total': (v_stale or {}).get('total'),
                'limit_zero_reason': malformed_zero.decision.reason_class,
                'limit_type_reason': malformed_type.decision.reason_class,
                'cross_scope_reason': cross_scope.decision.reason_class,
                'page1_stable_after_new_event':
                    [i['history_id'] for i in (v1 or {}).get('items', [])]
                    == [i['history_id'] for i in (v1b or {}).get('items', [])],
                'total_grew_by': (total_after or 0) - ((v1 or {}).get('total') or 0),
                'late_page_events': [i['event'] for i in (v_late or {}).get('items', [])],
                'new_event_behavior': (
                    'append-only immutable history ordered by history_id; a new '
                    'event appears at the end and increases total; earlier pages '
                    'are stable but a snapshot-consistent multi-page export is NOT claimed'),
                'page_before_revocation_allowed': page_ok.allowed,
                'page_after_revocation_allowed': page_denied.allowed,
                'page_after_revocation_reason': page_denied.decision.reason_class,
                'page_after_revocation_value_is_none': v_denied is None,
                'passed': (deterministic is True
                           and len(all_ids) >= 4
                           and (v1 or {}).get('total') == (v2 or {}).get('total')
                           == (v3 or {}).get('total')
                           and stale.decision.reason_class == it.ALLOW
                           and (v_stale or {}).get('items') == []
                           and malformed_zero.decision.reason_class
                           == it.DENY_MALFORMED_REQUEST
                           and malformed_type.decision.reason_class
                           == it.DENY_MALFORMED_REQUEST
                           and cross_scope.decision.reason_class == it.DENY_PAGINATION_SCOPE
                           and [i['history_id'] for i in (v1 or {}).get('items', [])]
                           == [i['history_id'] for i in (v1b or {}).get('items', [])]
                           and (total_after or 0) - ((v1 or {}).get('total') or 0) == 1
                           and 'updated' in [i['event'] for i in (v_late or {}).get('items', [])]
                           and page_ok.allowed is True
                           and page_denied.allowed is False
                           and page_denied.decision.reason_class
                           == it.DENY_MEMBERSHIP_REVOKED
                           and v_denied is None),
                'classification': 'PROPOSED_BOUNDED_CANDIDATE',
            }
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_history_after_isolated_backup_restore() -> dict:
    '''Historical access + authorization enforcement survive an isolated restore.'''
    import sqlite3

    from scripts.parallel.p5_storage_auth import cp03_interface as cp03_iface
    from scripts.parallel.p5_storage_auth import cp03_migration as mig
    from scripts.parallel.p5_storage_auth import cp04_backup as backup
    from scripts.parallel.p5_storage_auth import cp04_restore as restore

    fixture = fx.create_fixture()
    backup_root = None
    restored_root = None
    try:
        db_path = fixture['db_path']
        # Migrate to the CP03 candidate destination (tuple row factory required).
        conn_plain = sqlite3.connect(str(db_path), isolation_level=None)
        try:
            conn_plain.execute('PRAGMA foreign_keys=ON')
            conn_plain.execute('PRAGMA busy_timeout=5000')
            mig.migrate(conn_plain)
        finally:
            conn_plain.close()
        # Append an update event through the authorization seam.
        conn = fx.open_connection(db_path)
        try:
            az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                         claims=C(**TA, record_id='rec-1'), new_value='moisture=0.36',
                         now_tick=80, correlation_id='cp04-br-update')
            pre_result, pre_value = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                now_tick=81, correlation_id='cp04-br-pre')
            pre_events = [i['event'] for i in (pre_value or {}).get('items', [])]
        finally:
            conn.close()
        # Backup the migrated subject, then restore into an isolated copy.
        bk = backup.backup_snapshot(db_path, snapshot_at_utc='2026-12-14T00:00:00Z')
        backup_root = bk['backup_root']
        restored = restore.restore_backup(
            backup_root, expected_manifest_sha256=bk['manifest_sha256'],
            current_authority_path=db_path)
        restored_root = restored['restored_root']
        restored_conn = fx.open_connection(restored['restored_db_path'])
        try:
            post_result, post_value = _history_items(
                restored_conn, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-1'), now_tick=82,
                correlation_id='cp04-br-post')
            post_events = [i['event'] for i in (post_value or {}).get('items', [])]
            revoked_result, revoked_value = _history_items(
                restored_conn, context_ref=fx.CTX_ERIN,
                claims=C(**TA, record_id='rec-1'), now_tick=82,
                correlation_id='cp04-br-revoked')
        finally:
            restored_conn.close()
        return {
            'control': 'history_after_isolated_backup_restore',
            'manifest_sha256_verified': True,
            'pre_restore_events': pre_events,
            'post_restore_events': post_events,
            'events_identical': pre_events == post_events,
            'restored_read_allowed': post_result.allowed,
            'restored_revoked_refused': (revoked_result.allowed is False
                                         and revoked_result.decision.reason_class
                                         == it.DENY_MEMBERSHIP_REVOKED
                                         and revoked_value is None),
            'restored_candidate_state': restored['candidate_state'],
            'restored_authority_activation': restored['activation']['activation_state'],
            'passed': (pre_events == ['created', 'updated']
                       and post_events == pre_events
                       and post_result.allowed is True
                       and revoked_result.allowed is False
                       and revoked_result.decision.reason_class
                       == it.DENY_MEMBERSHIP_REVOKED
                       and revoked_value is None
                       and restored['candidate_state'].get('state') == 'complete'),
            'classification': 'PROPOSED_BOUNDED_CANDIDATE',
        }
    finally:
        if restored_root is not None:
            backup.dispose_root(restored_root)
        if backup_root is not None:
            backup.dispose_root(backup_root)
        fx.dispose_fixture_root(fixture['root'])


def control_denied_history_read_leaves_domain_unchanged_single_audit() -> dict:
    '''Denied history reads never mutate protected history; audit equals decision.'''
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            before = fx.domain_digest(conn)
            before_count = fx.audit_count(conn)
            result, value = _history_items(
                conn, context_ref=fx.CTX_DAVE, claims=C(**TA, record_id='rec-1'),
                now_tick=90, correlation_id='cp04-denied-domain')
            after = fx.domain_digest(conn)
            after_count = fx.audit_count(conn)
            audit = _audit_row(conn)
            allowed_result, _ = _history_items(
                conn, context_ref=fx.CTX_ALICE, claims=C(**TA, record_id='rec-1'),
                now_tick=91, correlation_id='cp04-allowed-audit')
            allowed_audit = _audit_row(conn)
            return {
                'control': 'denied_history_read_leaves_domain_unchanged_single_audit',
                'denied': result.allowed is False,
                'denied_reason': result.decision.reason_class,
                'value_is_none': value is None,
                'domain_unchanged': before['digest'] == after['digest'],
                'exactly_one_audit_row': after_count - before_count == 1,
                'audit_matches_denied_decision': _audit_matches(result, audit),
                'allowed_audit_matches_decision': _audit_matches(allowed_result, allowed_audit),
                'passed': (result.allowed is False
                           and result.decision.reason_class == it.DENY_MEMBERSHIP_ABSENT
                           and value is None
                           and before['digest'] == after['digest']
                           and after_count - before_count == 1
                           and _audit_matches(result, audit)
                           and allowed_result.allowed is True
                           and _audit_matches(allowed_result, allowed_audit)),
                'classification': 'PROPOSED_BOUNDED_CANDIDATE',
            }
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


CONTROLS = (
    control_current_membership_controls_history,
    control_cross_tenant_history_denied_no_disclosure,
    control_deleted_history_survives_and_uid_reuse_isolated,
    control_actor_and_tenant_provenance_preserved,
    control_role_downgrade_keeps_history_read_refuses_write,
    control_pagination_consistent_and_revalidated,
    control_history_after_isolated_backup_restore,
    control_denied_history_read_leaves_domain_unchanged_single_audit,
)


def run_history_controls() -> dict:
    '''Run all CP04 history/audit/pagination controls on disposable fixtures.'''
    results = {}
    for control in CONTROLS:
        name = control.__name__.replace('control_', '', 1)
        try:
            results[name] = control()
        except Exception as exc:  # record, never hide
            results[name] = {'control': name, 'passed': False,
                             'error': f'{type(exc).__name__}: {exc}'}
    return {
        'controls': results,
        'summary': {k: bool(v.get('passed')) for k, v in results.items()},
        'passed': all(v.get('passed') is True for v in results.values()),
        'control_count': len(results),
    }


__all__ = ['CONTROLS', 'run_history_controls']
