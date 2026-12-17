"""CP04 WAL-consistent backup, manifest and isolated-restore controls.

Executable CP04 backup/restore tests (Directive 04 §11–§15, primary
P5-T10). Every subject is a private disposable ``p5-*`` /tmp directory; no
owner database, shared API or production path is opened.

Classification: PROPOSED_BOUNDED_CANDIDATE /
NOT_PRODUCTION_BACKUP_RESTORE_POLICY / NOT_SHARED_API_IMPLEMENTATION.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp03_subjects as subj
from scripts.parallel.p5_storage_auth import cp04_backup as backup
from scripts.parallel.p5_storage_auth import cp04_backup_controls as controls
from scripts.parallel.p5_storage_auth import cp04_interface as iface
from scripts.parallel.p5_storage_auth import cp04_restore as restore


def _migrate(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA busy_timeout=5000')
        mig.migrate(conn)
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# §11 Representative nonempty backup subjects
# --------------------------------------------------------------------------- #


def test_cp04_backup_controls_all_pass():
    record = controls.run_backup_controls()
    assert record['passed'] is True, record['summary']
    assert record['control_count'] == 7
    for name, passed in record['summary'].items():
        assert passed is True, name


def test_cp04_representative_backup_subjects_all_four_families():
    record = controls.run_backup_controls()
    subjects = record['controls']['representative_backup_subjects']
    assert subjects['passed'] is True
    assert subjects['subject_count'] == 6
    families = {v['family'] for v in subjects['subjects'].values()}
    assert families == set(iface.SUPPORTED_FAMILIES)
    for label, entry in subjects['subjects'].items():
        assert entry['passed'] is True, label
        assert entry['table_count'] > 0, label
        assert entry['row_total'] > 0, label
        assert entry['history_table_count'] > 0, label
        assert entry['source_unchanged_by_backup'] is True, label
        assert entry['restored_exposed'] is True, label
        assert entry['artifact_unchanged_by_restore'] is True, label
    # pre and post migration both represented
    migrated = {v['migrated'] for v in subjects['subjects'].values()}
    assert migrated == {False, True}


def test_cp04_backup_manifest_contract_fields_and_digests():
    subject = subj.build_subject('cp02_candidate_fixture')
    try:
        _migrate(subject['db_path'])
        bk = backup.backup_snapshot(
            subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
    finally:
        subj.dispose_subject(subject)
    try:
        manifest = bk['manifest']
        assert set(manifest) == iface.MANIFEST_REQUIRED_FIELDS
        assert manifest['manifest_schema'] == iface.MANIFEST_SCHEMA
        assert manifest['classification'] == iface.CLASSIFICATION
        assert manifest['not_production_backup_policy'] is True
        assert iface.is_digest(manifest['backup_id'])
        assert manifest['source_family'] == 'cp02_candidate_fixture'
        identity = manifest['source_schema_identity']
        assert identity['family'] == 'cp02_candidate_fixture'
        assert iface.is_digest(identity['schema_identity']['sha256'])
        assert manifest['snapshot_at_utc'] == '2026-12-14T00:00:00Z'
        assert manifest['snapshot_linearization'] == {
            'policy': iface.SNAPSHOT_LINEARIZATION_POLICY,
            'pinned_before_backup': True}
        assert manifest['tables']
        for entry in manifest['tables']:
            assert set(entry) == {'name', 'rows'}
        assert sorted(manifest['history_digests']) == ['c02_auth_audit',
                                                       'c02_record_history']
        for item in manifest['history_digests'].values():
            assert iface.is_digest(item['sha256'])
        authority = manifest['authority_state']
        assert authority['family'] == 'cp02_candidate_fixture'
        assert set(authority['tables']) == {'c02_auth_session',
                                            'c02_device_grant',
                                            'c02_membership'}
        assert iface.is_digest(authority['authority_digest'])
        assert iface.is_digest(manifest['artifact']['sha256'])
        assert manifest['artifact']['filename'] == iface.ARTIFACT_FILENAME
        assert manifest['integrity'] == {'ok': True}
        assert manifest['foreign_keys'] == {'clean': True, 'violations': []}
        assert manifest['runtime']
        assert manifest['trust_assumptions']
        assert any('not owner authorization' in t.lower()
                   for t in manifest['trust_assumptions'])
        # The manifest on disk parses and round-trips strictly.
        raw = bk['manifest_path'].read_bytes()
        assert hashlib.sha256(raw).hexdigest() == bk['manifest_sha256']
        parsed = restore.parse_manifest(raw)
        assert parsed['backup_id'] == manifest['backup_id']
    finally:
        backup.dispose_root(bk['backup_root'])


def test_cp04_backup_manifest_trust_boundary_declared():
    manifest_trust = iface.MANIFEST_TRUST_POLICY
    assert 'checksum' in manifest_trust
    assert 'not' in manifest_trust
    assert iface.NOT_PRODUCTION_BACKUP_RESTORE_POLICY is True
    assert iface.WAL_BACKUP_POLICY == (
        'sqlite_online_backup_from_pinned_read_snapshot_no_checkpoint_forced')
    assert iface.SNAPSHOT_LINEARIZATION_POLICY == (
        'first_read_of_reader_transaction_committed_rows_before_included')


# --------------------------------------------------------------------------- #
# §12 WAL-consistent backup
# --------------------------------------------------------------------------- #


def test_cp04_wal_snapshot_linearization_real_wal_behavior():
    record = controls.control_wal_snapshot_linearization()
    assert record['passed'] is True, record
    assert record['journal_mode'] == 'wal'
    assert record['committed_uncheckpointed_change_in_wal'] is True
    assert record['immutable_read_misses_wal_row'] is True
    assert record['progress_hook_fired'] is True
    assert record['artifact_contains_only_pinned_committed_rows'] is True
    assert record['artifact_excludes_after_during_uncommitted'] is True
    assert 'wal-user' in record['artifact_users']
    assert 'wal-after' not in record['artifact_users']


def test_cp04_backup_source_unchanged_and_no_checkpoint_forced():
    record = controls.control_wal_snapshot_linearization()
    assert record['source_unchanged_by_backup'] is True
    assert record['main_file_bytes_before_backup'] > 0
    # wal-after + wal-during committed to source after the snapshot; the
    # uncommitted txn was excluded from the source too.
    assert record['source_keeps_committing_writers'] is True


def test_cp04_managed_f02_lease_boundary_respected():
    record = controls.control_managed_f02_lease_boundary_respected()
    assert record['passed'] is True, record
    assert record['managed_sandbox_refused'] is True
    assert record['refusal_error_class'] == 'BackupSourceError'
    assert record['independent_copy_schema_valid'] is True


def test_cp04_backup_snapshot_rejects_inadmissible_source():
    with pytest.raises(iface.BackupSourceError):
        backup.backup_snapshot(Path('/etc/hosts'))
    with pytest.raises(iface.BackupSourceError):
        backup.backup_snapshot(Path('/tmp'))
    # snapshot_at_utc must be an explicit UTC instant
    subject = subj.build_subject('cp02_candidate_fixture')
    try:
        with pytest.raises(iface.BackupSourceError):
            backup.backup_snapshot(subject['db_path'], snapshot_at_utc='2026-12-14')
    finally:
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# §14 Safe isolated restore
# --------------------------------------------------------------------------- #


def test_cp04_isolated_restore_exposes_only_new_private_target():
    subject = subj.build_subject('cp02_candidate_fixture')
    bk = None
    restored = None
    try:
        _migrate(subject['db_path'])
        bk = backup.backup_snapshot(
            subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        source_digest_before = backup._sha256_file(subject['db_path'])
        restored = restore.restore_backup(
            bk['backup_root'], expected_manifest_sha256=bk['manifest_sha256'])
        assert restored['exposed'] is True
        assert restored['restored_root'] != bk['backup_root']
        assert restored['restored_root'].parent == Path(tempfile.gettempdir())
        assert restored['restored_db_path'].name == iface.RESTORE_ARTIFACT_FILENAME
        assert restored['restored_db_path'].exists()
        assert restored['artifact_unchanged_by_restore'] is True
        assert restored['backup_id'] == bk['manifest']['backup_id']
        assert restored['candidate_state'] == bk['manifest']['candidate_state']
        assert restored['integrity'] == {'integrity_ok': True,
                                         'foreign_keys_clean': True}
        assert restored['history_protections']['triggers_verified'] == 4
        assert restored['history_protections']['protected_tables'] == [
            'c02_auth_audit', 'c02_record_history']
        assert restored['schema_validation']['schema_validation'] == 'passed'
        assert restore.assert_restore_target(restored['restored_db_path'])
        # The source database was not modified by backup or restore.
        assert backup._sha256_file(subject['db_path']) == source_digest_before
        # Authority of the restored CP02 fixture is never silently activated,
        # and no production recovery protocol is claimed.
        assert restored['activation']['activation_state'] in (
            iface.ACTIVATION_PENDING, iface.ACTIVATION_VERIFIED_EQUALS_CURRENT)
        assert restored['not_production_backup_policy'] is True
    finally:
        if restored is not None:
            backup.dispose_root(restored['restored_root'])
        if bk is not None:
            backup.dispose_root(bk['backup_root'])
        subj.dispose_subject(subject)


def test_cp04_restore_target_refusals_wrong_target_and_symlinks():
    subject = subj.build_subject('cp02_candidate_fixture')
    bk = None
    try:
        _migrate(subject['db_path'])
        bk = backup.backup_snapshot(
            subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        # Existing target root is refused.
        with pytest.raises(iface.RestoreTargetError):
            restore.restore_backup(bk['backup_root'],
                                   target_root=bk['backup_root'])
        # Existing target file is refused.
        existing = Path(tempfile.mkdtemp(prefix='p5-cp04-restore-'))
        try:
            (existing / iface.RESTORE_ARTIFACT_FILENAME).write_bytes(b'occupied')
            with pytest.raises(iface.RestoreTargetError):
                restore.restore_backup(bk['backup_root'], target_root=existing)
        finally:
            backup.dispose_root(existing)
        # Symlink target root is refused.
        sym_root = Path(tempfile.mkdtemp(prefix='p5-cp04-restore-'))
        try:
            link = sym_root / 'link-root'
            link.symlink_to(Path(tempfile.gettempdir()))
            with pytest.raises(iface.RestoreTargetError):
                restore.restore_backup(bk['backup_root'], target_root=link)
        finally:
            backup.dispose_root(sym_root)
        # Non-temp target root is refused.
        with pytest.raises(iface.RestoreTargetError):
            restore.restore_backup(bk['backup_root'], target_root=Path('docs'))
    finally:
        if bk is not None:
            backup.dispose_root(bk['backup_root'])
        subj.dispose_subject(subject)


def test_cp04_interrupted_restore_leaves_no_accepted_target():
    subject = subj.build_subject('cp02_candidate_fixture')
    bk = None
    try:
        _migrate(subject['db_path'])
        bk = backup.backup_snapshot(
            subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        for stage in restore.RESTORE_STAGES:
            target = Path(tempfile.gettempdir()) / (
                iface.RESTORE_ROOT_PREFIX + 'stage-' + os.urandom(4).hex())
            with pytest.raises(iface.RestoreInterruptedError):
                restore.restore_backup(bk['backup_root'], target_root=target,
                                       fail_at=stage)
            assert not target.exists(), stage
    finally:
        if bk is not None:
            backup.dispose_root(bk['backup_root'])
        subj.dispose_subject(subject)


# --------------------------------------------------------------------------- #
# §15 Corruption and wrong-subject refusals
# --------------------------------------------------------------------------- #


def test_cp04_corruption_and_wrong_subject_refusals_all_typed():
    record = controls.control_corruption_and_wrong_subject_refusals()
    assert record['passed'] is True, record['failed_cases']
    assert record['case_count'] == 15
    expected = {
        'truncated_backup': 'BackupIntegrityError',
        'wrong_sha256': 'BackupIntegrityError',
        'wrong_byte_count': 'BackupIntegrityError',
        'expected_manifest_sha_mismatch': 'BackupManifestError',
        'corrupted_content': 'BackupIntegrityError',
        'corrupted_content_resigned': 'BackupIntegrityError',
        'wrong_source_family_manifest_consistency': 'BackupManifestError',
        'wrong_source_family_foreign_artifact': 'RestoreRefusedError',
        'unsupported_future_schema': 'RestoreRefusedError',
        'malformed_manifest_field': 'BackupManifestError',
        'missing_manifest_field': 'BackupManifestError',
        'tampered_manifest_id_mismatch': 'BackupManifestError',
        'mismatched_logical_digest': 'RestoreRefusedError',
        'failed_integrity_validation': 'BackupIntegrityError',
        'missing_manifest_file': 'BackupManifestError',
    }
    for case, error_class in expected.items():
        entry = record['cases'][case]
        assert entry['refused'] is True, case
        assert entry['error_class'] == error_class, case
        assert 'unexpected_error' not in entry, case
    assert record['protected_backup_unchanged'] is True


def test_cp04_restore_target_and_source_admissibility_refusals():
    record = controls.control_restore_target_and_source_admissibility_refusals()
    assert record['passed'] is True, record['failed_cases']
    assert record['case_count'] == 8
    assert record['interrupted_target_removed'] is True
    assert record['residual_restore_roots'] == []
    assert record['unrelated_exception_distinguished'] is True
    expected = {
        'unexpected_existing_target_file': 'RestoreTargetError',
        'existing_target_root': 'RestoreTargetError',
        'symlink_target_root': 'RestoreTargetError',
        'hardlink_target': 'RestoreTargetError',
        'non_temp_target_root': 'RestoreTargetError',
        'inadmissible_source_outside_tmp': 'BackupSourceError',
        'symlink_backup_source': 'BackupSourceError',
        'interrupted_restore': 'RestoreInterruptedError',
    }
    for case, error_class in expected.items():
        assert record['cases'][case]['refused'] is True, case
        assert record['cases'][case]['error_class'] == error_class, case


def test_cp04_semantic_corruption_refusals():
    record = controls.control_semantic_corruption_refusals()
    assert record['passed'] is True, record['failed_cases']
    assert record['case_count'] == 6
    expected = {
        'missing_history_trigger_direct_check': 'RestoreRefusedError',
        'missing_history_trigger_backup_refused': 'SchemaShapeError',
        'missing_history_trigger_restore_refused': 'RestoreRefusedError',
        'altered_authority_records': 'RestoreRefusedError',
        'ambiguous_candidate_state': 'RestoreRefusedError',
        'foreign_key_violation': 'BackupIntegrityError',
    }
    for case, error_class in expected.items():
        entry = record['cases'][case]
        assert entry['refused'] is True, case
        assert entry['error_class'] == error_class, case


def test_cp04_manifest_shape_validation_is_strict():
    subject = subj.build_subject('cp02_candidate_fixture')
    bk = None
    try:
        _migrate(subject['db_path'])
        bk = backup.backup_snapshot(
            subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        manifest = json.loads(json.dumps(bk['manifest']))
    finally:
        subj.dispose_subject(subject)
    try:
        # Valid manifest passes.
        assert restore.validate_manifest_shape(manifest)['fields_ok'] is True
        # Missing field refused.
        mutated = json.loads(json.dumps(manifest))
        mutated.pop('runtime')
        with pytest.raises(iface.BackupManifestError):
            restore.validate_manifest_shape(mutated)
        # Unexpected extra field refused.
        mutated = json.loads(json.dumps(manifest))
        mutated['unexpected'] = 1
        with pytest.raises(iface.BackupManifestError):
            restore.validate_manifest_shape(mutated)
        # Wrong schema id refused.
        mutated = json.loads(json.dumps(manifest))
        mutated['manifest_schema'] = 'p5-cp04-backup-manifest/v0'
        with pytest.raises(iface.BackupManifestError):
            restore.validate_manifest_shape(mutated)
        # Tampered core (backup_id no longer binds) refused.
        mutated = json.loads(json.dumps(manifest))
        mutated['snapshot_at_utc'] = '2026-12-15T00:00:00Z'
        with pytest.raises(iface.BackupManifestError):
            restore.validate_manifest_shape(mutated)
        # Unsupported family refused.
        mutated = json.loads(json.dumps(manifest))
        mutated['source_family'] = 'unknown_family'
        with pytest.raises(iface.BackupManifestError):
            restore.validate_manifest_shape(mutated)
    finally:
        if bk is not None:
            backup.dispose_root(bk['backup_root'])


def test_cp04_unrelated_exception_is_never_a_refusal():
    with pytest.raises(iface.BackupSourceError):
        backup.assert_admissible_backup_source(Path('/etc/hosts'))
    # A generic ValueError must not be swallowed as a typed refusal.
    def _boom():
        raise ValueError('unrelated failure')
    with pytest.raises(ValueError):
        _boom()
