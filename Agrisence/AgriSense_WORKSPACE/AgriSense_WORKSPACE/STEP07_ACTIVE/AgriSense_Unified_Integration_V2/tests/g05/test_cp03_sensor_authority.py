"""CP03 -- profile versioning, binding revisions, sessions and the dependent-sensor gate."""
from __future__ import annotations

import pytest

from services.g05 import constants
from services.g05.sensors import run_cp03


@pytest.fixture(scope="module")
def campaign(tmp_path_factory):
    return run_cp03(tmp_path_factory.mktemp("cp03"))


def test_the_packaged_history_is_verified_by_digest(campaign):
    pins = campaign["controls"]["pins_match_bytes"]
    assert pins["result"] == constants.EXECUTED_PASSED
    assert len(pins["pins"]) == 2 and all(pins["pins"].values())
    assert all(len(digest) == 64 for digest in pins["hashes"].values())
    chain = campaign["controls"]["chain_loaded"]
    assert chain["revision"] == 2
    assert chain["profile_versions"] == ["1", "2"]
    assert chain["state_v1"] == "retired" and chain["state_v2"] == "active"


def test_incompatible_authority_documents_are_refused(campaign):
    for name in ("wrong_pin_refused", "missing_document_refused", "incomplete_chain_refused"):
        assert campaign["controls"][name]["refused"] is True, name


def test_a_binding_revision_change_updates_outputs_and_preserves_history(campaign):
    initial = campaign["controls"]["initial_ingestion"]
    replacement = campaign["controls"]["replacement_ingestion"]
    history = campaign["controls"]["historical_result_unchanged"]
    assert initial["profile_version"] == "1" and replacement["profile_version"] == "2"
    assert initial["binding_revision"] == 1 and replacement["binding_revision"] == 2
    assert history["historical_profile_digest_stable"] is True
    assert history["historical_state"] == "retired"
    assert initial["profile_digest"] != replacement["profile_digest"]
    assert history["identical_conversion_but_new_identity"] is True


def test_superseded_sessions_and_bindings_are_refused(campaign):
    old_session = campaign["controls"]["old_session_rejected"]
    superseded = campaign["controls"]["superseded_binding_rejected"]
    wrong_quantity = campaign["controls"]["incompatible_quantity_refused"]
    assert old_session["refused"] is True and "session unavailable" in old_session["detail"]
    assert superseded["refused"] is True and "binding unavailable" in superseded["detail"]
    assert wrong_quantity["refused"] is True
    assert wrong_quantity["registry_accepted"] is True
    assert wrong_quantity["boundary"] == "profile authority"


def test_calibration_replacement_is_synthetic_and_reference_level_only(campaign):
    calibration = campaign["controls"]["calibration_replacement"]
    assert calibration["scope_note"]
    assert "field" not in calibration.get("claimed", "").lower()
    assert campaign["evidence_scope"]["field_calibration_claimed"] is False
    assert campaign["evidence_scope"]["physical_commissioning_claimed"] is False


def test_missing_or_legacy_sensor_evidence_is_refused_downstream(campaign):
    controls = campaign["controls"]
    assert controls["required_sensor_missing"]["outcome"] == "unavailable"
    assert controls["legacy_scalar_refused"]["refused"] is True
    assert controls["typed_evidence_not_authorised"]["refused"] is True
    assert campaign["controls_failed"] == []
    assert campaign["source_untouched"]["untouched"] is True
