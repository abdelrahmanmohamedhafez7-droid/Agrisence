"""CP01 bounded causal control over a disposable copy of the subject.

The causal question: does the CP01 denial test actually detect the removal of
the specific enforcement, or would it pass against a permissive implementation?

This module builds a disposable copy of the exact executable subject OUTSIDE
the repository (``/tmp``), temporarily neutralises ONE enforcement point in that
copy, runs the central CP01 security predicate against the mutated copy and
asserts it FAILS, then rebuilds a pristine copy and asserts the predicate
PASSES again. The mutant is never written back into the repository.

The copy uses the SAME pinned source tree (HEAD tree), so it is the real source
subject and not a summary. Only one enforcement line is changed, and it is the
line the CP01 denial test is meant to exercise.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

#: Repository-relative prefix of the active backend root (relative to the repo
#: root). Used to extract the exact subject tree from the pinned commit.
BACKEND_PREFIX = (
    'Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/'
    'AgriSense_Unified_Integration_V2'
)

#: The single enforcement anchor the causal control neutralises.
#: In ``iot/f02_sessions.py`` ``Sessions._authority`` resolves the synthetic
#: principal against durable credential/node/tenant/deployment/binding state and
#: refuses a caller whose authoritative node does not match the claimed node.
#: The CP01 denial case ``claimed_node_mismatch`` depends on exactly the
#: ``claimed_node != rows[0][0]`` comparison. The mutant removes ONLY that
#: comparison; it keeps the row-count guard intact, so the predicate can still
#: detect an unknown principal -- the mutation isolates one denied claim.
TARGET_RELATIVE = 'iot/f02_sessions.py'
ORIGINAL_ANCHOR = ("if len(rows)!=1 or (claimed_node is not None and "
                   "claimed_node!=rows[0][0]):")
MUTANT_ANCHOR = ("if len(rows)!=1:  # CP01 causal mutant: claimed-node comparison "
                 "neutralised")

#: The security predicate, evaluated as a subprocess against the subject copy.
#: It returns exit 0 only when a MISMATCHED claimed node is correctly REFUSED.
#: (The same enrolled principal is used with a DIFFERENT claimed node so only
#: the claimed-node enforcement is under test.)
_PREDICATE = r'''
import os, sys, tempfile, shutil
sys.path.insert(0, sys.argv[1])
from iot.f02_database import create_new, ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, ChannelBinding, Registry, ResourceBinding, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal

root = tempfile.mkdtemp(prefix='p5-causal-')
os.chmod(root, 0o700)
lock = os.path.join(root, '.f02-b1-startup.lock')
fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600); os.close(fd)
try:
    create_new(root, environment='sim')
    def binding():
        return Binding(
            channels=(ChannelBinding('p5-chan-temp-1','p5-farm','p5-plot',
                hardware_inventory_ref='synthetic-hw-p5-1', measurement_type='temperature',
                native_unit='°C', canonical_unit='celsius', method='synthetic',
                profile_id='p5-profile', profile_version='1',
                verification_status='synthetic', telemetry=True),),
            resources=(ResourceBinding('pump','p5-farm','p5-plot',operation_evidence=True),
                       ResourceBinding('window','p5-farm','p5-plot','a'),
                       ResourceBinding('window','p5-farm','p5-plot','b')),
            heartbeat=True)
    with ManagedSimulation(root, environment='sim') as m:
        m.install_registry_extension(); m.install_b23_boundary()
        r = Registry(m, administrator=SyntheticAdministrator())
        r.create_tenant('p5-tenant'); r.register_plot('p5-tenant','p5-farm','p5-plot')
        r.enroll_node('p5-tenant','p5-node','main')
        r.register_credential('p5-node','p5-principal')
        r.transition_credential('p5-node',1,'active')
        r.activate_binding('p5-node', binding())
        r.transition_node('p5-node','active')
        s = Sessions(Registry(m, administrator=SyntheticAdministrator()))
        # The ENROLLED principal claims a DIFFERENT node than its authority.
        good = SyntheticPrincipal('sim','p5-principal',1)
        refused = False
        try:
            s.start_boot(good, 'p5-boot-1', 'p5-session-1',
                         authorization=SyntheticAdministrator(),
                         claimed_node='p5-node-other')
        except Exception:
            refused = True
        if not refused:
            print('CAUSAL_DENIAL_DETECTED=NO'); sys.exit(1)
        print('CAUSAL_DENIAL_DETECTED=YES'); sys.exit(0)
finally:
    shutil.rmtree(root, ignore_errors=True)
'''


def _hash_tree(root: Path) -> dict:
    digest = {}
    for path in sorted(root.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            rel = path.relative_to(root).as_posix()
            digest[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


def _extract_subject(repo_root: Path, destination: Path) -> None:
    """Extract the pinned commit's backend subtree into a disposable directory.

    The extraction is performed from the repository's own Git object database
    (``git archive`` of the checked-out HEAD) so it is exactly the pinned source.
    """
    destination.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ['git', '-C', str(repo_root), 'archive', 'HEAD', BACKEND_PREFIX],
        check=True, capture_output=True,
    )
    # ``tar -x`` from memory via a temp file; never leaves the repo.
    tar_path = destination / 'subject.tar'
    tar_path.write_bytes(archive.stdout)
    subprocess.run(['tar', '-x', '-f', str(tar_path), '-C', str(destination)],
                   check=True, capture_output=True)
    tar_path.unlink()
    subject = destination / Path(BACKEND_PREFIX)
    if not subject.is_dir():
        raise RuntimeError('subject extraction did not produce the backend root')
    return subject


def _run_predicate(subject: Path) -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, '-B', '-c', _PREDICATE, str(subject)],
        capture_output=True, text=True,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def run_causal_control(repo_root: str | Path) -> dict:
    """Run the bounded causal control and return an evidence record.

    Steps:
      1. Extract the pinned subject tree into a disposable /tmp directory.
      2. Positive control on the pristine copy: the denial predicate PASSES.
      3. Apply ONE enforcement-neutralising mutant to ``iot/f02_sessions.py`` in
         the disposable copy and assert the SAME predicate FAILS.
      4. Rebuild a pristine copy (never restoring the mutant in place) and
         assert the predicate PASSES again.
      5. Report the mutation applied, byte diffs, and the target-source digest.
    """
    repo_root = Path(repo_root).resolve()
    workdir = Path(tempfile.mkdtemp(prefix='p5-causal-work-'))
    try:
        # 1. pristine copy + positive
        pristine = workdir / 'pristine'
        subject_pristine = _extract_subject(repo_root, pristine)
        pristine_hash = _hash_tree(subject_pristine)
        rc_positive, out_positive, err_positive = _run_predicate(subject_pristine)

        # 2. mutant copy
        mutant = workdir / 'mutant'
        subject_mutant = _extract_subject(repo_root, mutant)
        target = subject_mutant / TARGET_RELATIVE
        original_text = target.read_text(encoding='utf-8')
        if ORIGINAL_ANCHOR not in original_text:
            raise RuntimeError('enforcement anchor not found in the pinned source')
        mutated_text = original_text.replace(ORIGINAL_ANCHOR, MUTANT_ANCHOR, 1)
        if mutated_text == original_text:
            raise RuntimeError('mutant substitution did not change the source')
        target.write_text(mutated_text, encoding='utf-8')
        mutant_hash = _hash_tree(subject_mutant)
        rc_mutant, out_mutant, err_mutant = _run_predicate(subject_mutant)

        # 3. rebuilt pristine copy (never restore in place; always a fresh copy)
        rebuilt = workdir / 'rebuilt'
        subject_rebuilt = _extract_subject(repo_root, rebuilt)
        rebuilt_hash = _hash_tree(subject_rebuilt)
        rc_rebuilt, out_rebuilt, err_rebuilt = _run_predicate(subject_rebuilt)

        changed_paths = sorted(
            k for k in set(pristine_hash) | set(mutant_hash)
            if pristine_hash.get(k) != mutant_hash.get(k)
        )

        record = {
            'target_relative': TARGET_RELATIVE,
            'original_anchor': ORIGINAL_ANCHOR,
            'mutant_anchor': MUTANT_ANCHOR,
            'mutated_paths': changed_paths,
            'pristine_positive_exit': rc_positive,
            'pristine_positive_stdout': out_positive,
            'pristine_positive_stderr': err_positive[:400],
            'mutant_detected_exit': rc_mutant,
            'mutant_detected_stdout': out_mutant,
            'mutant_detected_stderr': err_mutant[:400],
            'rebuilt_positive_exit': rc_rebuilt,
            'rebuilt_positive_stdout': out_rebuilt,
            'rebuilt_positive_stderr': err_rebuilt[:400],
            'rebuilt_matches_pristine': rebuilt_hash == pristine_hash,
            'mutant_committed': False,
        }
        if rc_positive != 0 or 'CAUSAL_DENIAL_DETECTED=YES' not in out_positive:
            raise AssertionError('pristine positive control failed')
        if rc_mutant == 0 or 'CAUSAL_DENIAL_DETECTED=NO' not in out_mutant:
            raise AssertionError('mutant was NOT detected by the security predicate')
        if rc_rebuilt != 0 or 'CAUSAL_DENIAL_DETECTED=YES' not in out_rebuilt:
            raise AssertionError('rebuilt pristine control did not restore PASS')
        if not record['rebuilt_matches_pristine']:
            raise AssertionError('rebuilt copy is not byte-identical to pristine')
        return record
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


__all__ = ['run_causal_control', 'BACKEND_PREFIX', 'TARGET_RELATIVE']
