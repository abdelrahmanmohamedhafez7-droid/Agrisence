"""R14 mandatory closure audit is fail-closed on proof loss and xfail."""
import hashlib
import runpy
from pathlib import Path
import pytest


def audit():return runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))


@pytest.mark.parametrize('defect',['missing_zero','missing_carrier','missing_semantics','skip','xfail','failure'])
def test_r14_mandatory_proof_cannot_be_missing_skipped_or_expected_failure(tmp_path,defect):
    a=audit();suite='simulation';names=['test_zero[dose-rounded-to-zero]','test_zero[runtime-rounded-to-zero]','test_carrier','test_semantics']
    manifest={suite:(len(names),hashlib.sha256(('\n'.join(sorted(names))+'\n').encode()).hexdigest())}
    cases=[]
    for name in names:
        if defect=='missing_zero' and name=='test_zero[dose-rounded-to-zero]':continue
        if defect=='missing_carrier' and name=='test_carrier':continue
        if defect=='missing_semantics' and name=='test_semantics':continue
        state=''
        if name=='test_zero[runtime-rounded-to-zero]' and defect in ('skip','xfail','failure'):
            state={'skip':'<skipped/>','xfail':'<skipped type="pytest.xfail"/>','failure':'<failure/>'}[defect]
        cases.append(f'<testcase classname="{suite}" name="{name}">{state}</testcase>')
    xml=tmp_path/'proof.xml';xml.write_text('<testsuite>'+''.join(cases)+'</testsuite>')
    issues=a['proof_report'](xml,manifest)
    assert issues and not a['completion_status'](issues,0,())


def test_r14_does_not_clear_global_obligations():
    a=audit();unresolved=[x for x in a['UNESTABLISHED'] if x not in a['proven_obligations']([],0,[])]
    assert 'independent_all_nine_consumers_bidirectional_semantics_and_carriers' in unresolved
    assert 'independent_all_supported_paths_and_ambiguities' in unresolved
    assert 'rule4_simulation_binary_rounding_can_exceed_existing_limits' in a['R14_UNRESOLVED']
    assert not a['completion_status']([],0,tuple(unresolved)+a['R14_UNRESOLVED'])
