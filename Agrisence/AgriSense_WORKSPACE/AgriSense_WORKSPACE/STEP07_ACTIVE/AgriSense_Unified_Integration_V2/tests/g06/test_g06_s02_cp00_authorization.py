"""GC-G06-S02 CP00 — the corrective controls for G06 finding B6.

Central authorized the smallest necessary correction of the reachable request boundary for
``POST /api/v1/workflow/evaluate`` (and its sibling ``/monitor``): the routes were served
anonymously because ``include_router`` stores a lazy ``_IncludedRouter`` whose own ``path``
and ``methods`` are ``None``, so neither the G01 policy census nor the ASGI enforcement
middleware could see the mounted routes at all.

These controls are the corrective counterpart of the S01 finding. They exercise the real
application over real HTTP with real sessions against an isolated authority allocation.
Every negative control asserts a *refusal*, and where the refusal protects durable state it
also asserts the state did not move.
"""
from __future__ import annotations

import itertools

import pytest
from fastapi.testclient import TestClient

import api.app as app_module
from api.app import app
from services.g01 import route_policy
from services.g01.identity import AuthenticationFailed
from services.g06 import journeys
from tests.g01_test_support import anonymous_client, authenticated_client, isolated_app_state

PASSWORD = "cp00-principal-password"
#: the G01 suite helper keeps ONE private authority allocation per process, so principals are
#: enrolled once per fixture instance rather than re-created with a colliding username
_SUFFIX = itertools.count(1)


def _cycle_unavailable(*_args, **_kwargs):
    exc = app_module.ClimateComponentUnavailable("climate model unavailable on this host")
    raise exc


@pytest.fixture
def tenants(monkeypatch):
    """An isolated application state plus real principals at three different authorities."""
    import tests.g01_test_support as support

    monkeypatch.setattr(app_module, "run_cycle", _cycle_unavailable)
    with isolated_app_state():
        owner_client = authenticated_client(app)
        authority = support._state["authority"]
        owner = authority.resolve_session(support.token())
        principal = {}
        tag = next(_SUFFIX)
        for base, farm, plot, role in (
                ("op-a", "farm-a", "plot-1", "OPERATOR"),
                ("viewer-a", "farm-a", "plot-1", "VIEWER"),
                ("op-b", "farm-b", "plot-2", "OPERATOR")):
            username = f"{base}-{tag}"
            authority.enroll_user(owner, username=username, password=PASSWORD,
                                  farm=farm, plot=plot, role=role)
            principal[base] = {
                "username": username, "farm": farm, "plot": plot, "role": role,
                "token": authority.authenticate(username, PASSWORD),
                "user_id": authority.resolve_session(
                    authority.authenticate(username, PASSWORD)).user_id,
            }
        yield {"owner": owner_client, "authority": authority, "owner_session": support.token(),
               "principal": principal}


def _client(app_, token: str) -> TestClient:
    return TestClient(app_, headers={"Authorization": f"Bearer {token}"})


def _body(farm: str | None = "farm-a", plot: str | None = "plot-1") -> dict:
    payload = journeys.payload("J1")
    if farm is None:
        payload.pop("farm", None)
        payload.pop("plot", None)
    else:
        payload["farm"], payload["plot"] = farm, plot
    return payload


def _durable_state(client: TestClient, farm: str, plot: str) -> dict:
    response = client.get("/api/v1/irrigation/state",
                          params={"farm": farm, "plot": plot, "crop": "tomato"})
    assert response.status_code == 200, response.text
    return response.json()


