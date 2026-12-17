"""CP02 causal authorization mutation campaign (≥3 mutants, never committed).

Each mutant neutralises exactly ONE enforcement point in a DISPOSABLE copy
(``/tmp``) of the exact tested subject (lane ``scripts/`` + ``tests/`` and the
shared ``iot/`` / ``services/`` / ``api/`` trees extracted from HEAD via
``git archive``). The mutant is NEVER written into the repository.

Four-step discipline per mutant:
  1. pristine copy -> the discriminating test PASSES;
  2. single weakening applied to the copy -> the SAME test detects it (fails);
  3. distinguish unrelated runtime errors: the mutant's failure must be a
     behavioural ``AssertionError`` from the discriminating test, NOT an
     import/syntax/runtime error;
  4. fresh pristine copy (never restoring in place) -> the test PASSES again
     and its tree hash matches the first pristine copy.

The discriminating test is a small standalone pytest file written into the
disposable copy's ``tests/`` tree; it imports the module under test through the
package path with the copy root first on ``sys.path``. Mutants:

  M1  missing tenant boundary enforcement  -> ``cp02_authorization._resolve_hierarchy``
      accepts a plot under another tenant (scope substitution not refused).
  M2  missing current membership/revocation  -> ``cp02_authorization._resolve_membership``
      treats a ``revoked`` membership as active.
  M3  wrong principal-domain acceptance  -> ``cp02_principal.FixturePrincipalProvider.resolve``
      accepts a ``device_fixture`` session as a human principal.
"""
from __future__ import annotations

import hashlib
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

#: Trees extracted into the disposable subject copy.
SUBJECT_TREES = (
    BACKEND_PREFIX + '/scripts',
    BACKEND_PREFIX + '/tests',
    BACKEND_PREFIX + '/iot',
    BACKEND_PREFIX + '/services',
    BACKEND_PREFIX + '/api',
    BACKEND_PREFIX + '/contracts',
)

#: Discriminating test written into the copy. It contains three focused tests,
#: one per mutant; each is run independently by name.
DISCRIMINATING_TEST = '''"""CP02 causal discriminating test (written into the disposable copy only)."""
from __future__ import annotations

import sys

from scripts.parallel.p5_storage_auth import (
    cp02_authorization as az,
    cp02_fixture_db as fx,
    cp02_interface as it,
    cp02_principal as pr,
)


def _fixture():
    f = fx.create_fixture()
    conn = fx.open_connection(f['db_path'])
    return f, conn


def _close(f, conn):
    conn.close()
    fx.dispose_fixture_root(f['root'])


def test_cross_tenant_scope_is_denied():
    f, conn = _fixture()
    try:
        # dave is a tenant-B owner who claims tenant-A scope (p5-ta/f1/p1).
        claims = it.RequestClaims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                                  record_id='rec-1')
        result = az.op_detail(conn, provider=pr.FixturePrincipalProvider(),
                              context_ref=fx.CTX_DAVE, claims=claims, now_tick=50,
                              correlation_id='causal-m1')
        assert result.allowed is False
        assert result.decision.reason_class in (
            it.DENY_SCOPE_SUBSTITUTION, it.DENY_MEMBERSHIP_ABSENT,
            it.DENY_MEMBERSHIP_REVOKED, it.DENY_UNRESOLVED_RESOURCE)
        assert result.value is None
    finally:
        _close(f, conn)


def test_revoked_membership_is_denied():
    f, conn = _fixture()
    try:
        claims = it.RequestClaims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                                  crop_session_id='c1', record_id='rec-1')
        result = az.op_detail(conn, provider=pr.FixturePrincipalProvider(),
                              context_ref=fx.CTX_ERIN, claims=claims, now_tick=50,
                              correlation_id='causal-m2')
        assert result.allowed is False
        assert result.decision.reason_class == it.DENY_MEMBERSHIP_REVOKED
        assert result.value is None
    finally:
        _close(f, conn)


def test_device_domain_cannot_act_as_human():
    f, conn = _fixture()
    try:
        claims = it.RequestClaims(tenant_id='p5-ta', farm_id='f1', plot_id='p1',
                                  record_id='rec-1')
        result = az.op_detail(conn, provider=pr.FixturePrincipalProvider(),
                              context_ref=fx.CTX_DEVICE_SESSION, claims=claims,
                              now_tick=50, correlation_id='causal-m3')
        assert result.allowed is False
        assert result.decision.reason_class == it.DENY_PRINCIPAL_DOMAIN_WRONG
        assert result.value is None
    finally:
        _close(f, conn)
'''

