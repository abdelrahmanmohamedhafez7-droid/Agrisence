"""CP04 backup/restore/history/audit causal controls (mutants never committed).

Directive 04 §18: genuine discriminating mutations covering the applicable
CP04 enforcement seams - disabled backup integrity validation, disabled
schema/destination verification, missing revocation restore gate, missing
historical tenant-scope enforcement, and incorrect audit/history conservation
checks.

For each enforcement seam, neutralising it in a DISPOSABLE ``/tmp`` copy of the
committed subject makes the same discriminating control FAIL (behavioural
failure, not a runtime error), while the pristine copy passes and a fresh
pristine extraction restores the pass.

Four-step discipline per mutant (identical to ``cp03_causal`` and
``cp03_correction_causal``):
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

DISCRIMINATING_TEST = '''"""CP04 causal discriminating tests (disposable copy only)."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

import pytest

from scripts.parallel.p5_storage_auth import cp02_authorization as az
from scripts.parallel.p5_storage_auth import cp02_fixture_db as fx
from scripts.parallel.p5_storage_auth import cp02_interface as it
from scripts.parallel.p5_storage_auth import cp02_revocation as rev
from scripts.parallel.p5_storage_auth import cp03_digest as dg
from scripts.parallel.p5_storage_auth import cp03_migration as mig
from scripts.parallel.p5_storage_auth import cp04_backup as backup
from scripts.parallel.p5_storage_auth import cp04_interface as iface
from scripts.parallel.p5_storage_auth import cp04_restore as restore
from scripts.parallel.p5_storage_auth.cp02_principal import FixturePrincipalProvider

PROVIDER = FixturePrincipalProvider()
C = it.RequestClaims
TA = dict(tenant_id='p5-ta', farm_id='f1', plot_id='p1', crop_session_id='c1')


def _migrate(db_path):
    conn = sqlite3.connect(str(db_path), isolation_level=None)
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA busy_timeout=5000')
        mig.migrate(conn)
    finally:
        conn.close()


