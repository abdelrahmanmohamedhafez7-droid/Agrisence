"""CP05 -- concurrency, in-flight selection, rollback/restart, authorization and the A6 census."""
from __future__ import annotations

import pytest

from services.g05.concurrency import run_cp05


@pytest.fixture(scope="module")
def campaign(tmp_path_factory):
    return run_cp05(tmp_path_factory.mktemp("cp05"))


def test_concurrent_activation_leaves_a_consistent_registry(campaign):
    control = campaign["controls"]["concurrent_activation"]
    assert control["registry_still_parsable"] is True
    assert control["active_is_one_of_the_candidates"] is True
    assert control["both_candidates_still_registered"] is True


def test_an_in_flight_consumer_keeps_its_pinned_version(campaign):
    control = campaign["controls"]["in_flight_selection"]
    assert control["in_flight_version_matches_pinned"] is True
    assert control["entry_immutable_after_rollback"] is True
    assert control["rollback_active_after"] != control["forward_active_after"]


def test_rollback_survives_a_restart(campaign):
    control = campaign["controls"]["rollback_and_restart"]
    assert control["rollback_visible_after_restart"] is True
    assert control["both_versions_registered"] is True


def test_the_authorization_boundary_is_the_http_one_and_the_gap_is_reported(campaign):
    control = campaign["controls"]["authorization_boundary"]
    assert control["http_boundary_enforced"] is True
    assert control["http_boundary_evidence"]
    # GC-G06-S01 CP01 closed this finding: the mutators now take an operational authority argument
    # and refuse a caller that supplies neither an authorized actor nor an offline grant.
    assert control["in_process_mutations_without_permission_argument"] == []
    finding = campaign["findings"]
    assert finding["applied"] is False  # the historical record of the finding is preserved


def test_an_unavailable_dependency_does_not_degrade_an_unrelated_consumer(campaign):
    control = campaign["controls"]["dependency_isolation"]
    assert control["isolation_holds"] is True
    assert control["uninstalled_store_reported"]["installed"] is False


def test_the_a6_census_is_non_vacuous_and_reconciles(campaign):
    census = campaign["controls"]["a6_census"]
    assert census["verdict_ok"] is True
    assert census["population_matches_declaration"] is True
    assert census["observation_count"] == census["attestation_count"] == 4
    assert census["vacuous_zero_operation_census"] is False
    assert campaign["controls_failed"] == []
