"""Prevent destructive climate registry writes that would break enabled workflows."""
from tests.g01_test_support import authenticated_client
from fastapi.testclient import TestClient
from api.app import app
from services.integration_dependency_gate import check_model_change


def test_existing_crops_cannot_be_deleted_or_disabled_by_unified_api():
    c=authenticated_client(app)
    assert c.delete('/api/v1/models/crops/tomato').status_code==422
    assert c.delete('/api/v1/models/crops/cucumber').status_code==422
    res=c.put('/api/v1/models/crops/tomato',json={'enabled':False})
    assert res.status_code==422
    res=c.get('/api/v1/models/crops').json()
    assert {c['id'] for c in res['crops']} >= {'tomato','cucumber'}


def test_original_pipeline_change_blocked_unless_staged():
    gate=check_model_change('tomato','upsert',{'enabled':True, 'pipeline':'models.unknown:Unapproved'})
    assert gate['allowed'] is False
    assert 'active_crop_pipeline_replacement_needs_staged_release_preflight' in gate['dependencies']


def test_unknown_crop_can_be_proposed_if_other_validations_pass():
    assert check_model_change('future_crop','delete')['allowed'] is True


def test_dependency_view_is_readonly_and_honest():
    result=authenticated_client(app).get('/api/v1/workflow/dependencies')
    assert result.status_code==200
    assert not result.json()['protected_model_deletions']['tomato']['allowed']
