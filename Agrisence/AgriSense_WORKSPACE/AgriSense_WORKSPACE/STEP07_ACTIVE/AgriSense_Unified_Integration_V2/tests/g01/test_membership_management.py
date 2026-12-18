"""GC-S17 CP03 — membership management for an existing user (A6-G02/A6-G03).

Why this module exists
----------------------
The S16 reconciliation showed that users, roles, memberships and the deny-by-default
permission matrix were all implemented, but that a membership could only be created at
enrolment and a role could only be changed by writing the row. A6-G02 asks for tenant
membership *management* and A6-G03 for role semantics, so those two entry points were
genuinely missing rather than merely undocumented.

These controls exercise the production implementation only: the real ``G01Authority``, the
real FastAPI routes, the real audit chain. No SQL is written by the controls to create
authority, and no decision is reproduced.

Host controls: they do not establish native qualification of anything beyond the G01
allocation's own qualification run, which is recorded in the campaign evidence.
"""
from __future__ import annotations

import pytest

from services.g01 import api_scope
from services.g01.identity import AuthorizationDenied, G01Authority, IdentityError

BOOTSTRAP = "gc-s17-membership-bootstrap-token"
PASSWORD = "correct-horse-battery-staple"


def _authority(tmp_path) -> G01Authority:
    return G01Authority(str(tmp_path / "authority.sqlite"))


@pytest.fixture()
def authority(tmp_path):
    return _authority(tmp_path)


@pytest.fixture()
def owner(authority, monkeypatch):
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    user_id = authority.bootstrap_owner(username="owner", password=PASSWORD,
                                        authority_token=BOOTSTRAP)
    token = authority.authenticate("owner", PASSWORD)
    return {"user_id": user_id, "token": token, "actor": authority.resolve_session(token)}


def _enrol(authority, owner, *, username="worker", farm="giza", plot="p1", role="OPERATOR"):
    return authority.enroll_user(owner["actor"], username=username,
                                 password="another-strong-password", farm=farm,
                                 plot=plot, role=role)


