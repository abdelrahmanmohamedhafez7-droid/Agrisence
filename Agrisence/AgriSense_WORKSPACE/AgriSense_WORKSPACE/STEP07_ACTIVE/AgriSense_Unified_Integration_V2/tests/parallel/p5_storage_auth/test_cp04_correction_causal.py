"""Two behavioral correction mutants, applied only to disposable extractions."""
import subprocess
from pathlib import Path
from scripts.parallel.p5_storage_auth import cp04_correction_causal as causal

def test_correction_causal_campaign():
    root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
    record = causal.run_campaign(root)
    assert record['mutant_count'] == 2
    assert record['all_detected'] and record['all_restored']
    for mutant in record['mutants']:
        assert mutant['pristine_exit'] == 0 and mutant['mutant_exit'] != 0 and mutant['rebuilt_exit'] == 0
        assert not mutant['mutant_distinguishable_unrelated_error']
        assert len(mutant['mutated_paths']) == 1
