"""GC-S10 §7 — the persisted crop-session resource.

The V7 master handoff lists crop sessions among the G01 resources, so this is an
existing requirement rather than a new feature request. It is implemented as the
minimum: one persisted identity per session, ownership derived from the existing
membership scope, a two-state lifecycle, and authoritative nested-resource
selection. No second farm/plot authority is created, no scheduling behaviour is
invented, and nothing here decides a scientific question.
"""
from __future__ import annotations

import os
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.g01 import api_scope
from services.g01.identity import G01Authority, IdentityError, AuthorizationDenied

BOOTSTRAP = "s10-crop-bootstrap-token-00001"
OWNER_PASSWORD = "owner-strong-password"
FARM_A = "greenhouse-a"
FARM_B = "greenhouse-b"


@pytest.fixture()
def tenants(tmp_path, monkeypatch):
    root = tmp_path / "authority-root"
    root.mkdir(mode=0o700)
    db_path = root / "authority.sqlite"
    monkeypatch.setenv("AGRISENCE_G01_BOOTSTRAP_TOKEN", BOOTSTRAP)
    monkeypatch.setenv("AGRISENCE_G01_DB", str(db_path))
    api_scope.reset_authority()
    authority = api_scope.authority()
    authority.bootstrap_owner(username="owner", password=OWNER_PASSWORD,
                              authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("owner", OWNER_PASSWORD)
    owner = authority.resolve_session(owner_token)
    authority.enroll_user(owner, username="operator-a", password="operator-a-password",
                          farm=FARM_A, plot=None, role="OPERATOR")
    authority.enroll_user(owner, username="viewer-a", password="viewer-a-password",
                          farm=FARM_A, plot="plot-1", role="VIEWER")
    authority.enroll_user(owner, username="owner-b", password="owner-b-password",
                          farm=FARM_B, plot=None, role="OWNER")
    tokens = {name: authority.authenticate(name, password) for name, password in (
        ("owner", OWNER_PASSWORD), ("operator-a", "operator-a-password"),
        ("viewer-a", "viewer-a-password"), ("owner-b", "owner-b-password"))}
    state = {"authority": authority, "db_path": db_path, "tokens": tokens}
    yield state
    api_scope.reset_authority()


def _app() -> TestClient:
    application = FastAPI()
    api_scope.install(application)
    return TestClient(application)


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_a_crop_session_is_persisted_with_authoritative_scope(tenants):
    authority = tenants["authority"]
    operator = authority.resolve_session(tenants["tokens"]["operator-a"])
    session = authority.create_crop_session(operator, farm=FARM_A, plot="plot-1",
                                            crop="cucumber")
    assert session["status"] == "ACTIVE" and session["revision"] == 1
    with sqlite3.connect(f"file:{tenants['db_path']}?mode=ro", uri=True) as connection:
        row = connection.execute("SELECT farm, plot, crop, status FROM g01_crop_sessions "
                                 "WHERE crop_session_id=?",
                                 (session["crop_session_id"],)).fetchone()
    assert row == (FARM_A, "plot-1", "cucumber", "ACTIVE")


def test_a_crop_session_cannot_invent_a_tenant(tenants):
    """An unknown farm is refused; G01 has no plot registry to invent against.

    G01's farm/plot identities are the membership resource itself, and the accepted
    directional rule says a farm-wide grant covers the plots of that farm. Inventing
    a separate plot registry here would create the second farm/plot authority the
    directive forbids, so the honest control is: unknown farm refused, a
    plot-scoped operator refused any other plot.
    """
    authority = tenants["authority"]
    operator = authority.resolve_session(tenants["tokens"]["operator-a"])
    with pytest.raises(AuthorizationDenied):
        authority.create_crop_session(operator, farm="unknown-farm", plot=None,
                                      crop="cucumber")
    owner = authority.resolve_session(tenants["tokens"]["owner"])
    authority.enroll_user(owner, username="operator-plot", password="operator-plot-pw",
                          farm=FARM_A, plot="plot-1", role="OPERATOR")
    plot_scoped = authority.resolve_session(
        authority.authenticate("operator-plot", "operator-plot-pw"))
    with pytest.raises(AuthorizationDenied):
        authority.create_crop_session(plot_scoped, farm=FARM_A, plot="plot-2",
                                      crop="cucumber")
    assert authority.create_crop_session(plot_scoped, farm=FARM_A, plot="plot-1",
                                         crop="cucumber")["status"] == "ACTIVE"


def test_cross_tenant_selection_and_mutation_are_refused(tenants):
    authority = tenants["authority"]
    owner = authority.resolve_session(tenants["tokens"]["owner"])
    session = authority.create_crop_session(owner, farm=FARM_A, plot=None,
                                            crop="tomato")
    # another farm's owner can neither read nor close it, even holding its id
    other = authority.resolve_session(tenants["tokens"]["owner-b"])
    with pytest.raises(AuthorizationDenied):
        authority.crop_session(other, session["crop_session_id"])
    with pytest.raises(AuthorizationDenied):
        authority.close_crop_session(other, session["crop_session_id"])
    # and it is absent from that tenant's listing
    assert authority.crop_sessions(other) == []


def test_a_plot_grant_does_not_select_the_farm_wide_session(tenants):
    """Directional coverage: plot-scoped membership never covers farm-wide."""
    authority = tenants["authority"]
    owner = authority.resolve_session(tenants["tokens"]["owner"])
    wide = authority.create_crop_session(owner, farm=FARM_A, plot=None, crop="tomato")
    narrow = authority.create_crop_session(owner, farm=FARM_A, plot="plot-1",
                                           crop="tomato")
    viewer = authority.resolve_session(tenants["tokens"]["viewer-a"])
    visible = {row["crop_session_id"] for row in authority.crop_sessions(viewer)}
    assert narrow["crop_session_id"] in visible
    assert wide["crop_session_id"] not in visible
    with pytest.raises(AuthorizationDenied):
        authority.crop_session(viewer, wide["crop_session_id"])


def test_lifecycle_is_a_real_transition(tenants):
    authority = tenants["authority"]
    operator = authority.resolve_session(tenants["tokens"]["operator-a"])
    session = authority.create_crop_session(operator, farm=FARM_A, plot="plot-1",
                                            crop="pepper")
    closed = authority.close_crop_session(operator, session["crop_session_id"],
                                          reason="harvested")
    assert closed["status"] == "ENDED" and closed["ended_at"] is not None
    assert closed["revision"] == 2 and closed["close_reason"] == "harvested"
    with pytest.raises(IdentityError):
        authority.close_crop_session(operator, session["crop_session_id"])
    # an ended session no longer blocks a new one for the same resource
    again = authority.create_crop_session(operator, farm=FARM_A, plot="plot-1",
                                          crop="pepper")
    assert again["crop_session_id"] != session["crop_session_id"]


def test_a_duplicate_active_session_is_refused(tenants):
    authority = tenants["authority"]
    operator = authority.resolve_session(tenants["tokens"]["operator-a"])
    authority.create_crop_session(operator, farm=FARM_A, plot="plot-1", crop="melon")
    with pytest.raises(IdentityError):
        authority.create_crop_session(operator, farm=FARM_A, plot="plot-1",
                                      crop="melon")


def test_the_governed_routes_enforce_the_same_boundaries(tenants):
    client = _app()
    operator = _auth(tenants["tokens"]["operator-a"])
    other = _auth(tenants["tokens"]["owner-b"])
    viewer = _auth(tenants["tokens"]["viewer-a"])

    created = client.post("/api/v1/g01/crops/sessions", headers=operator,
                          json={"farm": FARM_A, "plot": "plot-1", "crop": "basil"})
    assert created.status_code == 200, created.text
    session_id = created.json()["crop_session_id"]

    assert client.get(f"/api/v1/g01/crops/sessions/{session_id}",
                      headers=other).status_code == 403
    assert client.post(f"/api/v1/g01/crops/sessions/{session_id}/close",
                       headers=other).status_code == 403
    assert client.get("/api/v1/g01/crops/sessions", headers=other).json()["count"] == 0
    # a viewer may read but never write
    assert client.get(f"/api/v1/g01/crops/sessions/{session_id}",
                      headers=viewer).status_code == 200
    assert client.post("/api/v1/g01/crops/sessions", headers=viewer,
                       json={"farm": FARM_A, "plot": "plot-1",
                             "crop": "basil"}).status_code == 403
    # anonymous is refused outright
    assert client.get("/api/v1/g01/crops/sessions").status_code == 401
    # an unknown session is a 404, not an authorization oracle
    assert client.get("/api/v1/g01/crops/sessions/cs_doesnotexist",
                      headers=operator).status_code == 404


def test_crop_session_lifecycle_is_audited(tenants):
    authority = tenants["authority"]
    operator = authority.resolve_session(tenants["tokens"]["operator-a"])
    session = authority.create_crop_session(operator, farm=FARM_A, plot="plot-1",
                                            crop="kale")
    authority.close_crop_session(operator, session["crop_session_id"], reason="done")
    actions = [entry["action"] for entry in authority.audit_trail()]
    assert "crop_session.create" in actions and "crop_session.close" in actions
    assert authority.verify_audit_chain() is True


def test_crop_sessions_survive_a_coordinated_backup(tenants, tmp_path):
    """The new resource is part of the coordinated domain conservation."""
    import shutil
    import services.g01.allocation_backup as A
    import services.g01.storage_adoption as G
    from services.g01.identity import provision_allocation

    # the tenant authority is its own allocation; give it an application domain so
    # the coordinated backup has more than one member.
    root = tenants["db_path"].parent
    subject = G.build_representative_subject("moving")
    shutil.copy2(subject["db_path"], root / "app_state.sqlite3")
    provision_allocation(root / "app_state.sqlite3")
    G.adopt_existing_allocation(root)
    operator = tenants["authority"].resolve_session(tenants["tokens"]["operator-a"])
    tenants["authority"].create_crop_session(operator, farm=FARM_A, plot="plot-1",
                                             crop="chard")
    before = G._logical_digest(tenants["db_path"])
    backup = A.backup_allocation(root)
    restored = A.restore_allocation_isolated(
        backup["backup_root"], expected_manifest_sha256=backup["manifest_sha256"])
    members = sorted(os.listdir(restored["restored_root"]))
    authority_member = [name for name in members if name.startswith("authority")]
    assert authority_member, f"no authority member restored: {members}"
    restored_authority = os.path.join(restored["restored_root"], authority_member[0])
    assert G._logical_digest(restored_authority) == before
    with sqlite3.connect(f"file:{restored_authority}?mode=ro", uri=True) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM g01_crop_sessions WHERE crop='chard'").fetchone()[0] == 1
