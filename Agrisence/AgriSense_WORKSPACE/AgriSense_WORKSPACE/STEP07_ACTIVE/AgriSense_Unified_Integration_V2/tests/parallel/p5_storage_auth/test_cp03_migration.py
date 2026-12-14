"""P5 CP03 migration, conservation and idempotence tests (bounded synthetic).

Every test builds disposable 0700 ``p5-cp03-*`` subjects in the OS temp
directory. No production database, no shared API route and no owner database
is ever opened. Classification: PROPOSED_BOUNDED_CANDIDATE /
NOT_PRODUCTION_MIGRATION / NOT_LANE_ACCEPTANCE.
"""
from __future__ import annotations

import sqlite3

import pytest

from scripts.parallel.p5_storage_auth import cp03_cases as cases
from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_interface as iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp03_subjects as subj


def _open(path):
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=5000')
    return conn


# --------------------------------------------------------------------------- #
# Family-level migration cases (all four source families)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize('family', cases.ALL_FAMILIES)
def test_cp03_family_migration_conserves_and_is_idempotent(family):
    record = cases.run_family_case(family)
    assert record['passed'] is True, record
    assert record['outcome'] == 'migrated'
    assert record['wrote'] is True
    assert record['conservation_problems'] == []
    assert record['second_run']['outcome'] == 'already_applied'
    assert record['second_run']['wrote'] is False
    assert record['second_run']['destination_validated'] is True
    assert record['describe_after']['migration_needed'] is False
    assert record['post_foreign_keys_clean'] is True
    assert record['post_integrity_ok'] is True
    assert record['describe_after']['candidate_state']['state'] == 'complete'


def test_cp03_greenhouse_reopen_and_legacy_reconciliation():
    record = cases.run_family_case(iface.SCHEMA_GREENHOUSE_STORE)
    assert record['reopen_ok'] is True
    assert record['version_after'] == iface.GREENHOUSE_VENT_SCHEMA_VERSION
    assert record['plan_result']['reconciliation_seeded'] == 1
    assert record['plan_result']['light_migrated'] is True
    # greenhouse writes no candidate objects; its marker is PRAGMA user_version.
    assert record['candidate_objects'] == {
        'table': [], 'index': [], 'trigger': [], 'view': []}
    assert record['marker_rows'] == []


@pytest.mark.parametrize('family,expected_source_version', [
    (iface.SCHEMA_F02_IOT, iface.F02_REQUIRED_USER_VERSION),
    (iface.SCHEMA_F03_LEDGER, 0),
    (iface.SCHEMA_CP02_FIXTURE, 0),
])
def test_cp03_marker_families_write_candidate_marker_and_leave_source_version(
        family, expected_source_version):
    record = cases.run_family_case(family)
    assert len(record['marker_rows']) == 1
    row = record['marker_rows'][0]
    assert row[0] == iface.CANDIDATE_COMPONENT
    assert row[1] == iface.CANDIDATE_VERSION
    assert row[2] == record['source']['plan']
    assert row[3] == family
    # The SOURCE-owned pragma keeps its own contract value (F02 contract = 2);
    # the migration does not overwrite or re-purpose it as a candidate version.
    assert record['source']['user_version'] == expected_source_version
    assert record['version_after'] == expected_source_version
    objects = record['candidate_objects']
    assert 'c03_schema_meta' in objects['table']
    assert all(name.startswith('c03_') for name in objects['view'])
    assert all(name.startswith('c03_') for name in objects['index'])
    assert sorted(objects['trigger']) == sorted(mig.META_TRIGGER_NAMES)


# --------------------------------------------------------------------------- #
# Rollback across every named fault point (byte-identical pre-state)
# --------------------------------------------------------------------------- #


def _fault_cases():
    return (
        (iface.SCHEMA_GREENHOUSE_STORE, {'which': 'moving', 'legacy_light': True}),
        (iface.SCHEMA_F02_IOT, {}),
        (iface.SCHEMA_F03_LEDGER, {}),
        (iface.SCHEMA_CP02_FIXTURE, {}),
    )


