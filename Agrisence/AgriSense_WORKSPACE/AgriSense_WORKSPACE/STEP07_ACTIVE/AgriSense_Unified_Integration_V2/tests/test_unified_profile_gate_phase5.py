"""Keep canonical crops alive while allowing profile-only improvements."""
import copy
from tests.g01_test_support import authenticated_client
from fastapi.testclient import TestClient
from api.app import app
from services.integration_dependency_gate import check_profile_change
from services.profile_service import ProfileService


def test_cannot_delete_or_disable_active_crop_profile_through_api():
    c=authenticated_client(app)
    for crop in ('tomato','cucumber'):
        assert c.delete(f'/api/v1/profiles/crops/{crop}').status_code==422
        original=c.get(f'/api/v1/profiles/crops/{crop}').json()
        modified=copy.deepcopy(original)
        modified['metadata']['enabled']=False
        assert c.put(f'/api/v1/profiles/crops/{crop}',json=modified).status_code==422
        assert c.get(f'/api/v1/profiles/crops/{crop}').json()==original


def test_profile_change_gate_allows_non_destructive_updates():
    original=ProfileService().get_crop('tomato')
    assert check_profile_change('tomato','upsert',original)['allowed'] is True
    assert check_profile_change('pepper','delete')['allowed'] is True
    assert check_profile_change('cucumber','delete')['allowed'] is False


def test_unapproved_disable_with_missing_metadata_is_blocked():
    assert check_profile_change('tomato','upsert',{'metadata':{'enabled':False}})['allowed'] is False
