"""CP01 bounded causal control — the denial test detects a neutralised enforcement.

The control extracts the pinned backend subject into a disposable /tmp copy,
neutralises ONE enforcement comparison in ``iot/f02_sessions.py`` inside that
copy, and asserts the SAME security predicate that passes on pristine source
FAILS on the mutant. A fresh pristine copy is then re-extracted and the
predicate must PASS again. The mutant is never written into the repository.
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
    assert record['pristine_positive_exit'] == 0
    assert record['pristine_positive_stdout'] == 'CAUSAL_DENIAL_DETECTED=YES'
    assert record['mutant_detected_exit'] == 1
    assert record['mutant_detected_stdout'] == 'CAUSAL_DENIAL_DETECTED=NO'
    assert record['rebuilt_positive_exit'] == 0
    assert record['rebuilt_positive_stdout'] == 'CAUSAL_DENIAL_DETECTED=YES'
    assert record['rebuilt_matches_pristine'] is True
    assert record['mutated_paths'] == ['iot/f02_sessions.py']
    assert record['mutant_committed'] is False
