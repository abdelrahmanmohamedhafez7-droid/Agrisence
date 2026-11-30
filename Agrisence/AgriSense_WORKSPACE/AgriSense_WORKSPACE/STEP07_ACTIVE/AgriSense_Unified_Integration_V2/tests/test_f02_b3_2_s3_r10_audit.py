"""R10 fail-closed individual consumer audit negative cases."""
import runpy
from pathlib import Path
import pytest


def audit():return runpy.run_path(str(Path(__file__).resolve().parents[1]/'docs/M3/evidence/f02-b3-2-s3-r6/strict-completion-audit.py'))


@pytest.mark.parametrize('failure',['consumer','node','carrier','failed','skipped','error'])
def test_r10_consumer_audit_rejects_missing_or_unsuccessful_proof(tmp_path,failure):
    a=audit();groups={'pump_policy':('policy',('test_semantics','test_carrier')),'water_source':('water',('test_semantics',))}
    def case(suite,name,state=''):return f'<testcase classname="{suite}" name="{name}">{state}</testcase>'
    cases=[case('policy','test_semantics'),case('policy','test_carrier[x]'),case('water','test_semantics')]
    if failure=='consumer':groups.pop('pump_policy')
    elif failure=='node':cases.pop(0)
    elif failure=='carrier':cases.pop(1)
    else:cases[1]=case('policy','test_carrier[x]','<'+{'failed':'failure','skipped':'skipped','error':'error'}[failure]+'/>')
    xml=tmp_path/'proof.xml';xml.write_text('<testsuite>'+''.join(cases)+'</testsuite>')
    errors=a['r10_consumer_group_issues'](xml,groups)
    assert errors and not a['completion_status'](errors,0,())


def test_r10_incomplete_semantics_and_competing_global_mapping_stay_unestablished():
    a=audit();proven=a['proven_obligations']([],0,[])
    unresolved=[x for x in a['UNESTABLISHED'] if x not in proven]
    assert 'independent_all_nine_consumers_bidirectional_semantics_and_carriers' in unresolved
    assert 'independent_all_supported_paths_and_ambiguities' in unresolved
    assert not a['completion_status']([],0,unresolved)


@pytest.mark.parametrize('mutation',['semantics','competing_mapping'])
def test_r10_audit_observes_semantic_and_competing_mapping_failure(tmp_path,mutation):
    import copy
    from preprocessing.feature_compatibility import _feature_matrix
    from test_f02_b3_2_s3_r10_policy import check_policy_full_static_mapping
    m=copy.deepcopy(_feature_matrix())
    if mutation=='semantics':
        row=next(r for r in m['s3_contract_coverage'] if r['consumer']=='pump_policy' and r['path_pattern']=='^max_run_s$');row['authority_restriction']='incorrect'
    else:
        alias=next(a for a in m['path_aliases'] if a['consumer']=='pump_policy' and a['pattern']=='^max_run_s$')
        m['path_aliases'].append({**alias,'feature':'s3.pump_policy_max_daily_ml'})
    with pytest.raises(AssertionError):check_policy_full_static_mapping(m)
    # Model the JUnit case that the pinned real assertion would emit.
    xml=tmp_path/'result.xml';xml.write_text('<testsuite><testcase classname="policy" name="test_semantics"><failure/></testcase><testcase classname="water" name="test_semantics"/></testsuite>')
    a=audit();errors=a['r10_consumer_group_issues'](xml,{'pump_policy':('policy',('test_semantics',)),'water_source':('water',('test_semantics',))})
    assert errors and not a['completion_status'](errors,0,())
