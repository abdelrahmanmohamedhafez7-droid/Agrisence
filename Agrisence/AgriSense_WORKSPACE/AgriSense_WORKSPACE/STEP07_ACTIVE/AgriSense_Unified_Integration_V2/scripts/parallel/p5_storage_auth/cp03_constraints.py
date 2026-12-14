'''CP03 database-constraint enforcement controls (isolated synthetic lane).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` / NOT production migration /
NOT a shared API implementation.

Every control below attempts a REAL SQL write that a database invariant must
refuse (or a real scoped read whose plan/value must stay inside scope). The
invariants are enforced by SQLite itself - composite foreign keys, UNIQUE /
PRIMARY KEY constraints, partial unique indexes, NOT NULL, CHECK and trigger
RAISE(ABORT) - NEVER by Python prevalidation alone. For every refusal the
control also proves the exception class AND that the logical state digest is
unchanged, so a refusal cannot have left partial state behind.

Nothing here auto-repairs or rewrites legacy data: a legacy state that cannot
be migrated safely is refused/reported (see ``cp03_migration``), not fixed.

The database() context manager opens a strict connection to a DISPOSABLE
``p5-cp03-*`` /tmp subject and guarantees disposal.
'''
from __future__ import annotations

import contextlib
import sqlite3

from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_interface as iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp03_subjects as subj
from scripts.parallel.p5_storage_auth.cp03_interface import SchemaShapeError


