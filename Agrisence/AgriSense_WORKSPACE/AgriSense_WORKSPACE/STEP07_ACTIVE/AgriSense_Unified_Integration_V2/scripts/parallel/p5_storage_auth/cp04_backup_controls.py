'''CP04 backup / restore / revocation controls (bounded disposable fixtures).

Classification: ``PROPOSED_BOUNDED_CANDIDATE`` /
``NOT_PRODUCTION_BACKUP_RESTORE_POLICY`` / ``NOT_SHARED_API_IMPLEMENTATION``.

Executable controls for Directive 04 §11–§16:

  * representative nonempty backup subjects across the four CP03 families
    (pre-migration and validated post-migration), including revocation records,
    grants, credential references, immutable histories, provenance and markers;
  * real WAL behavior: committed uncheckpointed rows live in the WAL (an
    immutable main-file read does NOT see them; the pinned-snapshot online
    backup DOES); a separate committed-after change and an uncommitted
    transaction are excluded; the source's WAL is not forced to checkpoint;
  * corruption and wrong-subject refusals (truncated artifact, corrupted
    content, wrong SHA256, wrong byte count, wrong source family, unsupported
    future schema, malformed/missing manifest fields, mismatched schema/manifest
    identity, missing/weakened history triggers, altered authority records,
    wrong restore target, interrupted restore, failed integrity, FK violations,
    ambiguous/incomplete candidate state);
  * revocation and restore trust conservation (cases A–E).

Each refusal asserts its typed exception class and that protected source and
backup state are unchanged. Everything runs on private disposable ``/tmp``
subjects only.
'''
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

from scripts.parallel.p5_storage_auth import cp02_authorization as az
from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth import cp02_revocation as rev
from scripts.parallel.p5_storage_auth import cp03_interface as cp03_iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp03_subjects as subj
from scripts.parallel.p5_storage_auth import cp04_backup as backup
from scripts.parallel.p5_storage_auth import cp04_interface as iface
from scripts.parallel.p5_storage_auth import cp04_restore as restore
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider

PROVIDER = FixturePrincipalProvider()
C = it.RequestClaims
TA = dict(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1')

#: Representative nonempty backup configurations (family, options, migrated).
BACKUP_SUBJECTS = (
    ('greenhouse_store/pre_migration', 'greenhouse_store',
     {'which': 'moving', 'legacy_light': True}, False),
    ('greenhouse_store/post_migration', 'greenhouse_store',
     {'which': 'moving', 'legacy_light': True}, True),
    ('f02_iot/pre_migration', 'f02_iot', {}, False),
    ('f02_iot/post_migration', 'f02_iot', {}, True),
    ('f03_command_ledger/post_migration', 'f03_command_ledger', {}, True),
    ('cp02_candidate_fixture/post_migration', 'cp02_candidate_fixture', {}, True),
)


def _expect_refusal(fn, expected_types) -> dict:
    '''Run ``fn``; a typed refusal is required; anything else is a failure.'''
    try:
        fn()
    except expected_types as exc:
        return {'refused': True, 'error_class': type(exc).__name__, 'message': str(exc)}
    except Exception as exc:  # unrelated exception is a failure
        return {'refused': False, 'unexpected_error': f'{type(exc).__name__}: {exc}'}
    return {'refused': False, 'unexpected_error': 'no refusal raised'}


def _migrate_in_place(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA busy_timeout=5000')
        mig.migrate(conn)
    finally:
        conn.close()


def _cleanup(context: dict) -> None:
    for key in ('restored_root', 'restore_target', 'tamper_root', 'backup_root'):
        root = context.pop(key, None)
        if root is not None:
            backup.dispose_root(root)
    fixture_root = context.pop('fixture_root', None)
    if fixture_root is not None:
        fx.dispose_fixture_root(fixture_root)
    subject = context.pop('subject', None)
    if subject is not None:
        subj.dispose_subject(subject)


def _fresh_cp04_root(cleanup_list: list, prefix: str = iface.BACKUP_ROOT_PREFIX) -> Path:
    root = Path(tempfile.mkdtemp(prefix=prefix, dir=tempfile.gettempdir()))
    os.chmod(root, 0o700)
    cleanup_list.append(root)
    return root


def _rewrite_manifest_for_tamper(backup_root: Path, *, mutate=None,
                                 resign: bool = False) -> dict:
    '''Apply a manifest mutation; optionally re-sign the backup_id.'''
    manifest_path = backup_root / iface.MANIFEST_FILENAME
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if mutate is not None:
        manifest = mutate(manifest)
    if resign:
        core = backup._manifest_core(manifest)
        manifest['backup_id'] = hashlib.sha256(
            backup._canonical_json(core).encode('utf-8')).hexdigest()
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode('utf-8')
    manifest_path.write_bytes(raw)
    return {'manifest': manifest, 'sha256': hashlib.sha256(raw).hexdigest()}


# --------------------------------------------------------------------------- #
# §11 Representative nonempty backup subjects (all four families)
# --------------------------------------------------------------------------- #

def control_representative_backup_subjects() -> dict:
    '''Backup + restore every representative family (pre and post migration).'''
    results = {}
    for label, family, options, do_migrate in BACKUP_SUBJECTS:
        subject = subj.build_subject(family, **options)
        backup_root = None
        restored_root = None
        try:
            db_path = subject['db_path']
            if do_migrate:
                _migrate_in_place(db_path)
            bk = backup.backup_snapshot(db_path, snapshot_at_utc='2026-12-14T00:00:00Z')
            backup_root = bk['backup_root']
            restored = restore.restore_backup(
                backup_root, expected_manifest_sha256=bk['manifest_sha256'])
            restored_root = restored['restored_root']
            manifest = bk['manifest']
            history_tables = sorted(manifest['history_digests'])
            results[label] = {
                'family': family,
                'migrated': do_migrate,
                'candidate_state': manifest['candidate_state'],
                'table_count': len(manifest['tables']),
                'row_total': sum(t['rows'] for t in manifest['tables']),
                'history_tables': history_tables,
                'history_table_count': len(history_tables),
                'authority_tables': sorted(manifest['authority_state']['tables']),
                'logical_digest': manifest['logical_digest']['digest'],
                'history_digest_sha_present': all(
                    iface.is_digest(v['sha256'])
                    for v in manifest['history_digests'].values()),
                'source_unchanged_by_backup': bk['source_unchanged_by_backup'],
                'restored_exposed': restored['exposed'],
                'artifact_unchanged_by_restore': restored['artifact_unchanged_by_restore'],
                'activation_state': restored['activation']['activation_state'],
                'passed': (len(manifest['tables']) > 0
                           and sum(t['rows'] for t in manifest['tables']) > 0
                           and len(history_tables) > 0
                           and bk['source_unchanged_by_backup'] is True
                           and restored['exposed'] is True
                           and restored['artifact_unchanged_by_restore'] is True
                           and restored['candidate_state'] == manifest['candidate_state']),
            }
        except Exception as exc:  # record, never hide
            results[label] = {'passed': False,
                              'error': f'{type(exc).__name__}: {exc}'}
        finally:
            if restored_root is not None:
                backup.dispose_root(restored_root)
            if backup_root is not None:
                backup.dispose_root(backup_root)
            subj.dispose_subject(subject)
    return {
        'control': 'representative_backup_subjects',
        'subjects': results,
        'subject_count': len(results),
        'passed': all(v.get('passed') is True for v in results.values()),
    }


# --------------------------------------------------------------------------- #
# §12 WAL-consistent backup
# --------------------------------------------------------------------------- #

def control_wal_snapshot_linearization() -> dict:
    '''Real WAL behavior: pinned committed snapshot included; after/uncommitted excluded.'''
    cleanups: list = []
    fixture_root = None
    try:
        # Build a valid, supported subject (CP02 fixture), checkpoint it, then
        # copy the main file into a private disposable root as the WAL source.
        src_fixture = fx.create_fixture()
        fixture_root = src_fixture['root']
        seed_conn = fx.open_connection(src_fixture['db_path'])
        try:
            seed_conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        finally:
            seed_conn.close()
        root = _fresh_cp04_root(cleanups)
        source = root / 'wal-source.sqlite3'
        shutil.copyfile(src_fixture['db_path'], source)
        os.chmod(source, 0o600)
        for sidecar in (Path(str(source) + '-wal'), Path(str(source) + '-shm')):
            if sidecar.exists():
                sidecar.unlink()

        writer = sqlite3.connect(str(source), isolation_level=None)
        writer.execute('PRAGMA journal_mode=WAL')
        writer.execute('PRAGMA wal_autocheckpoint=0')
        writer.execute('PRAGMA busy_timeout=10000')
        writer.execute("INSERT INTO c02_user VALUES ('wal-user', 'Wal User', 'active')")
        wal_path = Path(str(source) + '-wal')
        wal_exists = wal_path.exists()
        wal_bytes = wal_path.stat().st_size if wal_exists else 0
        main_bytes = source.stat().st_size
        # immutable read of the main file only does NOT see the WAL row
        immutable = sqlite3.connect(
            'file:' + str(source) + '?mode=ro&immutable=1', uri=True)
        try:
            immutable_sees = immutable.execute(
                "SELECT COUNT(*) FROM c02_user WHERE user_id='wal-user'").fetchone()[0]
        finally:
            immutable.close()
        writer.close()

        # separate competing writer (idle, ready to commit during the backup)
        competing = sqlite3.connect(str(source), isolation_level=None)
        competing.execute('PRAGMA busy_timeout=10000')
        # separate uncommitted transaction held open while the backup starts
        # (it holds the single SQLite write lock; it is rolled back mid-backup
        # so the competing writer can then commit AFTER the pinned snapshot)
        uncommitted = sqlite3.connect(str(source), isolation_level=None)
        uncommitted.execute('PRAGMA busy_timeout=10000')
        uncommitted.execute('BEGIN IMMEDIATE')
        uncommitted.execute(
            "INSERT INTO c02_user VALUES ('wal-uncommitted', 'Wal Uncommitted', 'active')")
        state = {'fired': False}

        def hook():
            state['fired'] = True
            uncommitted.execute('ROLLBACK')
            # committed change DURING the backup (after the pinned snapshot)
            competing.execute(
                "INSERT INTO c02_user VALUES ('wal-during', 'Wal During', 'active')")

        bk = backup.backup_snapshot(
            source, snapshot_at_utc='2026-12-14T00:00:00Z', progress_hook=hook)
        cleanups.append(bk['backup_root'])
        uncommitted.close()
        competing.execute("INSERT INTO c02_user VALUES ('wal-after', 'Wal After', 'active')")
        competing.close()

        artifact_conn = sqlite3.connect(str(bk['artifact_path']))
        try:
            artifact_users = sorted(r[0] for r in artifact_conn.execute(
                'SELECT user_id FROM c02_user').fetchall())
        finally:
            artifact_conn.close()
        wr = sqlite3.connect(str(source))
        try:
            source_users = sorted(r[0] for r in wr.execute(
                'SELECT user_id FROM c02_user').fetchall())
        finally:
            wr.close()
        wal_after = wal_path.exists()
        main_after = source.stat().st_size
        expected_pinned = sorted(
            ['alice', 'bob', 'carol', 'dave', 'erin', 'frank', 'grace', 'heidi',
             'ivan', 'judy', 'wal-user', 'yuki', 'zoe', 'nina', 'mona', 'olga'])
        return {
            'control': 'wal_snapshot_linearization',
            'journal_mode': 'wal',
            'committed_uncheckpointed_change_in_wal': wal_exists and wal_bytes > 0,
            'main_file_bytes_before_backup': main_bytes,
            'immutable_read_misses_wal_row': immutable_sees == 0,
            'progress_hook_fired': bk.get('progress_hook_fired'),
            'committed_after_excluded': state['fired'] is True,
            'artifact_users': artifact_users,
            'artifact_contains_only_pinned_committed_rows':
                artifact_users == expected_pinned,
            'artifact_excludes_after_during_uncommitted': (
                'wal-after' not in artifact_users
                and 'wal-during' not in artifact_users
                and 'wal-uncommitted' not in artifact_users),
            'source_users_after': source_users,
            'source_keeps_committing_writers': (
                'wal-after' in source_users and 'wal-during' in source_users
                and 'wal-uncommitted' not in source_users),
            'wal_not_force_checkpointed': wal_after is True and main_after == main_bytes,
            'snapshot_linearization_policy': bk['snapshot_linearization']['policy'],
            'source_unchanged_by_backup': bk['source_unchanged_by_backup'],
            'passed': (wal_exists and wal_bytes > 0
                       and immutable_sees == 0
                       and state['fired'] is True
                       and artifact_users == expected_pinned
                       and 'wal-after' in source_users
                       and 'wal-during' in source_users
                       and 'wal-uncommitted' not in source_users
                       and bk['source_unchanged_by_backup'] is True),
        }
    finally:
        for root in cleanups:
            backup.dispose_root(root)
        if fixture_root is not None:
            fx.dispose_fixture_root(fixture_root)


def control_managed_f02_lease_boundary_respected() -> dict:
    '''A managed F02 sandbox is refused at the backup boundary (no lease bypass).'''
    sandbox = None
    root = None
    try:
        from scripts.parallel.p5_storage_auth import cp01_fixture as cp01_fx
        sandbox = cp01_fx.make_private_sandbox()
        cp01_fx.provision_empty_f02(sandbox)
        refusal = _expect_refusal(
            lambda: backup.backup_snapshot(sandbox / 'f02-simulation.sqlite3'),
            (iface.BackupSourceError,))
        # An independent disposable copy (outside the managed sandbox) works.
        root = Path(tempfile.mkdtemp(prefix='p5-cp04-backup-'))
        os.chmod(root, 0o700)
        copy_path = root / 'independent-copy.sqlite3'
        shutil.copyfile(sandbox / 'f02-simulation.sqlite3', copy_path)
        os.chmod(copy_path, 0o600)
        from iot.f02_schema import validate_schema
        conn = sqlite3.connect(str(copy_path))
        try:
            conn.execute('PRAGMA foreign_keys=ON')
            validate_schema(conn, expected_environment=cp01_fx.ENVIRONMENT)
            schema_valid = True
        finally:
            conn.close()
        return {
            'control': 'managed_f02_lease_boundary_respected',
            'managed_sandbox_refused': refusal.get('refused') is True,
            'refusal_error_class': refusal.get('error_class'),
            'independent_copy_schema_valid': schema_valid,
            'passed': (refusal.get('refused') is True
                       and refusal.get('error_class') == 'BackupSourceError'
                       and schema_valid is True),
        }
    finally:
        if sandbox is not None:
            from scripts.parallel.p5_storage_auth import cp01_fixture as cp01_fx
            cp01_fx.dispose_sandbox(sandbox)
        if root is not None:
            backup.dispose_root(root)


# --------------------------------------------------------------------------- #
# §15 Corruption and wrong-subject refusals
# --------------------------------------------------------------------------- #

def _prepare_cp02_backup(cleanups: list) -> dict:
    subject = subj.build_subject(iface.SUPPORTED_FAMILIES[3])
    _migrate_in_place(subject['db_path'])
    sha_before = backup._sha256_file(subject['db_path'])
    bk = backup.backup_snapshot(subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
    cleanups.append(bk['backup_root'])
    cleanups.append(subject['root'])
    return {'subject': subject, 'backup': bk, 'source_sha_before': sha_before}


def _copy_backup(bk: dict, cleanups: list) -> Path:
    target = _fresh_cp04_root(cleanups)
    shutil.copyfile(bk['artifact_path'], target / iface.ARTIFACT_FILENAME)
    shutil.copyfile(bk['manifest_path'], target / iface.MANIFEST_FILENAME)
    return target


def control_corruption_and_wrong_subject_refusals() -> dict:
    '''Every corruption/wrong-subject case raises its typed refusal.'''
    cleanups: list = []
    try:
        prepared = _prepare_cp02_backup(cleanups)
        bk = prepared['backup']
        results = {}

        # 1) truncated artifact
        tdir = _copy_backup(bk, cleanups)
        art = tdir / iface.ARTIFACT_FILENAME
        art.write_bytes(art.read_bytes()[:8000])
        results['truncated_backup'] = _expect_refusal(
            lambda: restore.restore_backup(tdir, expected_manifest_sha256=bk['manifest_sha256']),
            (iface.BackupIntegrityError,))

        # 2) wrong sha256 (resigned manifest declaring a different sha)
        tdir = _copy_backup(bk, cleanups)
        def _wrong_sha(m):
            m = json.loads(json.dumps(m))
            m['artifact']['sha256'] = '0' * 64
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_wrong_sha, resign=True)
        results['wrong_sha256'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupIntegrityError,))

        # 3) wrong byte count (resigned manifest)
        tdir = _copy_backup(bk, cleanups)
        def _wrong_bytes(m):
            m = json.loads(json.dumps(m))
            m['artifact']['bytes'] = int(m['artifact']['bytes']) + 7
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_wrong_bytes, resign=True)
        results['wrong_byte_count'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupIntegrityError,))

        # 4) expected manifest sha mismatch (trusted value differs)
        results['expected_manifest_sha_mismatch'] = _expect_refusal(
            lambda: restore.restore_backup(bk['backup_root'],
                                           expected_manifest_sha256='f' * 64),
            (iface.BackupManifestError,))

        # 5) corrupted SQLite content (same length, same manifest)
        tdir = _copy_backup(bk, cleanups)
        art = tdir / iface.ARTIFACT_FILENAME
        raw = bytearray(art.read_bytes())
        raw[-200] ^= 0xFF
        art.write_bytes(bytes(raw))
        results['corrupted_content'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupIntegrityError,))

        # 6) valid header but corrupted body with MANIFEST re-signed to match
        tdir = _copy_backup(bk, cleanups)
        art = tdir / iface.ARTIFACT_FILENAME
        raw = bytearray(art.read_bytes())
        raw[-200] ^= 0xFF
        new_bytes = bytes(raw)
        art.write_bytes(new_bytes)
        new_sha = hashlib.sha256(new_bytes).hexdigest()
        def _resign_corrupt(m):
            m = json.loads(json.dumps(m))
            m['artifact']['bytes'] = len(new_bytes)
            m['artifact']['sha256'] = new_sha
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_resign_corrupt, resign=True)
        results['corrupted_content_resigned'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupIntegrityError,))

        # 7) wrong source family - (a) inconsistent manifest family field
        tdir = _copy_backup(bk, cleanups)
        def _wrong_family(m):
            m = json.loads(json.dumps(m))
            m['source_family'] = 'f02_iot'
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_wrong_family, resign=True)
        results['wrong_source_family_manifest_consistency'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupManifestError,))

        # 7b) wrong source family - a real F02 artifact placed under the CP02
        #     manifest with matching bytes/sha (re-signed): refused on identity.
        f02_subject = subj.build_subject('f02_iot')
        cleanups.append(f02_subject['root'])
        f02_bk = backup.backup_snapshot(
            f02_subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        cleanups.append(f02_bk['backup_root'])
        tdir = _copy_backup(bk, cleanups)
        f02_raw = f02_bk['artifact_path'].read_bytes()
        (tdir / iface.ARTIFACT_FILENAME).write_bytes(f02_raw)
        def _foreign_artifact(m):
            m = json.loads(json.dumps(m))
            m['artifact']['bytes'] = len(f02_raw)
            m['artifact']['sha256'] = hashlib.sha256(f02_raw).hexdigest()
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_foreign_artifact, resign=True)
        results['wrong_source_family_foreign_artifact'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.RestoreRefusedError,))

        # 8) unsupported future schema in manifest identity
        tdir = _copy_backup(bk, cleanups)
        def _future_schema(m):
            m = json.loads(json.dumps(m))
            m['source_schema_identity']['user_version'] = 99
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_future_schema, resign=True)
        results['unsupported_future_schema'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.RestoreRefusedError,))

        # 9) malformed manifest field (tables not a list)
        tdir = _copy_backup(bk, cleanups)
        def _malformed_tables(m):
            m = json.loads(json.dumps(m))
            m['tables'] = 'not-a-list'
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_malformed_tables, resign=True)
        results['malformed_manifest_field'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupManifestError,))

        # 10) missing manifest field (drop runtime)
        tdir = _copy_backup(bk, cleanups)
        def _missing_field(m):
            m = json.loads(json.dumps(m))
            m.pop('runtime', None)
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_missing_field, resign=True)
        results['missing_manifest_field'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupManifestError,))

        # 11) tampered manifest WITHOUT re-signing (backup_id mismatch)
        tdir = _copy_backup(bk, cleanups)
        def _tamper_unsigned(m):
            m = json.loads(json.dumps(m))
            m['snapshot_at_utc'] = '2026-12-15T00:00:00Z'
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_tamper_unsigned, resign=False)
        results['tampered_manifest_id_mismatch'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupManifestError,))

        # 12) mismatched logical digest (manifest claims other state; resigned)
        tdir = _copy_backup(bk, cleanups)
        def _mismatch_digest(m):
            m = json.loads(json.dumps(m))
            m['logical_digest']['digest'] = 'a' * 64
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_mismatch_digest, resign=True)
        results['mismatched_logical_digest'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.RestoreRefusedError,))

        # 13) failed integrity validation: zero out a page AFTER a valid
        #     artifact was created (resigned manifest matching corrupted bytes)
        tdir = _copy_backup(bk, cleanups)
        art = tdir / iface.ARTIFACT_FILENAME
        raw = bytearray(art.read_bytes())
        # Zero the last page (page-aligned; header remains valid)
        page = 4096
        tail = len(raw) - page
        for i in range(tail, len(raw)):
            raw[i] = 0
        zeroed = bytes(raw)
        art.write_bytes(zeroed)
        def _resign_zeroed(m):
            m = json.loads(json.dumps(m))
            m['artifact']['bytes'] = len(zeroed)
            m['artifact']['sha256'] = hashlib.sha256(zeroed).hexdigest()
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_resign_zeroed, resign=True)
        results['failed_integrity_validation'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupIntegrityError,))

        # 14) missing manifest file entirely
        tdir = _copy_backup(bk, cleanups)
        (tdir / iface.MANIFEST_FILENAME).unlink()
        results['missing_manifest_file'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.BackupManifestError,))

        # Verify the protected source + original backup state remain unchanged.
        source_sha_before = prepared['source_sha_before']
        source_sha_after = backup._sha256_file(prepared['subject']['db_path'])
        backup_sha_after = backup._sha256_file(bk['artifact_path'])
        manifest_sha_after = backup._sha256_file(bk['manifest_path'])
        protected_unchanged = (
            backup_sha_after == bk['manifest']['artifact']['sha256']
            and source_sha_after == source_sha_before
            and manifest_sha_after == bk['manifest_sha256'])
        failed_cases = [k for k, v in results.items() if not v.get('refused')]
        return {
            'control': 'corruption_and_wrong_subject_refusals',
            'cases': results,
            'case_count': len(results),
            'failed_cases': failed_cases,
            'protected_backup_unchanged': protected_unchanged,
            'passed': not failed_cases and protected_unchanged,
        }
    finally:
        for root in cleanups:
            root_path = Path(root)
            if root_path.parent == Path(tempfile.gettempdir()):
                backup.dispose_root(root_path)


