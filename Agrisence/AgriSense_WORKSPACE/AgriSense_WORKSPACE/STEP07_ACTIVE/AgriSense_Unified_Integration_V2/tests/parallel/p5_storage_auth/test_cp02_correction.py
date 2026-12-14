"""Directive 03 targeted CP02 correction regressions (bounded synthetic fixture).

Discriminating controls for the four independently observed CP02 defects:

  C02-R1  pagination audit contradiction (denied op carried an ALLOW audit)
  C02-R2  invalid update audit contradiction (denied op carried an ALLOW audit)
  C02-R3  effective record ancestry (closed crop session bypassed by omitting
          the optional crop-session claim)
  C02-R4  read authorization consistency (revocation committed before the
          protected read's linearization point was not respected)

plus the Directive 03 §8 integrity controls: mutation/audit atomicity, actual
actor provenance and historical identity preservation.

Every test builds a fresh disposable SQLite fixture. No production state.
"""
from __future__ import annotations

import sqlite3
import threading

import pytest

from scripts.parallel.p5_storage_auth import cp02_authorization as az
from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider

PROVIDER = FixturePrincipalProvider()
C = it.RequestClaims
TA = dict(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1')
TA_NO_CROP = dict(tenant_id='p5-ta', farm_id='f1', plot_id='p1')


def _open():
    fixture = fx.create_fixture()
    return fixture, fx.open_connection(fixture['db_path'])


def _audit_rows(conn):
    return [dict(r) for r in conn.execute(
        'SELECT audit_seq, correlation_id, action, outcome, reason_class, actor '
        'FROM c02_auth_audit ORDER BY audit_seq').fetchall()]


# --------------------------------------------------------------------------- #
# C02-R1 — pagination audit contradiction
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize('op_name,pagination,expected', [
    ('op_list', {'limit': 0, 'offset': 0}, it.DENY_MALFORMED_REQUEST),
    ('op_list', {'limit': 101, 'offset': 0}, it.DENY_MALFORMED_REQUEST),
    ('op_list', {'limit': '2', 'offset': 0}, it.DENY_MALFORMED_REQUEST),
    ('op_list', {'limit': 2, 'offset': -1}, it.DENY_MALFORMED_REQUEST),
    ('op_list', ['not', 'a', 'dict'], it.DENY_MALFORMED_REQUEST),
    ('op_list', {'limit': 2, 'offset': 0, 'tenant_id': 'p5-tb'}, it.DENY_PAGINATION_SCOPE),
    ('op_paginate', {'limit': 0, 'offset': 0}, it.DENY_MALFORMED_REQUEST),
    ('op_paginate', {'limit': 2, 'offset': 0, 'plot_id': 'p2'}, it.DENY_PAGINATION_SCOPE),
    ('op_history', {'limit': 0, 'offset': 0}, it.DENY_MALFORMED_REQUEST),
    ('op_history', {'limit': 1, 'offset': 0, 'record_id': 'rec-2'}, it.DENY_PAGINATION_SCOPE),
])
def test_c02_r1_invalid_pagination_denies_with_truthful_audit(op_name, pagination, expected):
    fixture, conn = _open()
    try:
        claims = C(**TA, record_id='rec-1') if op_name == 'op_history' else C(**TA)
        before = fx.domain_digest(conn)['digest']
        op = getattr(az, op_name)
        result = op(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE, claims=claims,
                    now_tick=50, correlation_id=f'r1-{op_name}', pagination=pagination)
        rows = _audit_rows(conn)
        assert result.allowed is False
        assert result.decision.reason_class == expected
        assert result.value is None
        assert fx.domain_digest(conn)['digest'] == before
        # Exactly one truthful final decision audit, and it is NOT an ALLOW.
        assert len(rows) == 1
        assert rows[0]['outcome'] == 'denied'
        assert rows[0]['reason_class'] == expected == result.decision.reason_class
        assert all(r['outcome'] != 'allowed' and r['reason_class'] != it.ALLOW for r in rows)
        assert rows[0]['actor'] == 'alice'
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r1_valid_pagination_is_allowed_with_one_allow_audit():
    fixture, conn = _open()
    try:
        result = az.op_list(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE, claims=C(**TA),
                            now_tick=50, correlation_id='r1-valid',
                            pagination={'limit': 2, 'offset': 0})
        rows = _audit_rows(conn)
        assert result.allowed is True
        assert result.decision.reason_class == it.ALLOW
        assert result.value['count'] == 3
        assert len(rows) == 1
        assert rows[0]['outcome'] == 'allowed' and rows[0]['reason_class'] == it.ALLOW
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


# --------------------------------------------------------------------------- #
# C02-R2 — invalid update audit contradiction
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize('bad_value', ['', '   ', 42, None, 'x' * 257])
def test_c02_r2_invalid_update_denies_with_truthful_audit_and_no_state_change(bad_value):
    fixture, conn = _open()
    try:
        before_domain = fx.domain_digest(conn)['digest']
        before_value = conn.execute(
            "SELECT value, updated_tick FROM c02_record WHERE record_id='rec-2'").fetchone()
        result = az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                              claims=C(**TA, record_id='rec-2'), now_tick=50,
                              correlation_id='r2-invalid', new_value=bad_value)
        rows = _audit_rows(conn)
        assert result.allowed is False
        assert result.decision.reason_class == it.DENY_MALFORMED_REQUEST
        assert result.value is None
        assert fx.domain_digest(conn)['digest'] == before_domain
        after_value = conn.execute(
            "SELECT value, updated_tick FROM c02_record WHERE record_id='rec-2'").fetchone()
        assert dict(before_value) == dict(after_value)
        assert len(rows) == 1
        assert rows[0]['outcome'] == 'denied'
        assert rows[0]['reason_class'] == it.DENY_MALFORMED_REQUEST
        assert all(r['reason_class'] != it.ALLOW for r in rows)
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r2_valid_update_under_permitted_and_unpermitted_principal():
    fixture, conn = _open()
    try:
        ok = az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_BOB,
                          claims=C(**TA, record_id='rec-2'), now_tick=50,
                          correlation_id='r2-permitted', new_value='moisture=0.33')
        assert ok.allowed is True
        assert ok.value['value'] == 'moisture=0.33'
        rows = _audit_rows(conn)
        assert [r['reason_class'] for r in rows] == [it.ALLOW]

        viewer = az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_CAROL,
                              claims=C(**TA, record_id='rec-2'), now_tick=51,
                              correlation_id='r2-unpermitted', new_value='moisture=0.34')
        assert viewer.allowed is False
        assert viewer.decision.reason_class == it.DENY_ROLE_LACKS_PERMISSION
        rows = _audit_rows(conn)
        assert [r['reason_class'] for r in rows] == [it.ALLOW, it.DENY_ROLE_LACKS_PERMISSION]
        assert rows[-1]['outcome'] == 'denied'
        value_now = conn.execute(
            "SELECT value FROM c02_record WHERE record_id='rec-2'").fetchone()[0]
        assert value_now == 'moisture=0.33'
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


