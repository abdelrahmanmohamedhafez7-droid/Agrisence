"""Directive 04 targeted CP03 correction regression tests (C03-R1/R2/R3).

Every test builds a disposable 0700 ``p5-cp03-*`` subject in the OS temp
directory; no owner database, shared API or production path is opened.

  * C03-R1: conservation is a MANDATORY pre-commit gate; failure raises the
    typed refusal and rolls the complete transaction back; a verifier
    exception rolls back and propagates; no caller flag can disable it; the
    exact migration timestamp is verified; no competing writer can alter the
    authoritative AFTER snapshot between validation and COMMIT.
  * C03-R2: destination validation is exact structural validation (never
    object-name-only): same-name replacements of unique indexes, columns /
    predicates, candidate views, marker triggers/table, composite foreign
    keys, NOT NULL/CHECK/PK are all refused without repair, while a genuinely
    valid idempotent reopen stays a no-write ``already_applied``.
  * C03-R3: reopen re-validates the complete expected destination schema,
    immutable history/audit triggers, anti-reparenting, integrity and foreign
    keys inside one coherent snapshot; malformed marker metadata is refused.

Classification: PROPOSED_BOUNDED_CANDIDATE / NOT_PRODUCTION_MIGRATION.
"""
from __future__ import annotations

import sqlite3
import threading

import pytest

from scripts.parallel.p5_storage_auth import cp03_conservation as cons
from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_interface as iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp03_subjects as subj


def _open(path):
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=5000')
    return conn


def _state_digest(conn) -> str:
    tables = dg.table_names(conn)
    return dg.logical_state(conn, tables=tables)['digest']


