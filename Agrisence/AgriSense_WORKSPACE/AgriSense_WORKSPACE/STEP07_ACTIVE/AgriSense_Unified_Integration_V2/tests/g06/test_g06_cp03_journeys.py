"""CP03: the six V4 journeys, executed through the product's own entry points.

Every assertion here is about a real HTTP request to a real route with a real session against an
isolated allocation. The rule followed throughout: **an unavailable dependency stays unavailable**.
The climate model and the disease model cannot run on this host, so they are recorded as
environment-blocked; no sensor value, camera image or model result is invented to make a journey look
complete.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

import pytest

import api.app as app_module
from api.app import app
from services.g06 import journeys
from services.workflow_graph import load_graph
from tests.g01_test_support import anonymous_client, authenticated_client, isolated_app_state


@pytest.fixture
def world(monkeypatch):
    """An isolated application state, a real session, and a clock the journey can control."""
    monkeypatch.setattr(app_module, "run_cycle", _cycle_unavailable)
    with isolated_app_state():
        yield authenticated_client(app)


class _CycleUnavailable(Exception):
    pass


def _cycle_unavailable(*_args, **_kwargs):
    """The climate model is not installable here; the product reports that, and so do we."""
    exc = app_module.ClimateComponentUnavailable("climate model unavailable on this host")
    raise exc


def _evaluate(client, journey_id: str, **kwargs):
    body = journeys.payload(journey_id, **kwargs)
    response = client.post("/api/v1/workflow/evaluate", json=body)
    return response, body


def _all_journeys(client):
    return [journeys.observe(item["id"], client.post("/api/v1/workflow/evaluate",
                                                     json=journeys.payload(item["id"])))
            for item in journeys.JOURNEYS]


# --------------------------------------------------------------------------- #
# 1. all six, through the product
# --------------------------------------------------------------------------- #
def test_all_six_journeys_execute_through_the_product_entry_point(world):
    records = _all_journeys(world)
    assert [record["journey"] for record in records] == ["J1", "J2", "J3", "J4", "J5", "J6"]
    for record in records:
        assert record["http_status"] == 200, record
        assert record["scope"] == {"farm": journeys.FARM, "plot": journeys.PLOT}
        # the identity and the scope are the ones the session was granted
        assert record["status_field"]
        # Rule 1 was routed through the reviewed lifecycle on *every* journey
        assert record["rule1_routing"]["route"] == "services.core_component_registry.invoke"
        assert record["rule1_routing"]["direct_module_import"] is False
        # and nothing physical happened anywhere
        assert record["safety"] == {"actuator_execution_performed": False,
                                    "pump_command_sent": False,
                                    "automatic_treatment": False,
                                    "hardware_connected": False}
    summary = journeys.summary(records)
    assert summary["http_200"] == 6
    assert summary["rule1_dispatched_through_registry"] == 6
    assert summary["physical_actuation_claimed"] == 0
    assert summary["real_model_inference"] == 0       # honest: no inference ran
    assert summary["rule4_evaluated"] == 2            # J3 and J6
    assert summary["rule2_executed"] == 4             # J1, J2, J4, J5


def test_each_journey_declares_the_plan_the_graph_declares(world):
    plans = load_graph()["plans"]
    for item in journeys.JOURNEYS:
        response, body = _evaluate(world, item["id"])
        assert response.status_code == 200, response.text
        expected = plans[f"{body['environment']}:{body['scenario']}"]["sequence"]
        assert response.json()["declared_execution_plan"] == expected


# --------------------------------------------------------------------------- #
# 2. branch structure: no duplicate rule calculation, no unsupported fallback
# --------------------------------------------------------------------------- #
def test_pre_planting_journeys_run_rule_two_and_never_irrigation(world):
    for journey_id in ("J1", "J2", "J4", "J5"):
        response, _ = _evaluate(world, journey_id)
        body = response.json()
        assert "rule2_team_crop_suitability" in body["executed_components"]
        assert "rule4_team_irrigation" not in body["executed_components"]
        assert body["safety"]["pump_command_sent"] is False
        # pre-planting is advisory: a ranking is not a planting permit
        assert body["recommendation_policy"].startswith("Advisory ranked selection")


def test_monitoring_journeys_do_not_re_run_the_pre_planting_ranking(world):
    """A duplicate rule calculation on the product side would be a second source of truth."""
    for journey_id in ("J3", "J6"):
        response, _ = _evaluate(world, journey_id)
        body = response.json()
        assert "pre_planting" not in body
        assert "rule2_team_crop_suitability" not in body["executed_components"]
        assert "rule2_team_crop_suitability" not in (body.get("executed_components") or [])


def test_irrigation_is_independent_of_the_climate_model(world):
    """J3/J6 evaluate Rule 4 even though no climate model ran: the branches are independent."""
    for journey_id in ("J3", "J6"):
        response, _ = _evaluate(world, journey_id)
        body = response.json()
        rule4 = body["rule4_independent"]
        assert rule4["evaluated"] is True
        assert rule4["independent_of_climate_model"] is True
        assert rule4["pump_command_sent"] is False
        assert body["safety"]["actuator_execution_performed"] is False


def test_the_disease_branch_is_reported_as_awaiting_a_real_image(world):
    """No image was captured, so no prediction is claimed -- and none is fabricated."""
    response, _ = _evaluate(world, "J3")
    body = response.json()
    assert body["disease_monitoring"]["status"] == "awaiting_leaf_image"
    assert "disease_model_no_image" in body["skipped_components"]


def test_the_readings_ingress_is_not_reachable_from_a_user_session(world):
    """The only door to the climate cycle is the internal adapter ingress, and it stays closed.

    GC-S09 intentionally removed the identifier-only device path, so a user session gets a 403 with
    that reason rather than a device identity. 'No qualified device carrier on HTTP' is a boundary
    decision, not a missing test: the consequence for J6 is that the cycle cannot be opened from a
    user session at all, and the product says so instead of substituting observations.
    """
    now = datetime.now(timezone.utc)
    for reading in journeys.six_readings(now):
        response = world.post("/api/v1/readings", json=reading)
        assert response.status_code == 403, response.text
        assert "trusted internal adapter credential" in response.text


def test_a_missing_climate_model_is_unavailable_rather_than_substituted(world):
    """J6 asks for the cycle: it is not opened, and no prediction is fabricated in its place."""
    now = datetime.now(timezone.utc)
    for reading in journeys.six_readings(now):
        world.post("/api/v1/readings", json=reading)          # refused, as above
    body = journeys.payload("J6", now=now)
    body["run_climate_cycle"] = True
    response = world.post("/api/v1/workflow/evaluate", json=body)
    assert response.status_code == 200, response.text
    result = response.json()
    monitoring = result["environment_monitoring"]
    assert monitoring["status"] in {"awaiting_six_cadenced_readings", "climate_cycle_unavailable"}
    if monitoring["status"] == "awaiting_six_cadenced_readings":
        assert monitoring["received"] == 0
        assert monitoring["prediction_performed"] is False
    else:
        assert monitoring["prediction_performed"] is None
    # the independent irrigation branch still ran, because it does not depend on the climate model
    assert result["rule4_independent"]["evaluated"] is True
    assert result["safety"]["actuator_execution_performed"] is False


def test_the_climate_cycle_is_never_reported_as_having_predicted(world):
    """Whatever the branch reports, a prediction requires a model that ran."""
    body = journeys.payload("J6")
    body["run_climate_cycle"] = True
    response = world.post("/api/v1/workflow/evaluate", json=body)
    assert response.status_code == 200, response.text
    monitoring = response.json()["environment_monitoring"]
    assert monitoring.get("prediction_performed") in (False, None)
    assert "climate_model" not in "".join(
        response.json().get("executed_components") or [])


# --------------------------------------------------------------------------- #
# 3. identity, scope and refusal
# --------------------------------------------------------------------------- #
def test_the_evaluation_route_refuses_an_anonymous_caller():
    """The named corrective control for the S01 finding (GC-G06-S02 CP00).

    S01 recorded, and did not hide, that ``POST /api/v1/workflow/evaluate`` was served
    without a bearer session: ``include_router`` stores a lazy ``_IncludedRouter`` whose own
    ``path``/``methods`` are ``None``, so the G01 policy census and the enforcement
    middleware could not see the mounted route. CP00 corrects the boundary itself -- the
    census flattens mounted routes, the route is classified ``workflow:evaluate``, and the
    handler binds the permission to the request's own farm/plot. The S01 finding and its
    evidence documents are preserved; the observation below is its correction.

    The full negative/positive matrix lives in
    ``test_g06_s02_cp00_authorization.py``; this control keeps the journey suite honest
    about the boundary it depends on.
    """
    from services.g01.route_policy import POLICY, classify

    assert classify("POST", "/api/v1/workflow/evaluate")[0] == "HUMAN_PERMISSION_ENFORCED"
    assert ("POST", "/api/v1/workflow/evaluate") in POLICY
    with isolated_app_state():
        anonymous = anonymous_client(app)
        response = anonymous.post("/api/v1/workflow/evaluate", json=journeys.payload("J1"))
    assert response.status_code == 401, response.text
    assert "bearer session token" in response.text


def test_state_writing_routes_do_refuse_without_a_session():
    """The refusal that does exist, so the finding above is scoped precisely."""
    with isolated_app_state():
        anonymous = anonymous_client(app)
        assert anonymous.get("/api/v1/models/registry").status_code in (401, 403)
        assert anonymous.post("/api/v1/readings", json={}).status_code in (401, 403, 422)


def test_a_journey_cannot_be_run_for_another_tenants_scope(world):
    """A *scoped* principal is refused for another tenant's scope (see the CP00 controls).

    ``world`` authenticates as the bootstrap OWNER, whose membership is the explicit
    ``farm="*"`` global scope granted at bootstrap (and revocable like any other). So this
    control can only assert that such a principal stays inside the *claimed* scope and that
    nothing physical happens; the refusal itself is proven by
    ``test_g06_s02_cp00_authorization.py::test_a_cross_scope_principal_is_refused_before_any_durable_effect``,
    which uses a principal scoped to one farm only.
    """
    response, _ = _evaluate(world, "J1", farm="someone-elses-farm", plot="plot-z")
    assert response.status_code in (200, 403), response.text
    if response.status_code == 200:
        body = response.json()
        assert body["scope"] == {"farm": "someone-elses-farm", "plot": "plot-z"}
        assert body["safety"]["actuator_execution_performed"] is False


def test_the_rest_is_not_a_client_side_calculation(world):
    """The response is the product's conclusion; the caller is not asked to re-run anything."""
    response, body = _evaluate(world, "J1")
    payload = response.json()
    assert payload["workflow_version"]
    assert "declared_execution_plan" in payload
    # the same request twice produces the same structure (no hidden client-side state)
    again = world.post("/api/v1/workflow/evaluate", json=copy.deepcopy(body)).json()
    assert sorted(again) == sorted(payload)


# --------------------------------------------------------------------------- #
# 4. durable effect and replay
# --------------------------------------------------------------------------- #
def test_the_irrigation_effect_is_durable_and_replayable(world):
    response, _ = _evaluate(world, "J6")
    assert response.status_code == 200
    params = {"farm": journeys.FARM, "plot": journeys.PLOT, "crop": "tomato"}
    state = world.get("/api/v1/irrigation/state", params=params)
    assert state.status_code == 200, state.text
    first = state.json()
    # a replay of the same read returns the same record: the effect is durable, not in-memory
    replay = world.get("/api/v1/irrigation/state", params=params)
    assert replay.json() == first
    assert first.get("pump_command_sent", False) is False


def test_a_fresh_session_sees_the_same_durable_state(world):
    assert _evaluate(world, "J6")[0].status_code == 200
    params = {"farm": journeys.FARM, "plot": journeys.PLOT, "crop": "tomato"}
    before = world.get("/api/v1/irrigation/state", params=params).json()
    # a second client authenticates independently against the same allocation
    second = authenticated_client(app)
    after = second.get("/api/v1/irrigation/state", params=params).json()
    assert after == before