# --------------------------------------------------------------------------- #
# C02-R3 — actual (effective) resource ancestry
# --------------------------------------------------------------------------- #


def _close_crop(conn, tenant='p5-ta', farm='f1', plot='p1', crop='c1'):
    conn.execute('BEGIN IMMEDIATE')
    conn.execute("UPDATE c02_crop_session SET status='closed' WHERE tenant_id=? AND farm_id=? "
                 "AND plot_id=? AND crop_session_id=?", (tenant, farm, plot, crop))
    conn.execute('COMMIT')


def test_c02_r3_closed_crop_denies_identical_with_or_without_optional_claim():
    fixture, conn = _open()
    try:
        _close_crop(conn)
        with_claim = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                  claims=C(**TA, record_id='rec-1'), now_tick=50,
                                  correlation_id='r3-with')
        without_claim = az.op_detail(conn, provider=PROVIDER,
                                     context_ref=fx.CTX_ALICE,
                                     claims=C(**TA_NO_CROP, record_id='rec-1'),
                                     now_tick=50, correlation_id='r3-without')
        assert with_claim.allowed is False
        assert without_claim.allowed is False
        assert with_claim.decision.reason_class == it.DENY_RESOURCE_INACTIVE
        assert without_claim.decision.reason_class == it.DENY_RESOURCE_INACTIVE
        assert with_claim.value is None and without_claim.value is None
        # Equivalent detail/download/update/history-content paths agree.
        download = az.op_download(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                  claims=C(**TA_NO_CROP, record_id='rec-1'), now_tick=50,
                                  correlation_id='r3-download')
        update = az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                              claims=C(**TA_NO_CROP, record_id='rec-1'), now_tick=50,
                              correlation_id='r3-update', new_value='moisture=0.19')
        assert download.decision.reason_class == it.DENY_RESOURCE_INACTIVE
        assert update.decision.reason_class == it.DENY_RESOURCE_INACTIVE
        assert update.value is None
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r3_closed_crop_history_remains_readable_under_current_membership():
    fixture, conn = _open()
    try:
        _close_crop(conn)
        with_claim = az.op_history(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                   claims=C(**TA, record_id='rec-1'), now_tick=50,
                                   correlation_id='r3-hist-with')
        without_claim = az.op_history(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                      claims=C(**TA_NO_CROP, record_id='rec-1'), now_tick=50,
                                      correlation_id='r3-hist-without')
        assert with_claim.allowed is True and without_claim.allowed is True
        assert with_claim.value['total'] == 1 and without_claim.value['total'] == 1
        # Historical authorization uses CURRENT membership: a revoked member is denied.
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("UPDATE c02_membership SET status='revoked' WHERE membership_id='m-alice'")
        conn.execute('COMMIT')
        revoked = az.op_history(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                claims=C(**TA, record_id='rec-1'), now_tick=51,
                                correlation_id='r3-hist-revoked')
        assert revoked.allowed is False
        assert revoked.decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
        assert revoked.value is None
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r3_crop_limited_membership_uses_effective_record_crop():
    fixture, conn = _open()
    try:
        # olga is crop-limited to c2. rec-4 belongs to c2; rec-1 belongs to c1.
        allowed = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_OLGA,
                               claims=C(**TA_NO_CROP, record_id='rec-4'), now_tick=50,
                               correlation_id='r3-olga-allowed')
        assert allowed.allowed is True
        assert allowed.value['record_id'] == 'rec-4'
        denied = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_OLGA,
                              claims=C(**TA_NO_CROP, record_id='rec-1'), now_tick=50,
                              correlation_id='r3-olga-denied')
        assert denied.allowed is False
        assert denied.decision.reason_class == it.DENY_SCOPE_SUBSTITUTION
        assert denied.value is None
        # Explicit claim must match the actual record ancestry.
        mismatch = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                claims=C(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                                         crop_session_id='c2', record_id='rec-1'),
                                now_tick=50, correlation_id='r3-mismatch')
        assert mismatch.decision.reason_class == it.DENY_NESTED_MISMATCH
        # Overlapping local ids: tenant-B record with tenant-B scope only.
        tb_ok = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_DAVE,
                             claims=C(**{**TA_NO_CROP, 'tenant_id': 'p5-tb'}, record_id='rec-6'),
                             now_tick=50, correlation_id='r3-tb-ok')
        assert tb_ok.allowed is True and tb_ok.value['tenant_id'] == 'p5-tb'
        tb_bad = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_DAVE,
                              claims=C(**{**TA_NO_CROP, 'tenant_id': 'p5-tb'}, record_id='rec-1'),
                              now_tick=50, correlation_id='r3-tb-bad')
        assert tb_bad.decision.reason_class == it.DENY_NESTED_MISMATCH
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r3_inactive_ancestry_denied_without_optional_claim():
    fixture, conn = _open()
    try:
        _close_crop(conn, farm='f2', plot='p3', crop='c4')
        result = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_MONA,
                              claims=C(tenant_id='p5-ta', farm_id='f2', plot_id='p3',
                                       record_id='rec-8'), now_tick=50,
                              correlation_id='r3-inactive-c4')
        assert result.allowed is False
        assert result.decision.reason_class == it.DENY_RESOURCE_INACTIVE
        # Inactive farm / inactive plot still deny.
        farm = az.op_list(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                          claims=C(tenant_id='p5-ta', farm_id='f3', plot_id='p4',
                                   crop_session_id='c5'), now_tick=50, correlation_id='r3-farm')
        plot = az.op_list(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                          claims=C(tenant_id='p5-ta', farm_id='f4', plot_id='p5',
                                   crop_session_id='c6'), now_tick=50, correlation_id='r3-plot')
        assert farm.decision.reason_class == it.DENY_RESOURCE_INACTIVE
        assert plot.decision.reason_class == it.DENY_RESOURCE_INACTIVE
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