def _objects(conn):
    return sorted(tuple(r) for r in conn.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master WHERE sql IS NOT NULL"))


def _runtime_state(conn) -> dict:
    return {'digest': _state_digest(conn), 'objects': _objects(conn),
            'user_version': dg.user_version(conn),
            'candidate_objects': mig.candidate_objects(conn)}


# --------------------------------------------------------------------------- #
# C03-R1 - conservation is a mandatory PRE-COMMIT gate
# --------------------------------------------------------------------------- #


def test_cp03dc_r1_normal_migration_attests_precommit_gate():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            record = mig.migrate(conn)
            assert record['outcome'] == 'migrated'
            assert record['wrote'] is True
            assert record['conservation']['passed'] is True
            assert record['conservation']['problems'] == []
            assert record['conservation_gate'] == 'pre_commit_enforced'
            assert record['destination_validation'] is not None
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r1_injected_conservation_failure_rolls_back_completely(monkeypatch):
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            before = _runtime_state(conn)

            def _failed(*args, **kwargs):
                return {'passed': False,
                        'problems': ['INDEPENDENT_INJECTED_CONSERVATION_FAILURE']}

            monkeypatch.setattr(cons, 'verify_migration', _failed)
            with pytest.raises(iface.ConservationError,
                               match='INDEPENDENT_INJECTED_CONSERVATION_FAILURE'):
                mig.migrate(conn)
            assert conn.in_transaction is False
            after = _runtime_state(conn)
            assert after == before
            assert after['candidate_objects'] == {
                'table': [], 'index': [], 'trigger': [], 'view': []}
            # No residual marker, no advanced schema, no partial domain state.
            assert conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name LIKE 'c03_%'"
            ).fetchone()[0] == 0
            assert dg.integrity_report(conn)['ok'] is True
            assert dg.foreign_key_report(conn)['clean'] is True
            # A later invocation still migrates cleanly.
            monkeypatch.undo()
            record = mig.migrate(conn)
            assert record['outcome'] == 'migrated'
            assert record['conservation']['passed'] is True
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r1_verifier_exception_rolls_back_and_propagates(monkeypatch):
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            before = _runtime_state(conn)

            def _boom(*args, **kwargs):
                raise RuntimeError('verifier_explosion_probe')

            monkeypatch.setattr(cons, 'verify_migration', _boom)
            with pytest.raises(RuntimeError, match='verifier_explosion_probe'):
                mig.migrate(conn)
            assert conn.in_transaction is False
            assert _runtime_state(conn) == before
            assert not any(mig.candidate_objects(conn).values())
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r1_real_domain_mutation_by_disposable_mutant_rolls_back(monkeypatch):
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            original_value = conn.execute(
                "SELECT value FROM c02_record WHERE record_id='rec-1'").fetchone()[0]
            before = _runtime_state(conn)
            real_applier = mig._APPLIERS[iface.PLAN_CP02_FIXTURE]

            def _mutating_applier(conn_, source, applied_at_utc, fail_at):
                result = real_applier(conn_, source, applied_at_utc, fail_at)
                conn_.execute(
                    "UPDATE c02_record SET value = value || '-MUTATED' "
                    "WHERE record_id='rec-1'")
                return result

            monkeypatch.setitem(mig._APPLIERS, iface.PLAN_CP02_FIXTURE,
                                _mutating_applier)
            with pytest.raises(iface.ConservationError,
                               match='changed across migration'):
                mig.migrate(conn)
            assert conn.in_transaction is False
            assert _runtime_state(conn) == before
            assert conn.execute(
                "SELECT value FROM c02_record WHERE record_id='rec-1'"
            ).fetchone()[0] == original_value
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r1_conservation_bypass_is_refused_and_writes_nothing():
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        conn = _open(subject['db_path'])
        try:
            before = _runtime_state(conn)
            for value in (False, None, 0):
                with pytest.raises(iface.SchemaShapeError,
                                   match='mandatory pre-commit gate'):
                    mig.migrate(conn, verify_conservation=value)
            assert _runtime_state(conn) == before
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r1_verifier_receives_exact_intended_timestamp(monkeypatch):
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            seen = {}
            real = cons.verify_migration

            def _spy(before, after, *, source, plan_result, applied_at_utc=None):
                seen['applied_at_utc'] = applied_at_utc
                seen['in_transaction'] = conn.in_transaction
                return real(before, after, source=source,
                            plan_result=plan_result,
                            applied_at_utc=applied_at_utc)

            monkeypatch.setattr(cons, 'verify_migration', _spy)
            intended = '2026-12-14T12:34:56Z'
            record = mig.migrate(conn, applied_at_utc=intended)
            assert seen['applied_at_utc'] == intended
            assert seen['in_transaction'] is True
            assert record['conservation']['passed'] is True
            assert conn.execute(
                'SELECT applied_at_utc FROM c03_schema_meta').fetchone()[0] == intended
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r1_no_competing_writer_can_alter_snapshot_before_commit(monkeypatch):
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            probe = {'in_transaction': None, 'second_writer_blocked': None,
                     'verified_before_commit': None}
            real = cons.verify_migration

            def _spy(before, after, *, source, plan_result, applied_at_utc=None):
                probe['in_transaction'] = conn.in_transaction
                second = sqlite3.connect(str(path), isolation_level=None,
                                         timeout=0.05)
                try:
                    second.execute('PRAGMA busy_timeout=1')
                    try:
                        second.execute('BEGIN IMMEDIATE')
                        probe['second_writer_blocked'] = False
                        second.execute('ROLLBACK')
                    except sqlite3.OperationalError as exc:
                        probe['second_writer_blocked'] = 'locked' in str(exc)
                finally:
                    second.close()
                result = real(before, after, source=source,
                              plan_result=plan_result,
                              applied_at_utc=applied_at_utc)
                probe['verified_before_commit'] = conn.in_transaction
                return result

            monkeypatch.setattr(cons, 'verify_migration', _spy)
            record = mig.migrate(conn)
            assert record['outcome'] == 'migrated'
            assert probe['in_transaction'] is True
            assert probe['verified_before_commit'] is True
            assert probe['second_writer_blocked'] is True
            # After COMMIT a competing writer is admitted again.
            writer = _open(path)
            try:
                writer.execute('BEGIN IMMEDIATE')
                writer.execute(
                    "INSERT INTO c02_record (record_uid, record_id, tenant_id, "
                    "farm_id, plot_id, crop_session_id, kind, value, status, "
                    "created_tick, updated_tick) VALUES "
                    "('ruid-cp03-post','rec-cp03-post','p5-ta','f1','p1','c1',"
                    "'soil','0.5','active',60,60)")
                writer.execute('COMMIT')
            finally:
                writer.close()
            assert conn.execute(
                "SELECT COUNT(*) FROM c02_record WHERE record_id='rec-cp03-post'"
            ).fetchone()[0] == 1
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# C03-R2 - exact structural destination validation (never name-only)
# --------------------------------------------------------------------------- #


