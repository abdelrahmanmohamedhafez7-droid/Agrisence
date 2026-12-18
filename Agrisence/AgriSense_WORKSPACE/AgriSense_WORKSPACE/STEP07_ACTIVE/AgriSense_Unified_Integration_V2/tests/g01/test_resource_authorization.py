"""GC-S06 §2 — actual resource ownership enforcement over real HTTP.

Two independent resource owners hold nonempty data in the real application
store. Every control below issues a real HTTP request with a real session; no
mock principal is used and no response is post-filtered to look isolated.

The ownership authority is the persisted farm/plot scope of each record plus the
caller's G01 membership. A caller-supplied identifier never authorizes anything.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from tests.g01_test_support import (authenticated_client, authority,
                                    isolated_app_state, token)

FARM_A, PLOT_A = "giza", "p1"
FARM_B, PLOT_B = "aswan", "p9"


def _irrigation_block(now):
    iso = lambda dt: dt.isoformat()
    return {
        "medium": "mineral_soil",
        "moisture_method": "capacitive_calibrated",
        "moisture": {"value": 20.0, "unit": "%VWC", "method": "capacitive_calibrated",
                     "timestamp": iso(now - timedelta(seconds=10)), "quality": "ok"},
        "water_source": {"type": "tank", "tank": {"level_pct": {
            "value": 80.0, "unit": "%",
            "timestamp": iso(now - timedelta(seconds=10)), "quality": "ok"}}},
        "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                 "max_daily_ml": 400, "max_run_s": 300, "flow_ml_per_min": 105},
    }


def _create_body(event_id, farm, plot, now=None):
    now = now or datetime.now(timezone.utc)
    return {"event_id": event_id, "farm": farm, "plot": plot, "crop": "tomato",
            "stage": "vegetative", "environment": "open_field",
            "simulation": True, "simulation_confirmed": True,
            **_irrigation_block(now)}


@pytest.fixture(scope="module")
def world():
    from api.app import app
    with isolated_app_state():               # private disposable app store
        yield _world(app)


def _world(app):
    client = authenticated_client(app)       # binds a private allocation
    auth = authority()
    owner = token()
    owner_actor = auth.resolve_session(owner)
    people = {"owner": owner}
    for username, password, farm, plot, role in (
            ("tenant-a", "tenant-a-strong-pass", FARM_A, PLOT_A, "OPERATOR"),
            ("tenant-b", "tenant-b-strong-pass", FARM_B, PLOT_B, "OPERATOR"),
            ("viewer-a", "viewer-a-strong-pass", FARM_A, PLOT_A, "VIEWER")):
        auth.enroll_user(owner_actor, username=username, password=password,
                         farm=farm, plot=plot, role=role)
        people[username] = auth.authenticate(username, password)
    hdr = lambda who: {"Authorization": f"Bearer {people[who]}"}
    return {"client": client, "auth": auth, "people": people, "hdr": hdr}


def _create(world, who, event_id, farm, plot):
    return world["client"].post("/api/v1/pump-simulation/operations",
                                headers=world["hdr"](who),
                                json=_create_body(event_id, farm, plot))


@pytest.fixture(scope="module")
def resources(world):
    """Nonempty, independent data for two tenants — created over real HTTP."""
    unique = uuid.uuid4().hex[:8]
    a = _create(world, "tenant-a", f"evt-a-{unique}", FARM_A, PLOT_A)
    b = _create(world, "tenant-b", f"evt-b-{unique}", FARM_B, PLOT_B)
    assert a.status_code == 200, a.text
    assert b.status_code == 200, b.text
    return {"a": a.json()["operation"], "b": b.json()["operation"]}


# --------------------------------------------------------------------------- #
# authorized farm-scoped operation (no global Owner membership required)
# --------------------------------------------------------------------------- #
def test_farm_scoped_operator_can_create_and_read_its_own_resource(world, resources):
    op = resources["a"]
    detail = world["client"].get(
        f"/api/v1/pump-simulation/operations/{op['operation_id']}",
        headers=world["hdr"]("tenant-a"), params={"farm": FARM_A, "plot": PLOT_A})
    assert detail.status_code == 200, detail.text
    assert detail.json()["operation"]["farm"].lower() == FARM_A


# --------------------------------------------------------------------------- #
# cross-tenant isolation: detail, list, count and accounting
# --------------------------------------------------------------------------- #
def test_tenant_a_cannot_read_tenant_b_operation(world, resources):
    b = resources["b"]
    for params in ({"farm": FARM_A, "plot": PLOT_A}, {}):
        response = world["client"].get(
            f"/api/v1/pump-simulation/operations/{b['operation_id']}",
            headers=world["hdr"]("tenant-a"), params=params)
        assert response.status_code == 404, response.text
        assert "aswan" not in response.text.lower()


def test_scope_substitution_with_a_foreign_scope_is_refused(world, resources):
    b = resources["b"]
    # naming tenant B's scope does not grant it to tenant A
    response = world["client"].get(
        f"/api/v1/pump-simulation/operations/{b['operation_id']}",
        headers=world["hdr"]("tenant-a"), params={"farm": FARM_B, "plot": PLOT_B})
    assert response.status_code == 403, response.text


def test_list_count_is_constrained_before_the_response_is_built(world, resources):
    a = world["client"].get("/api/v1/pump-simulation/operations",
                            headers=world["hdr"]("tenant-a")).json()
    assert a["count"] == len(a["operations"]) == 1
    assert {op["farm"].lower() for op in a["operations"]} == {FARM_A}

    b = world["client"].get("/api/v1/pump-simulation/operations",
                            headers=world["hdr"]("tenant-b")).json()
    assert b["count"] == 1
    assert {op["farm"].lower() for op in b["operations"]} == {FARM_B}

    everything = world["client"].get("/api/v1/pump-simulation/operations",
                                     headers=world["hdr"]("owner")).json()
    assert everything["count"] == 2      # the global principal sees both tenants


def test_accounting_is_tenant_isolated(world, resources):
    ok = world["client"].get("/api/v1/pump-simulation/accounting",
                             headers=world["hdr"]("tenant-a"),
                             params={"farm": FARM_A, "plot": PLOT_A})
    assert ok.status_code == 200, ok.text
    foreign = world["client"].get("/api/v1/pump-simulation/accounting",
                                  headers=world["hdr"]("tenant-a"),
                                  params={"farm": FARM_B, "plot": PLOT_B})
    assert foreign.status_code == 403, foreign.text


# --------------------------------------------------------------------------- #
# mutation refusal without a protected mutation
# --------------------------------------------------------------------------- #
def test_viewer_mutation_is_refused(world):
    response = _create(world, "viewer-a", f"evt-viewer-{uuid.uuid4().hex[:8]}",
                       FARM_A, PLOT_A)
    assert response.status_code == 403, response.text


def test_cross_tenant_transition_is_refused_and_mutates_nothing(world, resources):
    b = resources["b"]
    before = world["client"].get(
        f"/api/v1/pump-simulation/operations/{b['operation_id']}",
        headers=world["hdr"]("owner")).json()
    body = {"event_type": "acknowledge", "event_id": "evt-x-ack", "farm": FARM_A,
            "plot": PLOT_A, "expected_version": before["operation"]["version"],
            "simulation": True, "simulation_confirmed": True}
    response = world["client"].post(
        f"/api/v1/pump-simulation/operations/{b['operation_id']}/transitions",
        headers=world["hdr"]("tenant-a"), json=body)
    assert response.status_code == 404, response.text
    after = world["client"].get(
        f"/api/v1/pump-simulation/operations/{b['operation_id']}",
        headers=world["hdr"]("owner")).json()
    assert after["operation"]["version"] == before["operation"]["version"]
    assert [e["event_type"] for e in after["operation"]["events"]] == \
           [e["event_type"] for e in before["operation"]["events"]]


def test_irrigation_read_refuses_the_ambiguous_legacy_scope(world):
    scoped = world["client"].get("/api/v1/irrigation/state",
                                 headers=world["hdr"]("tenant-a"),
                                 params={"crop": "tomato", "farm": FARM_A, "plot": PLOT_A})
    assert scoped.status_code != 403, scoped.text
    legacy = world["client"].get("/api/v1/irrigation/state",
                                 headers=world["hdr"]("tenant-a"),
                                 params={"crop": "tomato"})
    assert legacy.status_code == 403, legacy.text


# --------------------------------------------------------------------------- #
# ventilation: scope admission happens instead of payload evaluation
# --------------------------------------------------------------------------- #
def test_vent_state_scope_is_membership_checked(world):
    foreign = world["client"].get("/api/v1/vent-simulation/state",
                                  headers=world["hdr"]("tenant-a"),
                                  params={"farm": FARM_B, "plot": PLOT_B})
    assert foreign.status_code == 403, foreign.text
    own = world["client"].get("/api/v1/vent-simulation/state",
                              headers=world["hdr"]("tenant-a"),
                              params={"farm": FARM_A, "plot": PLOT_A})
    assert own.status_code == 200, own.text


def test_vent_mutation_scope_is_refused_with_a_valid_payload(world):
    from tests.test_m3_e_vent_api_integration import _create_body as vent_body
    now = datetime.now(timezone.utc)
    body = vent_body(now, event_id="evt-v-1")
    body["farm"], body["plot"] = FARM_A, PLOT_A
    foreign = world["client"].post("/api/v1/vent-simulation/operations",
                                   headers=world["hdr"]("tenant-b"), json=body)
    assert foreign.status_code == 403, foreign.text
    own = world["client"].post("/api/v1/vent-simulation/operations",
                               headers=world["hdr"]("tenant-a"), json=body)
    assert own.status_code != 403, own.text


# --------------------------------------------------------------------------- #
# revocation ordering
# --------------------------------------------------------------------------- #
def test_revocation_before_the_operation_refuses_and_creates_nothing(world):
    auth = world["auth"]
    victim = "tenant-b"
    login = world["client"].post("/api/v1/g01/sessions",
                                 json={"username": victim,
                                       "password": "tenant-b-strong-pass"})
    assert login.status_code == 200, login.text
    session = login.json()["session_token"]
    before = world["client"].get("/api/v1/pump-simulation/operations",
                                 headers=world["hdr"]("owner")).json()["count"]
    actor = auth.resolve_session(session)
    auth.revoke_session(actor, actor.session_id, reason="qualification")
    refused = world["client"].post("/api/v1/pump-simulation/operations",
                                   headers={"Authorization": f"Bearer {session}"},
                                   json=_create_body(f"evt-revoked-{uuid.uuid4().hex[:8]}",
                                                     FARM_B, PLOT_B))
    assert refused.status_code == 401, refused.text
    after = world["client"].get("/api/v1/pump-simulation/operations",
                                headers=world["hdr"]("owner")).json()["count"]
    assert after == before


def test_census_is_derived_from_the_executable_application():
    from api.app import app
    from services.g01.route_policy import POLICY, coverage_report
    report = coverage_report(app)
    assert report["unclassified_count"] == 0
    assert report["unbound_policy_entries"] == []
    counted = sum(report["by_class"].values())
    assert counted == report["registered"]
    assert report["policy_entries"] == len(POLICY)
    assert report["resource_scoped"] >= 5
    assert report["permission_enforced"] >= 18