# --------------------------------------------------------------------------- #
# C02-R4 — read authorization consistency (both deterministic orderings)
# --------------------------------------------------------------------------- #


def test_c02_r4_revocation_committed_before_read_linearization_denies_and_returns_no_data():
    fixture, conn = _open()
    try:
        started = threading.Event()
        committed = threading.Event()
        errors: list = []

        def revoker():
            c2 = fx.open_connection(fixture['db_path'], busy_timeout_ms=5000)
            try:
                c2.execute('BEGIN IMMEDIATE')
                c2.execute("UPDATE c02_membership SET status='revoked', "
                           "updated_tick=updated_tick+1 WHERE membership_id='m-alice'")
                started.set()
                c2.execute('COMMIT')
                committed.set()
            except Exception as exc:  # pragma: no cover - surfaced in assertion
                errors.append(f'{type(exc).__name__}: {exc}')
            finally:
                c2.close()

        def revocation_between_precheck_and_finalize():
            thread = threading.Thread(target=revoker, daemon=True)
            thread.start()
            assert started.wait(5), 'revoker did not start'
            assert committed.wait(5), 'revoker did not commit'
            thread.join(5)

        result = az.op_export(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                              claims=C(**TA), now_tick=50, correlation_id='r4-before',
                              after_authorize_hook=revocation_between_precheck_and_finalize)
        rows = _audit_rows(conn)
        assert errors == []
        assert result.allowed is False
        assert result.decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
        assert result.value is None
        assert len(rows) == 1
        assert rows[0]['outcome'] == 'denied'
        assert rows[0]['reason_class'] == it.DENY_MEMBERSHIP_REVOKED
        assert all(r['reason_class'] != it.ALLOW for r in rows)
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r4_revocation_during_finalize_is_ordered_after_the_read():
    fixture, conn = _open()
    try:
        attempted = threading.Event()
        done = threading.Event()
        errors: list = []

        def revoker():
            c2 = fx.open_connection(fixture['db_path'], busy_timeout_ms=5000)
            try:
                attempted.set()
                c2.execute('BEGIN IMMEDIATE')
                c2.execute("UPDATE c02_membership SET status='revoked', "
                           "updated_tick=updated_tick+1 WHERE membership_id='m-alice'")
                c2.execute('COMMIT')
            except Exception as exc:  # pragma: no cover
                errors.append(f'{type(exc).__name__}: {exc}')
            finally:
                c2.close()
                done.set()

        holder: dict = {}

        def hook():
            thread = threading.Thread(target=revoker, daemon=True)
            thread.start()
            holder['thread'] = thread
            assert attempted.wait(5)

        result = az.op_export(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                              claims=C(**TA), now_tick=50, correlation_id='r4-during',
                              in_finalize_hook=hook)
        assert done.wait(10), 'revoker did not complete after the read committed'
        rows_after_read = _audit_rows(conn)
        assert errors == []
        assert result.allowed is True
        assert result.value['count'] == 3
        assert rows_after_read[-1]['outcome'] == 'allowed'
        assert rows_after_read[-1]['reason_class'] == it.ALLOW
        # The very next read by the same principal is denied (no reusable permit).
        nxt = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                           claims=C(**TA, record_id='rec-1'), now_tick=51,
                           correlation_id='r4-after')
        assert nxt.allowed is False
        assert nxt.decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r4_target_replaced_between_precheck_and_finalize_is_denied():
    fixture, conn = _open()
    try:
        def replace_target():
            c2 = fx.open_connection(fixture['db_path'], busy_timeout_ms=5000)
            try:
                c2.execute('BEGIN IMMEDIATE')
                c2.execute("DELETE FROM c02_record WHERE record_id='rec-2'")
                c2.execute(
                    "INSERT INTO c02_record (record_uid, record_id, tenant_id, farm_id, plot_id, "
                    "crop_session_id, kind, value, status, created_tick, updated_tick) "
                    "VALUES ('ruid-rec-2-replaced','rec-2','p5-ta','f1','p1','c1','soil',"
                    "'moisture=0.99','active',50,50)")
                c2.execute('COMMIT')
            finally:
                c2.close()

        result = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                              claims=C(**TA, record_id='rec-2'), now_tick=50,
                              correlation_id='r4-replaced',
                              after_authorize_hook=replace_target)
        rows = _audit_rows(conn)
        assert result.allowed is False
        assert result.decision.reason_class == it.DENY_UNRESOLVED_RESOURCE
        assert result.value is None
        assert len(rows) == 1 and rows[0]['outcome'] == 'denied'
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