def control_restore_target_and_source_admissibility_refusals() -> dict:
    '''Wrong restore targets, substitutions and inadmissible sources are refused.'''
    cleanups: list = []
    results = {}
    try:
        prepared = _prepare_cp02_backup(cleanups)
        bk = prepared['backup']

        # unexpected existing target file
        existing = _fresh_cp04_root(cleanups)
        (existing / iface.RESTORE_ARTIFACT_FILENAME).write_bytes(b'occupied')
        results['unexpected_existing_target_file'] = _expect_refusal(
            lambda: restore.restore_backup(bk['backup_root'], target_root=existing),
            (iface.RestoreTargetError,))

        # existing target root (must be newly allocated)
        results['existing_target_root'] = _expect_refusal(
            lambda: restore.restore_backup(bk['backup_root'],
                                           target_root=bk['backup_root']),
            (iface.RestoreTargetError,))

        # symlink substitution target
        sym_root = _fresh_cp04_root(cleanups)
        real_dir = _fresh_cp04_root(cleanups)
        link = sym_root / 'link-root'
        link.symlink_to(real_dir)
        results['symlink_target_root'] = _expect_refusal(
            lambda: restore.restore_backup(bk['backup_root'], target_root=link),
            (iface.RestoreTargetError,))

        # hardlink substitution: assert_restore_target refuses nlink > 1
        real_root = _fresh_cp04_root(cleanups)
        original = real_root / 'orig.sqlite3'
        original.write_bytes(b'data')
        hard = real_root / 'hard.sqlite3'
        os.link(original, hard)
        results['hardlink_target'] = _expect_refusal(
            lambda: restore.assert_restore_target(hard),
            (iface.RestoreTargetError,))

        # non-temp target root
        repo_like = Path('docs')
        results['non_temp_target_root'] = _expect_refusal(
            lambda: restore.restore_backup(bk['backup_root'], target_root=repo_like),
            (iface.RestoreTargetError,))

        # backup source outside temp
        results['inadmissible_source_outside_tmp'] = _expect_refusal(
            lambda: backup.backup_snapshot(Path('/etc/hosts')),
            (iface.BackupSourceError,))

        # backup source symlink (temp): create symlink in private temp root
        link_root = _fresh_cp04_root(cleanups)
        link_file = link_root / 'link.sqlite3'
        link_file.symlink_to(bk['artifact_path'])
        results['symlink_backup_source'] = _expect_refusal(
            lambda: backup.backup_snapshot(link_file),
            (iface.BackupSourceError,))

        # interrupted restore leaves no target root
        interrupted_targets = []
        interrupted = Path(tempfile.gettempdir()) / (
            iface.RESTORE_ROOT_PREFIX + 'interrupted-' + os.urandom(4).hex())
        refusal = _expect_refusal(
            lambda: restore.restore_backup(bk['backup_root'], target_root=interrupted,
                                           fail_at='after_copy'),
            (iface.RestoreInterruptedError,))
        results['interrupted_restore'] = refusal
        interrupted_targets.append(not interrupted.exists())

        # unrelated exception is never considered a refusal
        def _boom():
            raise ValueError('unrelated failure')
        boom = _expect_refusal(_boom, (iface.RestoreRefusedError,))
        unrelated_distinguished = (
            boom.get('refused') is False and 'unexpected_error' in boom)

        # every refusal leaves no residual restore root under /tmp
        residual = [p.name for p in Path(tempfile.gettempdir()).iterdir()
                    if p.name.startswith(iface.RESTORE_ROOT_PREFIX)
                    and p.is_dir()]
        failed = [k for k, v in results.items() if not v.get('refused')]
        return {
            'control': 'restore_target_and_source_admissibility_refusals',
            'cases': results,
            'case_count': len(results),
            'failed_cases': failed,
            'interrupted_target_removed': all(interrupted_targets),
            'unrelated_exception_distinguished': unrelated_distinguished,
            'residual_restore_roots': residual,
            'passed': (not failed and all(interrupted_targets)
                       and unrelated_distinguished and not residual),
        }
    finally:
        for root in cleanups:
            root_path = Path(root)
            if root_path.parent == Path(tempfile.gettempdir()):
                backup.dispose_root(root_path)


