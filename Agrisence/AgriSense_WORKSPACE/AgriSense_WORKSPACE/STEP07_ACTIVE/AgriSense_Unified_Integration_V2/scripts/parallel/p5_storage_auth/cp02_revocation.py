"""CP02 revocation transaction policy + deterministic in-flight controls.

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` — isolated fixture only.

Linearization policy (see CP02_REVOCATION_TRANSACTION_POLICY.md):

  * An authorization decision and the protected mutation it guards execute in
    ONE ``BEGIN IMMEDIATE`` transaction on ONE SQLite connection. The
    membership/role/grant and resource ancestry are re-read inside that
    transaction; there is no cached permission.
  * A revocation is a committed write on its own connection. It is linearized
    at its COMMIT. Two consequences:
      - a revocation that COMMITS before the operation's write lock is
        acquired is seen by the operation's in-transaction re-read and the
        operation is DENIED (no stale authorization);
      - a revocation that is requested while the operation holds the write lock
        cannot commit until the operation commits, so the operation is
        linearized BEFORE the revocation and is allowed; the very next operation
        is DENIED. This is SQLite single-writer serialization, not a sleep race.

The controls below use ``threading.Event`` barriers and separate connections;
they never rely on ``time.sleep`` to win a race.
"""
from __future__ import annotations

import threading
import uuid

from scripts.parallel.p5_storage_auth import cp02_authorization as az
from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider

PROVIDER = FixturePrincipalProvider()


def revoke_membership_on_connection(db_path, membership_id: str) -> None:
    """Commit a membership revocation on its OWN connection (separate writer)."""
    conn = fx.open_connection(db_path, busy_timeout_ms=5000)
    try:
        conn.execute('BEGIN IMMEDIATE')
        cur = conn.execute(
            "UPDATE c02_membership SET status='revoked', updated_tick=updated_tick+1 "
            "WHERE membership_id=? AND status='active'", (membership_id,))
        if cur.rowcount != 1:
            conn.execute('ROLLBACK')
            raise RuntimeError('membership revocation did not affect exactly one row')
        conn.execute('COMMIT')
    finally:
        conn.close()


def downgrade_role_on_connection(db_path, membership_id: str, new_role: str) -> None:
    conn = fx.open_connection(db_path, busy_timeout_ms=5000)
    try:
        conn.execute('BEGIN IMMEDIATE')
        cur = conn.execute(
            'UPDATE c02_membership SET role=?, updated_tick=updated_tick+1 '
            'WHERE membership_id=?', (new_role, membership_id))
        if cur.rowcount != 1:
            conn.execute('ROLLBACK')
            raise RuntimeError('role downgrade did not affect exactly one row')
        conn.execute('COMMIT')
    finally:
        conn.close()


def revoke_device_grant_on_connection(db_path, grant_id: str) -> None:
    conn = fx.open_connection(db_path, busy_timeout_ms=5000)
    try:
        conn.execute('BEGIN IMMEDIATE')
        cur = conn.execute(
            "UPDATE c02_device_grant SET status='revoked', updated_tick=updated_tick+1 "
            "WHERE grant_id=? AND status='active'", (grant_id,))
        if cur.rowcount != 1:
            conn.execute('ROLLBACK')
            raise RuntimeError('device grant revocation did not affect exactly one row')
        conn.execute('COMMIT')
    finally:
        conn.close()


def _claims(**kw):
    return it.RequestClaims(**kw)