# --------------------------------------------------------------------------- #
# §8A — mutation and success audit atomicity
# --------------------------------------------------------------------------- #


def test_c02_audit_write_failure_rolls_back_the_protected_mutation():
    fixture, conn = _open()
    try:
        conn.execute("CREATE TRIGGER c02_audit_inject_fail BEFORE INSERT ON c02_auth_audit "
                     "BEGIN SELECT RAISE(ABORT,'injected audit write failure'); END")
        before_domain = fx.domain_digest(conn)['digest']
        before_hist = conn.execute(
            "SELECT COUNT(*) FROM c02_record_history WHERE record_id='rec-2'").fetchone()[0]
        before_audit = fx.audit_count(conn)
        with pytest.raises(sqlite3.DatabaseError):
            az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                         claims=C(**TA, record_id='rec-2'), now_tick=50,
                         correlation_id='r8a-fail', new_value='moisture=0.91')
        assert fx.domain_digest(conn)['digest'] == before_domain
        assert conn.execute(
            "SELECT COUNT(*) FROM c02_record_history WHERE record_id='rec-2'").fetchone()[0] == before_hist
        assert fx.audit_count(conn) == before_audit
        assert conn.in_transaction is False
        # Same failure for delete.
        with pytest.raises(sqlite3.DatabaseError):
            az.op_delete(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                         claims=C(**TA, record_id='rec-3'), now_tick=51,
                         correlation_id='r8a-fail-del')
        assert fx.domain_digest(conn)['digest'] == before_domain
        assert conn.execute(
            "SELECT COUNT(*) FROM c02_record WHERE record_id='rec-3'").fetchone()[0] == 1
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


