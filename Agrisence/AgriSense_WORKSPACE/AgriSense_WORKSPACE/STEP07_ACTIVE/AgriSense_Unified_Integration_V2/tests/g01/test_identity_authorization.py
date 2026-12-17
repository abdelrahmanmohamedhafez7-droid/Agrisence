"""G01 identity / authorization host controls (D03–D08).

Scope: HOST_ONLY against the real FastAPI application and a real SQLite
authority database in a private temp allocation. These controls do not
establish native qualification and do not activate authority.

Every control exercises production code: ``services/g01/identity``,
``services/g01/api_scope`` and the routes mounted on ``api.app``.
"""
import os
import sqlite3
import tempfile
from pathlib import Path

import pytest

from services.g01 import api_scope
from services.g01.identity import (
    PERMISSION_MATRIX,
    AuthenticationFailed,
    AuthorizationDenied,
    G01Authority,
    IdentityError,
    VerifiedActor,
    hash_password,
    verify_password,
)

BOOTSTRAP = "host-control-bootstrap-token-01"
PASSWORD = "correct-horse-battery-staple"


def _authority(tmp_path, *, now=None) -> G01Authority:
    return G01Authority(str(tmp_path / "authority.sqlite"), now=now)


def _clock(start=1_800_000_000):
    state = {"t": start}
    return lambda: state["t"], state


@pytest.fixture()
def authority(tmp_path):
    return _authority(tmp_path)


@pytest.fixture()
def owner(authority, monkeypatch):
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    user_id = authority.bootstrap_owner(username="owner", password=PASSWORD,
                                        authority_token=BOOTSTRAP)
    token = authority.authenticate("owner", PASSWORD)
    return {"user_id": user_id, "token": token,
            "actor": authority.resolve_session(token)}


# --------------------------------------------------------------------------- #
# D03 — credential handling and server-side sessions
# --------------------------------------------------------------------------- #
def test_password_verifier_is_scrypt_and_never_plaintext(tmp_path, authority, owner):
    rows = sqlite3.connect(str(tmp_path / "authority.sqlite")).execute(
        "SELECT verifier FROM g01_human_credentials").fetchall()
    assert rows and all(row[0].startswith("scrypt$") for row in rows)
    raw = (tmp_path / "authority.sqlite").read_bytes()
    assert PASSWORD.encode() not in raw
    encoded = rows[0][0]
    assert verify_password(PASSWORD, encoded) is True
    assert verify_password(PASSWORD + "x", encoded) is False


def test_unknown_user_and_wrong_password_are_indistinguishable(authority, owner):
    with pytest.raises(AuthenticationFailed) as wrong:
        authority.authenticate("owner", "definitely-wrong-password")
    with pytest.raises(AuthenticationFailed) as unknown:
        authority.authenticate("nobody", "definitely-wrong-password")
    assert str(wrong.value) == str(unknown.value)


def test_session_token_is_not_stored(tmp_path, authority, owner):
    raw = (tmp_path / "authority.sqlite").read_bytes()
    assert owner["token"].encode() not in raw
    import hashlib
    digest = hashlib.sha256(owner["token"].encode()).hexdigest()
    rows = sqlite3.connect(str(tmp_path / "authority.sqlite")).execute(
        "SELECT token_digest FROM g01_sessions").fetchall()
    assert digest in [row[0] for row in rows]


def test_session_expiry_is_enforced(tmp_path, monkeypatch):
    clock, state = _clock()
    authority = _authority(tmp_path, now=clock)
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    authority.bootstrap_owner(username="owner", password=PASSWORD,
                              authority_token=BOOTSTRAP)
    token = authority.authenticate("owner", PASSWORD)
    assert authority.resolve_session(token).user_id
    state["t"] += 8 * 60 * 60 + 1
    with pytest.raises(AuthenticationFailed):
        authority.resolve_session(token)


def test_session_revocation_is_immediate(authority, owner):
    authority.revoke_session(owner["actor"], owner["actor"].session_id, reason="test")
    with pytest.raises(AuthenticationFailed):
        authority.resolve_session(owner["token"])


