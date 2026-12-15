"""CP04 causal backup/restore/history/audit mutation campaign (never committed).

Neutralising each CP04 enforcement seam in a disposable /tmp copy of the
committed subject must make the same discriminating test fail (behavioural
failure, not a runtime error), while pristine passes and a fresh pristine copy
restores the pass. Covers disabled backup integrity validation, disabled
manifest/schema destination verification, missing revocation restore gate,
missing historical tenant-scope enforcement, and incorrect history/audit
conservation.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from scripts.parallel.p5_storage_auth import cp04_causal as causal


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


def test_cp04_causal_campaign_has_at_least_five_mutants():
    assert len(causal.MUTANTS) >= 5
    assert len(causal.MUTANTS) == 7
    ids = [m['mutant_id'] for m in causal.MUTANTS]
    assert len(ids) == len(set(ids))
    categories = ' '.join(ids)
    for token in ('SHA256', 'MANIFEST_BACKUP_ID', 'SCHEMA_DESTINATION',
                  'REVOCATION_RESTORE', 'HISTORY_TENANT_SCOPE',
                  'HISTORY_DIGEST', 'AUDIT'):
        assert token in categories, token
    for m in causal.MUTANTS:
        assert m['target_relative'].startswith('scripts/parallel/p5_storage_auth/')
        assert m['test_name'].startswith('test_cp04dc_')
        assert 'expected_detection' in m


def test_cp04_causal_campaign_detects_and_restores():
    record = causal.run_campaign(_repo_root())
    assert record['mutant_count'] == 7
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
