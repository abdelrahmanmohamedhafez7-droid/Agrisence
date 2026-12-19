"""CP02 -- the accepted R1-R5 lifecycle and the reviewed workflow graph."""
from __future__ import annotations

import pytest

from services.g05 import constants
from services.g05.graph import run_cp02_graph
from services.g05.rules import run_cp02


@pytest.fixture(scope="module")
def rules(tmp_path_factory):
    return run_cp02(tmp_path_factory.mktemp("cp02"))


@pytest.fixture(scope="module")
def graph(tmp_path_factory):
    return run_cp02_graph(tmp_path_factory.mktemp("cp02-graph"))


def test_unreviewed_and_unsafe_rule_plugins_are_refused(rules):
    controls = rules["controls"]
    for name in ("unreviewed_registration_refused", "misplaced_artifact_refused",
                 "actuating_rule_refused", "duplicate_registration_refused"):
        assert controls[name].get("refused") is True, name


def test_a_pinned_implementation_edit_is_detected(rules):
    refused = rules["controls"]["pinned_file_edit_detected"]
    assert refused["refused"] is True
    assert "missing or changed" in refused["detail"]


def test_activation_routes_through_the_registry_and_rollback_restores_the_pin(rules):
    activation = rules["controls"]["activation_and_consumer_routing"]
    assert activation["invoke_component_key"] == activation["active_after"]
    rollback = rules["controls"]["rollback"]
    assert rollback["pinned_artifact_unchanged"] is True
    assert rollback["active_after"] == "team_v1_2_4"
    assert rules["controls_failed"] == []


def test_the_api_direct_import_bypass_is_recorded_with_a_proposed_delta(rules):
    assert rules["bypass"]["api_ignores_active_rule1_selection"] is True
    assert rules["bypass"]["proposed_delta"]


def test_unsafe_graph_edits_are_refused(graph):
    # The only edit that may be allowed is the compatible addition; everything else must be
    # refused, so the module's "unexpectedly allowed" list must contain exactly that one.
    assert graph["controls_unexpectedly_allowed"] == ["compatible_addition_accepted"]
    for name in graph["controls_refused_as_expected"]:
        assert graph["controls"][name].get("refused") is True, name
    assert "cycle_rejected" in graph["controls_refused_as_expected"]
    assert "safety_branch_removal_rejected" in graph["controls_refused_as_expected"]


def test_a_compatible_addition_is_accepted_and_the_six_journeys_survive(graph):
    addition = graph["controls"]["compatible_addition_accepted"]
    assert addition["refused"] is False and addition["detail"]["valid"] is True
    assert graph["controls"]["rollback"]["six_journeys_present"] is True
    assert graph["controls"]["rollback"]["sha256_restored"] is True
    assert graph["source_untouched"]["untouched"] is True
