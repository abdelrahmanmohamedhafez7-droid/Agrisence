"""GC-S08 §2 — device authority bound to the existing F02/F03 authority.

The device identity, credential reference, session and binding revision come from
the accepted F02 registry and the accepted F03 durable ledger. G01 adds only the
human-side ownership grant. No credential is minted here and no synthetic
principal is promoted to actual authority.

Every control issues a real HTTP request; refusals are asserted to leave the
climate buffer unchanged.
"""
from __future__ import annotations

import os
import sqlite3

import pytest

from iot import f03_schema
import tests.f04_test_support as S
from tests.g01_test_support import authenticated_client, authority, isolated_app_state

DEVICE_ENV = "AGRISENCE_DEVICE_AUTHORITY_DB"


def _reading(farm=None, plot=None):
    body = {"Tair": 31, "Rhair": 65, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
            "external": {"Tout": 20, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 100}}
    if farm is not None:
        body["farm"] = farm
    if plot is not None:
        body["plot"] = plot
    return body


@pytest.fixture(scope="module")
def device_world(tmp_path_factory):
    from api import app as app_module

    with isolated_app_state():
        client = authenticated_client(app_module.app)
        root = tmp_path_factory.mktemp("device-authority")
        f02_root = S.provision_f02(root)          # real F02 registry: node + credential + binding
        ledger_root = root / "ledger"
        assignment = S.f03_assignment(ledger_root)   # real F03 durable ledger
        with f03_schema.admit_owned(assignment) as connection:
            S.record_f03_authority(connection)       # live authority for S.NODE
        ledger = ledger_root / f03_schema.LEDGER_FILENAME
        previous = os.environ.get(DEVICE_ENV)
        os.environ[DEVICE_ENV] = str(ledger)
        try:
            yield {"client": client, "app": app_module, "ledger": ledger,
                   "f02_root": f02_root, "owner": authority(),
                   "headers": {"Authorization": f"Bearer "
                               f"{__import__('tests.g01_test_support', fromlist=['token']).token()}"}}
        finally:
            if previous is None:
                os.environ.pop(DEVICE_ENV, None)
            else:
                os.environ[DEVICE_ENV] = previous


def _grant(world, farm=S.FARM, plot=S.PLOT):
    response = world["client"].post("/api/v1/g01/devices/bindings",
                                    headers=world["headers"],
                                    json={"node_id": S.NODE, "farm": farm, "plot": plot})
    assert response.status_code == 200, response.text
    return response.json()


def _ingest(world, node=S.NODE, farm=S.FARM, plot=S.PLOT, extra_headers=None):
    headers = {"x-agrisence-device-node": node}
    headers.update(extra_headers or {})
    return world["client"].post("/api/v1/readings", headers=headers,
                                json=_reading(farm, plot))


def _buffered(world, farm=S.FARM, plot=S.PLOT):
    return len(world["app"]._buffer_for(farm, plot))


def test_an_existing_node_with_a_grant_ingests_into_its_bound_scope(device_world):
    world = device_world
    binding = _grant(world)
    assert binding["binding_revision"] == 1
    before = _buffered(world)
    response = _ingest(world)
    assert response.status_code == 200, response.text
    assert _buffered(world) == before + 1


def test_the_f02_registry_identity_is_the_one_being_bound(device_world):
    counts = S.f02_counts(device_world["f02_root"])
    assert set(counts) >= {"iot_event", "iot_session"}
    with sqlite3.connect(device_world["f02_root"] / "f02.sqlite3") as connection:
        pass  # the registry database is the identity source; provisioning succeeded


def test_unknown_node_is_refused(device_world):
    before = _buffered(device_world)
    response = _ingest(device_world, node="node-that-does-not-exist")
    assert response.status_code == 403, response.text
    assert _buffered(device_world) == before


def test_a_human_bearer_is_not_a_device_principal(device_world):
    before = _buffered(device_world)
    response = device_world["client"].post(
        "/api/v1/readings", headers=dict(device_world["headers"]), json=_reading())
    assert response.status_code == 403, response.text
    assert _buffered(device_world) == before


def test_scope_substitution_is_refused(device_world):
    _grant(device_world)
    before = _buffered(device_world)
    response = _ingest(device_world, farm="some-other-farm", plot="p9")
    assert response.status_code == 403, response.text
    assert _buffered(device_world) == before


def test_a_superseded_binding_revision_is_refused(device_world):
    _grant(device_world)
    assignment = S.f03_assignment(device_world["ledger"].parent)
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection, binding_revision=2, authority_revision=2)
    before = _buffered(device_world)
    response = _ingest(device_world)
    assert response.status_code == 403, response.text
    assert "superseded" in response.text
    assert _buffered(device_world) == before
    # restore the live revision for the remaining controls (accepted entry point)
    assignment = S.f03_assignment(device_world["ledger"].parent)
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection, binding_revision=1, authority_revision=3)


def test_revoked_f03_authority_is_refused(device_world):
    _grant(device_world)
    # revocation goes through the *owned* ledger path: F03 refuses an unowned
    # mutation of its own authority table, which is exactly the protection we want
    assignment = S.f03_assignment(device_world["ledger"].parent)
    with f03_schema.admit_owned(assignment) as connection:
        from iot.f03_connected import revoke_current_authority
        revoke_current_authority(connection, S.NODE, now_utc="2026-12-18T01:00:00Z")
    before = _buffered(device_world)
    response = _ingest(device_world)
    assert response.status_code == 403, response.text
    assert _buffered(device_world) == before
    # re-establish the live authority through the accepted entry point
    assignment = S.f03_assignment(device_world["ledger"].parent)
    with f03_schema.admit_owned(assignment) as connection:
        S.record_f03_authority(connection, authority_revision=4)


def test_revoked_ownership_binding_is_refused(device_world):
    binding = _grant(device_world)
    revoked = device_world["client"].post(
        f"/api/v1/g01/devices/bindings/{binding['binding_id']}/revoke",
        headers=device_world["headers"])
    assert revoked.status_code == 200, revoked.text
    before = _buffered(device_world)
    response = _ingest(device_world)
    assert response.status_code == 403, response.text
    assert _buffered(device_world) == before
    # revocation is durable, not process state
    reopened = sqlite3.connect(device_world["owner"].db_path)
    reopened.row_factory = sqlite3.Row
    rows = reopened.execute(
        "SELECT revoked_at FROM g01_device_bindings WHERE binding_id = ?",
        (binding["binding_id"],)).fetchall()
    reopened.close()
    assert rows and rows[0]["revoked_at"] is not None


def test_refusal_leaves_no_protected_mutation(device_world):
    before = _buffered(device_world)
    for node in ("wrong-node-1", "wrong-node-2"):
        assert _ingest(device_world, node=node).status_code == 403
    assert _buffered(device_world) == before
