"""G01 identity / authorization host controls (D03–D08).

Scope: HOST_ONLY against the real FastAPI application and a real SQLite
authority database in a private temp allocation. These controls do not
establish native qualification and do not activate authority.

Every control exercises production code: ``services/g01/identity``,
``services/g01/api_scope`` and the routes mounted on ``api.app``.
"""
import dataclasses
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


def test_d01_stale_actor_is_refused_after_session_revocation(authority, owner):
    """Central's reproduced sequence: resolve, revoke, then require()."""
    actor = authority.resolve_session(owner["token"])
    authority.revoke_session(actor, actor.session_id, reason="central D01")
    with pytest.raises(AuthorizationDenied):
        authority.require(actor, "assets:write", farm="*")


def test_d01_cached_actor_is_refused_after_membership_revocation(authority, owner):
    authority.enroll_user(owner["actor"], username="op", password="operator-strong-pass",
                          farm="giza", plot="p1", role="OPERATOR")
    token = authority.authenticate("op", "operator-strong-pass")
    actor = authority.resolve_session(token)
    authority.require(actor, "irrigation:write", farm="giza", plot="p1")
    membership = [m for m in authority.membership_rows() if m["role"] == "OPERATOR"][0]
    authority.revoke_membership(owner["actor"], membership["membership_id"])
    with pytest.raises(AuthorizationDenied):
        authority.require(actor, "irrigation:write", farm="giza", plot="p1")


def test_d01_account_deactivation_is_observed_by_a_cached_actor(tmp_path, authority, owner):
    authority.require(owner["actor"], "assets:write", farm="*")
    connection = sqlite3.connect(str(tmp_path / "authority.sqlite"))
    connection.execute("UPDATE g01_users SET deactivated_at=1 WHERE user_id=?",
                       (owner["user_id"],))
    connection.commit()
    connection.close()
    with pytest.raises(AuthorizationDenied):
        authority.require(owner["actor"], "assets:write", farm="*")


def test_d01_role_downgrade_is_observed_by_a_cached_actor(tmp_path, authority, owner):
    authority.enroll_user(owner["actor"], username="op", password="operator-strong-pass",
                          farm="giza", plot="p1", role="OPERATOR")
    actor = authority.resolve_session(authority.authenticate("op", "operator-strong-pass"))
    authority.require(actor, "irrigation:write", farm="giza", plot="p1")
    connection = sqlite3.connect(str(tmp_path / "authority.sqlite"))
    connection.execute("UPDATE g01_memberships SET role='VIEWER' WHERE user_id="
                       "(SELECT user_id FROM g01_users WHERE username='op')")
    connection.commit()
    connection.close()
    with pytest.raises(AuthorizationDenied):
        authority.require(actor, "irrigation:write", farm="giza", plot="p1")


def test_d01_protected_operation_linearizes_admission_with_the_mutation(tmp_path, authority,
                                                                      owner):
    """The check and the mutation share one write transaction."""
    with authority.protected_operation(owner["actor"], "assets:write", farm="*") as (
            connection, fresh):
        connection.execute("CREATE TABLE IF NOT EXISTS d01_probe (id INTEGER)")
        connection.execute("INSERT INTO d01_probe (id) VALUES (1)")
    assert fresh.user_id == owner["user_id"]
    count = sqlite3.connect(str(tmp_path / "authority.sqlite")).execute(
        "SELECT COUNT(*) FROM d01_probe").fetchone()[0]
    assert count == 1
    # the admission audit is committed with the mutation
    assert any(e["action"] == "authorize:assets:write" for e in authority.audit_trail())


def test_d01_revocation_committed_before_admission_is_seen(tmp_path, authority, owner):
    actor = owner["actor"]
    other = sqlite3.connect(str(tmp_path / "authority.sqlite"))
    other.execute("UPDATE g01_sessions SET revoked_at=1 WHERE session_id=?",
                  (actor.session_id,))
    other.commit()
    other.close()
    with pytest.raises(AuthorizationDenied):
        with authority.protected_operation(actor, "assets:write", farm="*"):
            raise AssertionError("mutation must not be admitted")