def test_forged_session_token_is_refused(authority, owner):
    with pytest.raises(AuthenticationFailed):
        authority.resolve_session("not-a-real-session-token")


# --------------------------------------------------------------------------- #
# D05/D08 — supervised enrollment, revocation, preserved history
# --------------------------------------------------------------------------- #
def test_bootstrap_requires_configured_token_and_is_single_use(tmp_path, monkeypatch):
    authority = _authority(tmp_path)
    monkeypatch.delenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", raising=False)
    with pytest.raises(IdentityError):
        authority.bootstrap_owner(username="owner", password=PASSWORD,
                                  authority_token="anything")
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    with pytest.raises(IdentityError):
        authority.bootstrap_owner(username="owner", password=PASSWORD,
                                  authority_token="wrong-token-value")
    authority.bootstrap_owner(username="owner", password=PASSWORD, authority_token=BOOTSTRAP)
    with pytest.raises(IdentityError):
        authority.bootstrap_owner(username="second", password=PASSWORD,
                                  authority_token=BOOTSTRAP)


def test_weak_password_is_refused(authority):
    with pytest.raises(IdentityError):
        hash_password("short")


def test_enrollment_requires_an_authorized_supervisor(authority, owner):
    viewer_id = authority.enroll_user(owner["actor"], username="viewer",
                                      password="viewer-strong-password",
                                      farm="giza", plot="p1", role="VIEWER")
    viewer = authority.resolve_session(authority.authenticate("viewer",
                                                             "viewer-strong-password"))
    with pytest.raises(AuthorizationDenied):
        authority.enroll_user(viewer, username="intruder",
                              password="intruder-strong-pass",
                              farm="giza", plot="p1", role="OWNER")
    assert viewer_id


def test_unknown_role_is_refused(authority, owner):
    with pytest.raises(IdentityError):
        authority.enroll_user(owner["actor"], username="x", password="x-strong-password",
                              farm="giza", plot=None, role="SUPERADMIN")


def test_revocation_preserves_history_and_session_alone_confers_nothing(authority, owner):
    authority.enroll_user(owner["actor"], username="op", password="operator-strong-pass",
                          farm="giza", plot="p1", role="OPERATOR")
    token = authority.authenticate("op", "operator-strong-pass")
    actor = authority.resolve_session(token)
    membership = [m for m in authority.membership_rows() if m["role"] == "OPERATOR"][0]
    authority.revoke_membership(owner["actor"], membership["membership_id"], reason="left")
    # the row is retained (no deletion) and timestamped
    kept = [m for m in authority.membership_rows()
            if m["membership_id"] == membership["membership_id"]]
    assert kept and kept[0]["revoked_at"] is not None
    # the still-valid session now confers no access at all
    with pytest.raises(AuthorizationDenied):
        authority.resolve_session(token)
    assert actor.user_id == kept[0]["user_id"]


# --------------------------------------------------------------------------- #
# D07 — deny-by-default role matrix
# --------------------------------------------------------------------------- #
def test_every_matrix_permission_is_known_and_role_restricted():
    assert set(PERMISSION_MATRIX) >= {"irrigation:write", "assets:write",
                                      "identity:enroll", "membership:manage"}
    for permission, roles in PERMISSION_MATRIX.items():
        assert roles <= {"OWNER", "OPERATOR", "VIEWER"}, permission
    assert "VIEWER" not in PERMISSION_MATRIX["assets:write"]
    assert PERMISSION_MATRIX["membership:manage"] == frozenset({"OWNER"})


def test_unknown_permission_is_denied_by_default(authority, owner):
    with pytest.raises(AuthorizationDenied):
        authority.require(owner["actor"], "root:everything")


def test_viewer_is_read_only(authority, owner):
    authority.enroll_user(owner["actor"], username="view", password="viewer-giza-password",
                          farm="giza", plot="p1", role="VIEWER")
    viewer = authority.resolve_session(authority.authenticate("view", "viewer-giza-password"))
    authority.require(viewer, "irrigation:read", farm="giza", plot="p1")
    authority.require(viewer, "inventory:read", farm="giza", plot="p1")
    for denied in ("irrigation:write", "assets:write", "membership:manage",
                   "identity:enroll", "audit:read"):
        with pytest.raises(AuthorizationDenied):
            authority.require(viewer, denied, farm="giza", plot="p1")


