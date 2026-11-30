"""R15 mandatory numerical group and global gates remain fail-closed."""
import hashlib
import runpy
from pathlib import Path
import pytest


def audit():return runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))


@pytest.mark.parametrize('defect',['missing','skip','xfail','failure'])
def test_numerical_manifest_rejects_missing_or_nonpassing_proofs(tmp_path,defect):
    a=audit();suite='test_f02_b3_2_s3_r15_numerical';names=['test_advisory','test_reservation','test_advisory_omission','test_independent_downstream_omission']
    digest=hashlib.sha256(('\n'.join(sorted(names))+'\n').encode()).hexdigest();cases=[]
    for n in names:
        if n==names[-1] and defect=='missing':continue
        suffix={'skip':'<skipped/>','xfail':'<skipped type="pytest.xfail"/>','failure':'<failure/>'}.get(defect,'') if n==names[-1] else ''
        cases.append(f'<testcase classname="{suite}" name="{n}">{suffix}</testcase>')
    xml=tmp_path/'proof.xml';xml.write_text('<testsuite>'+''.join(cases)+'</testsuite>')
    assert a['proof_report'](xml,{suite:(len(names),digest)})


def test_r15_requires_actual_advisory_and_independent_downstream_omissions_and_preserves_globals():
    a=audit();group=a['R11_CONSUMER_GROUPS']['r15_numerical'][1]
    assert 'test_simulation_exact_guard_omission_recreates_r14_overshoot' in group
    assert 'test_pump_guard_omission_reproduces_overshoot_even_when_advisory_bypassed' in group
    assert 'independent_all_nine_consumers_bidirectional_semantics_and_carriers' in a['UNESTABLISHED']
    assert 'independent_all_supported_paths_and_ambiguities' in a['UNESTABLISHED']
    assert not a['completion_status']([],0,a['UNESTABLISHED'])
