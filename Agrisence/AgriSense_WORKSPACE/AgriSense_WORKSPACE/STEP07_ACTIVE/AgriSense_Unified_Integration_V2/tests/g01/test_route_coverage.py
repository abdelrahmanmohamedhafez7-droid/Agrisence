"""GC-S04 CP03 — executable route coverage and enforcement controls.

These controls drive the *real* application over HTTP. Authentication uses a
real session obtained by real login against the real authority; nothing here
injects a principal object.

Scope: HOST_ONLY. No native qualification, no authority activation.
"""
import os
import tempfile

import pytest

from services.g01 import api_scope
from services.g01.route_policy import (
    DEVICE_AUTHORITY,
    HUMAN_AUTHENTICATED,
    POLICY,
    PUBLIC_EXPLICIT,
    coverage_report,
)

PASSWORD = "route-coverage-owner-password"
BOOTSTRAP = "route-coverage-bootstrap-token-01"


@pytest.fixture(scope="module")
def client_and_authority():
    previous_db = os.environ.get("AGRISENCE_G01_DB")
    os.environ["AGRISENCE_G01_DB"] = os.path.join(
        tempfile.mkdtemp(prefix="g01-route-"), "authority.sqlite")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP
    api_scope.reset_authority()
    from fastapi.testclient import TestClient
    from api.app import app
    client = TestClient(app)
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="route-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    token = authority.authenticate("route-owner", PASSWORD)
    yield client, authority, token
    # restore the shared harness environment so later modules keep working
    if previous_db is None:
        os.environ.pop("AGRISENCE_G01_DB", None)
    else:
        os.environ["AGRISENCE_G01_DB"] = previous_db
    api_scope.reset_authority()


def _protected_routes(client_and_authority):
    client, _authority, _token = client_and_authority
    from api.app import app
    report = coverage_report(app)
    return [route for route in report["routes"]
            if route["class"] in (HUMAN_AUTHENTICATED,)]


def test_every_registered_route_is_classified(client_and_authority):
    client, _authority, _token = client_and_authority
    from api.app import app
    report = coverage_report(app)
    assert report["ok"], report["unclassified"]
    assert report["unclassified_count"] == 0
    assert report["registered"] >= 60
    assert report["by_class"].get(PUBLIC_EXPLICIT, 0) >= 1
    assert report["by_class"].get(HUMAN_AUTHENTICATED, 0) >= 40
    assert report["by_class"].get(DEVICE_AUTHORITY, 0) >= 2


def test_public_routes_are_only_liveness_and_schema(client_and_authority):
    client, _authority, _token = client_and_authority
    public = sorted(path for (method, path), (kind, _why) in POLICY.items()
                    if kind == PUBLIC_EXPLICIT)
    assert public == sorted([
        "/", "/health", "/api/v1/health", "/docs", "/docs/oauth2-redirect",
        "/openapi.json", "/redoc", "/api/v1/g01/sessions"])
    for path in ("/", "/health", "/api/v1/health"):
        assert client.get(path).status_code == 200


def test_every_protected_route_refuses_anonymous_access(client_and_authority):
    """No protected route may answer 2xx without a verified session."""
    client, _authority, _token = client_and_authority
    failures = []
    for route in _protected_routes(client_and_authority):
        method, path = route["method"], route["path"]
        concrete = (path.replace("{crop_id}", "tomato")
                        .replace("{sensor_id}", "bme280")
                        .replace("{operation_id}", "op-1")
                        .replace("{override_id}", "ov-1")
                        .replace("{crop_type}", "tomato")
                        .replace("{membership_id}", "mem-1"))
        response = client.request(method, concrete)
        if 200 <= response.status_code < 300:
            failures.append((method, concrete, response.status_code))
    assert not failures, f"protected routes answered anonymously: {failures}"


def test_protected_routes_accept_a_real_session(client_and_authority):
    """The same routes work for an authenticated owner (positive control)."""
    client, _authority, token = client_and_authority
    headers = {"Authorization": f"Bearer {token}"}
    for path in ("/api/v1/config", "/api/v1/components", "/api/v1/models/registry",
                 "/api/v1/sensors/registry", "/api/v1/sensors/mapping",
                 "/api/v1/profiles/crops", "/api/v1/models/crops",
                 "/api/v1/integration/status", "/api/v1/workflow/plan",
                 "/api/v1/guidance/coverage", "/api/v1/providers"):
        assert client.get(path, headers=headers).status_code == 200, path


def test_device_authority_routes_are_not_converted_to_human_authentication(
        client_and_authority):
    """Device paths keep their own fail-closed credential gate."""
    client, _authority, token = client_and_authority
    headers = {"Authorization": f"Bearer {token}"}
    # a human session must not satisfy the trusted-adapter device boundary:
    # the request still fails its own credential/validation gate
    response = client.put("/api/v1/irrigation/state", headers=headers, json={})
    assert response.status_code in (403, 422)
    assert response.status_code != 200
    # and the device path is classified as a device domain, not human auth
    assert POLICY[("PUT", "/api/v1/irrigation/state")][0] == DEVICE_AUTHORITY
    assert POLICY[("POST", "/api/v1/readings")][0] == DEVICE_AUTHORITY


def test_a_newly_registered_unclassified_route_is_denied(client_and_authority):
    """The coverage mechanism fails closed for a route nobody classified."""
    client, _authority, token = client_and_authority
    from api.app import app
    from fastapi.routing import APIRoute

    def _unclassified():
        return {"leaked": True}

    route = APIRoute("/api/v1/unclassified-probe", _unclassified, methods=["GET"])
    app.router.routes.append(route)
    try:
        anonymous = client.get("/api/v1/unclassified-probe")
        assert anonymous.status_code == 403
        assert "not classified" in anonymous.json()["detail"]
        # even an authenticated caller is refused: the route is not in policy
        authenticated = client.get("/api/v1/unclassified-probe",
                                   headers={"Authorization": f"Bearer {token}"})
        assert authenticated.status_code == 403
    finally:
        app.router.routes.remove(route)


def test_caller_supplied_identity_headers_confer_nothing(client_and_authority):
    client, _authority, _token = client_and_authority
    forged = {"X-User-Id": "usr-owner", "X-Role": "OWNER", "X-Farm": "giza",
              "X-G01-Actor": "OWNER"}
    assert client.get("/api/v1/config", headers=forged).status_code == 401
    assert client.get("/api/v1/config",
                      headers={**forged, "Authorization": "Bearer forged"}).status_code == 401


def test_revoked_session_is_refused_by_the_route_boundary(client_and_authority):
    client, authority, _token = client_and_authority
    token = authority.authenticate("route-owner", PASSWORD)
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/config", headers=headers).status_code == 200
    actor = authority.resolve_session(token)
    authority.revoke_session(actor, actor.session_id, reason="route coverage")
    assert client.get("/api/v1/config", headers=headers).status_code == 401
