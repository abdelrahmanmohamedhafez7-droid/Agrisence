"""Directive 04 CP03 correction causal controls (mutants never committed).

Proves the CP03 correction regressions (C03-R1/R2/R3) are DISCRIMINATING: for
each corrected enforcement seam, neutering the correction in a DISPOSABLE
``/tmp`` copy of the committed subject makes the same regression test FAIL,
while the pristine copy passes and a fresh pristine extraction restores the
pass.

Four-step discipline per mutant (identical to ``cp03_causal``):
  1. pristine copy -> discriminating test PASSES;
  2. single weakening -> the SAME test detects it (behavioural failure);
  3. the mutant's failure must not be an unrelated import/syntax/runtime error;
  4. fresh pristine copy -> PASS restored; the mutant is never committed.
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

DISCRIMINATING_TEST = '''"""CP03 correction causal discriminating tests (disposable copy only)."""
from __future__ import annotations

import sqlite3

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


def test_cp03dc_c1_conservation_failure_rolls_back(monkeypatch):
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            before = dg.logical_state(conn, tables=dg.table_names(conn))['digest']
            def _failed(*args, **kwargs):
                return {'passed': False, 'problems': ['INJECTED_GATE_FAILURE']}
            monkeypatch.setattr(cons, 'verify_migration', _failed)
            with pytest.raises(iface.ConservationError):
                mig.migrate(conn)
            assert conn.in_transaction is False
            after = dg.logical_state(conn, tables=dg.table_names(conn))['digest']
            assert before == after
            assert not any(mig.candidate_objects(conn).values())
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_c2_conservation_bypass_refused():
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        conn = _open(subject['db_path'])
        try:
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn, verify_conservation=False)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_c3_verifier_exception_rolls_back(monkeypatch):
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            def _boom(*args, **kwargs):
                raise RuntimeError('verifier_explosion_probe')
            monkeypatch.setattr(cons, 'verify_migration', _boom)
            with pytest.raises(RuntimeError):
                mig.migrate(conn)
            assert conn.in_transaction is False
            assert not any(mig.candidate_objects(conn).values())
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_c4_same_name_weakened_index_refused():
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
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_c5_dropped_history_trigger_refused():
    subject = subj.build_subject(iface.SCHEMA_CP02_FIXTURE)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            conn.execute('DROP TRIGGER c02_record_history_no_update')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_c6_weakened_candidate_view_refused():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            conn.execute('DROP VIEW c03_iot_plot_scope')
            conn.execute('CREATE VIEW c03_iot_plot_scope AS SELECT mode, '
                         'environment, tenant_id FROM iot_plot')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_c7_malformed_marker_metadata_refused():
    subject = subj.build_subject(iface.SCHEMA_F03_LEDGER)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            conn.execute('DROP TRIGGER c03_meta_no_update')
            conn.execute("UPDATE c03_schema_meta SET applied_at_utc='not-a-utc'")
            conn.execute(mig.META_TRIGGERS[0])
            with pytest.raises(iface.PartialCandidateStateError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)


def test_cp03dc_c8_embedded_greenhouse_trigger_drop_refused():
    subject = subj.build_subject(iface.SCHEMA_F02_IOT)
    try:
        conn = _open(subject['db_path'])
        try:
            mig.migrate(conn)
            conn.execute('DROP TRIGGER pump_stop_command_bindings_no_update')
            with pytest.raises(iface.SchemaShapeError):
                mig.migrate(conn)
        finally:
            conn.close()
    finally:
        subj.dispose_subject(subject)
'''

#: Correction mutants: id, description, target, original anchor, mutant, test.
MUTANTS = (
    {
        'mutant_id': 'DC1_CONSERVATION_GATE_RAISE_REMOVED',
        'description': ('pre-commit conservation gate refusal removed: a failed '
                        'conservation result no longer raises or rolls back - '
                        'the migration reports migrated with conservation failed'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""        if not conservation['passed']:
            raise ConservationError(
                'pre-commit conservation gate failed: '
                f'{conservation.get("problems")}')
""",
        'mutant': r"""        # CP03DC DC1: pre-commit conservation gate refusal removed
        if False:
            raise ConservationError('unreachable')
""",
        'test_name': 'test_cp03dc_c1_conservation_failure_rolls_back',
        'expected_detection': 'failed conservation did not raise/roll back',
    },
    {
        'mutant_id': 'DC2_CONSERVATION_BYPASS_REFUSAL_REMOVED',
        'description': ('mandatory-gate bypass refusal removed: '
                        'verify_conservation=False is accepted instead of refused'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    if verify_conservation is not True:
        raise SchemaShapeError(
            'conservation is a mandatory pre-commit gate; '
            'verify_conservation cannot be disabled')
""",
        'mutant': r"""    # CP03DC DC2: mandatory conservation bypass refusal removed
    if False:
        raise SchemaShapeError('unreachable')
""",
        'test_name': 'test_cp03dc_c2_conservation_bypass_refused',
        'expected_detection': 'verify_conservation=False accepted',
    },
    {
        'mutant_id': 'DC3_VERIFIER_ROLLBACK_REMOVED',
        'description': ('rollback handler removed from the migration engine: an '
                        'unexpected verifier exception leaves the transaction '
                        'open and the partial migration un-rolled-back'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise
""",
        'mutant': r"""    except BaseException:
        # CP03DC DC3: rollback handler removed
        raise
""",
        'test_name': 'test_cp03dc_c3_verifier_exception_rolls_back',
        'expected_detection': 'verifier exception did not roll back its transaction',
    },
    {
        'mutant_id': 'DC4_STRUCTURAL_COMPARISON_DISABLED',
        'description': ('exact structural/sql comparison reduced to object-name '
                        'membership: a same-name weakened candidate index is '
                        'accepted as a valid destination'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_schema_validation.py',
        'original': r"""    if missing or extra or sql_diffs or structural_diffs:
        raise SchemaShapeError(
""",
        'mutant': r"""    # CP03DC DC4: structural/sql differences ignored (name-only validation)
    if missing or extra:
        raise SchemaShapeError(
""",
        'test_name': 'test_cp03dc_c4_same_name_weakened_index_refused',
        'expected_detection': 'same-name weakened index accepted as valid destination',
    },
    {
        'mutant_id': 'DC5_MISSING_OBJECT_CHECK_DISABLED',
        'description': ('missing-object detection disabled in the structural '
                        'comparison: a dropped immutable history trigger is '
                        'accepted on reopen'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_schema_validation.py',
        'original': r"""    missing = sorted(k for k in reference if k not in act and k not in allow_missing)
""",
        'mutant': r"""    # CP03DC DC5: missing-object detection disabled
    missing = []
""",
        'test_name': 'test_cp03dc_c5_dropped_history_trigger_refused',
        'expected_detection': 'dropped history trigger accepted on reopen',
    },
    {
        'mutant_id': 'DC6_CANDIDATE_VIEW_DEFINITION_CHECK_DISABLED',
        'description': ('candidate view definition comparison disabled: a '
                        'weakened same-name scope view is accepted'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_schema_validation.py',
        'original': r"""    if normalize_sql(sql) != normalize_sql(expected_sql):
        raise SchemaShapeError(
""",
        'mutant': r"""    # CP03DC DC6: candidate view definition comparison disabled
    if False:
        raise SchemaShapeError(
""",
        'test_name': 'test_cp03dc_c6_weakened_candidate_view_refused',
        'expected_detection': 'weakened same-name candidate view accepted',
    },
    {
        'mutant_id': 'DC7_MARKER_METADATA_CHECK_DISABLED',
        'description': ('candidate marker metadata check disabled: a malformed '
                        'applied_at_utc marker row is accepted'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""    if not isinstance(applied_at, str) or not _UTC_RE.fullmatch(applied_at):
        raise PartialCandidateStateError(
            'candidate marker applied_at_utc is not a valid UTC instant')
""",
        'mutant': r"""    # CP03DC DC7: marker metadata validation disabled
    if False:
        raise PartialCandidateStateError('unreachable')
""",
        'test_name': 'test_cp03dc_c7_malformed_marker_metadata_refused',
        'expected_detection': 'malformed marker metadata accepted',
    },
    {
        'mutant_id': 'DC8_EMBEDDED_GREENHOUSE_VALIDATION_DISABLED',
        'description': ('F02 embedded GreenhouseStore structural validation '
                        'skipped: a dropped embedded stop-evidence trigger is '
                        'accepted on reopen'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp03_migration.py',
        'original': r"""        report['embedded_greenhouse'] = _validate_greenhouse_embedded_objects(conn)
""",
        'mutant': r"""        # CP03DC DC8: embedded greenhouse validation skipped
        report['embedded_greenhouse'] = {}
""",
        'test_name': 'test_cp03dc_c8_embedded_greenhouse_trigger_drop_refused',
        'expected_detection': 'dropped embedded greenhouse trigger accepted on reopen',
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
                 / 'test_cp03dc_causal_subject.py')
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text(DISCRIMINATING_TEST, encoding='utf-8')
    return subject


def _run_test(subject: Path, test_name: str) -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, '-B', '-m', 'pytest', '--noconftest',
         f'tests/parallel/p5_storage_auth/test_cp03dc_causal_subject.py::{test_name}',
         '-q', '-p', 'no:cacheprovider'],
        cwd=str(subject), capture_output=True, text=True,
        env={**os.environ, 'PYTHONPATH': str(subject), 'PYTHONDONTWRITEBYTECODE': '1'},
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def run_mutant(repo_root: str | Path, definition: dict) -> dict:
    repo_root = Path(repo_root).resolve()
    workdir = Path(tempfile.mkdtemp(prefix='p5-cp03dc-causal-'))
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
        mutated_text = original_text.replace(
            definition['original'], definition['mutant'], 1)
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
        'campaign': 'cp03_correction_causal_mutations',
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
