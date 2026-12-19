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
    """Whatever the environment does, the shipped model is never faked.

    Two honest outcomes, and the probe decides which: the runtime is blocked (and the refusal
    names the absent capability), or the shipped model actually executed against its registered
    artifact digests. What is never allowed is a fabricated label over a model that cannot run.
    """
    blocked = campaign["controls"]["shipped_runtime_unavailable"]
    assert blocked["registry_unchanged"] is True
    if blocked["refused"]:
        assert "shipped_runtime_unavailable" in campaign["controls_blocked"]
        assert blocked["result"] == constants.ENVIRONMENT_BLOCKED
        detail = blocked["detail"] or ""
        assert any(token in detail for token in ("Missing artifact", "torch", "ultralytics")), detail
    else:
        assert blocked["result"] == constants.EXECUTED_PASSED
        assert blocked["error_kind"] is None and blocked["detail"] is None
        assert "shipped_runtime_unavailable" not in campaign["controls_blocked"]


def test_the_unavailable_runtime_control_deliberately_exercises_an_unavailable_runtime(monkeypatch):
    """Force the runtime away, and require the refusal — on this host, at this moment.

    ``sys.modules[...] = None`` is Python's explicit "this import must fail" switch; the adapter
    imports torch lazily, so this is the *supported* unavailable boundary rather than an
    accident of what is installed.
    """
    import sys
    from unittest import mock

    from agrisense import adapters
    from services.g05.models import attempt_unavailable_runtime

    for name in ("predict", "load", "load_model", "_load"):
        function = getattr(adapters, name, None)
        cache_clear = getattr(function, "cache_clear", None)
        if callable(cache_clear):
            cache_clear()
    hidden = {"torch": None, "ultralytics": None, "torchvision": None}
    with mock.patch.dict(sys.modules, hidden):
        probe = attempt_unavailable_runtime()
    assert probe["refused"] is True, probe
    assert probe["registry_unchanged"] is True
    detail = (probe["detail"] or "").lower()
    assert "torch" in detail or "runtime" in detail or "ultralytics" in detail, probe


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