def test_d01_denied_operation_writes_no_mutation(tmp_path, authority, owner):
    actor = owner["actor"]
    authority.revoke_session(actor, actor.session_id)
    with pytest.raises(AuthorizationDenied):
        with authority.protected_operation(actor, "assets:write", farm="*") as (conn, _):
            conn.execute("CREATE TABLE d01_leak (id INTEGER)")
    tables = [r[0] for r in sqlite3.connect(str(tmp_path / "authority.sqlite")).execute(
        "SELECT name FROM sqlite_master WHERE type='table'")]
    assert "d01_leak" not in tables


def test_d02_fabricated_actor_with_nonexistent_session_is_refused(authority, owner):
    """Central's reproduction: build an actor for identities that never existed."""
    forged = VerifiedActor(user_id="usr-does-not-exist",
                           session_id="ses-does-not-exist", domain="human",
                           memberships=(("*", None, "OWNER"),), authenticated_at=0)
    with pytest.raises(AuthorizationDenied):
        authority.require(forged, "assets:write", farm="*")


def test_d02_actor_claiming_memberships_it_does_not_have_is_refused(authority, owner):
    authority.enroll_user(owner["actor"], username="view", password="viewer-giza-password",
                          farm="giza", plot="p1", role="VIEWER")
    viewer_token = authority.authenticate("view", "viewer-giza-password")
    real = authority.resolve_session(viewer_token)
    inflated = VerifiedActor(user_id=real.user_id, session_id=real.session_id,
                             memberships=(("*", None, "OWNER"),))
    # the claim is ignored; only authoritative membership rows are used
    with pytest.raises(AuthorizationDenied):
        authority.require(inflated, "assets:write", farm="*")
    with pytest.raises(AuthorizationDenied):
        authority.require(inflated, "membership:manage", farm="*")


def test_d02_cross_domain_actor_cannot_borrow_a_device_identity(authority, owner):
    # GC-S06 §3: the alternate issuer has no live switch; the test-only factory is
    # the only way to mint a credential that must not become authority.
    device_id, token = authority.issue_unqualified_device_for_qualification(
        owner["actor"], label="probe")
    cross = VerifiedActor(user_id=device_id, session_id=device_id, domain="human",
                          memberships=(("*", None, "OWNER"),))
    with pytest.raises(AuthorizationDenied):
        authority.require(cross, "assets:write", farm="*")


def test_i01_cross_domain_actor_is_refused(authority, owner):
    """Central I01: a real human session relabelled as a device is not a grant."""
    real = authority.resolve_session(owner["token"])
    authority.require(real, "identity:enroll", farm="*")   # positive control
    relabelled = dataclasses.replace(real, domain="device")
    with pytest.raises(AuthorizationDenied):
        authority.require(relabelled, "identity:enroll", farm="*")
    for domain in ("device", "system", "internal", "", "HUMAN"):
        with pytest.raises(AuthorizationDenied):
            authority.require(dataclasses.replace(real, domain=domain),
                              "identity:enroll", farm="*")


def test_i01_cross_domain_actor_is_refused_inside_a_protected_operation(authority, owner):
    real = authority.resolve_session(owner["token"])
    with pytest.raises(AuthorizationDenied):
        with authority.protected_operation(dataclasses.replace(real, domain="device"),
                                          "identity:enroll", farm="*") as (conn, _):
            conn.execute("CREATE TABLE i01_leak (id INTEGER)")
    tables = [r[0] for r in sqlite3.connect(authority.db_path).execute(
        "SELECT name FROM sqlite_master WHERE type='table'")]
    assert "i01_leak" not in tables