@pytest.mark.parametrize('family,options', _fault_cases())
def test_cp03_every_fault_point_rolls_back_to_pre_state(family, options):
    subject = subj.build_subject(family, **options)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            source = mig.identify_source(conn)
            plan = source['plan']
            before = mig.snapshot_state(conn)
        finally:
            conn.close()
        assert plan in mig.FAULT_POINTS
        assert len(mig.FAULT_POINTS[plan]) >= 3
        for fault in mig.FAULT_POINTS[plan]:
            conn = _open(path)
            try:
                with pytest.raises(iface.FaultInjectedError):
                    mig.migrate(conn, fail_at=fault)
                assert conn.in_transaction is False
                assert mig.describe(conn)['migration_needed'] is True
                assert mig.snapshot_state(conn) == before
            finally:
                conn.close()
        # After every fault the subject still migrates cleanly once.
        conn = _open(path)
        try:
            record = mig.migrate(conn)
            assert record['outcome'] == 'migrated'
            assert record['conservation']['passed'] is True
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_unknown_fault_point_is_refused_and_writes_nothing():
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        conn = _open(subject['db_path'])
        try:
            before = mig.snapshot_state(conn)
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn, fail_at='not_a_real_fault_point')
            assert mig.snapshot_state(conn) == before
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# Classification, refusals and version handling
# --------------------------------------------------------------------------- #