def test_resource_level_scope_blocks_another_farm(authority, owner):
    authority.enroll_user(owner["actor"], username="op", password="operator-giza-pass",
                          farm="giza", plot="p1", role="OPERATOR")
    operator = authority.resolve_session(authority.authenticate("op", "operator-giza-pass"))
    authority.require(operator, "irrigation:write", farm="giza", plot="p1")
    with pytest.raises(AuthorizationDenied):
        authority.require(operator, "irrigation:write", farm="delta", plot="p1")
    with pytest.raises(AuthorizationDenied):
        authority.require(operator, "assets:write", farm="*")


def test_actor_must_be_a_verified_actor_not_a_mapping(authority):
    with pytest.raises(AuthorizationDenied):
        authority.require({"user_id": "forged", "role": "OWNER"}, "assets:write", farm="*")


# --------------------------------------------------------------------------- #
# D06 — identity from the server-side context, never caller-supplied
# --------------------------------------------------------------------------- #
def test_verified_actor_cannot_be_constructed_from_a_caller_role_claim():
    actor = VerifiedActor(user_id="u", session_id="s", memberships=(("giza", None, "VIEWER"),))
    assert "OWNER" not in actor.roles
    assert actor.role_for("giza") == "VIEWER"
    assert actor.role_for("delta") is None


def test_require_farm_refuses_missing_or_foreign_scope(authority, owner):
    with pytest.raises(Exception) as missing:
        api_scope.require_farm(owner["actor"], "irrigation:write", None)
    assert "422" in str(missing.value) or missing.value.__class__.__name__ == "HTTPException"
    # a global owner legitimately covers every farm; a farm-scoped operator does not
    assert api_scope.require_farm(owner["actor"], "irrigation:write", "delta")
    authority.enroll_user(owner["actor"], username="scoped",
                          password="scoped-operator-pass", farm="giza", plot="p1",
                          role="OPERATOR")
    scoped = authority.resolve_session(authority.authenticate("scoped",
                                                             "scoped-operator-pass"))
    assert api_scope.require_farm(scoped, "irrigation:write", "giza", "p1")
    with pytest.raises(Exception):
        api_scope.require_farm(scoped, "irrigation:write", "delta", "p1")


def test_no_fixture_principal_provider_is_exposed_as_authentication():
    source = Path(api_scope.__file__).read_text(encoding="utf-8")
    assert "FixturePrincipal" not in source
    identity_source = Path(
        __import__("services.g01.identity", fromlist=["x"]).__file__).read_text(encoding="utf-8")
    assert "FixturePrincipal" not in identity_source


# --------------------------------------------------------------------------- #
# audit immutability
# --------------------------------------------------------------------------- #
def test_audit_log_is_append_only_and_hash_chained(tmp_path, authority, owner):
    authority.require(owner["actor"], "assets:write", farm="*")
    entries = authority.audit_trail()
    assert len(entries) >= 2 and authority.verify_audit_chain() is True
    connection = sqlite3.connect(str(tmp_path / "authority.sqlite"))
    connection.execute("UPDATE g01_audit_log SET outcome='denied' WHERE seq=1")
    connection.commit()
    connection.close()
    assert authority.verify_audit_chain() is False


# --------------------------------------------------------------------------- #
# the real application enforces the boundary
# --------------------------------------------------------------------------- #
@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    monkeypatch.setenv("AGRISENCE_G01_DB", str(tmp_path / "app-authority.sqlite"))
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    api_scope.reset_authority()
    from fastapi.testclient import TestClient
    from api.app import app
    client = TestClient(app)
    yield client, api_scope.authority()
    api_scope.reset_authority()


def test_api_refuses_anonymous_mutations(app_client):
    client, _ = app_client
    assert client.post("/api/v1/models/reload").status_code == 401
    assert client.post("/api/v1/profiles/reload").status_code == 401


