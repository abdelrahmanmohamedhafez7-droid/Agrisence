"""Directive 03 correction causal controls (mutants never committed).

Proves the CP02 correction regressions are DISCRIMINATING: for each corrected
enforcement seam, neutralising the correction in a DISPOSABLE ``/tmp`` copy of
the committed subject makes the same regression test FAIL, while the pristine
copy passes and a fresh pristine extraction restores the pass.

Four-step discipline per mutant (identical to ``cp02_causal``):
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
)

DISCRIMINATING_TEST = '''"""Directive 03 correction causal discriminating test (copy only)."""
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


def test_c02_r1_invalid_pagination_is_denied_without_allow_audit():
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            result = az.op_list(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                claims=C(**TA), now_tick=50, correlation_id='m4',
                                pagination={'limit': 0, 'offset': 0})
            rows = conn.execute(
                'SELECT outcome, reason_class FROM c02_auth_audit ORDER BY audit_seq').fetchall()
            assert result.allowed is False
            assert result.decision.reason_class == it.DENY_MALFORMED_REQUEST
            assert result.value is None
            assert [(r[0], r[1]) for r in rows] == [('denied', it.DENY_MALFORMED_REQUEST)]
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r3_closed_crop_is_denied_without_optional_claim():
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute("UPDATE c02_crop_session SET status='closed' WHERE tenant_id='p5-ta' "
                         "AND farm_id='f1' AND plot_id='p1' AND crop_session_id='c1'")
            conn.execute('COMMIT')
            result = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                  claims=C(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                                           record_id='rec-1'), now_tick=50,
                                  correlation_id='m5')
            assert result.allowed is False
            assert result.decision.reason_class == it.DENY_RESOURCE_INACTIVE
            assert result.value is None
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def test_c02_r4_revocation_before_finalize_denies_read():
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            def revoke_now():
                c2 = fx.open_connection(fixture['db_path'], busy_timeout_ms=5000)
                try:
                    c2.execute('BEGIN IMMEDIATE')
                    c2.execute("UPDATE c02_membership SET status='revoked', "
                               "updated_tick=updated_tick+1 WHERE membership_id='m-alice'")
                    c2.execute('COMMIT')
                finally:
                    c2.close()

            result = az.op_export(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                                  claims=C(**TA), now_tick=50, correlation_id='m6',
                                  after_authorize_hook=revoke_now)
            rows = conn.execute(
                'SELECT outcome, reason_class FROM c02_auth_audit ORDER BY audit_seq').fetchall()
            assert result.allowed is False
            assert result.decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
            assert result.value is None
            assert [(r[0], r[1]) for r in rows] == [('denied', it.DENY_MEMBERSHIP_REVOKED)]
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def test_c02_audit_write_failure_rolls_back_mutation():
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            conn.execute("CREATE TRIGGER c02_audit_inject_fail BEFORE INSERT ON c02_auth_audit "
                         "BEGIN SELECT RAISE(ABORT,'injected audit write failure'); END")
            before = fx.domain_digest(conn)['digest']
            with pytest.raises(sqlite3.DatabaseError):
                az.op_update(conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                             claims=C(**TA, record_id='rec-2'), now_tick=50,
                             correlation_id='m7', new_value='moisture=0.91')
            assert fx.domain_digest(conn)['digest'] == before
            assert conn.execute(
                "SELECT value FROM c02_record WHERE record_id='rec-2'").fetchone()[0] == 'moisture=0.34'
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])
'''

#: Correction mutants: id, description, target, original anchor, mutant, test.
MUTANTS = (
    {
        'mutant_id': 'M4_OPERATION_INPUT_CHECK_REMOVED',
        'description': ('operation input check removed from the decision pipeline: invalid '
                        'pagination no longer denies and would be recorded as an ALLOW audit'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_authorization.py',
        'original': ("    if operation_check is not None:\n"
                     "        op_error = operation_check(scope)\n"
                     "        if op_error is not None:\n"
                     "            return op_error, scope\n"),
        'mutant': ("    # CP03DC M4: operation input check removed\n"
                   "    if False and operation_check is not None:\n"
                   "        op_error = operation_check(scope)\n"
                   "        if op_error is not None:\n"
                   "            return op_error, scope\n"),
        'test_name': 'test_c02_r1_invalid_pagination_is_denied_without_allow_audit',
        'expected_detection': 'invalid pagination allowed (operation input validation removed)',
    },
    {
        'mutant_id': 'M5_EFFECTIVE_ANCESTRY_CROP_CHECK_REMOVED',
        'description': ('effective record-ancestry crop lifecycle check removed: omitting the '
                        'optional crop claim skips the closed-crop denial'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_authorization.py',
        'original': ("        effective_crop = record['crop_session_id']\n"
                     "        if claims.crop_session_id is None:\n"
                     "            crop = conn.execute(\n"
                     "                'SELECT status FROM c02_crop_session WHERE tenant_id=? AND farm_id=? '\n"
                     "                'AND plot_id=? AND crop_session_id=?',\n"
                     "                (tenant_id, farm_id, plot_id, effective_crop)).fetchone()\n"
                     "            if crop is None:\n"
                     "                return DENY_UNRESOLVED_RESOURCE, scope\n"
                     "            if crop['status'] != 'active' and not (\n"
                     "                    historical_read and crop['status'] == 'closed'):\n"
                     "                return DENY_RESOURCE_INACTIVE, scope\n"
                     "            scope['crop_session_id'] = effective_crop\n"),
        'mutant': ("        effective_crop = record['crop_session_id']\n"
                   "        # CP03DC M5: effective crop lifecycle check removed\n"
                   "        scope['crop_session_id'] = effective_crop\n"),
        'test_name': 'test_c02_r3_closed_crop_is_denied_without_optional_claim',
        'expected_detection': 'closed crop session allowed when the optional crop claim is omitted',
    },
    {
        'mutant_id': 'M6_READ_FINALIZE_REVERIFY_REMOVED',
        'description': ('read finalization re-verification removed: the pre-check decision is '
                        'reused as a permit, so a revocation committed before the finalizing '
                        'write lock is not respected and protected data is returned'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_authorization.py',
        'original': ("        reason, scope = _authorize(conn, ev_final, provider=provider,\n"
                     "                                   context_ref=context_ref, now_tick=now_tick,\n"
                     "                                   operation_check=operation_check,\n"
                     "                                   expected_record_uid=expected_record_uid)\n"
                     "        if reason != ALLOW:\n"),
        'mutant': ("        # CP03DC M6: pre-check decision reused as a permit\n"
                   "        reason, scope = pre_reason, pre_scope\n"
                   "        if False:\n"),
        'test_name': 'test_c02_r4_revocation_before_finalize_denies_read',
        'expected_detection': 'revocation committed before the read linearization point ignored',
    },
    {
        'mutant_id': 'M7_MUTATION_AUDIT_NOT_ATOMIC',
        'description': ('mutation committed before the mandatory success audit is appended: an '
                        'audit-write failure leaves a committed mutation without provenance'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_authorization.py',
        'original': ("        value = mutation(ev, scope)\n"
                     "        audit = ev.audit(ALLOW, outcome='allowed')\n"
                     "        _append_audit(conn, audit)\n"
                     "        conn.execute('COMMIT')\n"),
        'mutant': ("        value = mutation(ev, scope)\n"
                   "        # CP03DC M7: mutation committed before its success audit\n"
                   "        conn.execute('COMMIT')\n"
                   "        audit = ev.audit(ALLOW, outcome='allowed')\n"
                   "        _append_audit(conn, audit)\n"),
        'test_name': 'test_c02_audit_write_failure_rolls_back_mutation',
        'expected_detection': 'committed mutation without its mandatory audit row',
    },
)

_UNRELATED_ERROR_RE = re.compile(
    r'(SyntaxError|IndentationError|ImportError|ModuleNotFoundError|NameError|AttributeError)')


def _hash_tree(root: Path) -> dict:
    digest = {}
    for path in sorted(root.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            digest[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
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
    test_path = subject / 'tests' / 'parallel' / 'p5_storage_auth' / 'test_cp02dc_causal_subject.py'
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text(DISCRIMINATING_TEST, encoding='utf-8')
    return subject


def _run_test(subject: Path, test_name: str) -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, '-B', '-m', 'pytest', '--noconftest',
         f'tests/parallel/p5_storage_auth/test_cp02dc_causal_subject.py::{test_name}', '-q',
         '-p', 'no:cacheprovider'],
        cwd=str(subject), capture_output=True, text=True,
        env={**os.environ, 'PYTHONPATH': str(subject), 'PYTHONDONTWRITEBYTECODE': '1'},
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def run_mutant(repo_root: str | Path, definition: dict) -> dict:
    repo_root = Path(repo_root).resolve()
    workdir = Path(tempfile.mkdtemp(prefix='p5-cp02dc-causal-'))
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
            raise RuntimeError(f"mutant substitution changed nothing for {definition['mutant_id']}")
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
            raise AssertionError(f"{definition['mutant_id']}: pristine test did not pass: {out_pos} {err_pos}")
        if not detected:
            raise AssertionError(
                f"{definition['mutant_id']}: mutant not detected as a behavioural failure "
                f"(exit={rc_mut}, unrelated_error={unrelated_error}): {out_mut} {err_mut}")
        if rc_reb != 0 or not record['rebuilt_matches_pristine']:
            raise AssertionError(f"{definition['mutant_id']}: rebuilt pristine test did not restore PASS")
        return record
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def run_campaign(repo_root: str | Path) -> dict:
    records = [run_mutant(repo_root, definition) for definition in MUTANTS]
    return {
        'campaign': 'cp02_correction_causal_mutations',
        'mutant_count': len(records),
        'mutants': records,
        'all_detected': all(r['mutant_exit'] != 0 and not r['mutant_distinguishable_unrelated_error']
                            for r in records),
        'all_restored': all(r['rebuilt_exit'] == 0 and r['rebuilt_matches_pristine'] for r in records),
        'mutant_committed': False,
    }


__all__ = ['MUTANTS', 'run_mutant', 'run_campaign', 'DISCRIMINATING_TEST']
