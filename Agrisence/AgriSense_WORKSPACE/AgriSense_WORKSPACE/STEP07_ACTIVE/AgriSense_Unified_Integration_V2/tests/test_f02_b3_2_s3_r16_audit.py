"""Mandatory R16 proof cannot disappear or be skipped/xfail/fail."""
import hashlib
from pathlib import Path
import runpy
import pytest


def audit():
    return runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))


@pytest.mark.parametrize('defect',['missing','skipped','xfail','failed'])
def test_r16_exact_manifest_never_accepts_missing_or_nonpassing(tmp_path,defect):
    a=audit();suite='test_f02_b3_2_s3_r16_numerical';names=['test_actual_workflow','test_actual_history','test_actual_confirm','test_advisory_omission','test_confirmation_omission']
    manifest={suite:(len(names),hashlib.sha256(('\n'.join(sorted(names))+'\n').encode()).hexdigest())};cases=[]
    for name in names:
        if name==names[-1] and defect=='missing':continue
        state={'skipped':'<skipped/>','xfail':'<skipped type="pytest.xfail"/>','failed':'<failure/>'}.get(defect,'') if name==names[-1] else ''
        cases.append(f'<testcase classname="{suite}" name="{name}">{state}</testcase>')
    xml=tmp_path/'proof.xml';xml.write_text('<testsuite>'+''.join(cases)+'</testsuite>')
    assert a['proof_report'](xml,manifest)


def test_r16_keeps_global_obligations_and_requires_causal_actual_nodes():
    a=audit();nodes=a['R11_CONSUMER_GROUPS']['r16_numerical'][1]
    assert 'test_actual_sqlite_history_direct_and_http_workflow_authority' in nodes
    assert 'test_persisted_exact_accounting_across_lifecycle_midnight_and_uncertainty' in nodes
    assert 'test_actual_workflow_projection_guard_omission_recreates_reproduced_defect' in nodes
    assert 'test_confirmation_hardcap_guard_omission_accepts_adjacent_overshoot' in nodes
    assert 'test_original_integer_confirmation_is_not_rounded_below_hard_cap' in nodes
    assert 'independent_all_nine_consumers_bidirectional_semantics_and_carriers' in a['UNESTABLISHED']
    assert 'independent_all_supported_paths_and_ambiguities' in a['UNESTABLISHED']
    assert not a['completion_status']([],0,a['UNESTABLISHED'])