@contextlib.contextmanager
def migrated_subject(family: str, **options):
    '''Build a disposable subject, migrate it, yield (conn, migration_record).'''
    subject = subj.build_subject(family, **options)
    try:
        conn = sqlite3.connect(str(subject['db_path']), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('PRAGMA busy_timeout=5000')
            record = mig.migrate(conn)
            yield conn, record
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def _state_digest(conn) -> str:
    tables = dg.table_names(conn)
    return dg.logical_state(conn, tables=tables)['digest']


def _refusal(conn, *, check: str, expected_class: str, sql: str,
             params: tuple = (), expected_message_fragment: str | None = None) -> dict:
    '''Attempt one refused write inside a transaction; prove class + unchanged state.'''
    if conn.in_transaction:
        conn.execute('ROLLBACK')
    before = _state_digest(conn)
    error_type = None
    message = ''
    conn.execute('BEGIN IMMEDIATE')
    try:
        conn.execute(sql, params)
    except sqlite3.DatabaseError as exc:
        error_type = type(exc).__name__
        message = str(exc)
    finally:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
    after = _state_digest(conn)
    class_ok = error_type == expected_class
    message_ok = (expected_message_fragment is None
                  or expected_message_fragment in message)
    return {
        'check': check,
        'sql': sql,
        'expected_error_class': expected_class,
        'actual_error_class': error_type,
        'message': message,
        'expected_message_fragment': expected_message_fragment,
        'state_unchanged': before == after,
        'passed': bool(error_type) and class_ok and message_ok and before == after,
    }


def _accept(conn, *, check: str, sql: str, params: tuple = ()) -> dict:
    '''Attempt one legitimate write that must succeed (then rolled back).'''
    if conn.in_transaction:
        conn.execute('ROLLBACK')
    conn.execute('BEGIN IMMEDIATE')
    try:
        conn.execute(sql, params)
        accepted = True
        error = None
    except sqlite3.DatabaseError as exc:  # pragma: no cover - surfaced as failure
        accepted = False
        error = f'{type(exc).__name__}: {exc}'
    finally:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
    return {'check': check, 'sql': sql, 'accepted': accepted, 'error': error,
            'passed': accepted}


# --------------------------------------------------------------------------- #
# CP02 candidate fixture (migrated)
# --------------------------------------------------------------------------- #


def cp02_controls(conn) -> dict:
    checks = []
    # Seed one synthetic authorization audit row (append-only table permits
    # INSERT) so the immutability triggers have a row to fire on: SQLite row
    # triggers do not fire on a zero-row UPDATE/DELETE.
    conn.execute('BEGIN IMMEDIATE')
    conn.execute(
        "INSERT INTO c02_auth_audit (audit_id, clock_source, clock_value, "
        "correlation_id, actor, actor_domain, requested_scope, resolved_scope, "
        "action, outcome, reason_class, public_reason, membership_state, "
        "grant_state, auth_session_ref, principal_provenance, extra_json) VALUES "
        "('cp03-audit-1','monotonic','1','cp03-corr','alice','human','s','s',"
        "'op_read','allowed','none','ok','active','active','cp03-sess','fixture','{}')")
    conn.execute('COMMIT')
    # -- Valid nested rows are accepted (positive controls). ---------------
    checks.append(_accept(
        conn, check='valid_nested_membership_accepted',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-ok','ivan','p5-ta','f1','p1','c1','viewer','active',90)"))
    checks.append(_accept(
        conn, check='valid_plot_level_membership_accepted',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-ok2','ivan','p5-ta','f1','p2',NULL,'viewer','active',90)"))
    checks.append(_accept(
        conn, check='valid_device_grant_accepted',
        sql="INSERT INTO c02_device_grant VALUES "
            "('g-cp03-ok','ivan','p5-ta','f1','p1','d1','active',90)"))

    # -- Composite / nested foreign-key refusals. -------------------------
    # A crop session from another plot of the same tenant: nested mismatch.
    checks.append(_refusal(
        conn, check='nested_membership_wrong_plot_crop_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-bad','ivan','p5-ta','f1','p1','c3','viewer','active',90)"))
    # A crop session belonging to a DIFFERENT tenant under this tenant's plot
    # key: cross-tenant composite FK refusal.
    checks.append(_refusal(
        conn, check='cross_tenant_membership_crop_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-x','ivan','p5-ta','f1','p1','c4','viewer','active',90)"))
    checks.append(_refusal(
        conn, check='cross_tenant_membership_plot_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-y','ivan','p5-tb','f1','p9',NULL,'viewer','active',90)"))
    checks.append(_refusal(
        conn, check='orphan_child_record_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO c02_record (record_uid, record_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, kind, value, status, created_tick, updated_tick) "
            "VALUES ('ruid-cp03-bad','rec-cp03-bad','p5-ta','f1','p1','c9','soil',"
            "'x','active',90,90)"))
    checks.append(_refusal(
        conn, check='cross_tenant_device_grant_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO c02_device_grant VALUES "
            "('g-cp03-x','ivan','p5-ta','f1','p1','d3','active',90)"))
    checks.append(_refusal(
        conn, check='orphan_user_membership_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-u','ghost-user','p5-ta','f1','p1',NULL,'viewer','active',90)"))
    # -- Duplicate unique identity refusals. ------------------------------
    checks.append(_refusal(
        conn, check='duplicate_active_membership_same_level_refused',
        expected_class='IntegrityError',
        expected_message_fragment='UNIQUE constraint failed',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-dup','alice','p5-ta','f1','p1',NULL,'viewer','active',90)"))
    checks.append(_refusal(
        conn, check='duplicate_active_crop_membership_refused',
        expected_class='IntegrityError',
        expected_message_fragment='UNIQUE constraint failed',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-dup2','olga','p5-ta','f1','p1','c2','viewer','active',90)"))
    checks.append(_refusal(
        conn, check='duplicate_active_device_grant_refused',
        expected_class='IntegrityError',
        expected_message_fragment='UNIQUE constraint failed',
        sql="INSERT INTO c02_device_grant VALUES "
            "('g-cp03-dup','nina','p5-ta','f1','p1','d1','active',90)"))
    # An UPDATE that would create the same duplicate active level is refused.
    before = _state_digest(conn)
    error = None
    try:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("UPDATE c02_membership SET crop_session_id='c1' "
                     "WHERE membership_id='m-judy-plot'")
        conn.execute('ROLLBACK')
    except sqlite3.DatabaseError as exc:
        error = f'{type(exc).__name__}: {exc}'
        if conn.in_transaction:
            conn.execute('ROLLBACK')
    checks.append({'check': 'update_to_duplicate_active_level_refused',
                   'expected_error_class': 'IntegrityError',
                   'actual_error_class': (error.split(':')[0] if error else None),
                   'message': error or '',
                   'state_unchanged': before == _state_digest(conn),
                   'passed': bool(error) and 'UNIQUE constraint failed' in error
                             and before == _state_digest(conn)})
    # -- NOT NULL / CHECK refusals. ---------------------------------------
    checks.append(_refusal(
        conn, check='membership_role_null_refused',
        expected_class='IntegrityError', expected_message_fragment='NOT NULL',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-nn','ivan','p5-ta','f1','p1',NULL,NULL,'active',90)"))
    checks.append(_refusal(
        conn, check='membership_status_check_refused',
        expected_class='IntegrityError', expected_message_fragment='CHECK constraint failed',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-cp03-ck','ivan','p5-ta','f1','p1',NULL,'viewer','bogus',90)"))
    checks.append(_refusal(
        conn, check='crop_session_status_check_refused',
        expected_class='IntegrityError', expected_message_fragment='CHECK constraint failed',
        sql="INSERT INTO c02_crop_session VALUES "
            "('p5-ta','f1','p1','c99','bogus')"))
    # -- Immutable audit / history protection. -----------------------------
    checks.append(_refusal(
        conn, check='audit_update_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='immutable audit',
        sql="UPDATE c02_auth_audit SET outcome='tampered' "
            "WHERE audit_id='cp03-audit-1'"))
    checks.append(_refusal(
        conn, check='audit_delete_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='immutable audit',
        sql="DELETE FROM c02_auth_audit WHERE audit_id='cp03-audit-1'"))
    checks.append(_refusal(
        conn, check='history_update_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='immutable history',
        sql="UPDATE c02_record_history SET value='tampered'"))
    checks.append(_refusal(
        conn, check='history_delete_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='immutable history',
        sql="DELETE FROM c02_record_history WHERE record_id='rec-1'"))
    checks.append(_refusal(
        conn, check='record_reparent_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='record re-parenting forbidden',
        sql="UPDATE c02_record SET plot_id='p2' WHERE record_id='rec-2'"))
    checks.append(_refusal(
        conn, check='record_uid_change_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='record_uid immutable',
        sql="UPDATE c02_record SET record_uid='ruid-other' WHERE record_id='rec-2'"))
    # -- Ambiguous authority: same-level duplicate is impossible at storage. -
    # judy already holds two OVERLAPPING active memberships (plot + crop c1).
    # The storage fence forbids adding a second active row at the same level,
    # which is the storage source of ambiguous authority.
    checks.append(_refusal(
        conn, check='ambiguous_same_level_authority_refused',
        expected_class='IntegrityError',
        expected_message_fragment='UNIQUE constraint failed',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-judy-dup','judy','p5-ta','f1','p1',NULL,'owner','active',90)"))
    # A REVOKED duplicate at the same level is allowed (history preserved).
    checks.append(_accept(
        conn, check='revoked_duplicate_membership_allowed',
        sql="INSERT INTO c02_membership (membership_id, user_id, tenant_id, farm_id, "
            "plot_id, crop_session_id, role, status, updated_tick) "
            "VALUES ('m-alice-rev','alice','p5-ta','f1','p1',NULL,'viewer','revoked',90)"))

    # -- Query-scope verification (index usage + value containment). -------
    plans = {
        'record': dg.query_plan(
            conn,
            'SELECT record_id FROM c02_record WHERE tenant_id=? AND farm_id=? '
            'AND plot_id=? AND crop_session_id=? ORDER BY record_id',
            ('p5-ta', 'f1', 'p1', 'c1')),
        'membership': dg.query_plan(
            conn,
            'SELECT membership_id FROM c02_membership WHERE user_id=? AND tenant_id=? '
            'AND farm_id=? AND plot_id=?', ('alice', 'p5-ta', 'f1', 'p1')),
        'device_grant': dg.query_plan(
            conn,
            'SELECT grant_id FROM c02_device_grant WHERE user_id=? AND tenant_id=? '
            'AND farm_id=? AND plot_id=? AND device_id=?',
            ('nina', 'p5-ta', 'f1', 'p1', 'd1')),
    }
    index_checks = {
        'record': any('c03_c02_record_scope_idx' in p for p in plans['record']),
        'membership': any('c03_c02_membership_scope_idx' in p for p in plans['membership']),
        'device_grant': any('c03_c02_device_grant_scope_idx' in p for p in plans['device_grant']),
    }
    scoped = conn.execute(
        'SELECT record_id, tenant_id FROM c02_record WHERE tenant_id=? AND farm_id=? '
        'AND plot_id=? AND crop_session_id=? ORDER BY record_id',
        ('p5-ta', 'f1', 'p1', 'c1')).fetchall()
    tenant_b = conn.execute(
        'SELECT record_id FROM c02_record WHERE tenant_id=?', ('p5-tb',)).fetchall()
    containment = {
        'tenant_a_crop_c1_records': [r[0] for r in scoped],
        'all_in_scope': all(r[1] == 'p5-ta' for r in scoped),
        'tenant_b_records': [r[0] for r in tenant_b],
        'tenant_b_nonempty': len(tenant_b) >= 1,
        'overlap': sorted(r[0] for r in scoped) == sorted(
            set(r[0] for r in scoped) - {'rec-6'}),
    }
    return {
        'family': iface.SCHEMA_CP02_FIXTURE,
        'refusal_checks': checks,
        'passed': all(c['passed'] for c in checks),
        'query_plans': plans,
        'index_checks': index_checks,
        'scope_containment': containment,
        'scope_passed': all(index_checks.values()) and containment['all_in_scope']
                        and containment['overlap'],
    }


# --------------------------------------------------------------------------- #
# F02 IoT (migrated)
# --------------------------------------------------------------------------- #

def f02_controls(conn) -> dict:
    checks = []
    env = 'simulation', 'sim'
    # Positive: accepted F02 validators still pass on the migrated database.
    from iot.f02_b23_validation import validate_boundary
    from iot.f02_registry_extension import validate_extension
    from iot.f02_schema import validate_schema
    from iot.f02_sessions import validate_replay
    envelope_ok = True
    envelope_error = None
    try:
        validate_schema(conn, expected_environment='sim')
        validate_extension(conn)
        validate_boundary(conn)
        validate_replay(conn, environment='sim')
    except Exception as exc:
        envelope_ok = False
        envelope_error = f'{type(exc).__name__}: {exc}'

    # Composite FK / orphan refusals.
    checks.append(_refusal(
        conn, check='orphan_node_unknown_tenant_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO iot_node (mode,environment,node_id,tenant_id,node_role,"
            "lifecycle,created_at_utc) VALUES ('simulation','sim','p5-node-orphan',"
            "'p5-tenant-missing','main','pending','2026-12-14T00:00:00Z')"))
    # Composite (node, tenant) FK on a node with NO active binding, so the
    # active-identity trigger does not pre-empt the foreign-key check.
    checks.append(_refusal(
        conn, check='cross_tenant_composite_binding_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO iot_binding_revision (mode,environment,node_id,"
            "binding_revision,tenant_id,status,created_at_utc) VALUES "
            "('simulation','sim','p5-node-old',2,'p5-tenant-b','active',"
            "'2026-12-14T00:00:00Z')"))
    # Nested session -> binding_revision FK mismatch (non-active state so the
    # one-active-session trigger does not pre-empt the foreign-key check).
    checks.append(_refusal(
        conn, check='nested_session_binding_mismatch_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO iot_session (mode,environment,node_id,session_id,boot_id,"
            "credential_version,binding_revision,state,created_at_utc) VALUES "
            "('simulation','sim','p5-node','p5-session-bad','p5-boot-1',1,9,"
            "'revoked','2026-12-14T00:00:00Z')"))
    # The source's no_replace triggers refuse identity reuse before the PK/UNIQUE
    # index is consulted (BEFORE INSERT RAISE(ABORT)).
    checks.append(_refusal(
        conn, check='duplicate_tenancy_identity_refused',
        expected_class='IntegrityError',
        expected_message_fragment='identity reuse forbidden',
        sql="INSERT INTO iot_tenant (mode,environment,tenant_id,status) VALUES "
            "('simulation','sim','p5-tenant','active')"))
    checks.append(_refusal(
        conn, check='duplicate_plot_scope_refused',
        expected_class='IntegrityError',
        expected_message_fragment='identity reuse forbidden',
        sql="INSERT INTO iot_plot (mode,environment,tenant_id,farm_key,plot_key,status) "
            "VALUES ('simulation','sim','p5-tenant-b','p5-farm','p5-plot','active')"))
    checks.append(_refusal(
        conn, check='second_active_binding_refused',
        expected_class='IntegrityError', expected_message_fragment='active identity exists',
        sql="INSERT INTO iot_binding_revision (mode,environment,node_id,"
            "binding_revision,tenant_id,status,created_at_utc) VALUES "
            "('simulation','sim','p5-node',98,'p5-tenant','active',"
            "'2026-12-14T00:00:00Z')"))
    checks.append(_refusal(
        conn, check='not_null_tenant_status_refused',
        expected_class='IntegrityError', expected_message_fragment='NOT NULL',
        sql="INSERT INTO iot_plot (mode,environment,tenant_id,farm_key,plot_key,status) "
            "VALUES ('simulation','sim','p5-tenant','p5-farm-x','p5-plot-x',NULL)"))
    checks.append(_refusal(
        conn, check='lifecycle_enum_check_refused',
        expected_class='IntegrityError', expected_message_fragment='CHECK constraint failed',
        sql="INSERT INTO iot_node (mode,environment,node_id,tenant_id,node_role,"
            "lifecycle,created_at_utc) VALUES ('simulation','sim','p5-node-ck',"
            "'p5-tenant','main','bogus','2026-12-14T00:00:00Z')"))
    # Immutable registry audit / history.
    checks.append(_refusal(
        conn, check='registry_audit_delete_refused_by_trigger',
        expected_class='IntegrityError',
        expected_message_fragment='historical deletion forbidden',
        sql="DELETE FROM iot_registry_audit WHERE action='tenant_created'"))
    checks.append(_refusal(
        conn, check='registry_audit_update_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='immutable history',
        sql="UPDATE iot_registry_audit SET action='tampered' WHERE action='tenant_created'"))
    checks.append(_refusal(
        conn, check='credential_identity_immutable_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='immutable identity',
        sql="UPDATE iot_credential_ref SET principal_ref='tampered' "
            "WHERE node_id='p5-node' AND credential_version=1"))
    checks.append(_refusal(
        conn, check='active_session_uniqueness_refused',
        expected_class='IntegrityError', expected_message_fragment='active identity exists',
        sql="INSERT INTO iot_session (mode,environment,node_id,session_id,boot_id,"
            "credential_version,binding_revision,state,created_at_utc) VALUES "
            "('simulation','sim','p5-node','p5-session-extra','p5-boot-1',1,1,"
            "'active','2026-12-14T00:00:00Z')"))
    # Positive: a legitimate new plot under the second tenant is accepted.
    checks.append(_accept(
        conn, check='valid_new_plot_accepted',
        sql="INSERT INTO iot_plot (mode,environment,tenant_id,farm_key,plot_key,status) "
            "VALUES ('simulation','sim','p5-tenant-b','p5-farm-b','p5-plot-b2','active')"))

    # Query-scope verification.
    plans = {
        'node_scope': dg.query_plan(
            conn,
            'SELECT node_id FROM iot_node WHERE mode=? AND environment=? '
            'AND tenant_id=? AND lifecycle=?', ('simulation', 'sim', 'p5-tenant', 'active')),
    }
    index_checks = {
        'node_scope': any('iot_node_tenant_lifecycle' in p for p in plans['node_scope']),
    }
    scoped = conn.execute(
        'SELECT node_id, tenant_id FROM iot_node WHERE mode=? AND environment=? '
        'AND tenant_id=?', ('simulation', 'sim', 'p5-tenant')).fetchall()
    containment = {
        'tenant_nodes': [r[0] for r in scoped],
        'all_in_scope': all(r[1] == 'p5-tenant' for r in scoped),
        'other_tenant_node_present': conn.execute(
            "SELECT COUNT(*) FROM iot_node WHERE tenant_id='p5-tenant-b'").fetchone()[0] == 0,
    }
    return {
        'family': iface.SCHEMA_F02_IOT,
        'refusal_checks': checks,
        'accepted_validators_envelope': {'ok': envelope_ok, 'error': envelope_error},
        'passed': all(c['passed'] for c in checks) and envelope_ok,
        'query_plans': plans,
        'index_checks': index_checks,
        'scope_containment': containment,
        'scope_passed': all(index_checks.values()) and containment['all_in_scope'],
    }


# --------------------------------------------------------------------------- #
# F03 command ledger (migrated)
# --------------------------------------------------------------------------- #

def f03_controls(conn) -> dict:
    checks = []
    import iot.f03_schema as f03_schema
    envelope_ok = True
    envelope_error = None
    try:
        f03_schema.validate(conn, expected_schema_version=iface.F03_LEDGER_SCHEMA_VERSION)
    except Exception as exc:
        envelope_ok = False
        envelope_error = f'{type(exc).__name__}: {exc}'
    existing = conn.execute(
        "SELECT command_id FROM f03_command_ledger WHERE request_id='p5-req-1'").fetchone()
    if existing is None:
        raise iface.SchemaShapeError('F03 subject is missing the p5-req-1 command')
    command_id = existing[0]
    # Duplicate request identity inside the same scope (all 34 columns copied,
    # only command_id changed) -> UNIQUE (mode, environment, tenant_id, farm,
    # plot, request_id).
    checks.append(_refusal(
        conn, check='duplicate_request_identity_refused',
        expected_class='IntegrityError',
        expected_message_fragment='UNIQUE constraint failed',
        sql="INSERT INTO f03_command_ledger SELECT 'cmd-cp03-dup', request_id, "
            "request_digest, mode, environment, tenant_id, farm, plot, node_id, "
            "device_id, resource_type, resource_key, window_id, intent, "
            "parameters_json, operation_id, operation_version, command_sha256, "
            "wire_sha256, wire_payload, wire_payload_sha256, wire_bound_at_utc, "
            "wire_authority_revision, wire_session_id, wire_credential_id, "
            "wire_device_id, wire_issuer_node, wire_scope, expires_at_utc, "
            "authorized_at_utc, authorization_provenance, authorization_reference, "
            "disposition, created_at_utc FROM f03_command_ledger "
            "WHERE request_id='p5-req-1'"))
    # Orphan outbox row (outbox FK -> command ledger).
    checks.append(_refusal(
        conn, check='orphan_outbox_command_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO f03_command_outbox (command_id, attempt_no, state) "
            "VALUES ('cmd-cp03-ghost', 1, 'PENDING')"))
    # Receipt kind CHECK (command_id exists so the FK does not pre-empt CHECK).
    checks.append(_refusal(
        conn, check='invalid_receipt_kind_check_refused',
        expected_class='IntegrityError', expected_message_fragment='CHECK constraint failed',
        sql="INSERT INTO f03_operation_inbox (receipt_id, kind, command_id, "
            "command_sha256, payload_json, payload_sha256, received_at_utc, applied) "
            "VALUES ('rcpt-cp03-1','bogus',?,'" + 'a' * 64 + "','{}','" + 'b' * 64 +
            "','2026-12-14T00:00:00Z',1)", params=(command_id,)))
    # Receipt validity CHECK (applied must be 0/1).
    checks.append(_refusal(
        conn, check='invalid_receipt_applied_check_refused',
        expected_class='IntegrityError', expected_message_fragment='CHECK constraint failed',
        sql="INSERT INTO f03_operation_inbox (receipt_id, kind, command_id, "
            "command_sha256, payload_json, payload_sha256, received_at_utc, applied) "
            "VALUES ('rcpt-cp03-2','ack',?,'" + 'a' * 64 + "','{}','" + 'b' * 64 +
            "','2026-12-14T00:00:00Z',9)", params=(command_id,)))
    checks.append(_refusal(
        conn, check='command_identity_update_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='immutable',
        sql="UPDATE f03_command_ledger SET tenant_id='p5-tenant-x' "
            "WHERE request_id='p5-req-1'"))
    checks.append(_refusal(
        conn, check='command_delete_refused_by_trigger',
        expected_class='IntegrityError', expected_message_fragment='immutable',
        sql="DELETE FROM f03_command_ledger WHERE request_id='p5-req-1'"))
    # Insert one live authority row (commit it) so the live-authority fence and
    # the primary key can both be exercised against a real row.
    conn.execute('BEGIN IMMEDIATE')
    conn.execute(
        "INSERT INTO f03_current_authority (node_id, device_id, boot_id, "
        "session_id, credential_id, binding_revision, authority_revision, "
        "effective_at_utc, superseded_at_utc) VALUES "
        "('p5-node','p5-dev-1','p5-boot-1','p5-sess-1','p5-cred-1',1,1,"
        "'2026-12-14T00:00:00Z',NULL)")
    conn.execute('COMMIT')
    # SOURCE FACT: f03_current_authority_live is a NON-UNIQUE partial index.
    # A second LIVE authority row at a new revision is structurally ACCEPTED by
    # SQLite; the one-live-authority rule is applied by f03_connected (which
    # supersedes before inserting). Recorded here as a scope fact, not a
    # storage-enforced control: CP03 does not claim storage enforcement it does
    # not have, and does not alter the pinned F03 schema.
    checks.append(_accept(
        conn, check='second_live_authority_structurally_accepted_scope_fact',
        sql="INSERT INTO f03_current_authority (node_id, device_id, boot_id, "
            "session_id, credential_id, binding_revision, authority_revision, "
            "effective_at_utc, superseded_at_utc) VALUES "
            "('p5-node','p5-dev-1','p5-boot-1','p5-sess-2','p5-cred-2',1,2,"
            "'2026-12-14T00:00:01Z',NULL)"))
    # Duplicate authority_revision (PK) refused even when the row is superseded.
    checks.append(_refusal(
        conn, check='duplicate_authority_revision_refused',
        expected_class='IntegrityError',
        expected_message_fragment='UNIQUE constraint failed',
        sql="INSERT INTO f03_current_authority (node_id, device_id, boot_id, "
            "session_id, credential_id, binding_revision, authority_revision, "
            "effective_at_utc, superseded_at_utc) VALUES "
            "('p5-node','p5-dev-1','p5-boot-1','p5-sess-1','p5-cred-1',1,1,"
            "'2026-12-14T00:00:00Z','2026-12-14T01:00:00Z')"))
    # A SUPERSEDED second authority row at a new revision IS legitimate history.
    checks.append(_accept(
        conn, check='superseded_second_authority_accepted',
        sql="INSERT INTO f03_current_authority (node_id, device_id, boot_id, "
            "session_id, credential_id, binding_revision, authority_revision, "
            "effective_at_utc, superseded_at_utc) VALUES "
            "('p5-node','p5-dev-1','p5-boot-1','p5-sess-2','p5-cred-2',1,2,"
            "'2026-12-14T00:00:01Z','2026-12-14T00:01:00Z')"))
    # Authority revision CHECK (>= 1).
    checks.append(_refusal(
        conn, check='authority_revision_below_one_refused',
        expected_class='IntegrityError', expected_message_fragment='CHECK constraint failed',
        sql="INSERT INTO f03_current_authority (node_id, device_id, boot_id, "
            "session_id, credential_id, binding_revision, authority_revision, "
            "effective_at_utc, superseded_at_utc) VALUES "
            "('p5-node','p5-dev-1','p5-boot-1','p5-sess-3','p5-cred-3',1,0,"
            "'2026-12-14T00:00:02Z','2026-12-14T00:02:00Z')"))
    plans = {
        'ledger_request_scope': dg.query_plan(
            conn,
            'SELECT command_id FROM f03_command_ledger WHERE mode=? AND environment=? '
            'AND tenant_id=? AND farm=? AND plot=? AND request_id=?',
            ('simulation', 'fixture', 'p5-tenant', 'p5-farm', 'p5-plot', 'p5-req-1')),
    }
    index_checks = {
        'ledger_request_scope': any(
            'sqlite_autoindex_f03_command_ledger' in p
            for p in plans['ledger_request_scope']),
    }
    scoped = conn.execute(
        "SELECT tenant_id FROM f03_command_ledger WHERE tenant_id='p5-tenant'").fetchall()
    containment = {
        'tenant_rows': len(scoped),
        'all_in_scope': all(r[0] == 'p5-tenant' for r in scoped),
    }
    return {
        'family': iface.SCHEMA_F03_LEDGER,
        'refusal_checks': checks,
        'accepted_validator_envelope': {'ok': envelope_ok, 'error': envelope_error},
        'passed': all(c['passed'] for c in checks) and envelope_ok,
        'query_plans': plans,
        'index_checks': index_checks,
        'scope_containment': containment,
        'scope_passed': all(index_checks.values()) and containment['all_in_scope'],
    }


# --------------------------------------------------------------------------- #
# GreenhouseStore (migrated)
# --------------------------------------------------------------------------- #


def greenhouse_controls(conn) -> dict:
    '''Controls on the migrated legacy GreenhouseStore source shape.'''
    checks = []
    # Orphan irrigation event refused by the source's only legacy FK.
    checks.append(_refusal(
        conn, check='orphan_irrigation_event_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO irrigation_events (event_id, state_key, timestamp_utc, payload) "
            "VALUES ('ev-cp03-orphan','no-such-state','2026-12-14T00:00:00Z','{}')"))
    # Orphan pump event refused by pump_simulation_events -> operations FK.
    checks.append(_refusal(
        conn, check='orphan_pump_event_refused',
        expected_class='IntegrityError', expected_message_fragment='FOREIGN KEY',
        sql="INSERT INTO pump_simulation_events (event_id, operation_id, resource_key, "
            "event_type, expected_version, timestamp_utc, outcome, payload) VALUES "
            "('pev-cp03-orphan','no-such-op','k','x',1,'2026-12-14T00:00:00Z',"
            "'x','{}')"))
    # Duplicate scoped light sample refused by the rebuilt composite PK.
    checks.append(_refusal(
        conn, check='duplicate_light_sample_refused',
        expected_class='IntegrityError', expected_message_fragment='UNIQUE constraint failed',
        sql="INSERT INTO light_samples (kind, timestamp_utc, farm, plot, payload, "
            "created_at) VALUES ('ppfd','2026-01-01T00:00:00Z','','','{}','x')"))
    # Light kind CHECK survives the rebuild.
    checks.append(_refusal(
        conn, check='light_kind_check_refused',
        expected_class='IntegrityError', expected_message_fragment='CHECK constraint failed',
        sql="INSERT INTO light_samples (kind, timestamp_utc, farm, plot, payload, "
            "created_at) VALUES ('bogus','2026-01-01T00:00:00Z','','','{}','x')"))
    # Duplicate reconciliation identity refused by primary key.
    checks.append(_refusal(
        conn, check='duplicate_reconciliation_identity_refused',
        expected_class='IntegrityError', expected_message_fragment='UNIQUE constraint failed',
        sql="INSERT INTO vent_legacy_reconciliation (operation_id, blocked_at, reason) "
            "VALUES ('vent-op-fx-c3','2026-12-14T00:00:00Z','duplicate')"))
    checks.append(_refusal(
        conn, check='reconciliation_reason_not_null_refused',
        expected_class='IntegrityError', expected_message_fragment='NOT NULL',
        sql="INSERT INTO vent_legacy_reconciliation (operation_id, blocked_at, reason) "
            "VALUES ('vent-op-cp03-x','2026-12-14T00:00:00Z',NULL)"))
    # The blocked legacy operation is preserved untouched and remains blocked.
    blocked = conn.execute(
        'SELECT operation_id, status FROM vent_simulation_operations '
        "WHERE status IN ('awaiting_ack','acknowledged','moving','result_pending') "
        'ORDER BY operation_id').fetchall()
    reconciled = conn.execute(
        'SELECT operation_id FROM vent_legacy_reconciliation ORDER BY operation_id').fetchall()
    blocked_ids = [r[0] for r in blocked]
    reconciled_ids = [r[0] for r in reconciled]
    legacy_preserved = {
        'blocked_operation_ids': blocked_ids,
        'reconciled_operation_ids': reconciled_ids,
        'blocked_all_reconciled': set(blocked_ids) == set(reconciled_ids),
        'terminal_operations_untouched': conn.execute(
            "SELECT COUNT(*) FROM vent_simulation_operations WHERE status IN "
            "('confirmed','expired','failed','cancelled')").fetchone()[0] >= 1,
        'status_preserved': conn.execute(
            "SELECT status FROM vent_simulation_operations WHERE operation_id=?",
            (blocked_ids[0],)).fetchone()[0] == 'moving' if blocked_ids else False,
        'reconciliation_reason': conn.execute(
            'SELECT reason FROM vent_legacy_reconciliation').fetchone()[0],
        'user_version': dg.user_version(conn),
    }
    plans = {
        'vent_ops_by_resource': dg.query_plan(
            conn,
            'SELECT operation_id FROM vent_simulation_operations WHERE resource_key=? '
            'AND status=?', ('vent_v1:["al_zahra","a-7"]', 'moving')),
    }
    index_checks = {
        'vent_ops_by_resource': any(
            'idx_vent_ops_resource' in p for p in plans['vent_ops_by_resource']),
    }
    return {
        'family': iface.SCHEMA_GREENHOUSE_STORE,
        'refusal_checks': checks,
        'legacy_reconciliation': legacy_preserved,
        'passed': all(c['passed'] for c in checks)
                  and legacy_preserved['blocked_all_reconciled']
                  and legacy_preserved['status_preserved']
                  and legacy_preserved['reconciliation_reason']
                      == mig.GREENHOUSE_RECONCILIATION_REASON,
        'query_plans': plans,
        'index_checks': index_checks,
        'scope_passed': all(index_checks.values()),
    }


def greenhouse_reopen_controls() -> dict:
    '''The accepted GreenhouseStore opens the migrated copy and its full
    current-shape stop-evidence immutability triggers hold.'''
    from services.persistence import GreenhouseStore
    subject = subj.build_subject(iface.SCHEMA_GREENHOUSE_STORE, which='moving',
                                 legacy_light=True)
    try:
        conn = sqlite3.connect(str(subject['db_path']), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('PRAGMA busy_timeout=5000')
            mig.migrate(conn)
            before_reopen = _state_digest(conn)
        finally:
            conn.close()
        GreenhouseStore(subject['db_path'])  # accepted production reopen
        # A second reopen must be idempotent: the current shape is complete, so
        # the second open writes no schema and changes no logical state.
        conn = sqlite3.connect(str(subject['db_path']), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('PRAGMA busy_timeout=5000')
            shape_after_first_reopen = _state_digest(conn)
        finally:
            conn.close()
        GreenhouseStore(subject['db_path'])
        conn = sqlite3.connect(str(subject['db_path']), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('PRAGMA busy_timeout=5000')
            after_reopen = _state_digest(conn)
            objects = conn.execute(
                "SELECT type, COUNT(*) FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' GROUP BY type").fetchall()
            counts = dict(objects)
            checks = []
            checks.append(_accept(
                conn, check='valid_stop_authorization_accepted',
                sql="INSERT INTO pump_stop_authorizations (authorization_id, "
                    "request_key, run_command_id, device_operation_id, "
                    "domain_operation_id, owner_version, creation_event_id, "
                    "resource_key, deployment_mode, deployment_environment, "
                    "tenant_id, node_id, issuance_session_id, expires_at_utc, "
                    "request_digest, state, created_at_utc) VALUES "
                    "('auth-cp03','req-cp03','cmd-1','dev-op-1','sim-fx-pump-1',1,"
                    "'ev-1','k','simulation','sim','t','n','s',"
                    "'2026-12-14T00:00:00Z','d','authorized',"
                    "'2026-12-14T00:00:00Z')"))
            # Commit one inert authorization row so the immutability triggers
            # have a row to fire on (BEFORE UPDATE/DELETE fires per row).
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(
                "INSERT INTO pump_stop_authorizations (authorization_id, "
                "request_key, run_command_id, device_operation_id, "
                "domain_operation_id, owner_version, creation_event_id, "
                "resource_key, deployment_mode, deployment_environment, "
                "tenant_id, node_id, issuance_session_id, expires_at_utc, "
                "request_digest, state, created_at_utc) VALUES "
                "('auth-cp03','req-cp03','cmd-1','dev-op-1','sim-fx-pump-1',1,"
                "'ev-1','k','simulation','sim','t','n','s',"
                "'2026-12-14T00:00:00Z','d','authorized',"
                "'2026-12-14T00:00:00Z')")
            conn.execute('COMMIT')
            # A command binding referencing the authorization is immutable stop
            # evidence (triggers are on the binding/publication tables; the
            # authorizations table itself has CHECK + FK + UNIQUE only).
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(
                "INSERT INTO pump_stop_command_bindings (authorization_id, "
                "command_id, wire_sha256, authority_revision, session_id, "
                "bound_at_utc) VALUES ('auth-cp03','cmd-cp03',?,1,'s',"
                "'2026-12-14T00:00:00Z')", ('a' * 64,))
            conn.execute('COMMIT')
            checks.append(_refusal(
                conn, check='immutable_stop_evidence_update_refused',
                expected_class='IntegrityError',
                expected_message_fragment='immutable stop evidence',
                sql="UPDATE pump_stop_command_bindings SET session_id='x' "
                    "WHERE authorization_id='auth-cp03'"))
            checks.append(_refusal(
                conn, check='immutable_stop_evidence_delete_refused',
                expected_class='IntegrityError',
                expected_message_fragment='immutable stop evidence',
                sql="DELETE FROM pump_stop_command_bindings "
                    "WHERE authorization_id='auth-cp03'"))
            checks.append(_refusal(
                conn, check='immutable_stop_evidence_replace_refused',
                expected_class='IntegrityError',
                expected_message_fragment='immutable stop evidence',
                sql="INSERT INTO pump_stop_command_bindings (authorization_id, "
                    "command_id, wire_sha256, authority_revision, session_id, "
                    "bound_at_utc) VALUES ('auth-cp03','cmd-cp03b',?,1,'s',"
                    "'2026-12-14T00:00:00Z')", params=('b' * 64,)))
            checks.append(_refusal(
                conn, check='pump_check_owner_version_refused',
                expected_class='IntegrityError',
                expected_message_fragment='CHECK constraint failed',
                sql="INSERT INTO pump_stop_authorizations (authorization_id, "
                    "request_key, run_command_id, device_operation_id, "
                    "domain_operation_id, owner_version, creation_event_id, "
                    "resource_key, deployment_mode, deployment_environment, "
                    "tenant_id, node_id, issuance_session_id, expires_at_utc, "
                    "request_digest, state, created_at_utc) VALUES "
                    "('auth-cp03b','req-cp03b','cmd-1','dev-op-2','sim-fx-pump-1',"
                    "0,'ev-2','k','simulation','sim','t','n','s',"
                    "'2026-12-14T00:00:00Z','d','authorized',"
                    "'2026-12-14T00:00:00Z')"))
            projection = {
                'objects': counts,
                'user_version': dg.user_version(conn),
                'reconciliation_rows': conn.execute(
                    'SELECT COUNT(*) FROM vent_legacy_reconciliation').fetchone()[0],
                'light_rows': conn.execute(
                    'SELECT COUNT(*) FROM light_samples').fetchone()[0],
                'vent_operation_rows': conn.execute(
                    'SELECT COUNT(*) FROM vent_simulation_operations').fetchone()[0],
                'digest_before_first_reopen_differs_from_after': (
                    before_reopen != shape_after_first_reopen),
                'second_reopen_idempotent': shape_after_first_reopen == after_reopen,
                'reopen_completed_current_shape': (
                    counts.get('table') == 21 and counts.get('trigger') == 18),
            }
            expected_shape = (
                counts.get('table') == 21 and counts.get('trigger') == 18
                and projection['user_version'] == iface.GREENHOUSE_VENT_SCHEMA_VERSION
                and projection['reconciliation_rows'] == 1
                and projection['second_reopen_idempotent'])
            return {
                'family': iface.SCHEMA_GREENHOUSE_STORE + ':reopen',
                'refusal_checks': checks,
                'projection': projection,
                'passed': all(c['passed'] for c in checks) and bool(expected_shape),
            }
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# Dangling-FK detection (fail-closed) via the accepted validators
# --------------------------------------------------------------------------- #


def dangling_fk_fails_closed() -> dict:
    '''A row inserted with foreign_keys OFF is detected by check + validator.'''
    from iot.f02_schema import SchemaError, validate_schema
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = sqlite3.connect(str(subject['db_path']), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            mig.migrate(conn)
            # A cooperating same-UID writer that bypassed FK enforcement:
            conn.execute('PRAGMA foreign_keys=OFF')
            conn.execute(
                "INSERT INTO iot_channel (mode,environment,node_id,channel_id,"
                "created_at_utc) VALUES ('simulation','sim','p5-node-ghost',"
                "'ch-ghost','2026-12-14T00:00:00Z')")
            conn.execute('PRAGMA foreign_keys=ON')
            violations = dg.foreign_key_report(conn)['violations']
            validator_refused = False
            validator_message = ''
            try:
                validate_schema(conn, expected_environment='sim')
            except SchemaError as exc:
                validator_refused = True
                validator_message = str(exc)
            # The subject is disposable (0700 p5-cp03-* root); the injected
            # orphan row is NOT deleted here (deletion history is immutable).
            return {
                'check': 'dangling_fk_detected_and_refused_fail_closed',
                'foreign_key_check_violations': violations,
                'validator_refused': validator_refused,
                'validator_message': validator_message,
                'passed': bool(violations) and validator_refused,
            }
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def run_constraint_controls() -> dict:
    '''Run every family's database-constraint controls on migrated subjects.'''
    results = {}
    for family, options, runner in (
        (iface.SCHEMA_CP02_FIXTURE, {}, cp02_controls),
        (iface.SCHEMA_F02_IOT, {}, f02_controls),
        (iface.SCHEMA_F03_LEDGER, {}, f03_controls),
        (iface.SCHEMA_GREENHOUSE_STORE, {'which': 'moving', 'legacy_light': True},
         greenhouse_controls),
    ):
        with migrated_subject(family, **options) as (conn, record):
            family_result = runner(conn)
            family_result['migrated'] = record['outcome'] == 'migrated'
            family_result['checks_passed'] = all(
                c['passed'] for c in family_result['refusal_checks'])
            results[family] = family_result
    results['greenhouse_store:reopen'] = greenhouse_reopen_controls()
    dangling = dangling_fk_fails_closed()
    results['dangling_fk'] = dangling
    family_keys = (iface.SCHEMA_CP02_FIXTURE, iface.SCHEMA_F02_IOT,
                   iface.SCHEMA_F03_LEDGER, iface.SCHEMA_GREENHOUSE_STORE)
    overall = all(results[k].get('passed', False) for k in family_keys) \
        and all(results[k].get('scope_passed', False) for k in family_keys) \
        and results[iface.SCHEMA_GREENHOUSE_STORE + ':reopen']['passed'] \
        and dangling['passed']
    return {
        'families': results,
        'dangling_fk': dangling,
        'passed': bool(overall),
        'summary': {
            family: {
                'refusal_checks': len(r['refusal_checks']),
                'refusal_checks_passed': sum(1 for c in r['refusal_checks'] if c['passed']),
                'passed': r.get('passed'),
                'scope_passed': r.get('scope_passed'),
            }
            for family, r in results.items()
            if family not in ('dangling_fk', iface.SCHEMA_GREENHOUSE_STORE + ':reopen')
        },
    }


__all__ = [
    'migrated_subject', 'cp02_controls', 'f02_controls', 'f03_controls',
    'greenhouse_controls', 'greenhouse_reopen_controls',
    'dangling_fk_fails_closed', 'run_constraint_controls',
]