def control_revocation_persists_across_restart() -> dict:
    """T05: revoke membership at operation time; refusal survives reopen."""
    fixture = fx.create_fixture()
    try:
        db_path = fixture['db_path']
        claims = _claims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                         crop_session_id='c1', record_id='rec-1')
        conn = fx.open_connection(db_path)
        try:
            before = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                  claims=claims, now_tick=50, correlation_id='rev-before')
            revoked_self = fx.audit_count(conn)
        finally:
            conn.close()
        # Revocation commits on a separate connection (operation time).
        revoke_membership_on_connection(db_path, 'm-alice')
        conn = fx.open_connection(db_path)
        try:
            immediate = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                     claims=claims, now_tick=51, correlation_id='rev-after')
            # Close and reopen (restart) with a fresh connection.
            conn.close()
            conn = fx.open_connection(db_path)
            after_restart = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                         claims=claims, now_tick=52, correlation_id='rev-restart')
        finally:
            conn.close()
        return {
            'control': 'revocation_at_operation_time_and_restart',
            'before_revocation_allowed': before.allowed,
            'before_revocation_reason': before.decision.reason_class,
            'revoked_immediate_allowed': immediate.allowed,
            'revoked_immediate_reason': immediate.decision.reason_class,
            'revoked_after_restart_allowed': after_restart.allowed,
            'revoked_after_restart_reason': after_restart.decision.reason_class,
            'audit_rows_after_before': revoked_self,
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_revocation_before_linearization() -> dict:
    """Deterministic control: revocation committed BEFORE the op re-read denies it.

    Connection B takes the write lock and starts a revocation, then signals a
    barrier and COMMITS. Connection A (the protected operation) is started only
    after B holds the lock; A's ``BEGIN IMMEDIATE`` waits for B's commit, then
    re-reads the revoked membership and DENIES. No sleep is used to win a race:
    ordering is forced by B's lock + explicit Event handshake.
    """
    fixture = fx.create_fixture()
    try:
        db_path = fixture['db_path']
        claims = _claims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                         crop_session_id='c1', record_id='rec-2')
        writer_locked = threading.Event()
        writer_committed = threading.Event()
        writer_error: list = []

        def revoker():
            conn_b = fx.open_connection(db_path, busy_timeout_ms=5000)
            try:
                conn_b.execute('BEGIN IMMEDIATE')
                conn_b.execute(
                    "UPDATE c02_membership SET status='revoked', updated_tick=updated_tick+1 "
                    "WHERE membership_id='m-alice' AND status='active'")
                writer_locked.set()
                # Commit immediately; A cannot acquire the write lock until now.
                conn_b.execute('COMMIT')
                writer_committed.set()
            except Exception as exc:  # pragma: no cover - surfaced in record
                writer_error.append(f'{type(exc).__name__}: {exc}')
            finally:
                conn_b.close()

        t = threading.Thread(target=revoker, daemon=True)
        t.start()
        assert writer_locked.wait(5), 'revoker did not acquire the write lock'
        # Deterministic ordering: the operation starts only AFTER the revocation
        # COMMIT has landed, so its read snapshot must observe the revoked row.
        assert writer_committed.wait(5), 'revoker did not commit the revocation'
        conn_a = fx.open_connection(db_path, busy_timeout_ms=5000)
        try:
            result = az.op_detail(conn_a, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                  claims=claims, now_tick=55,
                                  correlation_id='rev-before-linearization')
        finally:
            conn_a.close()
        t.join(5)
        return {
            'control': 'revocation_before_linearization',
            'writer_error': writer_error,
            'writer_committed': writer_committed.is_set(),
            'operation_allowed': result.allowed,
            'operation_reason': result.decision.reason_class,
            'linearization': 'revocation_commit_before_operation_write_lock',
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_in_flight_revocation_after_linearization() -> dict:
    """Deterministic control: revocation requested DURING an op is ordered after it.

    Connection A runs an authorized update inside ``BEGIN IMMEDIATE``. A hook
    inside the transaction launches connection B which attempts to revoke the
    membership while A holds the write lock. B blocks on the write lock. A
    commits (linearized first). B then commits the revocation. The operation is
    allowed; the very next operation by the same user is DENIED. Ordering is
    forced by the SQLite write lock and explicit Events, never by a sleep.
    """
    fixture = fx.create_fixture()
    try:
        db_path = fixture['db_path']
        claims = _claims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                         crop_session_id='c1', record_id='rec-2')
        revoker_started = threading.Event()
        revoker_attempted_lock = threading.Event()
        revoker_done = threading.Event()
        revoker_errors: list = []

        def revoker():
            conn_b = fx.open_connection(db_path, busy_timeout_ms=5000)
            try:
                revoker_started.set()
                revoker_attempted_lock.set()
                conn_b.execute('BEGIN IMMEDIATE')
                conn_b.execute(
                    "UPDATE c02_membership SET status='revoked', updated_tick=updated_tick+1 "
                    "WHERE membership_id='m-alice' AND status='active'")
                conn_b.execute('COMMIT')
            except Exception as exc:  # pragma: no cover
                revoker_errors.append(f'{type(exc).__name__}: {exc}')
            finally:
                conn_b.close()
                revoker_done.set()

        holder: dict = {}

        def hook():
            # Runs INSIDE connection A's write transaction, after authorization.
            thread = threading.Thread(target=revoker, daemon=True)
            thread.start()
            holder['thread'] = thread
            revoker_attempted_lock.wait(5)
            # The revoker cannot commit while A holds the write lock; to keep the
            # handshake deterministic without sleeping we simply proceed: A's
            # COMMIT will release the lock and B's waiting BEGIN IMMEDIATE will
            # succeed after it.

        conn_a = fx.open_connection(db_path, busy_timeout_ms=5000)
        try:
            result = az.op_update(
                conn_a, provider=PROVIDER, context_ref=fx.CTX_ALICE, claims=claims,
                now_tick=56, correlation_id='in-flight-revocation',
                new_value='moisture=0.36', after_authorize_hook=hook)
            revoker_done.wait(10)
            # Next operation after the in-flight revocation must be denied.
            after = az.op_detail(conn_a, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                 claims=claims, now_tick=57, correlation_id='after-in-flight')
        finally:
            conn_a.close()
        return {
            'control': 'in_flight_revocation_after_linearization',
            'in_flight_operation_allowed': result.allowed,
            'in_flight_operation_reason': result.decision.reason_class,
            'in_flight_updated_value': (result.value or {}).get('value'),
            'revoker_errors': revoker_errors,
            'revoker_completed': revoker_done.is_set(),
            'next_operation_allowed': after.allowed,
            'next_operation_reason': after.decision.reason_class,
            'linearization': 'operation_commit_before_revocation_commit',
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_role_downgrade() -> dict:
    """T05/T06: a role downgrade invalidates the ability to write."""
    fixture = fx.create_fixture()
    try:
        db_path = fixture['db_path']
        claims = _claims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                         crop_session_id='c1', record_id='rec-2')
        conn = fx.open_connection(db_path)
        try:
            before = az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                  claims=claims, now_tick=50, correlation_id='dg-before',
                                  new_value='moisture=0.35')
            downgrade_role_on_connection(db_path, 'm-alice', 'viewer')
            after = az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                 claims=claims, now_tick=51, correlation_id='dg-after',
                                 new_value='moisture=0.36')
        finally:
            conn.close()
        return {
            'control': 'role_downgrade_invalidates',
            'before_allowed': before.allowed,
            'after_allowed': after.allowed,
            'after_reason': after.decision.reason_class,
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_unrelated_tenant_unaffected() -> dict:
    """T05: revoking tenant-a membership leaves tenant-b access working."""
    fixture = fx.create_fixture()
    try:
        db_path = fixture['db_path']
        ta_claims = _claims(tenant_id='p5-ta', farm_id='f1', plot_id='p1', record_id='rec-1')
        tb_claims = _claims(tenant_id='p5-tb', farm_id='f1', plot_id='p1', record_id='rec-6')
        revoke_membership_on_connection(db_path, 'm-alice')
        conn = fx.open_connection(db_path)
        try:
            ta = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                              claims=ta_claims, now_tick=52, correlation_id='unrel-ta')
            tb = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_DAVE,
                              claims=tb_claims, now_tick=52, correlation_id='unrel-tb')
        finally:
            conn.close()
        return {
            'control': 'unrelated_tenant_unaffected',
            'revoked_user_tenant_a_allowed': ta.allowed,
            'revoked_user_tenant_a_reason': ta.decision.reason_class,
            'other_tenant_user_allowed': tb.allowed,
            'other_tenant_user_reason': tb.decision.reason_class,
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


def control_device_grant_revocation() -> dict:
    """T05/T07: revoking a device grant removes the device-scoped authority."""
    fixture = fx.create_fixture()
    try:
        db_path = fixture['db_path']
        claims = _claims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                         crop_session_id='c1', device_id='d1')
        conn = fx.open_connection(db_path)
        try:
            before = az.op_nested_lookup(conn, provider=PROVIDER, context_ref=fx.CTX_NINA,
                                         claims=claims, now_tick=50, correlation_id='dg-before')
            revoke_device_grant_on_connection(db_path, 'g-nina-d1')
            after = az.op_nested_lookup(conn, provider=PROVIDER, context_ref=fx.CTX_NINA,
                                        claims=claims, now_tick=51, correlation_id='dg-after')
        finally:
            conn.close()
        return {
            'control': 'device_grant_revocation',
            'before_allowed': before.allowed,
            'after_allowed': after.allowed,
            'after_reason': after.decision.reason_class,
        }
    finally:
        fx.dispose_fixture_root(fixture['root'])


__all__ = [
    'revoke_membership_on_connection', 'downgrade_role_on_connection',
    'revoke_device_grant_on_connection', 'control_revocation_persists_across_restart',
    'control_revocation_before_linearization',
    'control_in_flight_revocation_after_linearization', 'control_role_downgrade',
    'control_unrelated_tenant_unaffected', 'control_device_grant_revocation',
]