def test_i02_fabricated_actor_cannot_revoke_a_real_session(authority, owner):
    """Central I02: a fabricated global-OWNER actor must not revoke anything."""
    victim = owner["actor"]
    forged = VerifiedActor(user_id="usr-fabricated", session_id="ses-fabricated",
                           memberships=(("*", None, "OWNER"),))
    with pytest.raises(AuthorizationDenied):
        authority.revoke_session(forged, victim.session_id)
    # the victim's session is untouched
    assert authority.resolve_session(owner["token"]).user_id == owner["user_id"]


def test_i02_stale_actor_cannot_revoke(authority, owner):
    authority.enroll_user(owner["actor"], username="op2", password="operator-second-pass",
                          farm="giza", plot="p1", role="OPERATOR")
    token = authority.authenticate("op2", "operator-second-pass")
    stale = authority.resolve_session(token)
    authority.revoke_session(stale, stale.session_id, reason="self logout")
    with pytest.raises(AuthorizationDenied):
        authority.revoke_session(stale, stale.session_id)


def test_i02_authorized_self_logout_and_owner_revocation_still_work(authority, owner):
    authority.enroll_user(owner["actor"], username="op3", password="operator-third-pass",
                          farm="giza", plot="p1", role="OPERATOR")
    op_token = authority.authenticate("op3", "operator-third-pass")
    op_actor = authority.resolve_session(op_token)
    # self logout
    authority.revoke_session(op_actor, op_actor.session_id, reason="self")
    with pytest.raises(AuthenticationFailed):
        authority.resolve_session(op_token)
    # owner revoking another principal's session is an administrative act
    second = authority.authenticate("op3", "operator-third-pass")
    second_actor = authority.resolve_session(second)
    authority.revoke_session(owner["actor"], second_actor.session_id, reason="admin")
    with pytest.raises(AuthenticationFailed):
        authority.resolve_session(second)


def test_i02_session_revocation_is_audited_with_the_authoritative_actor(authority, owner):
    authority.enroll_user(owner["actor"], username="op4", password="operator-fourth-pass",
                          farm="giza", plot="p1", role="OPERATOR")
    token = authority.authenticate("op4", "operator-fourth-pass")
    actor = authority.resolve_session(token)
    authority.revoke_session(owner["actor"], actor.session_id, reason="admin revoke")
    entries = [e for e in authority.audit_trail() if e["action"] == "session.revoke"]
    assert entries and entries[-1]["actor_user_id"] == owner["user_id"]
    assert authority.verify_audit_chain() is True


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


def test_require_farm_refuses_missing_or_foreign_scope(authority, owner, monkeypatch):
    # bind the process authority to the same database as the fixture
    monkeypatch.setenv("AGRISENCE_G01_DB", authority.db_path)
    api_scope.reset_authority()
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
    """D03: the database boundary itself refuses re-write and deletion."""
    authority.require(owner["actor"], "assets:write", farm="*")
    entries = authority.audit_trail()
    assert len(entries) >= 2 and authority.verify_audit_chain() is True

    connection = sqlite3.connect(str(tmp_path / "authority.sqlite"))
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("UPDATE g01_audit_log SET outcome='denied' WHERE seq=1")
    connection.rollback()
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("DELETE FROM g01_audit_log WHERE seq=(SELECT MAX(seq) "
                           "FROM g01_audit_log)")
    connection.rollback()
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("DELETE FROM g01_audit_seal")
    connection.rollback()
    connection.close()
    # nothing was removed, and the chain is still intact
    assert len(authority.audit_trail()) == len(entries)
    assert authority.verify_audit_chain() is True