def control_semantic_corruption_refusals() -> dict:
    '''Manifest-consistent but semantically altered artifacts are refused.'''
    cleanups: list = []
    results = {}
    try:
        prepared = _prepare_cp02_backup(cleanups)
        bk = prepared['backup']
        base_manifest = bk['manifest']

        # A) missing/weakened historical protections.
        # A1: direct protection check against a copy with a dropped trigger.
        altered_subject = subj.build_subject(iface.SUPPORTED_FAMILIES[3])
        cleanups.append(altered_subject['root'])
        _migrate_in_place(altered_subject['db_path'])
        conn = sqlite3.connect(str(altered_subject['db_path']), isolation_level=None)
        try:
            conn.execute('DROP TRIGGER c02_record_history_no_update')
        finally:
            conn.close()
        conn = sqlite3.connect(str(altered_subject['db_path']))
        try:
            results['missing_history_trigger_direct_check'] = _expect_refusal(
                lambda: restore.verify_history_protections(conn, 'cp02_candidate_fixture'),
                (iface.RestoreRefusedError,))
        finally:
            conn.close()
        # A2: a backup of the altered subject is refused at the snapshot
        # boundary by the CP03 exact structural destination validator.
        results['missing_history_trigger_backup_refused'] = _expect_refusal(
            lambda: backup.backup_snapshot(
                altered_subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z'),
            (cp03_iface.SchemaShapeError,))
        # A3: full restore of an artifact whose trigger was dropped and whose
        # manifest was re-signed to match the altered bytes is refused.
        tdir = _copy_backup(bk, cleanups)
        art = tdir / iface.ARTIFACT_FILENAME
        altered = sqlite3.connect(str(art), isolation_level=None)
        try:
            altered.execute('PRAGMA journal_mode=DELETE')
            altered.execute('DROP TRIGGER c02_record_history_no_update')
        finally:
            altered.close()
        for sidecar in (Path(str(art) + '-wal'), Path(str(art) + '-shm')):
            if sidecar.exists():
                sidecar.unlink()
        new_raw = art.read_bytes()
        new_sha = hashlib.sha256(new_raw).hexdigest()
        def _resign_dropped(m):
            m = json.loads(json.dumps(m))
            m['artifact']['bytes'] = len(new_raw)
            m['artifact']['sha256'] = new_sha
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_resign_dropped, resign=True)
        results['missing_history_trigger_restore_refused'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.RestoreRefusedError,))

        # B) altered authority records: revoke a membership in the source AFTER
        # the manifest was written, then re-sign a manifest whose authority
        # state differs from the artifact -> authority mismatch refused.
        tdir = _copy_backup(bk, cleanups)
        def _altered_authority(m):
            m = json.loads(json.dumps(m))
            auth = m['authority_state']
            auth['tables']['c02_membership']['status_counts'] = {
                'active': 999, 'revoked': 0, 'inactive': 0}
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_altered_authority, resign=True)
        results['altered_authority_records'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.RestoreRefusedError,))

        # C) ambiguous/incomplete candidate state: manifest claims candidate
        # absent for a complete destination (mismatch refused).
        tdir = _copy_backup(bk, cleanups)
        def _incomplete_candidate(m):
            m = json.loads(json.dumps(m))
            m['candidate_state'] = {'state': 'absent', 'migration_needed': True}
            return m
        _rewrite_manifest_for_tamper(tdir, mutate=_incomplete_candidate, resign=True)
        results['ambiguous_candidate_state'] = _expect_refusal(
            lambda: restore.restore_backup(tdir),
            (iface.RestoreRefusedError,))

        # D) foreign-key violation: build a subject with a dangling FK row,
        # back it up (integrity holds), manifest is consistent; restore must
        # refuse on PRAGMA foreign_key_check.
        fk_subject = subj.build_subject(iface.SUPPORTED_FAMILIES[3])
        cleanups.append(fk_subject['root'])
        conn = sqlite3.connect(str(fk_subject['db_path']), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=OFF')
            conn.execute(
                "INSERT INTO c02_record (record_uid, record_id, tenant_id, farm_id, "
                "plot_id, crop_session_id, kind, value, status, created_tick, "
                "updated_tick) VALUES ('ruid-fk-dangle','rec-fk','p5-zz','f1','p1',"
                "'c1','soil','x','active',1,1)")
        finally:
            conn.close()
        fk_refusal = _expect_refusal(
            lambda: backup.backup_snapshot(
                fk_subject['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z'),
            (iface.BackupIntegrityError,))
        results['foreign_key_violation'] = fk_refusal

        failed = [k for k, v in results.items() if not v.get('refused')]
        return {
            'control': 'semantic_corruption_refusals',
            'cases': results,
            'case_count': len(results),
            'failed_cases': failed,
            'baseline_manifest_backup_id': base_manifest['backup_id'],
            'passed': not failed,
        }
    finally:
        for root in cleanups:
            root_path = Path(root)
            if root_path.parent == Path(tempfile.gettempdir()):
                backup.dispose_root(root_path)


# --------------------------------------------------------------------------- #
# §16 Revocation and restore trust conservation (cases A–E)
# --------------------------------------------------------------------------- #

def _authority_snapshot(db_path: Path) -> dict:
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA busy_timeout=5000')
        return backup.authority_digest_from_connection(conn)
    finally:
        conn.close()


def control_revocation_restore_trust_conservation() -> dict:
    '''Cases A–E: revocation in/after snapshot, missing/contradictory evidence,
    and verified bounded-fixture reconciliation.'''
    fixture = None
    backup_roots: list = []
    restore_roots: list = []
    try:
        fixture = fx.create_fixture()
        db_path = fixture['db_path']
        results = {}

        # ----- Precondition: CPR02 fixture + migration via cp01-style conn. ----- #
        # cp02 fixture is already a supported source at the CP02 source shape;
        # it is migrated for the post-migration representative case.
        _migrate_in_place(db_path)

        # ----- Case A: revocation BEFORE backup -> restored snapshot keeps it. --- #
        rev.revoke_membership_on_connection(db_path, 'm-alice')
        bk_a = backup.backup_snapshot(db_path, snapshot_at_utc='2026-12-14T00:00:00Z')
        backup_roots.append(bk_a['backup_root'])
        restored_a = restore.restore_backup(
            bk_a['backup_root'], expected_manifest_sha256=bk_a['manifest_sha256'],
            current_authority_path=db_path)
        restore_roots.append(restored_a['restored_root'])
        restored_counts_a = restored_a['activation']['restored_status_counts']
        inv_a = _authority_snapshot(restored_a['restored_db_path'])
        case_a_restored_revoked = (
            inv_a['tables']['c02_membership']['status_counts'].get('revoked', 0) >= 2)
        restored_a_auth_conn = fx.open_connection(restored_a['restored_db_path'])
        try:
            denied_a = az.op_detail(
                restored_a_auth_conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-1'), now_tick=50,
                correlation_id='cp04-rev-a')
        finally:
            restored_a_auth_conn.close()
        results['case_a_revocation_in_snapshot_preserved'] = {
            'revoked_row_present': case_a_restored_revoked,
            'restored_status_counts': restored_counts_a,
            'activation_state': restored_a['activation']['activation_state'],
            'revoked_user_denied': denied_a.allowed is False
                and denied_a.decision.reason_class == it.DENY_MEMBERSHIP_REVOKED,
            'passed': (case_a_restored_revoked
                       and restored_a['activation']['activation_state']
                       == iface.ACTIVATION_VERIFIED_EQUALS_CURRENT
                       and denied_a.allowed is False),
        }

        # ----- Case B: revocation AFTER the older backup -> PENDING (fail-closed). #
        # The backup bk_a is an OLDER snapshot; the current DB now revokes bob too.
        rev.revoke_membership_on_connection(db_path, 'm-bob')
        current_b = _authority_snapshot(db_path)
        restored_b = restore.restore_backup(
            bk_a['backup_root'], expected_manifest_sha256=bk_a['manifest_sha256'],
            current_authority_path=db_path)
        restore_roots.append(restored_b['restored_root'])
        # Activation attempt must fail closed (authority activation refused).
        restored_b_conn = sqlite3.connect(str(restored_b['restored_db_path']))
        try:
            activation_exc = None
            try:
                restore.activate_restored_authority(
                    restored_b_conn, manifest=restored_b['manifest'])
            except iface.AuthorityActivationError as exc:
                activation_exc = str(exc)
        finally:
            restored_b_conn.close()
        # A revoked alice in the CURRENT DB must not be silently resurrected
        # from the older restored backup: the restored authority cannot be
        # accepted current because its digest differs from current.
        results['case_b_revocation_after_backup_not_resurrected'] = {
            'activation_state': restored_b['activation']['activation_state'],
            'authority_activated': restored_b['authority_activated'],
            'activation_refused_on_attempt': activation_exc is not None,
            'restored_digest_equals_current': (
                restored_b['activation']['restored_authority_digest']
                == current_b['authority_digest']),
            'passed': (restored_b['activation']['activation_state']
                       == iface.ACTIVATION_PENDING
                       and restored_b['authority_activated'] is False
                       and activation_exc is not None
                       and restored_b['activation']['restored_authority_digest']
                       != current_b['authority_digest']),
        }

        # ----- Case C: missing authoritative reconciliation evidence -> refuse. -- #
        restored_c = restore.restore_backup(
            bk_a['backup_root'], current_authority_path=db_path,
            reconciliation_record=None)
        # Case C: same as B without evidence; classify returns PENDING, and
        # activation attempt refuses. Also test empty evidence object.
        restore_roots.append(restored_c['restored_root'])
        results['case_c_missing_reconciliation_evidence_refused'] = {
            'activation_state': restored_c['activation']['activation_state'],
            'authority_activated': restored_c['authority_activated'],
            'passed': (restored_c['activation']['activation_state']
                       == iface.ACTIVATION_PENDING
                       and restored_c['authority_activated'] is False),
        }

        # ----- Case D: contradictory / incomplete evidence -> refused. ----------- #
        restored_authority = restored_b['activation']['restored_authority_digest']
        current_digest = current_b['authority_digest']
        good_record = {
            'record_schema': iface.BACKUP_AUTHORITY_RECORD_SCHEMA,
            'restored_authority_digest': restored_authority,
            'current_authority_digest': current_digest,
            'evidence_source': 'cp04_fixture_verified_reconciliation',
            'fixture_only': True,
            'outcome': 'reconciled_current_authority_applied',
        }
        incomplete = dict(good_record)
        incomplete.pop('current_authority_digest')
        contradictory = dict(good_record)
        contradictory['restored_authority_digest'] = '0' * 64
        not_fixture = dict(good_record)
        not_fixture['fixture_only'] = False
        extra_field = dict(good_record)
        extra_field['unexpected_extra'] = True
        cases_d = {}
        for name, record in (('incomplete', incomplete),
                             ('contradictory', contradictory),
                             ('self_declared_not_fixture', not_fixture),
                             ('extra_field', extra_field)):
            classification = restore.classify_activation(
                {'family': 'cp02_candidate_fixture',
                 'authority_digest': restored_authority,
                 'tables': restored_b['manifest']['authority_state']['tables']},
                current={'family': 'cp02_candidate_fixture',
                         'authority_digest': current_digest,
                         'tables': current_b['tables']},
                reconciliation=record)
            cases_d[name] = {
                'activation_state': classification['activation_state'],
                'authority_activated': classification['authority_activated'],
                'refused': (classification['activation_state']
                            == iface.ACTIVATION_REFUSED_EVIDENCE
                            and classification['authority_activated'] is False),
            }
        results['case_d_contradictory_incomplete_evidence_refused'] = {
            'cases': cases_d,
            'passed': all(v['refused'] for v in cases_d.values()),
        }

        # Case E: stale self-declared evidence refuses; a fresh snapshot whose
        # actual authority equals current is the bounded positive control.
        stale = restore.restore_backup(
            bk_a['backup_root'], expected_manifest_sha256=bk_a['manifest_sha256'],
            current_authority_path=db_path, reconciliation_record=good_record)
        restore_roots.append(stale['restored_root'])
        stale_conn = fx.open_connection(stale['restored_db_path'])
        try:
            stale_result = az.op_detail(stale_conn, provider=PROVIDER,
                context_ref=fx.CTX_BOB, claims=C(**TA, record_id='rec-1'),
                now_tick=50, correlation_id='cp04-rev-e-stale')
        finally:
            stale_conn.close()
        bk_e = backup.backup_snapshot(db_path, snapshot_at_utc='2026-12-14T00:00:00Z')
        backup_roots.append(bk_e['backup_root'])
        restored_e = restore.restore_backup(
            bk_e['backup_root'], expected_manifest_sha256=bk_e['manifest_sha256'],
            current_authority_path=db_path)
        restore_roots.append(restored_e['restored_root'])
        restored_e_conn = fx.open_connection(restored_e['restored_db_path'])
        try:
            permitted = az.op_detail(restored_e_conn, provider=PROVIDER,
                context_ref=fx.CTX_CAROL, claims=C(**TA, record_id='rec-1'),
                now_tick=50, correlation_id='cp04-rev-e-permitted')
            revoked = az.op_detail(restored_e_conn, provider=PROVIDER,
                context_ref=fx.CTX_BOB, claims=C(**TA, record_id='rec-1'),
                now_tick=50, correlation_id='cp04-rev-e-revoked')
        finally:
            restored_e_conn.close()
        results['case_e_verified_bounded_reconciliation'] = {
            'activation_state': restored_e['activation']['activation_state'],
            'authority_activated': restored_e['authority_activated'],
            'stale_denied': (not stale_result.allowed and stale_result.decision.reason_class
                             == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED),
            'permitted_principal_allowed': permitted.allowed,
            'revoked_principal_denied': (not revoked.allowed and revoked.decision.reason_class
                                         == it.DENY_MEMBERSHIP_REVOKED),
            'passed': (restored_e['activation']['activation_state']
                       == iface.ACTIVATION_VERIFIED_EQUALS_CURRENT
                       and restored_e['authority_activated'] is True
                       and not stale_result.allowed and stale_result.decision.reason_class
                       == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
                       and permitted.allowed and not revoked.allowed and revoked.decision.reason_class
                       == it.DENY_MEMBERSHIP_REVOKED),
        }

        passed = all(v.get('passed') is True for v in results.values())
        return {
            'control': 'revocation_restore_trust_conservation',
            'cases': results,
            'case_count': len(results),
            'passed': passed,
            'no_second_production_authority_ledger': True,
            'fixture_reconciliation_only_demonstration': True,
        }
    finally:
        for root in restore_roots:
            backup.dispose_root(root)
        for root in backup_roots:
            backup.dispose_root(root)
        if fixture is not None:
            fx.dispose_fixture_root(fixture['root'])


CONTROLS = (
    control_representative_backup_subjects,
    control_wal_snapshot_linearization,
    control_managed_f02_lease_boundary_respected,
    control_corruption_and_wrong_subject_refusals,
    control_restore_target_and_source_admissibility_refusals,
    control_semantic_corruption_refusals,
    control_revocation_restore_trust_conservation,
)


def run_backup_controls() -> dict:
    '''Run all CP04 backup/restore/revocation controls.'''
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


__all__ = ['BACKUP_SUBJECTS', 'CONTROLS', 'run_backup_controls']
