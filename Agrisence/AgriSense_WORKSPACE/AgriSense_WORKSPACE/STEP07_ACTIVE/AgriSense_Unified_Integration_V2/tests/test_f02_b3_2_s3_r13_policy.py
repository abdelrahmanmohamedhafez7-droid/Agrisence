"""Versioned, executable backend policy/scope conformance fixtures."""
import json
from pathlib import Path
import pytest

FIXTURE=json.loads((Path(__file__).parent/'fixtures/f02_b3_2_s3_r13_policy_conformance.json').read_text())


def test_fixture_revision_and_existing_diagnostic_matrix_version():
    from preprocessing.feature_compatibility import _feature_matrix
    assert FIXTURE['fixture_revision']=='s3-r13-policy-conformance/1'
    assert FIXTURE['matrix_schema']==_feature_matrix()['schema']=='f02-b3-2-feature-contracts/1'
    assert FIXTURE['resource_key_encoding']=='v1'
    assert FIXTURE['status']=='development-candidate-not-release'


@pytest.mark.parametrize('case',FIXTURE['valid'])
def test_policy_versioned_identity_fixtures(case):
    from services.pump_simulation import resource_key
    assert resource_key(case['farm'],case['plot'])==case['key']


@pytest.mark.parametrize('field',['farm','plot'])
@pytest.mark.parametrize('bad',FIXTURE['invalid'])
def test_policy_invalid_scope_fixture_rejects_before_any_write(tmp_path,field,bad):
    from services.pump_simulation import PumpSimulationError
    from test_f02_b3_2_s3_r10_policy import _baseline_policy,_args
    from test_f02_b3_2_s3_r2 import dump
    farm,plot=(None,'plot') if field=='farm' else ('farm',None)
    store,sim=_baseline_policy(tmp_path,farm,plot);before=dump(store);args=_args();args.update(farm=farm,plot=plot);args[field]=bad
    with pytest.raises(PumpSimulationError,match=field):sim.set_policy(**args)
    assert dump(store)==before


@pytest.mark.parametrize('field',['farm','plot'])
def test_workflow_conflicting_scope_never_selects_policy(field):
    from api.unified_workflow import WorkflowRequest,_resolve_effective_scope
    top={'farm':'farm','plot':'plot'}; nested=dict(top);nested[field]='different'
    item=WorkflowRequest.model_construct(**top,irrigation=nested,climate_context=None)
    with pytest.raises(ValueError,match='conflicts'): _resolve_effective_scope(item)
