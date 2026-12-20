"""UX-CP02-B — the farm, plot and greenhouse a membership names, described once.

A membership has always named a farm by string, and nothing owned that name: there was no
label, no timezone, no plot list and no greenhouse structure anywhere in the system, so every
screen that needed one either invented it or left a blank. These controls exercise the
additive domain contract that fills that gap, through the real application and a real
authority database:

  GET  /api/v1/g01/farms                                (membership-scoped read)
  PUT  /api/v1/g01/farms/{farm_id}                      (owner writes the record)
  PUT  /api/v1/g01/farms/{farm_id}/plots/{plot_id}      (farm-scoped crops:write)

What is deliberately not true: describing a farm grants nothing. The actor who creates the
record still needs a membership to see it, and a farm with no record is reported as
undescribed instead of being given an invented label.
"""
from __future__ import annotations

import json
import os
import sqlite3

import pytest

PASSWORD = "ux-cp02-b-owner-password"
BOOTSTRAP = "ux-cp02-b-bootstrap-token-01"


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("ux-cp02-b")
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
    os.environ["AGRISENSE_TENANT_ID"] = "tenant-ux-cp02-b"

    from services.g01 import api_scope

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="cp02b-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("cp02b-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)
    authority.enroll_user(owner, username="cp02b-operator", password=PASSWORD,
                          farm="farm-a", plot="plot-1", role="OPERATOR")
    # A second farm the operator has no membership in: its record must stay invisible.
    authority.enroll_user(owner, username="cp02b-farmer", password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")

    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    yield {"client": client, "authority": authority, "allocation": str(allocation),
           "owner_token": owner_token, "db": str(allocation / "authority.sqlite3")}

    api_scope.reset_authority()
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _login(world, username, password=PASSWORD):
    response = world["client"].post("/api/v1/g01/sessions",
                                    json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["session_token"]


# --------------------------------------------------------------------------- #
# 1. the record
# --------------------------------------------------------------------------- #
def test_owner_describes_a_farm_and_it_becomes_readable(world):
    headers = _headers(world["owner_token"])
    created = world["client"].put("/api/v1/g01/farms/farm-a", headers=headers,
                                  json={"label": "North field", "timezone_name": "Africa/Cairo"})
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["farm"] == "farm-a"
    assert body["label"] == "North field"
    assert body["timezone"] == "Africa/Cairo"
    assert body["revision"] == 1
    assert body["described"] is True

    listed = world["client"].get("/api/v1/g01/farms", headers=headers)
    assert listed.status_code == 200, listed.text
    farms = {row["farm"]: row for row in listed.json()["farms"]}
    assert farms["farm-a"]["label"] == "North field"


def test_a_membership_without_a_record_is_reported_undescribed(world):
    headers = _headers(_login(world, "cp02b-operator"))
    listed = world["client"].get("/api/v1/g01/farms", headers=headers)
    assert listed.status_code == 200, listed.text
    farms = {row["farm"]: row for row in listed.json()["farms"]}
    assert "farm-a" in farms
    # farm-b's record, if one ever exists, is not in this actor's memberships at all.
    assert "farm-b" not in farms


def test_an_undescribed_farm_carries_nulls_not_invented_values(world):
    # A membership the owner's records never described: the label is absent, and absent is
    # what the notebook is told — not a prettified "Farm 7" and not an empty string.
    headers = _headers(world["owner_token"])
    # G01 has no user listing (enrolment answers with the id it minted), so the farmer's own
    # id is read from the farmer's own session.
    farmer_id = world["client"].get("/api/v1/g01/me",
                                    headers=_headers(_login(world, "cp02b-farmer"))
                                    ).json()["user_id"]
    created = world["client"].post(
        "/api/v1/g01/memberships", headers=headers,
        json={"user_id": farmer_id, "farm": "farm-c", "plot": "plot-3",
              "role": "OPERATOR"})
    assert created.status_code == 200, created.text
    farmer = _headers(_login(world, "cp02b-farmer"))
    listed = world["client"].get("/api/v1/g01/farms", headers=farmer)
    assert listed.status_code == 200, listed.text
    farms = {row["farm"]: row for row in listed.json()["farms"]}
    assert "farm-c" in farms
    assert farms["farm-c"]["described"] is False
    assert farms["farm-c"]["label"] is None
    assert farms["farm-c"]["revision"] is None
    assert farms["farm-c"]["plots"] == []


def test_a_plot_is_described_with_its_environment(world):
    headers = _headers(world["owner_token"])
    response = world["client"].put("/api/v1/g01/farms/farm-a/plots/plot-1", headers=headers,
                                   json={"label": "House 1", "environment": "greenhouse",
                                         "characteristics": {"ventilation_type": "ridge",
                                                             "ventilation_capacity_m3_h": 18000,
                                                             "window_area_sqm": 42.5,
                                                             "heat_load_kw": 0}})
    assert response.status_code == 200, response.text
    plot = response.json()
    assert plot["environment"] == "greenhouse"
    assert plot["characteristics"]["ventilation_capacity_m3_h"] == 18000
    assert plot["characteristics"]["ventilation_type"] == "ridge"
    assert plot["revision"] == 1

    listed = world["client"].get("/api/v1/g01/farms", headers=headers).json()
    farm = {row["farm"]: row for row in listed["farms"]}["farm-a"]
    assert [row["plot"] for row in farm["plots"]] == ["plot-1"]


def test_open_field_plots_cannot_carry_greenhouse_structure(world):
    headers = _headers(world["owner_token"])
    response = world["client"].put("/api/v1/g01/farms/farm-a/plots/plot-2", headers=headers,
                                   json={"label": "River strip", "environment": "open_field",
                                         "characteristics": {"ventilation_type": "ridge"}})
    assert response.status_code == 422, response.text
    assert "ventilation_type is not a open_field characteristic" in response.json()["detail"]

    clean = world["client"].put("/api/v1/g01/farms/farm-a/plots/plot-2", headers=headers,
                                json={"label": "River strip", "environment": "open_field"})
    assert clean.status_code == 200, clean.text
    assert clean.json()["characteristics"] == {}


def test_an_unknown_environment_is_refused(world):
    headers = _headers(world["owner_token"])
    response = world["client"].put("/api/v1/g01/farms/farm-a/plots/plot-x", headers=headers,
                                   json={"label": "?", "environment": "orchard"})
    assert response.status_code == 422, response.text
    assert "environment must be one of" in response.json()["detail"]


# --------------------------------------------------------------------------- #
# 2. the refusals that matter
# --------------------------------------------------------------------------- #
def test_the_wildcard_is_not_a_farm(world):
    headers = _headers(world["owner_token"])
    for path, payload in (("/api/v1/g01/farms/%2A", {"label": "everything"}),
                          ("/api/v1/g01/farms/farm-a/plots/%2A", {"label": "everything",
                                                                  "environment": "open_field"})):
        response = world["client"].put(path, headers=headers, json=payload)
        assert response.status_code == 422, (path, response.text)
        assert "'*' is not a" in response.json()["detail"]


def test_describing_a_farm_is_not_a_membership(world):
    # The operator may read farm-a (it has a membership) but may not write its record, and
    # writing farm-b — which it cannot see at all — is refused without revealing whether
    # farm-b has a record.
    operator = _headers(_login(world, "cp02b-operator"))
    own = world["client"].put("/api/v1/g01/farms/farm-a", headers=operator,
                              json={"label": "Operator's farm"})
    assert own.status_code == 403, own.text
    foreign = world["client"].put("/api/v1/g01/farms/farm-b", headers=operator,
                                  json={"label": "Not mine"})
    assert foreign.status_code == 403, foreign.text
    assert foreign.json()["detail"] == own.json()["detail"]


def test_a_plot_needs_a_farm_record_to_live_in(world):
    headers = _headers(world["owner_token"])
    response = world["client"].put("/api/v1/g01/farms/farm-z/plots/plot-1", headers=headers,
                                   json={"label": "Floating", "environment": "open_field"})
    assert response.status_code == 422, response.text
    assert "FARM_UNKNOWN" in response.json()["detail"]


def test_a_stale_revision_is_a_conflict_not_a_silent_overwrite(world):
    headers = _headers(world["owner_token"])
    first = world["client"].put("/api/v1/g01/farms/farm-a", headers=headers,
                                json={"label": "North field, renamed",
                                      "timezone_name": "Africa/Cairo",
                                      "expected_revision": 1})
    assert first.status_code == 200, first.text
    assert first.json()["revision"] == 2

    stale = world["client"].put("/api/v1/g01/farms/farm-a", headers=headers,
                                json={"label": "North field, renamed again",
                                      "expected_revision": 1})
    assert stale.status_code == 409, stale.text
    assert "CONFLICT_REVISION" in stale.json()["detail"]

    current = world["client"].get("/api/v1/g01/farms", headers=headers).json()
    farm = {row["farm"]: row for row in current["farms"]}["farm-a"]
    assert farm["label"] == "North field, renamed"
    assert farm["revision"] == 2


def test_the_routes_need_a_session(world):
    anonymous = world["client"].get("/api/v1/g01/farms")
    assert anonymous.status_code in (401, 403), anonymous.status_code
    for path in ("/api/v1/g01/farms/farm-a", "/api/v1/g01/farms/farm-a/plots/plot-1"):
        response = world["client"].put(path, json={"label": "x", "environment": "open_field"})
        assert response.status_code in (401, 403), (path, response.status_code)


def test_unknown_fields_are_refused(world):
    headers = _headers(world["owner_token"])
    response = world["client"].put("/api/v1/g01/farms/farm-a", headers=headers,
                                   json={"label": "x", "owner_id": "usr-other"})
    assert response.status_code == 422, response.text


# --------------------------------------------------------------------------- #
# 3. what is persisted, and what is audited
# --------------------------------------------------------------------------- #
def test_the_record_is_persisted_and_the_write_is_audited(world):
    connection = sqlite3.connect(world["db"])
    connection.row_factory = sqlite3.Row
    farm = connection.execute("SELECT * FROM g01_farms WHERE farm_id='farm-a'").fetchone()
    assert farm is not None and farm["label"] == "North field, renamed"
    plot = connection.execute("SELECT * FROM g01_plots WHERE farm_id='farm-a'"
                              " AND plot_id='plot-1'").fetchone()
    assert plot["environment"] == "greenhouse"
    assert json.loads(plot["characteristics_json"])["ventilation_capacity_m3_h"] == 18000

    updated = world["client"].put("/api/v1/g01/farms/farm-a/plots/plot-1", headers=_headers(
        world["owner_token"]), json={"label": "House 1 (west bay)", "environment": "greenhouse",
                                     "characteristics": {"ventilation_type": "ridge"},
                                     "expected_revision": 1})
    assert updated.status_code == 200, updated.text
    assert updated.json()["revision"] == 2

    actions = [row["action"] for row in connection.execute(
        "SELECT action FROM g01_audit_log ORDER BY seq").fetchall()]
    assert "farm.create" in actions and "plot.create" in actions
    assert "plot.update" in actions
    connection.close()

    audit = world["client"].get("/api/v1/g01/audit", headers=_headers(world["owner_token"]))
    assert audit.status_code == 200, audit.text
    entries = audit.json()
    rows = entries["entries"] if isinstance(entries, dict) else entries
    farm_rows = [row for row in rows if row.get("action") == "farm.create"]
    assert farm_rows and farm_rows[0]["outcome"] == "allowed"


def test_the_greenhouse_characteristics_are_declared_not_measured(world):
    headers = _headers(world["owner_token"])
    response = world["client"].put("/api/v1/g01/farms/farm-a/plots/plot-3", headers=headers,
                                   json={"label": "House 2", "environment": "greenhouse",
                                         "characteristics": {"ventilation_capacity_m3_h": None,
                                                             "wind_shield_installed": True}})
    assert response.status_code == 200, response.text
    characteristics = response.json()["characteristics"]
    # A field the grower left blank is absent. It is not a zero, and it is not "unknown".
    assert "ventilation_capacity_m3_h" not in characteristics
    assert characteristics["wind_shield_installed"] is True
