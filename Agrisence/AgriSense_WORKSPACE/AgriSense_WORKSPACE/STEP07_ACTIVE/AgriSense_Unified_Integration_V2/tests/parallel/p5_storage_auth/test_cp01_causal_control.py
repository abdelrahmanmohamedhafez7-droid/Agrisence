"""CP01 bounded causal control — the denial test detects a neutralised enforcement.

The control extracts the pinned backend subject into a disposable /tmp copy,
neutralises ONE enforcement comparison in ``iot/f02_sessions.py`` inside that
copy, and asserts the SAME security predicate that passes on pristine source
FAILS on the mutant. A fresh pristine copy is then re-extracted and the
predicate must PASS again. The mutant is never written into the repository.

Directive 02 §5 hardening applies: the predicate distinguishes a TYPED
authorization refusal (``ProvisioningError`` / stable reason ``synthetic
authority unavailable``) from an unrelated exception, unexpected acceptance and
unexpected mutation. Valid authority must still succeed under the same fixtures,
and an unrelated injected error must never yield a false security PASS.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from scripts.parallel.p5_storage_auth import cp01_causal as causal


def _repo_root() -> Path:
    """Resolve the actual git repository root containing this test file."""
    probe = Path(__file__).resolve().parent
    proc = subprocess.run(
        ['git', '-C', str(probe), 'rev-parse', '--show-toplevel'],
        capture_output=True, text=True,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip()).resolve()
    # Fallback: walk upward for a .git directory.
    current = probe
    while current.parent != current:
        if (current / '.git').exists():
            return current
        current = current.parent
    raise RuntimeError('could not locate the git repository root')


def test_cp01_causal_mutant_is_detected_and_pristine_restored():
    record = causal.run_causal_control(_repo_root())
    assert record['pristine_positive_exit'] == causal.EXIT_TYPED_REFUSAL_OK
    assert record['pristine_parsed']['CAUSAL_DENIAL_DETECTED'] == 'YES'
    assert record['pristine_positive_stdout'].splitlines()[0] == 'CAUSAL_DENIAL_DETECTED=YES'
    assert record['mutant_detected_exit'] == causal.EXIT_UNEXPECTED_ACCEPTANCE
    assert record['mutant_parsed']['CAUSAL_UNEXPECTED_ACCEPTANCE'] == 'YES'
    assert record['mutant_parsed']['CAUSAL_DENIAL_DETECTED'] == 'NO'
    assert record['rebuilt_positive_exit'] == causal.EXIT_TYPED_REFUSAL_OK
    assert record['rebuilt_parsed']['CAUSAL_DENIAL_DETECTED'] == 'YES'
    assert record['rebuilt_parsed']['CAUSAL_REFUSAL_CLASS'] == 'TYPED'
    assert record['rebuilt_matches_pristine'] is True
    assert record['mutated_paths'] == ['iot/f02_sessions.py']
    assert record['mutant_committed'] is False


def test_cp01_causal_hardened_unrelated_error_cannot_false_pass():
    """An unrelated injected error must FAIL the control, never yield a false PASS."""
    record = causal.run_unrelated_error_control(_repo_root())
    assert record['false_security_pass'] is False
    assert record['classified_unrelated'] is True
    assert record['exit'] == causal.EXIT_UNRELATED_ERROR
    assert record['parsed']['CAUSAL_DENIAL_DETECTED'] == 'NO'
    assert record['parsed']['CAUSAL_UNRELATED_ERROR'] == 'YES'


def test_cp01_causal_hardened_expected_refusal_is_typed():
    """The pristine refusal must be the primitive's typed, stable-reason refusal."""
    record = causal.run_causal_control(_repo_root())
    assert record['hardened_predicate'] is True
    assert record['expected_refusal'] == {
        'type': 'ProvisioningError',
        'reason': 'synthetic authority unavailable',
    }
    parsed = record['pristine_parsed']
    assert parsed['CAUSAL_REFUSAL_CLASS'] == 'TYPED'
    assert parsed['CAUSAL_REFUSAL_TYPE'] == 'ProvisioningError'
    assert parsed['CAUSAL_REFUSAL_REASON'] == 'synthetic authority unavailable'
    assert parsed['CAUSAL_VALID_AUTHORITY_SUCCEEDED'] == 'YES'
    assert parsed['CAUSAL_STATE_MUTATED'] == 'NO'
    assert record['mutant_parsed']['CAUSAL_UNEXPECTED_ACCEPTANCE'] == 'YES'
    assert record['mutant_detected_exit'] == causal.EXIT_UNEXPECTED_ACCEPTANCE
