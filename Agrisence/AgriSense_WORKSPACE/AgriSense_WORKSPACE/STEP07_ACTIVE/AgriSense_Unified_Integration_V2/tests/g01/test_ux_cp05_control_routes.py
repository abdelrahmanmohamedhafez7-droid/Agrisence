"""UX-CP05-C — the two backend reads the control pages depend on.

The notebook had no way to ask which (medium, method) pairs a simulation may use, and the
pump-simulation list ignored the farm/plot it was given. These controls hold the two new
answers: the documented thresholds are readable and never claim verification, and the list
is admitted against membership for the plot it names.
"""
from __future__ import annotations

import pytest

import api.app as api_module
from services.g01 import api_scope
from tests.g01_test_support import anonymous_client, authenticated_client


@pytest.fixture()
def client():
    api_scope.reset_authority()
    return authenticated_client(api_module.app)


def test_the_documented_simulation_profiles_are_readable_and_provisional(client):
    response = client.get("/api/v1/irrigation/simulation-profiles")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "software_only_simulation"
    assert body["verified"] is False
    assert body["production_actuation_enabled"] is False
    assert body["profiles"], "the deployment documents at least one enabled profile"
    for profile in body["profiles"]:
        assert profile["verified"] is False
        assert profile["status"] == "provisional_unverified"
        assert profile["unit"] == "%VWC"
        assert 0 <= profile["start"] < profile["target"] < profile["stop"] <= 100
        assert profile["source"]


def test_the_profile_read_is_not_public():
    api_scope.reset_authority()
    response = anonymous_client(api_module.app).get("/api/v1/irrigation/simulation-profiles")
    assert response.status_code == 401


def test_the_operation_list_answers_for_the_plot_it_is_given(client):
    first = client.get("/api/v1/pump-simulation/operations",
                       params={"farm": "farm-a", "plot": "plot-1"})
    assert first.status_code == 200, first.text
    assert first.json()["count"] == 0
    assert first.json()["physical_pump_command"] is False

    other = client.get("/api/v1/pump-simulation/operations",
                       params={"farm": "farm-b", "plot": "plot-9"})
    assert other.status_code == 200
    assert other.json()["count"] == 0


def test_a_caller_supplied_resource_key_must_match_the_scope_it_names(client):
    response = client.get("/api/v1/pump-simulation/operations",
                          params={"farm": "farm-a", "plot": "plot-1",
                                  "resource_key_query": 'v1:["farm-b","plot-9"]'})
    assert response.status_code == 422
    assert "resource_key" in response.json()["detail"]


def test_the_scope_less_list_is_still_available_to_an_owner(client):
    response = client.get("/api/v1/pump-simulation/operations")
    assert response.status_code == 200
    assert isinstance(response.json()["operations"], list)