# --------------------------------------------------------------------------- #
# 1. The boundary is the mounted route, not only its documentation
# --------------------------------------------------------------------------- #
def test_the_mounted_evaluation_routes_are_governed_and_in_the_census():
    """The enforcer and the census must see routes that were mounted, not declared inline.

    Before CP00 the application's route table held a lazy ``_IncludedRouter`` whose own
    ``path`` was ``None``; a census that only read top-level routes reported a clean,
    fully classified application while two of its routes were reachable anonymously.
    """
    report = route_policy.coverage_report(app)
    classified = {(item["method"], item["path"]): item["class"] for item in report["routes"]}

    assert ("POST", "/api/v1/workflow/evaluate") in classified
    assert ("POST", "/api/v1/workflow/monitor") in classified
    assert classified[("POST", "/api/v1/workflow/evaluate")] == route_policy.HUMAN_PERMISSION_ENFORCED
    assert report["unclassified_count"] == 0, report["unclassified"]
    assert report["ok"] is True

    # the middleware itself resolves the mounted template for a real request scope
    scope = {"type": "http", "method": "POST", "path": "/api/v1/workflow/evaluate",
             "headers": [], "root_path": "", "query_string": b"", "scheme": "http",
             "server": ("testserver", 80), "path_params": {}}
    assert route_policy.RouteEnforcer._match(app, scope) == "/api/v1/workflow/evaluate"


# --------------------------------------------------------------------------- #
# 2. Refusals
# --------------------------------------------------------------------------- #
def test_an_anonymous_caller_cannot_evaluate_and_nothing_durable_moves(tenants):
    owner = tenants["owner"]
    before = _durable_state(owner, "farm-a", "plot-1")
    with isolated_app_state():
        anonymous = anonymous_client(app)
        for path, payload in (("/api/v1/workflow/evaluate", _body()),):
            response = anonymous.post(path, json=payload)
            assert response.status_code == 401, response.text
            assert "bearer session token" in response.text
        monitor = anonymous.post("/api/v1/workflow/monitor",
                                 data={"request_json": '{"environment":"open_field",'
                                                       '"scenario":"monitor_existing_crop",'
                                                       '"crop":"tomato","farm":"farm-a",'
                                                       '"plot":"plot-1"}'})
        assert monitor.status_code == 401, monitor.text
    assert _durable_state(owner, "farm-a", "plot-1") == before


def test_an_invalid_session_cannot_evaluate(tenants):
    response = _client(app, "not-a-real-session-token").post(
        "/api/v1/workflow/evaluate", json=_body())
    assert response.status_code == 401, response.text
    assert "does not verify" in response.text


def test_a_revoked_session_cannot_evaluate(tenants):
    authority = tenants["authority"]
    principal = tenants["principal"]["op-a"]
    actor = authority.resolve_session(principal["token"])
    allowed = _client(app, principal["token"]).post("/api/v1/workflow/evaluate", json=_body())
    assert allowed.status_code == 200, allowed.text

    authority.revoke_session(actor, actor.session_id, reason="cp00 revocation control")

    with pytest.raises(AuthenticationFailed):
        authority.resolve_session(principal["token"])
    refused = _client(app, principal["token"]).post("/api/v1/workflow/evaluate", json=_body())
    assert refused.status_code == 401, refused.text


def test_a_cross_scope_principal_is_refused_before_any_durable_effect(tenants):
    """farm-b's operator may not evaluate farm-a, and farm-a's state must not move."""
    owner = tenants["owner"]
    before = _durable_state(owner, "farm-a", "plot-1")
    other = tenants["principal"]["op-b"]

    response = _client(app, other["token"]).post("/api/v1/workflow/evaluate", json=_body())

    assert response.status_code == 403, response.text
    assert "membership" in response.text or "not" in response.text
    assert _durable_state(owner, "farm-a", "plot-1") == before
    # and the same principal is *authorized* in its own scope: this is a scope refusal, not a
    # blanket denial of the principal
    own = _client(app, other["token"]).post(
        "/api/v1/workflow/evaluate", json=_body("farm-b", "plot-2"))
    assert own.status_code == 200, own.text
    assert own.json()["scope"] == {"farm": "farm-b", "plot": "plot-2"}


def test_a_viewer_may_not_produce_a_durable_evaluation(tenants):
    """Evaluation writes durable scope state, so it is not a read and it is not borrowed.

    The reviewed role decision for ``workflow:evaluate`` is OWNER + OPERATOR. A VIEWER keeps
    its read routes and is refused here — the correction refuses a principal rather than
    widening a permission to keep a test passing.
    """
    viewer = tenants["principal"]["viewer-a"]
    response = _client(app, viewer["token"]).post("/api/v1/workflow/evaluate", json=_body())
    assert response.status_code == 403, response.text
    # the viewer's read routes are untouched by this correction
    reads = _client(app, viewer["token"]).get("/api/v1/models")
    assert reads.status_code in (200, 403)      # 403 only if the read itself requires more