def _tampered_reopen(family, options, statements, *, expect_exception):
    subject = subj.build_subject(family, **options)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            for sql in statements:
                conn.execute(sql)
            with pytest.raises(expect_exception):
                mig.migrate(conn)
            # Refusal never repairs: the tampering is still present.
            return _runtime_state(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r2_same_name_non_unique_index_refused():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            conn.execute('DROP INDEX c03_c02_membership_active_level')
            conn.execute(
                'CREATE INDEX c03_c02_membership_active_level '
                'ON c02_membership(user_id)')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
            # Still weakened - no silent repair.
            listing = {r[1]: r for r in conn.execute(
                'PRAGMA index_list(c02_membership)').fetchall()}
            assert listing['c03_c02_membership_active_level'][2] == 0
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r2_same_name_wrong_columns_refused():
    _tampered_reopen(
        iface.SCHEMA_CP02_FIXTURE, {},
        ['DROP INDEX c03_c02_membership_active_level',
         'CREATE UNIQUE INDEX c03_c02_membership_active_level '
         'ON c02_membership (membership_id, user_id)'],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r2_same_name_missing_partial_predicate_refused():
    _tampered_reopen(
        iface.SCHEMA_CP02_FIXTURE, {},
        ['DROP INDEX c03_c02_membership_active_level',
         "CREATE UNIQUE INDEX c03_c02_membership_active_level ON c02_membership "
         "(user_id, tenant_id, farm_id, plot_id, COALESCE(crop_session_id,''))"],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r2_same_name_device_grant_non_unique_refused():
    _tampered_reopen(
        iface.SCHEMA_CP02_FIXTURE, {},
        ['DROP INDEX c03_c02_device_grant_active',
         'CREATE INDEX c03_c02_device_grant_active ON c02_device_grant '
         "(user_id, tenant_id, farm_id, plot_id, device_id) WHERE status='active'"],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r2_same_name_candidate_view_weakened_refused():
    _tampered_reopen(
        iface.SCHEMA_F02_IOT, {},
        ['DROP VIEW c03_iot_plot_scope',
         'CREATE VIEW c03_iot_plot_scope AS SELECT mode, environment, tenant_id '
         'FROM iot_plot'],
        expect_exception=iface.SchemaShapeError)
    _tampered_reopen(
        iface.SCHEMA_F03_LEDGER, {},
        ['DROP VIEW c03_f03_ledger_scope',
         'CREATE VIEW c03_f03_ledger_scope AS SELECT mode, environment, tenant_id '
         'FROM f03_command_ledger'],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r2_marker_trigger_same_name_noop_body_refused():
    _tampered_reopen(
        iface.SCHEMA_F02_IOT, {},
        ['DROP TRIGGER c03_meta_no_update',
         'CREATE TRIGGER c03_meta_no_update BEFORE UPDATE ON c03_schema_meta '
         'BEGIN SELECT 1; END'],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r2_marker_table_weakened_check_refused():
    # Rebuild the marker table without the immutability CHECK constraints,
    # preserving the exact table NAME so name-only validation would pass.
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            row = conn.execute(
                'SELECT component, version, plan, source_family, source_version, '
                'applied_at_utc FROM c03_schema_meta').fetchone()
            conn.execute('DROP TRIGGER c03_meta_no_update')
            conn.execute('DROP TRIGGER c03_meta_no_delete')
            conn.execute('DROP TABLE c03_schema_meta')
            conn.execute(
                'CREATE TABLE c03_schema_meta (component TEXT, version INTEGER, '
                'plan TEXT, source_family TEXT, source_version TEXT, '
                'applied_at_utc TEXT, PRIMARY KEY (component))')
            conn.execute(
                'INSERT INTO c03_schema_meta VALUES (?,?,?,?,?,?)', tuple(row))
            for trigger in mig.META_TRIGGERS:
                conn.execute(trigger)
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r2_valid_idempotent_reopen_stays_no_write():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            before = _runtime_state(conn)
            changes_before = conn.total_changes
            second = mig.migrate(conn)
            assert second['outcome'] == 'already_applied'
            assert second['wrote'] is False
            assert second['destination_validation'] is not None
            assert _runtime_state(conn) == before
            assert conn.total_changes == changes_before
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# C03-R3 - source history protections re-validated on reopen
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize('trigger', [
    'c02_record_history_no_update',
    'c02_record_history_no_delete',
    'c02_auth_audit_no_update',
    'c02_auth_audit_no_delete',
    'c02_record_no_reparent',
    'c02_record_uid_immutable',
])
def test_cp03dc_r3_cp02_protected_trigger_drop_refused_on_reopen(trigger):
    _tampered_reopen(
        iface.SCHEMA_CP02_FIXTURE, {},
        [f'DROP TRIGGER {trigger}'],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r3_cp02_history_index_drop_refused_on_reopen():
    _tampered_reopen(
        iface.SCHEMA_CP02_FIXTURE, {},
        ['DROP INDEX c02_record_history_uid_idx'],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r3_cp02_same_name_weakened_history_trigger_refused():
    _tampered_reopen(
        iface.SCHEMA_CP02_FIXTURE, {},
        ['DROP TRIGGER c02_record_history_no_update',
         'CREATE TRIGGER c02_record_history_no_update BEFORE UPDATE '
         'ON c02_record_history BEGIN SELECT 1; END'],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r3_greenhouse_legacy_missing_mandatory_index_refused():
    _tampered_reopen(
        iface.SCHEMA_GREENHOUSE_STORE,
        {'which': 'moving', 'legacy_light': True},
        ['DROP INDEX idx_vent_ops_resource'],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r3_greenhouse_current_trigger_body_weakened_refused():
    subject = subj.build_subject(iface.SCHEMA_GREENHOUSE_STORE, which='moving',
                                 legacy_light=True)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            mig.migrate(conn)
        finally:
            conn.close()
        from services.persistence import GreenhouseStore
        GreenhouseStore(path)  # accepted reopen to the full current shape
        conn = _open(path)
        try:
            conn.execute('DROP TRIGGER pump_stop_command_bindings_no_update')
            conn.execute(
                'CREATE TRIGGER pump_stop_command_bindings_no_update '
                'BEFORE UPDATE ON pump_stop_command_bindings '
                'BEGIN SELECT 1; END')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r3_f02_embedded_greenhouse_trigger_drop_refused():
    _tampered_reopen(
        iface.SCHEMA_F02_IOT, {},
        ['DROP TRIGGER pump_stop_command_bindings_no_update'],
        expect_exception=iface.SchemaShapeError)


def test_cp03dc_r3_f03_source_trigger_drop_refused_with_cause():
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            conn.execute('DROP TRIGGER f03_command_ledger_no_delete')
            with pytest.raises(iface.SchemaShapeError) as excinfo:
                mig.migrate(conn)
            from iot.f03_contracts import F03SchemaError
            assert isinstance(excinfo.value.__cause__, F03SchemaError)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r3_malformed_marker_metadata_refused():
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            # Rewrite the marker applied_at_utc to a malformed value while
            # keeping the exact trigger DDL (so only metadata is malformed).
            conn.execute('DROP TRIGGER c03_meta_no_update')
            conn.execute(
                "UPDATE c03_schema_meta SET applied_at_utc='not-a-utc'")
            conn.execute(mig.META_TRIGGERS[0])
            with pytest.raises(iface.PartialCandidateStateError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r3_reopen_integrity_and_fk_checked():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            # Dangling FK bypassing enforcement: integrity check on reopen
            # must refuse (the accepted F02 validator refuses FK violations).
            conn.execute('PRAGMA foreign_keys=OFF')
            conn.execute(
                "INSERT INTO iot_channel (mode,environment,node_id,channel_id,"
                "created_at_utc) VALUES ('simulation','sim','ghost-node',"
                "'ch-ghost','2026-12-14T00:00:00Z')")
            conn.execute('PRAGMA foreign_keys=ON')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_r3_describe_reports_complete_destination_after_reopen():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            description = mig.describe(conn)
            assert description['migration_needed'] is False
            assert description['candidate_state']['state'] == 'complete'
            assert description['source_validation']['destination_objects_compared'] == 28
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)