def _prepared_fixture():
    fixture = fx.create_fixture()
    _migrate(fixture['db_path'])
    bk = backup.backup_snapshot(
        fixture['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
    return fixture, bk


def _copy_backup(bk):
    target = Path(tempfile.mkdtemp(prefix='p5-cp04-restore-'))
    shutil.copyfile(bk['artifact_path'], target / iface.ARTIFACT_FILENAME)
    shutil.copyfile(bk['manifest_path'], target / iface.MANIFEST_FILENAME)
    return target


def _rewrite_manifest(backup_root, mutate=None, resign=True):
    path = backup_root / iface.MANIFEST_FILENAME
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if mutate is not None:
        manifest = mutate(manifest)
    if resign:
        core = backup._manifest_core(manifest)
        manifest['backup_id'] = hashlib.sha256(
            backup._canonical_json(core).encode('utf-8')).hexdigest()
    path.write_bytes(
        (json.dumps(manifest, indent=2, sort_keys=True) + '\\n').encode('utf-8'))
    return manifest


def test_cp04dc_m1_restore_refuses_wrong_artifact_sha256():
    fixture, bk = _prepared_fixture()
    tdir = None
    try:
        tdir = _copy_backup(bk)

        def _wrong_sha(m):
            m = json.loads(json.dumps(m))
            m['artifact']['sha256'] = '0' * 64
            return m

        _rewrite_manifest(tdir, mutate=_wrong_sha)
        with pytest.raises(iface.BackupIntegrityError):
            restored = restore.restore_backup(tdir)
            backup.dispose_root(restored['restored_root'])
    finally:
        if tdir is not None:
            backup.dispose_root(tdir)
        backup.dispose_root(bk['backup_root'])
        fx.dispose_fixture_root(fixture['root'])


def test_cp04dc_m2_restore_refuses_tampered_manifest_id():
    fixture, bk = _prepared_fixture()
    tdir = None
    try:
        tdir = _copy_backup(bk)

        def _tamper(m):
            m = json.loads(json.dumps(m))
            m['snapshot_at_utc'] = '2026-12-15T00:00:00Z'
            return m

        _rewrite_manifest(tdir, mutate=_tamper, resign=False)
        with pytest.raises(iface.BackupManifestError):
            restored = restore.restore_backup(tdir)
            backup.dispose_root(restored['restored_root'])
    finally:
        if tdir is not None:
            backup.dispose_root(tdir)
        backup.dispose_root(bk['backup_root'])
        fx.dispose_fixture_root(fixture['root'])


def test_cp04dc_m3_restore_schema_validation_enforced():
    fixture = fx.create_fixture()
    try:
        _migrate(fixture['db_path'])
        conn = sqlite3.connect(str(fixture['db_path']), isolation_level=None)
        try:
            conn.execute('DROP TRIGGER c02_record_no_reparent')
            with pytest.raises(iface.RestoreRefusedError):
                restore.verify_restored_schema(
                    conn, 'cp02_candidate_fixture',
                    {'state': 'complete', 'migration_needed': False})
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def test_cp04dc_m4_revocation_activation_gate_enforced():
    fixture = fx.create_fixture()
    bk = None
    restored = None
    try:
        _migrate(fixture['db_path'])
        rev.revoke_membership_on_connection(fixture['db_path'], 'm-alice')
        bk = backup.backup_snapshot(
            fixture['db_path'], snapshot_at_utc='2026-12-14T00:00:00Z')
        rev.revoke_membership_on_connection(fixture['db_path'], 'm-bob')
        restored = restore.restore_backup(
            bk['backup_root'], expected_manifest_sha256=bk['manifest_sha256'],
            current_authority_path=fixture['db_path'])
        assert restored['activation']['activation_state'] == iface.ACTIVATION_PENDING
        conn = sqlite3.connect(str(restored['restored_db_path']))
        try:
            with pytest.raises(iface.AuthorityActivationError):
                restore.activate_restored_authority(conn, manifest=restored['manifest'])
        finally:
            conn.close()
        conn = fx.open_connection(restored['restored_db_path'])
        try:
            result = az.op_detail(conn, provider=PROVIDER, context_ref=fx.CTX_BOB,
                                  claims=C(**TA, record_id='rec-1'), now_tick=50,
                                  correlation_id='cp04dc-m4')
            assert result.allowed is False and result.value is None
            assert result.decision.reason_class == it.DENY_RESTORED_AUTHORITY_NOT_ACTIVATED
        finally:
            conn.close()
    finally:
        if restored is not None:
            backup.dispose_root(restored['restored_root'])
        if bk is not None:
            backup.dispose_root(bk['backup_root'])
        fx.dispose_fixture_root(fixture['root'])


def test_cp04dc_m5_history_tenant_scope_enforced():
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute(
                'INSERT INTO c02_record_history (record_uid, record_id, tenant_id, '
                'farm_id, plot_id, crop_session_id, event, value, tick, actor, '
                "actor_domain, correlation_id) VALUES ('ruid-rec-1','rec-1','p5-tb',"
                "'f1','p1','c1','foreign-injected','x',99,'other-tenant',"
                "'fixture_seed','x-tenant')")
            conn.execute('COMMIT')
            result = az.op_history(
                conn, provider=PROVIDER, context_ref=fx.CTX_ALICE,
                claims=C(**TA, record_id='rec-1'), now_tick=50,
                correlation_id='cp04dc-m5')
            assert result.allowed is True
            events = [i['event'] for i in result.value['items']]
            assert events == ['created']
            assert result.value['total'] == 1
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])


def test_cp04dc_m6_history_digest_conservation_enforced():
    fixture, bk = _prepared_fixture()
    try:
        manifest = bk['manifest']
        hist = manifest['history_digests']
        assert set(hist) == {'c02_record_history', 'c02_auth_audit'}
        conn = sqlite3.connect(str(fixture['db_path']))
        try:
            expected = dg.table_digest(conn, 'c02_record_history')
        finally:
            conn.close()
        assert hist['c02_record_history'] == expected
        assert hist['c02_record_history']['row_count'] >= 1
    finally:
        backup.dispose_root(bk['backup_root'])
        fx.dispose_fixture_root(fixture['root'])