#: Mutant definitions: id, description, relative path, original anchor, mutant
#: replacement, discriminating test name, expected detection reason.
MUTANTS = (
    {
        'mutant_id': 'M1_TENANT_BOUNDARY_REMOVED',
        'description': ('missing tenant boundary enforcement: membership lookup drops the '
                        'tenant predicate so another tenant\'s membership covers the claim'),
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_authorization.py',
        'original': ("        'SELECT membership_id, role, status, crop_session_id FROM c02_membership '\n"
                     "        'WHERE user_id=? AND tenant_id=? AND farm_id=? AND plot_id=?',\n"
                     "        (user_id, claims.tenant_id, claims.farm_id, claims.plot_id)).fetchall()"),
        'mutant': ("        'SELECT membership_id, role, status, crop_session_id FROM c02_membership '\n"
                   "        'WHERE user_id=? AND farm_id=? AND plot_id=?',  # CP02 M1: tenant predicate removed\n"
                   "        (user_id, claims.farm_id, claims.plot_id)).fetchall()"),
        'test_name': 'test_cross_tenant_scope_is_denied',
        'expected_detection': 'cross-tenant claim covered by another tenant\'s membership (tenant boundary missing)',
    },
    {
        'mutant_id': 'M2_REVOKED_MEMBERSHIP_ACCEPTED',
        'description': 'missing current membership/revocation enforcement: revoked counts as active',
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_authorization.py',
        'original': "    active = [r for r in relevant if r['status'] == 'active']",
        'mutant': "    active = [r for r in relevant if r['status'] in ('active', 'revoked')]  # CP02 M2",
        'test_name': 'test_revoked_membership_is_denied',
        'expected_detection': 'revoked membership authorized',
    },
    {
        'mutant_id': 'M3_DEVICE_DOMAIN_ACCEPTED_AS_HUMAN',
        'description': 'wrong principal-domain acceptance: device_fixture session treated as human',
        'target_relative': 'scripts/parallel/p5_storage_auth/cp02_principal.py',
        'original': ("        if domain == DEVICE_PRINCIPAL_DOMAIN:\n"
                     "            # A device-domain credential MUST NOT be accepted as a human\n"
                     "            # principal, even if its stored user_id names a human user.\n"
                     "            raise PrincipalResolutionRefused(\n"
                     "                DENY_PRINCIPAL_DOMAIN_WRONG,\n"
                     "                'device-domain auth session refused at the human principal seam')\n"
                     "        if domain != HUMAN_PRINCIPAL_DOMAIN:\n"
                     "            raise PrincipalResolutionRefused(\n"
                     "                DENY_PRINCIPAL_DOMAIN_WRONG, f'unexpected principal domain {domain!r}')"),
        'mutant': ("        # CP02 M3: principal-domain boundary neutralised; device session accepted as human.\n"
                   "        if domain not in (HUMAN_PRINCIPAL_DOMAIN, DEVICE_PRINCIPAL_DOMAIN):\n"
                   "            raise PrincipalResolutionRefused(\n"
                   "                DENY_PRINCIPAL_DOMAIN_WRONG, f'unexpected principal domain {domain!r}')\n"
                   "        domain = HUMAN_PRINCIPAL_DOMAIN"),
        'test_name': 'test_device_domain_cannot_act_as_human',
        'expected_detection': 'device-domain session accepted as a human principal',
    },
)

_UNRELATED_ERROR_RE = re.compile(r'(SyntaxError|IndentationError|ImportError|ModuleNotFoundError|NameError|AttributeError|TypeError: )')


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
    # Write the discriminating test into the copy's tests tree.
    test_path = subject / 'tests' / 'parallel' / 'p5_storage_auth' / 'test_cp02_causal_subject.py'
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text(DISCRIMINATING_TEST, encoding='utf-8')
    return subject


def _run_test(subject: Path, test_name: str) -> tuple[int, str, str]:
    env_path = str(subject)
    # ``--noconftest`` avoids loading the shared F04 tests/conftest.py in the
    # disposable copy (it transitively imports services/rules/models, which are
    # not part of this causal subject and are unrelated to the CP02 candidate).
    # The discriminating test is self-contained and imports via PYTHONPATH.
    proc = subprocess.run(
        [sys.executable, '-B', '-m', 'pytest', '--noconftest',
         f'tests/parallel/p5_storage_auth/test_cp02_causal_subject.py::{test_name}', '-q',
         '-p', 'no:cacheprovider'],
        cwd=str(subject), capture_output=True, text=True,
        env={**__import__('os').environ, 'PYTHONPATH': env_path, 'PYTHONDONTWRITEBYTECODE': '1'},
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def run_mutant(repo_root: str | Path, definition: dict) -> dict:
    """Run the 4-step discipline for one mutant definition."""
    repo_root = Path(repo_root).resolve()
    workdir = Path(tempfile.mkdtemp(prefix='p5-cp02-causal-'))
    try:
        # Step 1: pristine positive.
        pristine = workdir / 'pristine'
        subject_pristine = _extract_subject(repo_root, pristine)
        pristine_hash = _hash_tree(subject_pristine)
        rc_pos, out_pos, err_pos = _run_test(subject_pristine, definition['test_name'])

        # Step 2: single weakening in a fresh copy.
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

        # Step 4: fresh pristine copy (never restore in place).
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
                    hashlib.sha256(
                        str(sorted(pristine_hash.items())).encode()).digest()).hexdigest(),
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
    """Run all mutant definitions and return the campaign record."""
    records = [run_mutant(repo_root, definition) for definition in MUTANTS]
    return {
        'campaign': 'cp02_causal_authorization_mutations',
        'mutant_count': len(records),
        'mutants': records,
        'all_detected': all(r['mutant_exit'] != 0 and not r['mutant_distinguishable_unrelated_error']
                            for r in records),
        'all_restored': all(r['rebuilt_exit'] == 0 and r['rebuilt_matches_pristine'] for r in records),
        'mutant_committed': False,
    }


__all__ = ['MUTANTS', 'run_mutant', 'run_campaign', 'DISCRIMINATING_TEST']
