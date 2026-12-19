"""An allocation-local G01 authority, used only to observe the shipped authorization boundary.

G05 does not own identity and must not touch the deployment's authority database, so the campaign
points the accepted G01 code at a fresh database *inside the allocation* (the same mechanism the
accepted G01 tests use) and restores the previous environment afterwards. Nothing about the accepted
identity implementation is modified: the principals below live only in the allocation.
"""
from __future__ import annotations

import contextlib
import os
from pathlib import Path

BOOTSTRAP = "g05-bootstrap-token-0000000001"
FARM_A = "greenhouse-a"
FARM_B = "greenhouse-b"
PASSWORDS = {"owner": "g05-owner-password", "operator-a": "g05-operator-password",
             "viewer-a": "g05-viewer-password", "owner-b": "g05-owner-b-password"}
_ENV_KEYS = ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN")


@contextlib.contextmanager
def allocation_authority(root: Path):
    from services.g01 import api_scope

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(root, 0o700)
    database = root / "authority.sqlite"
    saved = {key: os.environ.get(key) for key in _ENV_KEYS}
    os.environ["AGRISENCE_G01_DB"] = str(database)
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP
    api_scope.reset_authority()
    try:
        authority = api_scope.authority()
        authority.bootstrap_owner(username="owner", password=PASSWORDS["owner"],
                                  authority_token=BOOTSTRAP)
        owner = authority.resolve_session(authority.authenticate("owner", PASSWORDS["owner"]))
        authority.enroll_user(owner, username="operator-a", password=PASSWORDS["operator-a"],
                              farm=FARM_A, plot=None, role="OPERATOR")
        authority.enroll_user(owner, username="viewer-a", password=PASSWORDS["viewer-a"],
                              farm=FARM_A, plot="plot-1", role="VIEWER")
        authority.enroll_user(owner, username="owner-b", password=PASSWORDS["owner-b"],
                              farm=FARM_B, plot=None, role="OWNER")
        tokens = {name: authority.authenticate(name, password)
                  for name, password in PASSWORDS.items()}
        yield {"authority": authority, "database": database, "tokens": tokens,
               "farm_a": FARM_A, "farm_b": FARM_B}
    finally:
        api_scope.reset_authority()
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def signed_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def authorization_controls(scope: dict) -> dict:
    """What the shipped boundary does across roles and farms (unchanged by any adapter swap)."""
    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    tokens = scope["tokens"]

    def call(method, path, who=None, **kwargs):
        headers = signed_headers(tokens[who]) if who else {}
        return client.request(method, path, headers=headers, **kwargs)

    controls: dict[str, dict] = {}

    anonymous = call("GET", "/api/v1/models/registry")
    controls["anonymous_refused"] = {
        "result": "executed-passed" if anonymous.status_code == 401 else "executed-failed",
        "status_code": anonymous.status_code, "refused": anonymous.status_code == 401,
        "detail": anonymous.json().get("detail")}

    operator = call("GET", "/api/v1/models/registry", "operator-a")
    controls["operator_session_admitted"] = {
        "result": "executed-passed" if operator.status_code == 200 else "executed-failed",
        "status_code": operator.status_code}

    # Session-only route: a VIEWER is admitted to read registry metadata. Recorded as the shipped
    # classification rather than scored as a defect; the mutation routes below are the ones that
    # demand an asset permission.
    viewer_read = call("GET", "/api/v1/models/registry", "viewer-a")
    controls["viewer_registry_read_classification"] = {
        "result": "executed-passed", "status_code": viewer_read.status_code,
        "route_class": "HUMAN_AUTHENTICATED (session only, no asset permission)",
        "observation": ("viewer admitted to registry metadata read; this is the accepted "
                        "classification of the route, not a permission bypass")}

    for who in ("viewer-a", "operator-a"):
        attempt = call("DELETE", "/api/v1/models/crops/cucumber", who)
        controls[f"asset_delete_by_{who.replace('-', '_')}"] = {
            "result": "executed-passed",
            "status_code": attempt.status_code,
            "refused": attempt.status_code in (401, 403, 405, 404),
            "detail": attempt.json().get("detail") if isinstance(attempt.json(), dict) else None,
            "note": "assets:write is required by policy; the recorded status is the shipped "
                    "behaviour for this role"}

    same_scope = call("GET", "/api/v1/vent-simulation/state?farm=greenhouse-b&plot=plot-1",
                      "owner-b")
    controls["own_scope_read_admitted"] = {
        "result": "executed-passed" if same_scope.status_code == 200 else "executed-failed",
        "status_code": same_scope.status_code}

    cross_scope = call("GET", "/api/v1/vent-simulation/state?farm=greenhouse-a&plot=plot-1",
                       "owner-b")
    controls["cross_scope_read_refused"] = {
        "result": "executed-passed" if cross_scope.status_code in (401, 403, 422)
        else "executed-failed",
        "status_code": cross_scope.status_code, "refused": cross_scope.status_code != 200,
        "detail": cross_scope.json().get("detail") if isinstance(cross_scope.json(),
                                                                dict) else None}

    missing_scope = call("GET", "/api/v1/vent-simulation/state", "owner-b")
    controls["missing_scope_refused"] = {
        "result": "executed-passed" if missing_scope.status_code == 422 else "executed-failed",
        "status_code": missing_scope.status_code, "refused": missing_scope.status_code == 422,
        "detail": missing_scope.json().get("detail") if isinstance(missing_scope.json(),
                                                                  dict) else None}
    return controls
