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
    # Every requirement carries exactly one explicit disposition -- never silently counted
    # as passed because the host happens to be capable (or incapable).
    statuses = list(summary["requirement_status"].values())
    assert len(statuses) == summary["requirements_total"] == 12
    assert set(statuses) <= {"executed-passed", "partial", "executed-synthetic-scope",
                             "environment-blocked", "not-executed", "failed"}
    assert summary["requirements_executed_passed"] == statuses.count("executed-passed")
    assert summary["requirements_partial"] == statuses.count("partial")
    assert summary["counting_rules"]["registry_only_demo_counted_as_routing"] is False


def test_the_environment_blocked_runtime_is_carried_not_counted(campaign):
    summary = campaign["summary"]
    blocked = summary["counts"].get("environment-blocked", 0)
    states = {entry["id"]: entry["state"] for entry in summary["closure_register"]}
    # Carried regardless of this host: the register keeps the environment-dependent items.
    assert states["DEP-09"] == "environment-blocked"
    assert states["DEP-01"] == "carried"
    assert summary["counting_rules"]["environment_blocked_counted_as_pass"] is False
    if blocked:
        assert summary["requirements"]["MOD-01"]["blocked"]
    else:
        # A qualified runtime executed the shipped model, so nothing is blocked -- and nothing
        # is claimed either: acceptance is still Central's.
        assert summary["flags"]["G05_ACCEPTED"] == "FALSE_PENDING_CENTRAL_REVIEW"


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
