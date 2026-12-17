"""Freshness mutants run only on disposable copies of committed subject."""
import subprocess
from pathlib import Path
from scripts.parallel.p5_storage_auth import cp04_freshness_causal as causal

def test_freshness_causal_campaign():
    root=Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
    result=causal.run_campaign(root)
    assert result['mutant_count']==2 and result['all_detected'] and result['all_restored']
    for m in result['mutants']:
        assert m['pristine_exit']==0 and m['mutant_exit']!=0 and m['rebuilt_exit']==0
        assert not m['mutant_distinguishable_unrelated_error'] and len(m['mutated_paths'])==1
