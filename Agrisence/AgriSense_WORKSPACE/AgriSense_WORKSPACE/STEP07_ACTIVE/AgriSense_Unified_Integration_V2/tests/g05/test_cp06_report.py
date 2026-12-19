"""CP06 -- the per-requirement record and its counting rules."""
from __future__ import annotations

import json

import pytest

from services.g05 import constants
from services.g05.report import run_cp06, write_evidence


@pytest.fixture(scope="module")
def campaign(tmp_path_factory):
    return run_cp06(tmp_path_factory.mktemp("cp06"))


def test_every_requirement_has_a_record(campaign):
    summary = campaign["summary"]
    assert sorted(summary["requirements"]) == [f"MOD-{index:02d}" for index in range(1, 13)]
    for name, record in summary["requirements"].items():
        assert record["title"], name
        assert record["phase"], name
        assert record["evidence_class"] in constants.RESULT_CLASSES, name
        assert record["counts"], name


def test_no_control_failed_in_any_phase(campaign):
    for name, result in campaign["results"].items():
        assert result.get("controls_failed", []) == [], name


def test_the_record_does_not_claim_twelve_of_twelve(campaign):
    summary = campaign["summary"]
    assert summary["twelve_of_twelve_claimed"] is False
    assert summary["requirements_total"] == 12
    assert summary["requirements_failed"] == 0
    assert summary["requirements_partial"] >= 1
    assert summary["counting_rules"]["registry_only_demo_counted_as_routing"] is False


def test_the_environment_blocked_runtime_is_carried_not_counted(campaign):
    summary = campaign["summary"]
    assert summary["counts"]["environment-blocked"] >= 1
    assert summary["requirements"]["MOD-01"]["blocked"]
    states = {entry["id"]: entry["state"] for entry in summary["closure_register"]}
    assert states["DEP-09"] == "environment-blocked"
    assert states["DEP-01"] == "carried"


def test_the_flags_and_claims_are_carried_unchanged(campaign):
    summary = campaign["summary"]
    assert summary["flags"] == constants.FLAGS
    assert summary["flags"]["G05_ACCEPTED"] == "FALSE_PENDING_CENTRAL_REVIEW"
    assert summary["flags"]["G04_ACCEPTED"] == "FALSE_PENDING_INTEGRATED_QUALIFICATION"
    assert summary["claims_not_made"]["scientific_release_promoted"] is False


def test_the_summary_is_written_as_evidence(campaign, tmp_path):
    written = write_evidence(campaign["summary"], tmp_path)
    payload = json.loads(open(written["path"], encoding="utf-8").read())
    assert payload["campaign"] == constants.CAMPAIGN
    assert payload["entry_head"] == constants.ENTRY_HEAD
