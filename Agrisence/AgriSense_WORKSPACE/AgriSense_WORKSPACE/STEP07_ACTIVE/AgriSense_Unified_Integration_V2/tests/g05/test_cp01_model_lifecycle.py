"""CP01 -- model replacement: refusals, activation, routing, rollback."""
from __future__ import annotations

import pytest

from services.g05 import constants
from services.g05.models import run_cp01


@pytest.fixture(scope="module")
def campaign(tmp_path_factory):
    return run_cp01(tmp_path_factory.mktemp("cp01"))


def test_registration_pins_artifact_digests(campaign):
    registration = campaign["controls"]["registration"]
    assert registration["result"] == constants.EXECUTED_SYNTHETIC_SCOPE
    assert len(registration["weights_sha256"]) == 64
    assert len(registration["implementation_sha256"]) == 64


def test_incompatible_candidates_are_refused(campaign):
    controls = campaign["controls"]
    for name in ("registration_rejects_escaping_artifact", "duplicate_registration_refused",
                 "shape_contract_refused", "out_of_contract_class_refused",
                 "corrupted_artifact_refused"):
        assert controls[name].get("refused") is True, name
    # There is no removal API at all; deleting referenced weights is detected and reversible.
    removal = controls["removal_of_referenced_artifact"]
    assert removal["lifecycle_exposes_removal_api"] is False
    assert removal["artifact_removal_refused"] is True
    assert removal["artifact_restored_sha256"]


def test_the_shipped_runtime_is_blocked_not_faked(campaign):
    blocked = campaign["controls"]["shipped_runtime_unavailable"]
    assert "shipped_runtime_unavailable" in campaign["controls_blocked"]
    assert blocked["result"] == constants.ENVIRONMENT_BLOCKED
    assert ("Missing artifact" in blocked["detail"] or "torch" in blocked["detail"]
            or "ultralytics" in blocked["detail"])
    assert blocked["registry_unchanged"] is True


def test_activation_routes_to_the_new_version_and_rollback_restores(campaign):
    activation = campaign["controls"]["activation"]
    rollback = campaign["controls"]["rollback"]
    assert activation["active_after"] == activation["routed_registry_key"]
    assert rollback["active_after_rollback"] != rollback["second_active_routed"]
    assert rollback["routed_after_rollback"] == rollback["active_after_rollback"]


def test_the_client_envelope_is_unchanged(campaign):
    keys = campaign["envelope_keys"]
    assert keys and sorted(keys) == sorted(set(keys))
    assert campaign["controls"]["rollback"]["envelope_keys_identical"] is True


def test_the_shipped_registry_was_not_modified(campaign):
    assert campaign["shipped_registry_modified"] is False
    assert campaign["scientific_release_promoted"] is False
    assert campaign["source_untouched"]["untouched"] is True