def test_d03_tail_truncation_is_detected(tmp_path, authority, owner):
    """A tail removed outside the trigger boundary breaks conservation."""
    authority.require(owner["actor"], "assets:write", farm="*")
    assert authority.verify_audit_chain() is True
    path = str(tmp_path / "authority.sqlite")
    connection = sqlite3.connect(path)
    connection.execute("DROP TRIGGER g01_audit_no_delete")
    connection.execute("DELETE FROM g01_audit_log WHERE seq=(SELECT MAX(seq) "
                       "FROM g01_audit_log)")
    connection.commit()
    connection.close()
    # an even number of rows still chains internally, so only the seal can
    # detect that the durable tail is gone
    assert authority.verify_audit_chain() is False


def test_d03_seal_cannot_shrink_or_be_replaced(tmp_path, authority, owner):
    authority.require(owner["actor"], "assets:write", farm="*")
    connection = sqlite3.connect(str(tmp_path / "authority.sqlite"))
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("UPDATE g01_audit_seal SET entry_count=0 WHERE id=1")
    connection.rollback()
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("INSERT INTO g01_audit_seal (id, entry_count, head_hash, "
                           "updated_at) VALUES (1, 1, 'x', 1)")
    connection.rollback()
    connection.close()
    assert authority.verify_audit_chain() is True


# --------------------------------------------------------------------------- #
# the real application enforces the boundary
# --------------------------------------------------------------------------- #
@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    import os as _os
    previous_db = _os.environ.get("AGRISENCE_G01_DB")
    monkeypatch.setenv("AGRISENCE_G01_DB", str(tmp_path / "app-authority.sqlite"))
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    api_scope.reset_authority()
    from fastapi.testclient import TestClient
    from api.app import app
    client = TestClient(app)
    yield client, api_scope.authority()
    if previous_db is None:
        _os.environ.pop("AGRISENCE_G01_DB", None)
    else:
        _os.environ["AGRISENCE_G01_DB"] = previous_db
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


def test_alternate_device_issuer_is_disabled_by_default(authority, owner):
    """3B: G01 must not issue an unqualified alternate device authority."""
    with pytest.raises(IdentityError):
        authority.register_device(owner["actor"], label="unqualified")
    assert sqlite3.connect(authority.db_path).execute(
        "SELECT COUNT(*) FROM g01_device_credentials").fetchone()[0] == 0


def test_api_device_domain_is_separate_from_human_sessions(app_client):
    """The API route is closed; the domain separation is proven at the seam."""
    client, authority = app_client
    authority.bootstrap_owner(username="owner", password=PASSWORD, authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("owner", PASSWORD)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    closed = client.post("/api/v1/g01/devices", headers=owner_headers,
                         json={"label": "esp32"})
    assert closed.status_code != 200          # no issuer reachable from the API
    actor = authority.resolve_session(owner_token)
    _device_id, device_token = authority.issue_unqualified_device_for_qualification(
        actor, label="esp32")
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


# --------------------------------------------------------------------------- #
# S04 requirement A — the authority is not a second connection authority
# --------------------------------------------------------------------------- #
def test_authority_opens_are_observed_by_the_managed_instrumentation(authority, owner):
    """Every authority connection is an observed managed open, not a probe."""
    authority.require(owner["actor"], "assets:write", farm="*")
    ledger = authority.opens_ledger()
    assert ledger.observations, "no observations were produced"
    assert all(o.outcome == "opened" for o in ledger.observations)
    assert all(o.producer == "g01.managed_sqlite_opener/v2" for o in ledger.observations)
    operations = {o.operation_id for o in ledger.observations}
    assert any(op.startswith("authority-") for op in operations)


def test_authority_opens_reconcile_as_a_governed_population(authority, owner):
    from services.g01.sqlite_open_reconciliation import qualify_campaign
    authority.require(owner["actor"], "assets:write", farm="*")
    ledger = authority.opens_ledger()
    roots = [o for o in ledger.observations if o.role == "parent"]
    expected = ledger.declare_expected(
        operation_ids={o.operation_id for o in ledger.observations},
        root_count=len(roots), child_count=0)
    verdict = qualify_campaign(ledger, expected=expected)
    assert verdict.ok, verdict.errors
