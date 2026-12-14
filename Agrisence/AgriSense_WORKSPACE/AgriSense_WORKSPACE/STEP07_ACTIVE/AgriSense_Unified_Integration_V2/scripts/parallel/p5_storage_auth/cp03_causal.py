"""CP03 causal storage/migration mutation campaign (mutants never committed).

Proves the CP03 storage and constraint enforcement points are DISCRIMINATING:
for each enforcement seam, neutralising it in a DISPOSABLE ``/tmp`` copy of the
committed subject makes the same discriminating test FAIL, while the pristine
copy passes and a fresh pristine extraction restores the pass.

Four-step discipline per mutant (identical to ``cp02_causal`` and
``cp02_correction_causal``):
  1. pristine copy -> discriminating test PASSES;
  2. single weakening -> the SAME test detects it (behavioural failure);
  3. the mutant's failure must not be an unrelated import/syntax/runtime error;
  4. fresh pristine copy -> PASS restored; the mutant is never committed.

Mutants cover the database-enforced constraint seams (composite crop foreign
key, partial-unique active identity, membership status CHECK, FK enforcement
precondition), the single-transaction rollback handler, the legacy
reconciliation classification rule, and the light_samples conservation
projection check.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND_PREFIX = (
    'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/'
    'AgriSense_Unified_Integration_V2'
)

SUBJECT_TREES = (
    BACKEND_PREFIX + '/scripts',
    BACKEND_PREFIX + '/tests',
    BACKEND_PREFIX + '/iot',
    BACKEND_PREFIX + '/services',
    BACKEND_PREFIX + '/api',
    BACKEND_PREFIX + '/contracts',
    # services.persistence imports the advisory rule engine package.
    BACKEND_PREFIX + '/rules',
)

DISCRIMINATING_TEST = '''"""CP03 storage causal discriminating tests (disposable copy only)."""
from __future__ import annotations

import copy
import sqlite3

import pytest

from scripts.parallel.p5_storage_auth import cp03_conservation as conservation
from scripts.parallel.p5_storage_auth import cp03_interface as iface
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp03_subjects as subj


def _open(path):
    conn = sqlite3.connect(str(path), isolation_level=None)
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=5000')
    return conn


def test_cp03_m1_fk_precondition_required():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = sqlite3.connect(str(subject['db_path']), isolation_level=None)
        try:
            conn.execute('PRAGMA foreign_keys=OFF')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
            conn.execute('PRAGMA foreign_keys=ON')
            assert mig.describe(conn)['migration_needed'] is True
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_m2_fault_rolls_back_and_releases_transaction():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            before = mig.snapshot_state(conn)
            with pytest.raises(iface.FaultInjectedError):
                mig.migrate(conn, fail_at='after_marker')
            assert conn.in_transaction is False
            assert mig.snapshot_state(conn) == before
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_m3_windowed_identity_reconciled():
    subject = subj.build_subject(iface.SCHEMA_GREENHOUSE_STORE, which='moving',
                                 legacy_light=True)
    try:
        conn = _open(subject['db_path'])
        try:
            record = mig.migrate(conn)
            rows = conn.execute(
                'SELECT operation_id, reason FROM vent_legacy_reconciliation '
                'ORDER BY operation_id').fetchall()
            assert [r[0] for r in rows] == ['vent-op-fx-c3']
            assert rows[0][1] == mig.GREENHOUSE_RECONCILIATION_REASON
            assert record['plan_result']['reconciliation_seeded'] == 1
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_m4_cp02_membership_nested_crop_fk_enforced():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            with pytest.raises(sqlite3.IntegrityError, match='FOREIGN KEY'):
                conn.execute(
                    "INSERT INTO c02_membership (membership_id, user_id, tenant_id, "
                    "farm_id, plot_id, crop_session_id, role, status, updated_tick) "
                    "VALUES ('m-cp03-bad','ivan','p5-ta','f1','p1','c3','viewer',"
                    "'active',90)")
            assert conn.execute(
                "SELECT COUNT(*) FROM c02_membership "
                "WHERE membership_id='m-cp03-bad'").fetchone()[0] == 0
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_m5_cp02_active_level_uniqueness_enforced():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            with pytest.raises(sqlite3.IntegrityError, match='UNIQUE constraint failed'):
                conn.execute(
                    "INSERT INTO c02_membership (membership_id, user_id, tenant_id, "
                    "farm_id, plot_id, crop_session_id, role, status, updated_tick) "
                    "VALUES ('m-cp03-dup','alice','p5-ta','f1','p1',NULL,'viewer',"
                    "'active',90)")
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_m6_conservation_detects_light_projection_tamper():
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
        assert record['conservation']['passed'] is True
        tampered = copy.deepcopy(after)
        rows = tampered['rows']['light_samples']
        rows[0][4] = '{"synthetic":true,"v":99}'
        result = conservation.verify_migration(
            before, tampered, source=record['source'],
            plan_result=record['plan_result'],
            applied_at_utc=iface.DEFAULT_APPLIED_AT_UTC)
        assert 'legacy light_samples projection mismatch' in result['problems']
        assert result['passed'] is False
    finally:
        subj.dispose_subject(subject)


def test_cp03_m7_cp02_membership_status_check_enforced():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            with pytest.raises(sqlite3.IntegrityError, match='CHECK constraint failed'):
                conn.execute(
                    "INSERT INTO c02_membership (membership_id, user_id, tenant_id, "
                    "farm_id, plot_id, crop_session_id, role, status, updated_tick) "
                    "VALUES ('m-cp03-ck','ivan','p5-ta','f1','p1',NULL,'viewer',"
                    "'bogus',90)")
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_m8_incompatible_future_version_refused():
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
            before = mig.snapshot_state(conn)
            with pytest.raises(iface.IncompatibleSchemaVersion):
                mig.migrate(conn)
            assert mig.snapshot_state(conn) == before
            assert conn.execute('PRAGMA user_version').fetchone()[0] == 3
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03_m9_cp02_active_device_grant_uniqueness_enforced():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            with pytest.raises(sqlite3.IntegrityError, match='UNIQUE constraint failed'):
                conn.execute(
                    "INSERT INTO c02_device_grant (grant_id, user_id, tenant_id, "
                    "farm_id, plot_id, device_id, status, updated_tick) VALUES "
                    "('g-cp03-dup','nina','p5-ta','f1','p1','d1','active',90)")
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)
'''

#: CP03 mutants: id, description, target, original anchor, mutant, test.
MUTANTS = (
    {
        'mutant_id': 'M1_FK_PRECONDITION_REMOVED',
        'description': ('FK enforcement precondition removed from the connection '
                        'guard: migrate() runs on a connection with foreign_keys OFF'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    if conn.execute('PRAGMA foreign_keys').fetchone()[0] != 1:
        raise SchemaShapeError('foreign keys must be enabled on the connection')
""",
        'mutant': r"""    # CP03 M1: FK enforcement precondition removed
    if conn.execute('PRAGMA foreign_keys').fetchone()[0] != 999999:
        pass
""",
        'test_name': 'test_cp03_m1_fk_precondition_required',
        'expected_detection': 'migration proceeded with foreign key enforcement disabled',
    },
    {
        'mutant_id': 'M2_TRANSACTION_ROLLBACK_REMOVED',
        'description': ('rollback handler removed from the migration engine: an '
                        'injected failure leaves the transaction open and state dirty'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise
""",
        'mutant': r"""    except BaseException:
        # CP03 M2: rollback handler removed
        raise
""",
        'test_name': 'test_cp03_m2_fault_rolls_back_and_releases_transaction',
        'expected_detection': 'fault-injected migration did not roll back its transaction',
    },
    {
        'mutant_id': 'M3_WINDOWED_IDENTITY_RULE_NEUTERED',
        'description': ('legacy vent classification rule neutered: every vent_v1 '
                        'operation is treated as already windowed, so the non-terminal '
                        'legacy operation is never reconciled'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    if not isinstance(parts, list) or len(parts) != 3:
        return False
""",
        'mutant': r"""    # CP03 M3: windowed identity rule neutered
    return True
""",
        'test_name': 'test_cp03_m3_windowed_identity_reconciled',
        'expected_detection': 'blocked legacy operation silently omitted from reconciliation',
    },
    {
        'mutant_id': 'M4_CP02_CROP_FK_REMOVED',
        'description': ('composite crop foreign key removed from the rebuilt '
                        'c02_membership table: nested crop scope is no longer enforced'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    "  FOREIGN KEY(tenant_id, farm_id, plot_id) REFERENCES c02_plot(tenant_id, farm_id, plot_id),\n"
    "  FOREIGN KEY(tenant_id, farm_id, plot_id, crop_session_id) "
    "REFERENCES c02_crop_session(tenant_id, farm_id, plot_id, crop_session_id) "
    "ON UPDATE RESTRICT ON DELETE RESTRICT\n"
""",
        'mutant': r"""    "  FOREIGN KEY(tenant_id, farm_id, plot_id) REFERENCES c02_plot(tenant_id, farm_id, plot_id)\n"
""",
        'test_name': 'test_cp03_m4_cp02_membership_nested_crop_fk_enforced',
        'expected_detection': 'rebuild without the composite crop foreign key not refused',
    },
    {
        'mutant_id': 'M5_CP02_ACTIVE_LEVEL_UNIQUENESS_REMOVED',
        'description': ('partial unique index on active membership level made '
                        'non-unique: duplicate active membership at the same level accepted'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    "CREATE UNIQUE INDEX c03_c02_membership_active_level ON c02_membership "
""",
        'mutant': r"""    "CREATE INDEX c03_c02_membership_active_level ON c02_membership "
""",
        'test_name': 'test_cp03_m5_cp02_active_level_uniqueness_enforced',
        'expected_detection': 'duplicate active membership accepted at the same scope level',
    },
    {
        'mutant_id': 'M6_LIGHT_PROJECTION_CONSERVATION_REMOVED',
        'description': ('legacy light_samples projection conservation check '
                        'removed: a tampered after-snapshot passes conservation'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_conservation.py',
        'original': r"""            if sorted(new_rows, key=str) != sorted(expected_rows, key=str):
                problems.append('legacy light_samples projection mismatch')
""",
        'mutant': r"""            # CP03 M6: projection conservation check removed
            if False:
                problems.append('legacy light_samples projection mismatch')
""",
        'test_name': 'test_cp03_m6_conservation_detects_light_projection_tamper',
        'expected_detection': 'tampered light projection not flagged by conservation',
    },
    {
        'mutant_id': 'M7_CP02_STATUS_CHECK_REMOVED',
        'description': ('membership status CHECK constraint removed from the '
                        'rebuilt c02_membership table: an invalid status is accepted'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    "  status TEXT NOT NULL CHECK(status IN ('active','revoked','inactive')),\n"
""",
        'mutant': r"""    "  status TEXT NOT NULL,\n"
""",
        'test_name': 'test_cp03_m7_cp02_membership_status_check_enforced',
        'expected_detection': 'invalid membership status accepted after rebuild',
    },
    {
        'mutant_id': 'M8_FUTURE_VERSION_REFUSAL_REMOVED',
        'description': ('future-version guard neutered: a GreenhouseStore database '
                        'declaring user_version=3 is accepted and modified instead '
                        'of being refused as incompatible'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""        if uv > iface.GREENHOUSE_VENT_SCHEMA_VERSION:
            raise IncompatibleSchemaVersion(
                f'greenhouse vent schema version {uv} is newer than the supported '
                f'{iface.GREENHOUSE_VENT_SCHEMA_VERSION}; refusing to open or modify it')
""",
        'mutant': r"""        # CP03 M8: future-version guard removed
        if False:
            raise IncompatibleSchemaVersion('unreachable')
""",
        'test_name': 'test_cp03_m8_incompatible_future_version_refused',
        'expected_detection': 'unknown future schema version opened and modified',
    },
    {
        'mutant_id': 'M9_CP02_DEVICE_GRANT_UNIQUENESS_REMOVED',
        'description': ('partial unique index on active device grant made '
                        'non-unique: duplicate active device grant accepted'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    "CREATE UNIQUE INDEX c03_c02_device_grant_active ON c02_device_grant "
""",
        'mutant': r"""    "CREATE INDEX c03_c02_device_grant_active ON c02_device_grant "
""",
        'test_name': 'test_cp03_m9_cp02_active_device_grant_uniqueness_enforced',
        'expected_detection': 'duplicate active device grant accepted',
    },
)

_UNRELATED_ERROR_RE = re.compile(
    r'(SyntaxError|IndentationError|ImportError|ModuleNotFoundError|NameError|AttributeError)')


def _hash_tree(root: Path) -> dict:
    digest = {}
    for path in sorted(root.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            digest[path.relative_to(root).as_posix()] = hashlib.sha256(
                path.read_bytes()).hexdigest()
    return digest


def _extract_subject(repo_root: Path, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ['git', '-C', str(repo_root), 'archive', 'HEAD', *SUBJECT_TREES],
        check=True, capture_output=True,
    )
    tar_path = destination / 'subject.tar'
    tar_path.write_bytes(archive.stdout)
    subprocess.run(['tar', '-x', '-f', str(tar_path), '-C', str(destination)],
                   check=True, capture_output=True)
    tar_path.unlink()
    subject = destination / Path(BACKEND_PREFIX)
    if not subject.is_dir():
        raise RuntimeError('subject extraction did not produce the backend root')
    test_path = (subject / 'tests' / 'parallel' / 'p5_storage_auth'
                 / 'test_cp03_causal_subject.py')
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text(DISCRIMINATING_TEST, encoding='utf-8')
    return subject


def _run_test(subject: Path, test_name: str) -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, '-B', '-m', 'pytest', '--noconftest',
         f'tests/parallel/p5_storage_auth/test_cp03_causal_subject.py::{test_name}',
         '-q', '-p', 'no:cacheprovider'],
        cwd=str(subject), capture_output=True, text=True,
        env={**os.environ, 'PYTHONPATH': str(subject), 'PYTHONDONTWRITEBYTECODE': '1'},
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def run_mutant(repo_root: str | Path, definition: dict) -> dict:
    repo_root = Path(repo_root).resolve()
    workdir = Path(tempfile.mkdtemp(prefix='p5-cp03-causal-'))
    try:
        pristine = workdir / 'pristine'
        subject_pristine = _extract_subject(repo_root, pristine)
        pristine_hash = _hash_tree(subject_pristine)
        rc_pos, out_pos, err_pos = _run_test(subject_pristine, definition['test_name'])

        mutant = workdir / 'mutant'
        subject_mutant = _extract_subject(repo_root, mutant)
        target = subject_mutant / definition['target_relative']
        original_text = target.read_text(encoding='utf-8')
        if definition['original'] not in original_text:
            raise RuntimeError(f"anchor not found for {definition['mutant_id']}")
        mutated_text = original_text.replace(definition['original'], definition['mutant'], 1)
        if mutated_text == original_text:
            raise RuntimeError(
                f"mutant substitution changed nothing for {definition['mutant_id']}")
        target.write_text(mutated_text, encoding='utf-8')
        mutant_hash = _hash_tree(subject_mutant)
        rc_mut, out_mut, err_mut = _run_test(subject_mutant, definition['test_name'])

        rebuilt = workdir / 'rebuilt'
        subject_rebuilt = _extract_subject(repo_root, rebuilt)
        rebuilt_hash = _hash_tree(subject_rebuilt)
        rc_reb, out_reb, err_reb = _run_test(subject_rebuilt, definition['test_name'])

        changed_paths = sorted(
            k for k in set(pristine_hash) | set(mutant_hash)
            if pristine_hash.get(k) != mutant_hash.get(k)
        )
        combined_mut = out_mut + '\n' + err_mut
        unrelated_error = bool(_UNRELATED_ERROR_RE.search(combined_mut))
        detected = rc_mut != 0 and 'FAILED' in out_mut and not unrelated_error

        record = {
            'mutant_id': definition['mutant_id'],
            'description': definition['description'],
            'target_relative': definition['target_relative'],
            'discriminating_test': definition['test_name'],
            'expected_detection_reason': definition['expected_detection'],
            'mutated_paths': changed_paths,
            'pristine_exit': rc_pos,
            'pristine_output': out_pos[-400:],
            'mutant_exit': rc_mut,
            'mutant_output': out_mut[-800:],
            'mutant_distinguishable_unrelated_error': unrelated_error,
            'rebuilt_exit': rc_reb,
            'rebuilt_output': out_reb[-400:],
            'rebuilt_matches_pristine': rebuilt_hash == pristine_hash,
            'mutant_committed': False,
            'restored_identity': {
                'pristine_tree_sha256': hashlib.sha256(
                    hashlib.sha256(str(sorted(pristine_hash.items())).encode()).digest()
                ).hexdigest(),
                'rebuilt_matches_pristine': rebuilt_hash == pristine_hash,
            },
        }
        if rc_pos != 0:
            raise AssertionError(
                f"{definition['mutant_id']}: pristine test did not pass: {out_pos} {err_pos}")
        if not detected:
            raise AssertionError(
                f"{definition['mutant_id']}: mutant not detected as a behavioural failure "
                f"(exit={rc_mut}, unrelated_error={unrelated_error}): {out_mut} {err_mut}")
        if rc_reb != 0 or not record['rebuilt_matches_pristine']:
            raise AssertionError(
                f"{definition['mutant_id']}: rebuilt pristine test did not restore PASS")
        return record
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def run_campaign(repo_root: str | Path) -> dict:
    records = [run_mutant(repo_root, definition) for definition in MUTANTS]
    return {
        'campaign': 'cp03_storage_causal_mutations',
        'mutant_count': len(records),
        'mutants': records,
        'all_detected': all(
            r['mutant_exit'] != 0 and not r['mutant_distinguishable_unrelated_error']
            for r in records),
        'all_restored': all(
            r['rebuilt_exit'] == 0 and r['rebuilt_matches_pristine'] for r in records),
        'mutant_committed': False,
    }


__all__ = ['MUTANTS', 'run_mutant', 'run_campaign', 'DISCRIMINATING_TEST']
