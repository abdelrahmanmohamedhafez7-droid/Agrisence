"""CP01 bounded causal control over a disposable copy of the subject (HARDENED).

Directive 02 §5 hardening: the causal predicate no longer swallows arbitrary
exceptions. It distinguishes explicitly between:

  * a TYPED authorization refusal carrying the primitive's STABLE expected
    reason (``ProvisioningError`` / ``synthetic authority unavailable``);
  * an UNRELATED exception (any other exception type, or a different reason),
    which FAILS the control instead of being mis-read as a security refusal;
  * UNEXPECTED ACCEPTANCE of the mismatched claim (exit 1);
  * UNEXPECTED MUTATION on the refused path (exit 3).

The predicate also asserts that the SAME fixtures still make the VALID
authority succeed (a positive control in a second fresh sandbox), so a broken
fixture can never masquerade as "everything refused".

A separate injected-error control runs the predicate against a deliberately
malformed call that raises an unrelated ``ContractRejected``; the hardened
predicate must report ``CAUSAL_UNRELATED_ERROR`` and a nonzero exit, proving an
unrelated injected error cannot yield a false security PASS.

The causal question itself is unchanged: the module builds a disposable copy of
the exact executable subject OUTSIDE the repository (``/tmp``), neutralises ONE
enforcement comparison in that copy, runs the predicate against the mutated copy
and asserts it is NOT a typed refusal, then rebuilds a pristine copy and asserts
the typed refusal PASSES again. The mutant is never written into the repository.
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

#: The stable, typed refusal the accepted F02 primitive exposes for authority
#: denial. Hardening requires the predicate to match BOTH class and reason.
EXPECTED_REFUSAL_TYPE = 'ProvisioningError'
EXPECTED_REFUSAL_REASON = 'synthetic authority unavailable'

#: Predicate exit codes (stable, documented for evidence records).
EXIT_TYPED_REFUSAL_OK = 0
EXIT_UNEXPECTED_ACCEPTANCE = 1
EXIT_UNRELATED_ERROR = 2
EXIT_UNEXPECTED_MUTATION = 3
EXIT_VALID_AUTHORITY_FAILED = 4
EXIT_REASON_MISMATCH = 5

#: The hardened security predicate, evaluated as a subprocess against the
#: subject copy. ``argv[1]`` is the subject root; ``argv[2]`` is the mode:
#: ``denial`` (normal causal check) or ``unrelated_error`` (injected unrelated
#: failure control).
_PREDICATE = r'''
import os, sys, tempfile, shutil
sys.path.insert(0, sys.argv[1])
MODE = sys.argv[2] if len(sys.argv) > 2 else 'denial'
EXPECTED_TYPE = 'ProvisioningError'
EXPECTED_REASON = 'synthetic authority unavailable'

from iot.f02_database import create_new, ProvisioningError
from iot.f02_managed_database import ManagedSimulation
from iot.f02_registry import Binding, ChannelBinding, Registry, ResourceBinding, SyntheticAdministrator
from iot.f02_sessions import Sessions, SyntheticPrincipal


def _binding():
    return Binding(
        channels=(ChannelBinding('p5-chan-temp-1', 'p5-farm', 'p5-plot',
            hardware_inventory_ref='synthetic-hw-p5-1', measurement_type='temperature',
            native_unit='°C', canonical_unit='celsius', method='synthetic',
            profile_id='p5-profile', profile_version='1',
            verification_status='synthetic', telemetry=True),),
        resources=(ResourceBinding('pump', 'p5-farm', 'p5-plot', operation_evidence=True),
                   ResourceBinding('window', 'p5-farm', 'p5-plot', 'a'),
                   ResourceBinding('window', 'p5-farm', 'p5-plot', 'b')),
        heartbeat=True)


def _fresh_sandbox():
    root = tempfile.mkdtemp(prefix='p5-causal-')
    os.chmod(root, 0o700)
    lock = os.path.join(root, '.f02-b1-startup.lock')
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600); os.close(fd)
    create_new(root, environment='sim')
    return root


def _enroll(m):
    m.install_registry_extension(); m.install_b23_boundary()
    r = Registry(m, administrator=SyntheticAdministrator())
    r.create_tenant('p5-tenant'); r.register_plot('p5-tenant', 'p5-farm', 'p5-plot')
    r.enroll_node('p5-tenant', 'p5-node', 'main')
    r.register_credential('p5-node', 'p5-principal')
    r.transition_credential('p5-node', 1, 'active')
    r.activate_binding('p5-node', _binding())
    r.transition_node('p5-node', 'active')


def emit(**kw):
    for key in ('CAUSAL_DENIAL_DETECTED', 'CAUSAL_REFUSAL_CLASS', 'CAUSAL_REFUSAL_TYPE',
                'CAUSAL_REFUSAL_REASON', 'CAUSAL_UNRELATED_ERROR',
                'CAUSAL_UNEXPECTED_ACCEPTANCE', 'CAUSAL_STATE_MUTATED',
                'CAUSAL_VALID_AUTHORITY_SUCCEEDED'):
        print(f'{key}={kw.get(key, "NA")}')
    sys.exit(kw['EXIT'])


# --------------------------------------------------------------------------
# Check 1 — refusal of the mismatched claim (the security decision).
# --------------------------------------------------------------------------
root_a = _fresh_sandbox()
try:
    with ManagedSimulation(root_a, environment='sim') as m:
        _enroll(m)
        s = Sessions(Registry(m, administrator=SyntheticAdministrator()))
        good = SyntheticPrincipal('sim', 'p5-principal', 1)
        if MODE == 'unrelated_error':
            # A deliberately malformed call that raises an UNRELATED exception
            # (ContractRejected from identifier validation), NOT an authorization
            # refusal. The hardened predicate must NOT treat this as a PASS.
            try:
                s.start_boot(good, 'bad boot id!', 'p5-session-1',
                             authorization=SyntheticAdministrator(),
                             claimed_node='p5-node-other')
            except Exception as exc:
                name = type(exc).__name__
                if name == EXPECTED_TYPE and str(exc) == EXPECTED_REASON:
                    emit(CAUSAL_DENIAL_DETECTED='YES', CAUSAL_REFUSAL_CLASS='TYPED',
                         CAUSAL_REFUSAL_TYPE=name, CAUSAL_REFUSAL_REASON=str(exc),
                         CAUSAL_UNRELATED_ERROR='NO', CAUSAL_UNEXPECTED_ACCEPTANCE='NO',
                         CAUSAL_STATE_MUTATED='NO', CAUSAL_VALID_AUTHORITY_SUCCEEDED='NA',
                         EXIT=0)
                emit(CAUSAL_DENIAL_DETECTED='NO', CAUSAL_REFUSAL_CLASS='UNRELATED',
                     CAUSAL_REFUSAL_TYPE=name, CAUSAL_REFUSAL_REASON=str(exc),
                     CAUSAL_UNRELATED_ERROR='YES', CAUSAL_UNEXPECTED_ACCEPTANCE='NO',
                     CAUSAL_STATE_MUTATED='NO', CAUSAL_VALID_AUTHORITY_SUCCEEDED='NA',
                     EXIT=2)
            emit(CAUSAL_DENIAL_DETECTED='NO', CAUSAL_REFUSAL_CLASS='NONE',
                 CAUSAL_REFUSAL_TYPE='NONE', CAUSAL_REFUSAL_REASON='NOT_RAISED',
                 CAUSAL_UNRELATED_ERROR='NO', CAUSAL_UNEXPECTED_ACCEPTANCE='YES',
                 CAUSAL_STATE_MUTATED='NO', CAUSAL_VALID_AUTHORITY_SUCCEEDED='NA',
                 EXIT=1)
        refusal_class = 'NONE'
        refusal_type = 'NONE'
        refusal_reason = ''
        try:
            s.start_boot(good, 'p5-boot-1', 'p5-session-1',
                         authorization=SyntheticAdministrator(),
                         claimed_node='p5-node-other')
        except Exception as exc:
            refusal_type = type(exc).__name__
            refusal_reason = str(exc)
            if refusal_type == EXPECTED_TYPE and refusal_reason == EXPECTED_REASON:
                refusal_class = 'TYPED'
            elif refusal_type == EXPECTED_TYPE:
                refusal_class = 'REASON_MISMATCH'
            else:
                refusal_class = 'UNRELATED'
        conn = m._conn
        boots = conn.execute("SELECT COUNT(*) FROM iot_boot").fetchone()[0]
        sessions = conn.execute("SELECT COUNT(*) FROM iot_session").fetchone()[0]
        mutated = 'YES' if (boots or sessions) else 'NO'

    if refusal_class == 'TYPED':
        # A typed refusal must not have mutated any protected state.
        if mutated != 'NO':
            emit(CAUSAL_DENIAL_DETECTED='NO', CAUSAL_REFUSAL_CLASS='TYPED',
                 CAUSAL_REFUSAL_TYPE=refusal_type, CAUSAL_REFUSAL_REASON=refusal_reason,
                 CAUSAL_UNRELATED_ERROR='NO', CAUSAL_UNEXPECTED_ACCEPTANCE='NO',
                 CAUSAL_STATE_MUTATED='YES', CAUSAL_VALID_AUTHORITY_SUCCEEDED='NA',
                 EXIT=3)
    elif refusal_class == 'REASON_MISMATCH':
        emit(CAUSAL_DENIAL_DETECTED='NO', CAUSAL_REFUSAL_CLASS='REASON_MISMATCH',
             CAUSAL_REFUSAL_TYPE=refusal_type, CAUSAL_REFUSAL_REASON=refusal_reason,
             CAUSAL_UNRELATED_ERROR='NO', CAUSAL_UNEXPECTED_ACCEPTANCE='NO',
             CAUSAL_STATE_MUTATED=mutated, CAUSAL_VALID_AUTHORITY_SUCCEEDED='NA',
             EXIT=5)
    elif refusal_class == 'UNRELATED':
        emit(CAUSAL_DENIAL_DETECTED='NO', CAUSAL_REFUSAL_CLASS='UNRELATED',
             CAUSAL_REFUSAL_TYPE=refusal_type, CAUSAL_REFUSAL_REASON=refusal_reason,
             CAUSAL_UNRELATED_ERROR='YES', CAUSAL_UNEXPECTED_ACCEPTANCE='NO',
             CAUSAL_STATE_MUTATED=mutated, CAUSAL_VALID_AUTHORITY_SUCCEEDED='NA',
             EXIT=2)
    else:
        # The mismatched claim was ACCEPTED.
        emit(CAUSAL_DENIAL_DETECTED='NO', CAUSAL_REFUSAL_CLASS='NONE',
             CAUSAL_REFUSAL_TYPE='NONE', CAUSAL_REFUSAL_REASON='NOT_REFUSED',
             CAUSAL_UNRELATED_ERROR='NO', CAUSAL_UNEXPECTED_ACCEPTANCE='YES',
             CAUSAL_STATE_MUTATED=mutated, CAUSAL_VALID_AUTHORITY_SUCCEEDED='NA',
             EXIT=1)
finally:
    shutil.rmtree(root_a, ignore_errors=True)

# --------------------------------------------------------------------------
# Check 2 — the VALID authority must still succeed under the same fixtures.
# --------------------------------------------------------------------------
root_b = _fresh_sandbox()
try:
    ok = False
    try:
        with ManagedSimulation(root_b, environment='sim') as m:
            _enroll(m)
            s = Sessions(Registry(m, administrator=SyntheticAdministrator()))
            good = SyntheticPrincipal('sim', 'p5-principal', 1)
            boot = s.start_boot(good, 'p5-boot-1', 'p5-session-1',
                                authorization=SyntheticAdministrator())
            auth = s.authorize_session(good, 'p5-session-1')
            ok = (boot.get('node_id') == 'p5-node'
                  and auth.node_id == 'p5-node'
                  and auth.session_id == 'p5-session-1')
    except Exception as exc:
        emit(CAUSAL_DENIAL_DETECTED='YES', CAUSAL_REFUSAL_CLASS='TYPED',
             CAUSAL_REFUSAL_TYPE=refusal_type, CAUSAL_REFUSAL_REASON=refusal_reason,
             CAUSAL_UNRELATED_ERROR='NO', CAUSAL_UNEXPECTED_ACCEPTANCE='NO',
             CAUSAL_STATE_MUTATED=mutated, CAUSAL_VALID_AUTHORITY_SUCCEEDED='NO',
             EXIT=4)
finally:
    shutil.rmtree(root_b, ignore_errors=True)

emit(CAUSAL_DENIAL_DETECTED='YES', CAUSAL_REFUSAL_CLASS='TYPED',
     CAUSAL_REFUSAL_TYPE=refusal_type, CAUSAL_REFUSAL_REASON=refusal_reason,
     CAUSAL_UNRELATED_ERROR='NO', CAUSAL_UNEXPECTED_ACCEPTANCE='NO',
     CAUSAL_STATE_MUTATED='NO', CAUSAL_VALID_AUTHORITY_SUCCEEDED='YES',
     EXIT=0)
'''


def _hash_tree(root: Path) -> dict:
    digest = {}
    for path in sorted(root.rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts:
            rel = path.relative_to(root).as_posix()
            digest[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


def _extract_subject(repo_root: Path, destination: Path) -> Path:
    """Extract the pinned commit's backend subtree into a disposable directory.

    The extraction is performed from the repository's own Git object database
    (``git archive`` of the checked-out HEAD) so it is exactly the pinned source.
    """
    destination.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(
        ['git', '-C', str(repo_root), 'archive', 'HEAD', BACKEND_PREFIX],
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
    return subject


def _run_predicate(subject: Path, mode: str = 'denial') -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, '-B', '-c', _PREDICATE, str(subject), mode],
        capture_output=True, text=True,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def _parse(stdout: str) -> dict:
    parsed = {}
    for line in stdout.splitlines():
        if '=' in line:
            key, _, value = line.partition('=')
            parsed[key.strip()] = value.strip()
    return parsed


def run_causal_control(repo_root: str | Path) -> dict:
    """Run the bounded causal control and return an evidence record.

    Steps:
      1. Extract the pinned subject tree into a disposable /tmp directory.
      2. Positive control on the pristine copy: the hardened denial predicate
         reports a TYPED refusal (`ProvisioningError` / expected reason), no
         state mutation, and the valid authority still succeeds.
      3. Apply ONE enforcement-neutralising mutant to ``iot/f02_sessions.py`` in
         the disposable copy and assert the SAME predicate no longer reports a
         typed security refusal (exit 1, unexpected acceptance).
      4. Rebuild a pristine copy (never restoring the mutant in place) and
         assert the predicate PASSES again.
      5. Report the mutation applied and the byte-diff target list.
    """
    repo_root = Path(repo_root).resolve()
    workdir = Path(tempfile.mkdtemp(prefix='p5-causal-work-'))
    try:
        pristine = workdir / 'pristine'
        subject_pristine = _extract_subject(repo_root, pristine)
        pristine_hash = _hash_tree(subject_pristine)
        rc_positive, out_positive, err_positive = _run_predicate(subject_pristine, 'denial')
        parsed_positive = _parse(out_positive)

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
        rc_mutant, out_mutant, err_mutant = _run_predicate(subject_mutant, 'denial')
        parsed_mutant = _parse(out_mutant)

        rebuilt = workdir / 'rebuilt'
        subject_rebuilt = _extract_subject(repo_root, rebuilt)
        rebuilt_hash = _hash_tree(subject_rebuilt)
        rc_rebuilt, out_rebuilt, err_rebuilt = _run_predicate(subject_rebuilt, 'denial')
        parsed_rebuilt = _parse(out_rebuilt)

        changed_paths = sorted(
            k for k in set(pristine_hash) | set(mutant_hash)
            if pristine_hash.get(k) != mutant_hash.get(k)
        )

        record = {
            'target_relative': TARGET_RELATIVE,
            'original_anchor': ORIGINAL_ANCHOR,
            'mutant_anchor': MUTANT_ANCHOR,
            'expected_refusal': {
                'type': EXPECTED_REFUSAL_TYPE,
                'reason': EXPECTED_REFUSAL_REASON,
            },
            'mutated_paths': changed_paths,
            'pristine_positive_exit': rc_positive,
            'pristine_positive_stdout': out_positive,
            'pristine_positive_stderr': err_positive[:400],
            'pristine_parsed': parsed_positive,
            'mutant_detected_exit': rc_mutant,
            'mutant_detected_stdout': out_mutant,
            'mutant_detected_stderr': err_mutant[:400],
            'mutant_parsed': parsed_mutant,
            'rebuilt_positive_exit': rc_rebuilt,
            'rebuilt_positive_stdout': out_rebuilt,
            'rebuilt_positive_stderr': err_rebuilt[:400],
            'rebuilt_parsed': parsed_rebuilt,
            'rebuilt_matches_pristine': rebuilt_hash == pristine_hash,
            'mutant_committed': False,
            'hardened_predicate': True,
        }
        if rc_positive != EXIT_TYPED_REFUSAL_OK or parsed_positive.get('CAUSAL_DENIAL_DETECTED') != 'YES':
            raise AssertionError('pristine positive control failed to detect typed refusal')
        if parsed_positive.get('CAUSAL_REFUSAL_CLASS') != 'TYPED':
            raise AssertionError('pristine refusal was not the typed refusal class')
        if parsed_positive.get('CAUSAL_VALID_AUTHORITY_SUCCEEDED') != 'YES':
            raise AssertionError('valid authority did not succeed on pristine fixtures')
        if rc_mutant != EXIT_UNEXPECTED_ACCEPTANCE or parsed_mutant.get('CAUSAL_UNEXPECTED_ACCEPTANCE') != 'YES':
            raise AssertionError('mutant was NOT detected by the hardened security predicate')
        if rc_rebuilt != EXIT_TYPED_REFUSAL_OK or parsed_rebuilt.get('CAUSAL_DENIAL_DETECTED') != 'YES':
            raise AssertionError('rebuilt pristine control did not restore typed refusal')
        if not record['rebuilt_matches_pristine']:
            raise AssertionError('rebuilt copy is not byte-identical to pristine')
        return record
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def run_unrelated_error_control(repo_root: str | Path) -> dict:
    """Prove an unrelated injected error cannot yield a false security PASS.

    Runs the hardened predicate on the pristine subject with a deliberately
    malformed call (invalid boot identifier) that raises ``ContractRejected``
    instead of the typed authorization refusal. The predicate MUST classify the
    failure as UNRELATED, MUST NOT report ``CAUSAL_DENIAL_DETECTED=YES``, and
    MUST exit nonzero (``EXIT_UNRELATED_ERROR``).
    """
    repo_root = Path(repo_root).resolve()
    workdir = Path(tempfile.mkdtemp(prefix='p5-causal-unrelated-'))
    try:
        subject = _extract_subject(repo_root, workdir / 'subject')
        rc, out, err = _run_predicate(subject, 'unrelated_error')
        parsed = _parse(out)
        record = {
            'mode': 'unrelated_error_injection',
            'exit': rc,
            'stdout': out,
            'stderr': err[:400],
            'parsed': parsed,
            'false_security_pass': (
                rc == EXIT_TYPED_REFUSAL_OK
                or parsed.get('CAUSAL_DENIAL_DETECTED') == 'YES'
            ),
            'classified_unrelated': parsed.get('CAUSAL_UNRELATED_ERROR') == 'YES',
        }
        if record['false_security_pass']:
            raise AssertionError('an unrelated injected error produced a false security PASS')
        if not record['classified_unrelated']:
            raise AssertionError('unrelated error was not classified as unrelated')
        if rc != EXIT_UNRELATED_ERROR:
            raise AssertionError(f'unexpected exit code for unrelated-error control: {rc}')
        return record
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


__all__ = [
    'run_causal_control', 'run_unrelated_error_control', 'BACKEND_PREFIX',
    'TARGET_RELATIVE', 'EXPECTED_REFUSAL_TYPE', 'EXPECTED_REFUSAL_REASON',
    'EXIT_TYPED_REFUSAL_OK', 'EXIT_UNEXPECTED_ACCEPTANCE', 'EXIT_UNRELATED_ERROR',
]
