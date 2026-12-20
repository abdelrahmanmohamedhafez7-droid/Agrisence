"""UX-CP02-A — the account lifecycle, on G01's own authority and nothing else.

There is no frontend user table, no second credential store and no way for this screen to
change a password G01 has not verified. These controls run against the real FastAPI
application, a real authority database, real logins and real sessions; the two additive
routes (`GET /api/v1/g01/me/capabilities`, `POST /api/v1/g01/me/password`) are exercised
through the same HTTP surface the notebook uses.
"""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PASSWORD = "ux-cp02-a-owner-password"
NEW_PASSWORD = "ux-cp02-a-owner-password-2"
BOOTSTRAP = "ux-cp02-a-bootstrap-token-01"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("ux-cp02-a")
    allocation = root / "allocation"
    allocation.mkdir(mode=0o700)

    names = ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN", "AGRISENSE_G02_ROOT",
             "AGRISENSE_DB_PATH", "AGRISENSE_G02_ENV", "AGRISENSE_TENANT_ID")
    previous = {name: os.environ.get(name) for name in names}
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP
    os.environ["AGRISENSE_G02_ROOT"] = str(allocation)
    os.environ["AGRISENSE_DB_PATH"] = str(allocation / "agrisense_state.sqlite3")
    os.environ["AGRISENSE_G02_ENV"] = "broker"
    os.environ["AGRISENSE_TENANT_ID"] = "tenant-ux-cp02-a"

    from services.g01 import api_scope

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="cp02a-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("cp02a-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)
    authority.enroll_user(owner, username="cp02a-operator", password=PASSWORD,
                          farm="farm-a", plot="plot-1", role="OPERATOR")

    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    yield {"client": client, "authority": authority, "allocation": str(allocation),
           "owner_token": owner_token, "owner": owner}

    api_scope.reset_authority()
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def _login(world, username, password):
    return world["client"].post("/api/v1/g01/sessions",
                                json={"username": username, "password": password})


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


# --------------------------------------------------------------------------- #
# 1. what the account may do
# --------------------------------------------------------------------------- #
def test_capabilities_come_from_the_authoritys_own_matrix(world):
    response = world["client"].get("/api/v1/g01/me/capabilities",
                                   headers=_headers(world["owner_token"]))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user_id"] == world["owner"].user_id
    assert "OWNER" in body["roles"]
    scopes = {(row["farm"], row["plot"]): row for row in body["scopes"]}
    assert ("*", None) in scopes
    global_perms = scopes[("*", None)]["permissions"]
    assert "identity:enroll" in global_perms and "device:manage" in global_perms

    token = _login(world, "cp02a-operator", PASSWORD).json()["session_token"]
    operator = world["client"].get("/api/v1/g01/me/capabilities", headers=_headers(token))
    assert operator.status_code == 200, operator.text
    operator_scopes = {(row["farm"], row["plot"]): row for row in operator.json()["scopes"]}
    assert ("farm-a", "plot-1") in operator_scopes
    assert "device:manage" not in operator_scopes[("farm-a", "plot-1")]["permissions"]
    assert "workflow:evaluate" in operator_scopes[("farm-a", "plot-1")]["permissions"]


def test_capabilities_are_not_reachable_without_a_session(world):
    response = world["client"].get("/api/v1/g01/me/capabilities")
    assert response.status_code in (401, 403)


# --------------------------------------------------------------------------- #
# 2. the password change
# --------------------------------------------------------------------------- #
def test_the_current_password_is_verified_by_the_authority(world):
    token = _login(world, "cp02a-operator", PASSWORD).json()["session_token"]
    wrong = world["client"].post(
        "/api/v1/g01/me/password",
        json={"current_password": "not-the-right-password", "new_password": NEW_PASSWORD},
        headers=_headers(token))
    assert wrong.status_code == 401, wrong.text
    assert "does not verify" in wrong.text
    # nothing moved: the same password still signs in, and the session is still alive
    assert _login(world, "cp02a-operator", PASSWORD).status_code == 200
    assert world["client"].get("/api/v1/g01/me", headers=_headers(token)).status_code == 200


def test_a_password_change_ends_every_other_session_and_keeps_this_one(world):
    first = _login(world, "cp02a-operator", PASSWORD).json()["session_token"]
    second = _login(world, "cp02a-operator", PASSWORD).json()["session_token"]
    changed = world["client"].post(
        "/api/v1/g01/me/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=_headers(first))
    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert body["changed"] is True
    assert body["sessions_revoked"] >= 1
    # the session that made the change is still the actor's
    assert world["client"].get("/api/v1/g01/me", headers=_headers(first)).status_code == 200
    # the one opened with the old password is not
    assert world["client"].get("/api/v1/g01/me", headers=_headers(second)).status_code == 401
    # and the old secret no longer signs in, while the new one does
    assert _login(world, "cp02a-operator", PASSWORD).status_code == 401
    assert _login(world, "cp02a-operator", NEW_PASSWORD).status_code == 200


def test_a_short_new_password_is_refused_before_anything_changes(world):
    token = _login(world, "cp02a-operator", NEW_PASSWORD).json()["session_token"]
    refused = world["client"].post(
        "/api/v1/g01/me/password",
        json={"current_password": NEW_PASSWORD, "new_password": "too-short"},
        headers=_headers(token))
    assert refused.status_code == 422, refused.text
    assert _login(world, "cp02a-operator", NEW_PASSWORD).status_code == 200


def test_the_change_names_no_other_account_and_forbids_extra_fields(world):
    token = _login(world, "cp02a-operator", NEW_PASSWORD).json()["session_token"]
    extra = world["client"].post(
        "/api/v1/g01/me/password",
        json={"current_password": NEW_PASSWORD, "new_password": "another-password-value",
              "user_id": world["owner"].user_id},
        headers=_headers(token))
    assert extra.status_code == 422, extra.text
    # the owner's credential is untouched by the attempt
    assert _login(world, "cp02a-owner", PASSWORD).status_code == 200


def test_the_change_is_audited_without_ever_recording_a_password(world):
    token = _login(world, "cp02a-owner", PASSWORD).json()["session_token"]
    changed = world["client"].post(
        "/api/v1/g01/me/password",
        json={"current_password": PASSWORD, "new_password": "ux-cp02-a-owner-password-3"},
        headers=_headers(token))
    assert changed.status_code == 200, changed.text
    trail = world["client"].get("/api/v1/g01/audit", headers=_headers(token))
    assert trail.status_code == 200, trail.text
    entries = [row for row in trail.json()["entries"]
               if row.get("action") == "identity.change_password"]
    assert entries, "the change must be in the audit chain"
    assert entries[-1]["outcome"] == "allowed"
    detail = str(entries[-1].get("detail") or "")
    assert "ux-cp02-a-owner-password-3" not in detail and PASSWORD not in detail
    assert trail.json()["chain_valid"] is True


def test_a_password_change_needs_a_session(world):
    response = world["client"].post(
        "/api/v1/g01/me/password",
        json={"current_password": PASSWORD, "new_password": "anything-long-enough-1"})
    assert response.status_code in (401, 403)


def test_the_credential_is_stored_as_a_verifier_not_as_text(world):
    """The one fact a frontend must never be tempted to keep: there is no plaintext."""
    sys.path.insert(0, ROOT)
    import sqlite3

    path = os.path.join(world["allocation"], "authority.sqlite3")
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute(
            "SELECT verifier FROM g01_human_credentials").fetchall()
    finally:
        connection.close()
    assert rows
    for (verifier,) in rows:
        assert verifier.startswith("scrypt$"), verifier[:20]
        assert NEW_PASSWORD not in verifier