# --------------------------------------------------------------------------- #
# §8B — actual actor attribution in historical rows
# --------------------------------------------------------------------------- #


def test_c02_history_rows_carry_actual_trusted_actor_and_correlation():
    fixture, conn = _open()
    try:
        az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_BOB,
                     claims=C(**TA, record_id='rec-2'), now_tick=60,
                     correlation_id='r8b-update', new_value='moisture=0.37')
        row = conn.execute(
            "SELECT record_uid, record_id, tenant_id, farm_id, plot_id, crop_session_id, "
            "event, value, tick, actor, actor_domain, correlation_id FROM c02_record_history "
            "WHERE record_id='rec-2' ORDER BY history_id DESC LIMIT 1").fetchone()
        assert row['event'] == 'updated'
        assert row['actor'] == 'bob'
        assert row['actor_domain'] == 'human_fixture'
        assert row['correlation_id'] == 'r8b-update'
        assert row['record_uid'] == 'ruid-rec-2'
        assert (row['tenant_id'], row['farm_id'], row['plot_id'], row['crop_session_id']) == (
            'p5-ta', 'f1', 'p1', 'c1')
        az.op_delete(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                     claims=C(**TA, record_id='rec-3'), now_tick=61,
                     correlation_id='r8b-delete')
        deleted = conn.execute(
            "SELECT event, actor, actor_domain, correlation_id FROM c02_record_history "
            "WHERE record_id='rec-3' ORDER BY history_id DESC LIMIT 1").fetchone()
        assert deleted['event'] == 'deleted'
        assert deleted['actor'] == 'alice'
        assert deleted['actor_domain'] == 'human_fixture'
        assert deleted['correlation_id'] == 'r8b-delete'
        assert deleted['actor'] != 'human_fixture:authorized'
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


