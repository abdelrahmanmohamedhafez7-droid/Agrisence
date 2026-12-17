"""CP03 causal storage/constraint mutation campaign (>=4 mutants, never committed).

Neutralising each CP03 enforcement seam in a disposable /tmp copy of the
committed subject must make the same discriminating test fail (behavioural
failure, not a runtime error), while pristine passes and a fresh pristine copy
restores the pass.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from scripts.parallel.p5_storage_auth import cp03_causal as causal


def _repo_root() -> Path:
    probe = Path(__file__).resolve().parent
    proc = subprocess.run(
        ['git', '-C', str(probe), 'rev-parse', '--show-toplevel'],
        capture_output=True, text=True,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return Path(proc.stdout.strip()).resolve()
    current = probe
    while current.parent != current:
        if (current / '.git').exists():
            return current
        current = current.parent
    raise RuntimeError('could not locate the git repository root')


def test_cp03_causal_campaign_has_at_least_four_mutants():
    assert len(causal.MUTANTS) >= 4
    assert len(causal.MUTANTS) == 9
    ids = [m['mutant_id'] for m in causal.MUTANTS]
    assert len(ids) == len(set(ids))
    categories = ' '.join(m['mutant_id'] for m in causal.MUTANTS)
    assert 'CROP_FK' in categories
    assert 'ACTIVE_LEVEL_UNIQUENESS' in categories
    assert 'STATUS_CHECK' in categories
    assert 'FUTURE_VERSION' in categories
    assert 'DEVICE_GRANT_UNIQUENESS' in categories
    assert 'ROLLBACK' in categories


def test_cp03_causal_campaign_detects_and_restores():
    record = causal.run_campaign(_repo_root())
    assert record['mutant_count'] == len(causal.MUTANTS)
    assert record['all_detected'] is True
    assert record['all_restored'] is True
    assert record['mutant_committed'] is False
    for mutant in record['mutants']:
        assert mutant['pristine_exit'] == 0, mutant
        assert mutant['mutant_exit'] != 0, mutant
        assert mutant['mutant_distinguishable_unrelated_error'] is False, mutant
        assert mutant['rebuilt_exit'] == 0, mutant
        assert mutant['rebuilt_matches_pristine'] is True, mutant
        assert mutant['mutant_committed'] is False
        assert len(mutant['mutated_paths']) == 1