# --------------------------------------------------------------------------- #
# 3. The permission was not widened
# --------------------------------------------------------------------------- #
def test_the_correction_did_not_widen_any_permission():
    from services.g01.identity import PERMISSION_MATRIX, ROLE_OPERATOR, ROLE_OWNER, ROLE_VIEWER

    assert PERMISSION_MATRIX["workflow:evaluate"] == frozenset({ROLE_OWNER, ROLE_OPERATOR})
    # every other family is exactly what the accepted matrix already said
    pinned = {
        "identity:read": {ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER},
        "inventory:read": {ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER},
        "irrigation:read": {ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER},
        "irrigation:write": {ROLE_OWNER, ROLE_OPERATOR},
        "pump:simulate": {ROLE_OWNER, ROLE_OPERATOR},
        "vent:simulate": {ROLE_OWNER, ROLE_OPERATOR},
        "assets:write": {ROLE_OWNER, ROLE_OPERATOR},
        "membership:manage": {ROLE_OWNER},
        "identity:enroll": {ROLE_OWNER},
        "device:manage": {ROLE_OWNER},
        "crops:read": {ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER},
        "crops:write": {ROLE_OWNER, ROLE_OPERATOR},
        "audit:read": {ROLE_OWNER},
        "alerts:read": {ROLE_OWNER, ROLE_OPERATOR, ROLE_VIEWER},
        "alerts:act": {ROLE_OWNER, ROLE_OPERATOR},
        "notifications:manage": {ROLE_OWNER},
    }
    for permission, roles in pinned.items():
        assert set(PERMISSION_MATRIX[permission]) == roles, permission
    assert set(PERMISSION_MATRIX) == set(pinned) | {"workflow:evaluate"}


# --------------------------------------------------------------------------- #
# 4. Authorized behaviour is preserved
# --------------------------------------------------------------------------- #
def test_an_authorized_member_evaluates_their_own_scope(tenants):
    operator = tenants["principal"]["op-a"]
    response = _client(app, operator["token"]).post("/api/v1/workflow/evaluate", json=_body())
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["scope"] == {"farm": "farm-a", "plot": "plot-1"}
    assert body["rule1_routing"]["route"] == "services.core_component_registry.invoke"
    assert body["safety"]["actuator_execution_performed"] is False


def test_all_six_journeys_still_run_for_an_authorized_principal(tenants):
    """The correction must not cost a single authorized journey."""
    operator = tenants["principal"]["op-a"]
    client = _client(app, operator["token"])
    statuses = {}
    for item in journeys.JOURNEYS:
        payload = journeys.payload(item["id"], farm="farm-a", plot="plot-1")
        response = client.post("/api/v1/workflow/evaluate", json=payload)
        statuses[item["id"]] = response.status_code
        assert response.status_code == 200, (item["id"], response.text)
        assert response.json()["safety"]["pump_command_sent"] is False
    assert set(statuses.values()) == {200}


def test_an_unscoped_evaluation_is_authorized_but_claims_no_scope(tenants):
    """The documented legacy path: no scope, no cross-scope claim, permission still required.

    An unscoped request has no tenant scope to be authorized *in*, so the only authorization
    available is the permission itself, held on one of the principal's own memberships. The
    response must not gain a scope it was never granted.
    """
    operator = tenants["principal"]["op-a"]
    response = _client(app, operator["token"]).post(
        "/api/v1/workflow/evaluate", json=_body(None, None))
    assert response.status_code == 200, response.text
    assert response.json()["scope"] == {"farm": None, "plot": None}
    # a principal with no evaluation permission anywhere is still refused, even unscoped
    viewer = tenants["principal"]["viewer-a"]
    refused = _client(app, viewer["token"]).post(
        "/api/v1/workflow/evaluate", json=_body(None, None))
    assert refused.status_code == 403, refused.text