def test_cp03_unknown_schema_is_refused_without_inventing_a_migration():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = sqlite3.connect(':memory:', isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('CREATE TABLE unrelated (id INTEGER PRIMARY KEY)')
            with pytest.raises(iface.UnknownSchemaError):
                mig.identify_source(conn)
            with pytest.raises(iface.UnknownSchemaError):
                mig.migrate(conn)
            assert conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name LIKE 'c03_%'"
            ).fetchone()[0] == 0
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_future_greenhouse_version_is_refused_and_untouched():
    subject = subj.build_subject(iface.SCHEMA_GREENHOUSE_STORE, which='moving',
                                 legacy_light=True)
    try:
        conn = _open(subject['db_path'])
        try:
            conn.execute('PRAGMA user_version=3')
        finally:
            conn.close()
        conn = _open(subject['db_path'])
        try:
            with pytest.raises(iface.IncompatibleSchemaVersion):
                mig.identify_source(conn)
            with pytest.raises(iface.IncompatibleSchemaVersion):
                mig.migrate(conn)
            assert dg.user_version(conn) == 3
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_future_f03_ledger_version_is_refused():
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        conn = _open(subject['db_path'])
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('UPDATE f03_ledger_meta SET schema_version=10')
            conn.execute('COMMIT')
            with pytest.raises(iface.IncompatibleSchemaVersion):
                mig.identify_source(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_foreign_key_disabled_connection_is_refused():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = sqlite3.connect(str(subject['db_path']), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=OFF')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_row_factory_connection_is_refused():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = sqlite3.connect(str(subject['db_path']), isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_partial_candidate_state_is_refused_fail_closed():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            mig.migrate(conn)
            # Create a partial state: delete the marker table, leave a view.
            conn.execute('PRAGMA foreign_keys=OFF')
        finally:
            conn.close()
        # Simulate a partial candidate state by dropping the marker table.
        conn = _open(path)
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('DROP TRIGGER c03_meta_no_update')
            conn.execute('DROP TRIGGER c03_meta_no_delete')
            conn.execute('DROP TABLE c03_schema_meta')
            conn.execute('COMMIT')
        finally:
            conn.close()
        conn = _open(path)
        try:
            with pytest.raises(iface.PartialCandidateStateError):
                mig.candidate_state(conn, mig.identify_source(conn))
            with pytest.raises(iface.PartialCandidateStateError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_validate_source_rejects_shape_drift_before_writes():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            # Drop an accepted F02 index -> shape drift.
            conn.execute('DROP INDEX iot_node_tenant_lifecycle')
        finally:
            conn.close()
        conn = _open(path)
        try:
            with pytest.raises(iface.SchemaShapeError) as excinfo:
                mig.migrate(conn)
            # The declared F02 validator class is preserved as the cause; the
            # F02 validator itself is unchanged.
            from iot.f02_schema import SchemaError
            assert isinstance(excinfo.value.__cause__, (SchemaError,))
            assert not any(mig.candidate_objects(conn).values())
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_f02_supported_source_version_is_two_and_version_two_subject_migrates():
    # F02's governing contract fixes PRAGMA user_version=2 for the source; a
    # valid version-2 subject must migrate (not be refused as "future").
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            assert dg.user_version(conn) == iface.F02_REQUIRED_USER_VERSION == 2
            source = mig.identify_source(conn)
            assert source['family'] == iface.SCHEMA_F02_IOT
            assert source['user_version'] == iface.F02_REQUIRED_USER_VERSION
            record = mig.migrate(conn)
            assert record['outcome'] == 'migrated'
            assert dg.user_version(conn) == iface.F02_REQUIRED_USER_VERSION
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_f02_wrong_user_version_is_typed_incompatible_and_no_mutation():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            conn.execute('PRAGMA user_version=1')
        finally:
            conn.close()
        conn = _open(path)
        try:
            before = mig.snapshot_state(conn)
            with pytest.raises(iface.IncompatibleSchemaVersion):
                mig.migrate(conn)
            assert mig.snapshot_state(conn) == before
            assert dg.user_version(conn) == 1
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_f03_shape_drift_is_typed_schema_refusal_with_cause():
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        path = subject['db_path']
        conn = _open(path)
        try:
            # Extra c03-free view named f03_* is inside the accepted F03 object
            # namespace, so the accepted validator detects the drift.
            conn.execute('CREATE VIEW f03_shape_drift_probe AS SELECT 1 AS x')
        finally:
            conn.close()
        conn = _open(path)
        try:
            with pytest.raises(iface.SchemaShapeError) as excinfo:
                mig.migrate(conn)
            from iot.f03_contracts import F03SchemaError
            assert isinstance(excinfo.value.__cause__, F03SchemaError)
            assert not any(mig.candidate_objects(conn).values())
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_f02_validator_non_schema_exception_is_not_reclassified(monkeypatch):
    # A non-declared exception must NOT be translated into a schema refusal;
    # it propagates unchanged (guards against blanket Exception catching).
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            import iot.f02_schema as f02_schema

            def _boom(*args, **kwargs):
                raise RuntimeError('unrelated validator explosion')

            monkeypatch.setattr(f02_schema, 'validate_schema', _boom)
            with pytest.raises(RuntimeError, match='unrelated validator explosion'):
                mig.validate_f02_source(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_greenhouse_projection_and_marker_shape_are_exact():
    subject = subj.build_subject(iface.SCHEMA_GREENHOUSE_STORE, which='moving',
                                 legacy_light=True)
    try:
        conn = _open(subject['db_path'])
        try:
            before = mig.snapshot_state(conn)
            record = mig.migrate(conn)
            after = mig.snapshot_state(conn)
        finally:
            conn.close()
        conservation = record['conservation']
        assert conservation['passed'] is True
        transformed = conservation['transformed_tables']
        assert 'light_samples' in transformed
        assert transformed['light_samples']['kind'] == 'legacy_unscoped_to_scoped_rebuild'
        assert transformed['vent_legacy_reconciliation']['blocked_operation_ids'] == [
            'vent-op-fx-c3']
        # Protected greenhouse history tables are byte-identical.
        for table in ('irrigation_states', 'irrigation_events',
                      'vent_simulation_operations', 'vent_simulation_events',
                      'vent_simulation_states'):
            assert before['rows'][table] == after['rows'][table]
            assert table in conservation['unchanged_tables_verified_identical']
    finally:
        subj.dispose_subject(subject)


def test_cp03_default_applied_at_utc_is_explicit_and_deterministic():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            record = mig.migrate(conn)
            assert record['outcome'] == 'migrated'
            row = conn.execute(
                'SELECT applied_at_utc FROM c03_schema_meta').fetchone()
            assert row[0] == iface.DEFAULT_APPLIED_AT_UTC
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_applied_at_utc_must_be_explicit_utc():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            for bad in ('2026-12-14', '2026-12-14T00:00:00', 'not-a-time'):
                with pytest.raises(iface.SchemaShapeError):
                    mig.migrate(conn, applied_at_utc=bad)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)