# --------------------------------------------------------------------------- #
# Assignment of an existing user (A6-G02)
# --------------------------------------------------------------------------- #
def test_an_existing_user_can_be_given_a_second_membership(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    result = authority.assign_membership(owner["actor"], user_id=user_id,
                                         farm="giza", plot="p2", role="VIEWER")
    assert result["plot"] == "p2" and result["role"] == "VIEWER"
    live = [m for m in authority.membership_rows()
            if m["user_id"] == user_id and m["revoked_at"] is None]
    assert {(m["farm"], m["plot"], m["role"]) for m in live} == {
        ("giza", "p1", "OPERATOR"), ("giza", "p2", "VIEWER")}


def test_the_new_membership_actually_confers_the_plot(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="VIEWER")
    token = authority.authenticate("worker", "another-strong-password")
    actor = authority.resolve_session(token)
    with pytest.raises(AuthorizationDenied):
        authority.require(actor, "irrigation:read", farm="giza", plot="p2")
    authority.assign_membership(owner["actor"], user_id=user_id, farm="giza",
                                plot="p2", role="VIEWER")
    # fresh resolution: the row is read from the database, not from a cached claim
    actor = authority.resolve_session(authority.authenticate(
        "worker", "another-strong-password"))
    authority.require(actor, "irrigation:read", farm="giza", plot="p2")


def test_assigning_an_active_membership_twice_is_refused(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    with pytest.raises(IdentityError, match="already exists"):
        authority.assign_membership(owner["actor"], user_id=user_id, farm="giza",
                                    plot="p1", role="VIEWER")


def test_a_revoked_membership_can_be_re_granted(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    membership = [m for m in authority.membership_rows() if m["user_id"] == user_id][0]
    authority.revoke_membership(owner["actor"], membership["membership_id"])
    result = authority.assign_membership(owner["actor"], user_id=user_id, farm="giza",
                                         plot="p1", role="VIEWER")
    assert result["membership_id"] == membership["membership_id"]
    live = [m for m in authority.membership_rows() if m["membership_id"] ==
            membership["membership_id"]][0]
    assert live["revoked_at"] is None and live["role"] == "VIEWER"


def test_an_unknown_user_cannot_be_given_a_membership(authority, owner):
    with pytest.raises(IdentityError, match="unknown user"):
        authority.assign_membership(owner["actor"], user_id="usr-does-not-exist",
                                    farm="giza", plot="p1", role="VIEWER")


def test_an_unknown_role_is_refused(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    with pytest.raises(IdentityError, match="unknown role"):
        authority.assign_membership(owner["actor"], user_id=user_id, farm="giza",
                                    plot="p2", role="SUPERUSER")


def test_a_membership_cannot_be_granted_outside_the_actors_own_scope(authority, owner):
    """An OPERATOR cannot grant: ``membership:manage`` is OWNER-only."""
    _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    operator = authority.resolve_session(authority.authenticate(
        "worker", "another-strong-password"))
    with pytest.raises(AuthorizationDenied):
        authority.assign_membership(operator, user_id=owner["user_id"], farm="giza",
                                    plot="p9", role="OWNER")


# --------------------------------------------------------------------------- #
# Role management (A6-G03)
# --------------------------------------------------------------------------- #
def test_a_role_change_is_applied_and_recorded_with_its_previous_role(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    membership = [m for m in authority.membership_rows() if m["user_id"] == user_id][0]
    result = authority.change_membership_role(owner["actor"],
                                              membership["membership_id"], role="VIEWER")
    assert result == {"membership_id": membership["membership_id"],
                      "previous_role": "OPERATOR", "role": "VIEWER", "changed": True}
    with authority._connect() as connection:
        entry = connection.execute(
            "SELECT detail FROM g01_audit_log WHERE action = "
            "'identity.membership_role_change' ORDER BY seq DESC").fetchone()
    assert entry["detail"] == "OPERATOR->VIEWER"


def test_a_downgrade_takes_effect_on_the_next_authorization(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    membership = [m for m in authority.membership_rows() if m["user_id"] == user_id][0]
    token = authority.authenticate("worker", "another-strong-password")
    actor = authority.resolve_session(token)
    authority.require(actor, "irrigation:write", farm="giza", plot="p1")
    authority.change_membership_role(owner["actor"], membership["membership_id"],
                                     role="VIEWER")
    with pytest.raises(AuthorizationDenied):
        authority.require(actor, "irrigation:write", farm="giza", plot="p1")


def test_changing_the_role_of_a_revoked_membership_is_refused(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    membership = [m for m in authority.membership_rows() if m["user_id"] == user_id][0]
    authority.revoke_membership(owner["actor"], membership["membership_id"])
    with pytest.raises(IdentityError, match="unknown or revoked"):
        authority.change_membership_role(owner["actor"],
                                         membership["membership_id"], role="VIEWER")


def test_setting_the_role_it_already_has_does_not_claim_a_change(authority, owner):
    user_id = _enrol(authority, owner, farm="giza", plot="p1", role="OPERATOR")
    membership = [m for m in authority.membership_rows() if m["user_id"] == user_id][0]
    result = authority.change_membership_role(owner["actor"],
                                              membership["membership_id"],
                                              role="OPERATOR")
    assert result["changed"] is False


# --------------------------------------------------------------------------- #
# The same two operations through the API, on the Owner's session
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


def test_api_assigns_a_membership_and_changes_a_role(app_client):
    client, authority = app_client
    authority.bootstrap_owner(username="owner", password=PASSWORD,
                              authority_token=BOOTSTRAP)
    token = authority.authenticate("owner", PASSWORD)
    headers = {"Authorization": f"Bearer {token}"}

    enrolled = client.post("/api/v1/g01/users", headers=headers, json={
        "username": "worker", "password": "another-strong-password",
        "farm": "giza", "plot": "p1", "role": "OPERATOR"})
    assert enrolled.status_code == 200, enrolled.text
    user_id = enrolled.json()["user_id"]

    assigned = client.post("/api/v1/g01/memberships", headers=headers, json={
        "user_id": user_id, "farm": "giza", "plot": "p2", "role": "VIEWER"})
    assert assigned.status_code == 200, assigned.text
    membership_id = assigned.json()["membership_id"]

    changed = client.post(f"/api/v1/g01/memberships/{membership_id}/role", headers=headers,
                          json={"role": "OPERATOR"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["previous_role"] == "VIEWER"


def test_api_refuses_a_membership_change_for_a_viewer(app_client):
    client, authority = app_client
    authority.bootstrap_owner(username="owner", password=PASSWORD,
                              authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("owner", PASSWORD)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    client.post("/api/v1/g01/users", headers=owner_headers, json={
        "username": "watcher", "password": "another-strong-password",
        "farm": "giza", "plot": "p1", "role": "VIEWER"})
    viewer_token = authority.authenticate("watcher", "another-strong-password")
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}

    refused = client.post("/api/v1/g01/memberships", headers=viewer_headers, json={
        "user_id": "someone", "farm": "giza", "plot": "p2", "role": "OWNER"})
    assert refused.status_code == 403
    anonymous = client.post("/api/v1/g01/memberships", json={
        "user_id": "someone", "farm": "giza", "plot": "p2", "role": "OWNER"})
    assert anonymous.status_code == 401