def test_cp04dc_m7_denied_audit_outcome_matches_decision():
    fixture = fx.create_fixture()
    try:
        conn = fx.open_connection(fixture['db_path'])
        try:
            result = az.op_history(
                conn, provider=PROVIDER, context_ref=fx.CTX_ERIN,
                claims=C(**TA, record_id='rec-1'), now_tick=50,
                correlation_id='cp04dc-m7')
            assert result.allowed is False
            audit = conn.execute(
                'SELECT outcome, reason_class FROM c02_auth_audit '
                'ORDER BY audit_seq DESC LIMIT 1').fetchone()
            assert audit['outcome'] == 'denied'
            assert audit['reason_class'] == result.decision.reason_class
        finally:
            conn.close()
    finally:
        fx.dispose_fixture_root(fixture['root'])
'''

#: CP04 causal mutants: id, description, target, original anchor, mutant, test.
MUTANTS = (
    {
        'mutant_id': 'M1_BACKUP_ARTIFACT_SHA256_CHECK_DISABLED',
        'description': ('restore artifact SHA256 verification disabled: a backup '
                        'whose manifest declares a different artifact hash is '
                        'accepted instead of refused'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp04_restore.py',
        'original': r"""    if artifact_sha != manifest['artifact']['sha256']:
        raise iface.BackupIntegrityError(
            'artifact SHA256 does not match the backup manifest')
""",
        'mutant': r"""    # CP04DC M1: artifact SHA256 verification against the manifest disabled
    if False:
        raise iface.BackupIntegrityError(
            'artifact SHA256 does not match the backup manifest')
""",
        'test_name': 'test_cp04dc_m1_restore_refuses_wrong_artifact_sha256',
        'expected_detection': 'wrong artifact SHA256 accepted by restore',
    },
    {
        'mutant_id': 'M2_MANIFEST_BACKUP_ID_CONSISTENCY_DISABLED',
        'description': ('manifest self-consistency check disabled: a tampered '
                        'manifest whose backup_id no longer binds the manifest '
                        'core is accepted'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp04_restore.py',
        'original': r"""    if manifest['backup_id'] != expected_id:
        raise iface.BackupManifestError(
            'backup_id does not match the manifest core (manifest tampered)')
""",
        'mutant': r"""    # CP04DC M2: manifest backup_id self-consistency check disabled
    if False:
        raise iface.BackupManifestError(
            'backup_id does not match the manifest core (manifest tampered)')
""",
        'test_name': 'test_cp04dc_m2_restore_refuses_tampered_manifest_id',
        'expected_detection': 'tampered manifest accepted by restore',
    },
    {
        'mutant_id': 'M3_RESTORE_SCHEMA_DESTINATION_VERIFICATION_DISABLED',
        'description': ('exact schema/destination verification disabled in '
                        'restore: a restored copy with a dropped producer '
                        'trigger is reported valid'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp04_restore.py',
        'original': r"""    try:
        description = mig.describe(conn)
        source = description['source']
        if candidate_state.get('state') == 'complete':
            report = mig.validate_candidate_destination(conn, source)
        else:
            report = mig.validate_source(conn, source)
    except (cp03_iface.UnknownSchemaError, cp03_iface.IncompatibleSchemaVersion) as exc:
        raise iface.RestoreRefusedError(
            f'restored schema is not a supported schema: {type(exc).__name__}: {exc}') from exc
    except cp03_iface.Cp03StorageError as exc:
        raise iface.RestoreRefusedError(
            f'restored schema failed exact validation: {type(exc).__name__}: {exc}') from exc
    return {'schema_validation': 'passed', 'report': report}
""",
        'mutant': r"""    # CP04DC M3: exact schema/destination verification disabled
    return {'schema_validation': 'passed', 'report': {'skipped': True}}
""",
        'test_name': 'test_cp04dc_m3_restore_schema_validation_enforced',
        'expected_detection': 'weakened restored schema reported valid',
    },
    {
        'mutant_id': 'M4_REVOCATION_RESTORE_ACTIVATION_GATE_REMOVED',
        'description': ('revocation restore gate removed: restored authority '
                        'that cannot be established as current is activated '
                        'instead of refused'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp04_restore.py',
        'original': r"""    if classification['activation_state'] in (
            iface.ACTIVATION_NOT_APPLICABLE,
            iface.ACTIVATION_VERIFIED_EQUALS_CURRENT,
            iface.ACTIVATION_VERIFIED_RECONCILED):
        return classification
    raise iface.AuthorityActivationError(
        f"authority activation refused: {classification['activation_state']} "
        f"({classification['evidence'].get('reason')})")
""",
        'mutant': r"""    # CP04DC M4: revocation/restore authority activation gate removed
    return classification
""",
        'test_name': 'test_cp04dc_m4_revocation_activation_gate_enforced',
        'expected_detection': 'pending restored authority activated without evidence',
    },
    {
        'mutant_id': 'M5_HISTORY_TENANT_SCOPE_FILTER_REMOVED',
        'description': ('historical tenant/scope predicates removed from the '
                        'history query: a foreign-tenant-stamped history row '
                        'for the same record_uid is disclosed'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_authorization.py',
        'original': r"""        scope_params = (scope['record_uid'], scope['tenant_id'], scope['farm_id'],
                        scope['plot_id'], scope['crop_session_id'])
        base = ('FROM c02_record_history WHERE record_uid=? AND tenant_id=? AND farm_id=? '
                'AND plot_id=? AND crop_session_id=?')
""",
        'mutant': r"""        scope_params = (scope['record_uid'], scope['tenant_id'], scope['farm_id'],
                        scope['plot_id'], scope['crop_session_id'])
        # CP04DC M5: tenant/scope predicates removed from the history query
        base = ('FROM c02_record_history WHERE record_uid=? AND ? IS NOT NULL '
                'AND ? IS NOT NULL AND ? IS NOT NULL AND ? IS NOT NULL')
""",
        'test_name': 'test_cp04dc_m5_history_tenant_scope_enforced',
        'expected_detection': 'foreign-tenant history row disclosed',
    },
    {
        'mutant_id': 'M6_HISTORY_DIGEST_CONSERVATION_DISABLED',
        'description': ('immutable history/audit digest conservation disabled: '
                        'the backup manifest carries no history digests, so '
                        'altered history/audit rows are not detected'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp04_backup.py',
        'original': r"""def _history_digests(conn, family: str, tables: list[str]) -> dict:
    present = set(tables)
    digests = {}
    for table in iface.FAMILY_HISTORY_TABLES.get(family, ()):
        if table in present:
            digests[table] = dg.table_digest(conn, table)
    return digests
""",
        'mutant': r"""def _history_digests(conn, family: str, tables: list[str]) -> dict:
    # CP04DC M6: immutable history/audit digest conservation disabled
    return {}
""",
        'test_name': 'test_cp04dc_m6_history_digest_conservation_enforced',
        'expected_detection': 'history digests missing from backup manifest',
    },
    {
        'mutant_id': 'M7_DENIED_AUDIT_OUTCOME_DECOUPLED_FROM_DECISION',
        'description': ('audit/decision conservation broken: a denied read '
                        'appends an audit row recording outcome allowed while '
                        'the returned decision is denied'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_authorization.py',
        'original': r"""    if pre_reason != ALLOW:
        audit = ev.audit(pre_reason, outcome='denied')
        _append_audit(conn, audit)
        return OpResult(_decision(pre_reason), audit)
""",
        'mutant': r"""    if pre_reason != ALLOW:
        # CP04DC M7: denied audit outcome decoupled from the decision
        audit = ev.audit(pre_reason, outcome='allowed')
        _append_audit(conn, audit)
        return OpResult(_decision(pre_reason), audit)
""",
        'test_name': 'test_cp04dc_m7_denied_audit_outcome_matches_decision',
        'expected_detection': 'denied decision audited as allowed',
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
                 / 'test_cp04dc_causal_subject.py')
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text(DISCRIMINATING_TEST, encoding='utf-8')
    return subject


def _run_test(subject: Path, test_name: str) -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, '-B', '-m', 'pytest', '--noconftest',
         f'tests/parallel/p5_storage_auth/test_cp04dc_causal_subject.py::{test_name}',
         '-q', '-p', 'no:cacheprovider'],
        cwd=str(subject), capture_output=True, text=True,
        env={**os.environ, 'PYTHONPATH': str(subject), 'PYTHONDONTWRITEBYTECODE': '1'},
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def run_mutant(repo_root: str | Path, definition: dict) -> dict:
    repo_root = Path(repo_root).resolve()
    workdir = Path(tempfile.mkdtemp(prefix='p5-cp04dc-causal-'))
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
        'campaign': 'cp04_causal_mutations',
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