# --------------------------------------------------------------------------- #
# §8C — historical identity preservation
# --------------------------------------------------------------------------- #


def test_c02_history_survives_delete_and_id_reuse_cannot_expose_old_history():
    fixture, conn = _open()
    try:
        az.op_delete(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                     claims=C(**TA, record_id='rec-3'), now_tick=61,
                     correlation_id='r8c-delete')
        # History survives deletion (immutable rows are not cascaded away).
        kept = conn.execute(
            "SELECT COUNT(*) FROM c02_record_history WHERE record_id='rec-3'").fetchone()[0]
        assert kept == 2
        assert conn.execute(
            "SELECT COUNT(*) FROM c02_record WHERE record_id='rec-3'").fetchone()[0] == 0
        # Reuse the same record_id for a NEW instance in the same scope.
        conn.execute('BEGIN IMMEDIATE')
        conn.execute(
            "INSERT INTO c02_record (record_uid, record_id, tenant_id, farm_id, plot_id, "
            "crop_session_id, kind, value, status, created_tick, updated_tick) "
            "VALUES ('ruid-rec-3-new','rec-3','p5-ta','f1','p1','c1','soil',"
            "'moisture=0.12','active',62,62)")
        conn.execute(
            "INSERT INTO c02_record_history (record_uid, record_id, tenant_id, farm_id, plot_id, "
            "crop_session_id, event, value, tick, actor, actor_domain, correlation_id) "
            "VALUES ('ruid-rec-3-new','rec-3','p5-ta','f1','p1','c1','created',"
            "'moisture=0.12',62,'fixture-seed','fixture_seed','seed')")
        conn.execute('COMMIT')
        result = az.op_history(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                               claims=C(**TA, record_id='rec-3'), now_tick=63,
                               correlation_id='r8c-reuse')
        assert result.allowed is True
        assert result.value['total'] == 1
        assert [i['record_uid'] for i in result.value['items']] == ['ruid-rec-3-new']
        assert [i['event'] for i in result.value['items']] == ['created']
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])


def test_c02_reparenting_is_refused_and_history_pagination_is_scope_bound():
    fixture, conn = _open()
    try:
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("UPDATE c02_record SET plot_id='p2' WHERE record_id='rec-2'")
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("UPDATE c02_record SET record_uid='ruid-other' WHERE record_id='rec-2'")
        az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                     claims=C(**TA, record_id='rec-2'), now_tick=60,
                     correlation_id='r8c-p1', new_value='moisture=0.41')
        az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                     claims=C(**TA, record_id='rec-2'), now_tick=61,
                     correlation_id='r8c-p2', new_value='moisture=0.42')
        page = az.op_history(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                             claims=C(**TA, record_id='rec-2'), now_tick=62,
                             correlation_id='r8c-page',
                             pagination={'limit': 1, 'offset': 1})
        assert page.allowed is True
        assert page.value['total'] == 3
        assert len(page.value['items']) == 1
        # All history rows belong to the resolved scope and uid.
        for item in page.value['items']:
            assert item['record_uid'] == 'ruid-rec-2'
        # Cross-tenant history attempt is denied (scope not widened by pagination).
        cross = az.op_history(conn, provider=PROVIDER, context_ref=fx.CTX_DAVE,
                              claims=C(**{**TA_NO_CROP, 'tenant_id': 'p5-tb'}, record_id='rec-2'),
                              now_tick=62, correlation_id='r8c-cross',
                              pagination={'limit': 100, 'offset': 0})
        assert cross.allowed is False
        assert cross.decision.reason_class == it.DENY_NESTED_MISMATCH
    finally:
        conn.close()
        fx.dispose_fixture_root(fixture['root'])