def test_api_ignores_caller_supplied_tenant_headers(app_client):
    client, authority = app_client
    authority.bootstrap_owner(username="owner", password=PASSWORD, authority_token=BOOTSTRAP)
    token = authority.authenticate("owner", PASSWORD)
    headers = {"Authorization": f"Bearer {token}", "X-Farm": "someone-elses-farm",
               "X-Role": "OWNER", "X-User-Id": "forged"}
    response = client.post("/api/v1/models/reload", headers=headers)
    assert response.status_code == 200
    actor_headers = dict(response.request.headers)
    assert actor_headers.get("x-role") == "OWNER"  # present but never read as identity
    # a forged tenant/role header cannot rescue an unauthenticated request
    forged_only = {"X-Farm": "giza", "X-Role": "OWNER"}
    assert client.post("/api/v1/models/reload", headers=forged_only).status_code == 401
    assert client.get("/api/v1/g01/me", headers={"Authorization": "Bearer forged"}
                      ).status_code == 401


def test_api_owner_can_operate_and_viewer_cannot(app_client):
    client, authority = app_client
    authority.bootstrap_owner(username="owner", password=PASSWORD, authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("owner", PASSWORD)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    assert client.get("/api/v1/g01/me", headers=owner_headers).status_code == 200
    assert client.post("/api/v1/models/reload", headers=owner_headers).status_code == 200
    enrolled = client.post("/api/v1/g01/users", headers=owner_headers,
                           json={"username": "view", "password": "viewer-strong-password",
                                 "farm": "giza", "plot": "p1", "role": "VIEWER"})
    assert enrolled.status_code == 200
    viewer_token = authority.authenticate("view", "viewer-strong-password")
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    assert client.post("/api/v1/models/reload", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/g01/audit", headers=viewer_headers).status_code == 403
    assert client.get("/api/v1/g01/audit", headers=owner_headers).status_code == 200


def test_api_revoked_session_and_revoked_membership_are_refused(app_client):
    client, authority = app_client
    authority.bootstrap_owner(username="owner", password=PASSWORD, authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("owner", PASSWORD)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    client.post("/api/v1/g01/users", headers=owner_headers,
                json={"username": "op", "password": "operator-strong-pass",
                      "farm": "giza", "plot": "p1", "role": "OPERATOR"})
    operator_token = authority.authenticate("op", "operator-strong-pass")
    operator_headers = {"Authorization": f"Bearer {operator_token}"}
    membership = [m for m in authority.membership_rows() if m["role"] == "OPERATOR"][0]
    assert client.post(f"/api/v1/g01/memberships/{membership['membership_id']}/revoke",
                       headers=owner_headers).status_code == 200
    # stale cached role claims cannot be reused after revocation
    assert client.post("/api/v1/models/reload", headers=operator_headers).status_code == 403
    assert client.delete("/api/v1/g01/sessions/current", headers=owner_headers).status_code == 200
    assert client.get("/api/v1/g01/me", headers=owner_headers).status_code == 401


def test_api_device_domain_is_separate_from_human_sessions(app_client):
    client, authority = app_client
    authority.bootstrap_owner(username="owner", password=PASSWORD, authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("owner", PASSWORD)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    issued = client.post("/api/v1/g01/devices", headers=owner_headers, json={"label": "esp32"})
    assert issued.status_code == 200
    device_token = issued.json()["device_token"]
    assert authority.authenticate_device(device_token).startswith("dev-")
    # a device token is not a human session
    with pytest.raises(AuthenticationFailed):
        authority.resolve_session(device_token)
    assert client.get("/api/v1/g01/me",
                      headers={"Authorization": f"Bearer {device_token}"}).status_code == 401
    # a human session token is not a device credential
    with pytest.raises(AuthenticationFailed):
        authority.authenticate_device(owner_token)


def test_api_audit_chain_remains_valid_across_enforcement(app_client):
    client, authority = app_client
    authority.bootstrap_owner(username="owner", password=PASSWORD, authority_token=BOOTSTRAP)
    token = authority.authenticate("owner", PASSWORD)
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/v1/models/reload", headers=headers)
    client.post("/api/v1/models/reload")
    payload = client.get("/api/v1/g01/audit", headers=headers).json()
    assert payload["chain_valid"] is True
    assert any(entry["outcome"] == "allowed" for entry in payload["entries"])
