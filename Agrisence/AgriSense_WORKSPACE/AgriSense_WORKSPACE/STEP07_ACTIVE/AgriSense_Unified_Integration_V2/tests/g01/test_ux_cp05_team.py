"""UX-CP05-A — the team listing an account-creation screen must be able to show.

The notebook could create an account and then had nothing to show for it: the only listing
was ``membership_rows()``, unscoped. These controls prove the read is scoped, that it never
returns a verifier or a session, and that a farm-scoped owner cannot see another farm.
"""
from __future__ import annotations

import os

import pytest

PASSWORD = "ux-cp05-team-owner-password"
BOOTSTRAP = "ux-cp05-team-bootstrap-01"


@pytest.fixture(scope="module")
def authority(tmp_path_factory):
    root = tmp_path_factory.mktemp("ux-cp05-team")
    allocation = root / "allocation"
    allocation.mkdir(mode=0o700)
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP

    from services.g01 import api_scope

    api_scope.reset_authority()
    store = api_scope.authority()
    if not store.membership_rows():
        store.bootstrap_owner(username="team-owner", password=PASSWORD,
                              authority_token=BOOTSTRAP)
    owner = store.resolve_session(store.authenticate("team-owner", PASSWORD))
    store.enroll_user(owner, username="house-owner", password=PASSWORD, farm="farm-a",
                      plot="plot-1", role="OWNER")
    store.enroll_user(owner, username="field-op", password=PASSWORD, farm="farm-a",
                      plot="plot-2", role="OPERATOR")
    store.enroll_user(owner, username="other-op", password=PASSWORD, farm="farm-b",
                      plot="plot-9", role="OPERATOR")
    yield store, owner
    api_scope.reset_authority()


def actor(store, username, password=PASSWORD):
    return store.resolve_session(store.authenticate(username, password))


def test_the_global_owner_sees_every_membership_without_secrets(authority):
    store, _owner = authority
    rows = store.team(actor(store, "team-owner"))
    assert {row["username"] for row in rows} >= {"team-owner", "house-owner", "field-op",
                                                 "other-op"}
    for row in rows:
        assert set(row) == {"membership_id", "user_id", "username", "display_name", "farm",
                            "plot", "role", "granted_at", "granted_by", "revoked_at",
                            "deactivated_at"}
        assert "verifier" not in row and "session_id" not in row


def test_a_plot_scoped_owner_sees_only_that_plot(authority):
    """A membership on one plot is not a licence to read the whole farm's staff."""
    store, _owner = authority
    rows = store.team(actor(store, "house-owner"), farm="farm-a", plot="plot-1")
    assert [row["username"] for row in rows] == ["house-owner"]
    assert rows[0]["role"] == "OWNER"

    from services.g01.identity import AuthorizationDenied

    with pytest.raises(AuthorizationDenied):
        store.team(actor(store, "house-owner"), farm="farm-a")


def test_a_farm_owner_cannot_read_another_farm(authority):
    from services.g01.identity import AuthorizationDenied

    store, _owner = authority
    with pytest.raises(AuthorizationDenied):
        store.team(actor(store, "house-owner"), farm="farm-b", plot="plot-9")


def test_a_farm_scoped_owner_cannot_ask_the_unscoped_question(authority):
    from services.g01.identity import AuthorizationDenied

    store, _owner = authority
    with pytest.raises(AuthorizationDenied):
        store.team(actor(store, "house-owner"))


def test_a_plot_filter_narrows_to_that_plot_and_its_farm_wide_rows(authority):
    store, _owner = authority
    rows = store.team(actor(store, "team-owner"), farm="farm-a", plot="plot-2")
    assert [row["username"] for row in rows] == ["field-op"]
