"""UX-CP03-A — accepted sensor history, durable and scoped.

The six-sample climate buffer is a model input: bounded, in memory, discarded on a cadence
break by design. These controls are about the *other* record — the append-only ledger of
readings the ingestion path accepted — and about the refusals that keep it honest:

  * only accepted readings appear (a rejected one leaves no row, a cadence-restart reading
    *was* accepted and does);
  * every point carries its instant, its values in the merger's canonical units and per-value
    provenance;
  * a sample labelled synthetic at ingestion is stored as synthetic, and an unlabelled one is
    stored as unspecified rather than promoted to a field measurement;
  * the read route is scope-bound, refuses `*`, bounds its window, and reads back after a
    process restart because the rows are on disk.

Nothing in this module seeds the ledger: the only way a row exists is through
`POST /api/v1/readings`, which is device authority and is never proxied to a browser.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest

from fastapi.testclient import TestClient

PASSWORD = "ux-cp03-a-owner-password"
BOOTSTRAP = "ux-cp03-a-bootstrap-token-01"
ADAPTER_TOKEN = "ux-cp03-a-adapter-secret-01"
TRUSTED = {"X-Agrisence-Trusted-Adapter-Token": ADAPTER_TOKEN}


def _reading(start: datetime, index: int, *, farm="farm-a", plot="plot-1",
             origin=None, tair=31.0):
    payload = {
        "Tair": tair, "Rhair": 65.0, "CO2air": 500.0, "VentLee": 0.0, "Ventwind": 0.0,
        "timestamp": (start + timedelta(minutes=5 * index)).isoformat(),
        "external": {"Tout": 20.0, "Rhout": 60.0, "Windsp": 2.0, "Rain": 0.0, "Iglob": 100.0},
        "farm": farm, "plot": plot,
    }
    if origin is not None:
        payload["origin"] = origin
    return payload


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("ux-cp03-a")
    allocation = root / "allocation"
    allocation.mkdir(mode=0o700)

    names = ("AGRISENCE_G01_DB", "AGRISENCE_G01_BOOTSTRAP_TOKEN", "AGRISENSE_G02_ROOT",
             "AGRISENSE_DB_PATH", "AGRISENSE_G02_ENV", "AGRISENSE_TENANT_ID",
             "AGRISENCE_TRUSTED_ADAPTER_TOKEN")
    previous = {name: os.environ.get(name) for name in names}
    os.environ["AGRISENCE_G01_DB"] = str(allocation / "authority.sqlite3")
    os.environ["AGRISENCE_G01_BOOTSTRAP_TOKEN"] = BOOTSTRAP
    os.environ["AGRISENSE_G02_ROOT"] = str(allocation)
    os.environ["AGRISENSE_DB_PATH"] = str(allocation / "agrisense_state.sqlite3")
    os.environ["AGRISENSE_G02_ENV"] = "broker"
    os.environ["AGRISENSE_TENANT_ID"] = "tenant-ux-cp03-a"
    os.environ["AGRISENCE_TRUSTED_ADAPTER_TOKEN"] = ADAPTER_TOKEN

    from services.g01 import api_scope

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="cp03a-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("cp03a-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)
    authority.enroll_user(owner, username="cp03a-operator", password=PASSWORD,
                          farm="farm-a", plot="plot-1", role="OPERATOR")
    authority.enroll_user(owner, username="cp03a-other", password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")

    from api import observations as observations_api
    from api.app import app
    from services.observations import ObservationHistory

    observations_api.configure(allocation / "agrisense_state.sqlite3")
    # The write side is the application's own handle, so it is pointed at the same file
    # explicitly: when another suite imported `api.app` first, its import-time handle belongs
    # to that suite's allocation, and a fixture that only configured the read surface would
    # write rows somewhere this test cannot see.
    app_module = __import__("api.app", fromlist=["observation_history"])
    previous_history = app_module.observation_history
    app_module.observation_history = ObservationHistory(allocation / "agrisense_state.sqlite3")
    # One client, built here, over this fixture's own allocation: no second test-support
    # allocator is involved, so a token minted here is the token the app resolves.
    client = TestClient(app, headers=TRUSTED)
    anonymous = TestClient(app)

    yield {"client": client, "anonymous": anonymous, "authority": authority,
           "owner_token": owner_token,
           "db_path": str(allocation / "agrisense_state.sqlite3"),
           "history": ObservationHistory(allocation / "agrisense_state.sqlite3")}

    app_module.observation_history = previous_history
    observations_api.reset()
    api_scope.reset_authority()
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _login(world, username, password=PASSWORD):
    response = world["client"].post("/api/v1/g01/sessions", headers=TRUSTED,
                                    json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["session_token"]


def _ingest(world, payload):
    return world["client"].post("/api/v1/readings", headers=TRUSTED, json=payload)


# --------------------------------------------------------------------------- #
# 1. accepted readings, and only accepted readings
# --------------------------------------------------------------------------- #
def test_an_accepted_reading_becomes_one_history_row(world):
    start = datetime.now(timezone.utc) - timedelta(minutes=30)
    for index in range(6):
        response = _ingest(world, _reading(start, index, tair=30.0 + index))
        assert response.status_code == 200, response.text

    body = world["client"].get(
        "/api/v1/observations", headers=_headers(world["owner_token"]),
        params={"farm": "farm-a", "plot": "plot-1"}).json()
    assert body["state"] == "RECORDED"
    assert body["count"] == 6
    first = body["observations"][0]
    assert first["values"]["Tair"] == 30.0
    assert first["values"]["Tout"] == 20.0
    # Per-value provenance: the air temperature arrived on the field packet, the outdoor
    # temperature from the weather provider fetched during ingestion.
    assert first["provenance"]["Tair"] == "field_sensor"
    assert first["provenance"]["Tout"] == "external_provider"
    # Units are the merger's own canonical units, not ones this route invented.
    assert first["units"]["Tair"] == "°C"
    assert body["latest"]["observationId"] == body["observations"][-1]["observationId"]


def test_a_rejected_reading_leaves_no_row(world):
    before = world["history"].count(farm="farm-a", plot="plot-x1")
    # Wrong shape for the sensor manager: a feature that is not numeric.
    response = world["client"].post("/api/v1/readings", headers=TRUSTED, json={
        "Tair": "not-a-number", "Rhair": 65, "CO2air": 500, "VentLee": 0, "Ventwind": 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "external": {"Tout": 20, "Rhout": 60, "Windsp": 2, "Rain": 0, "Iglob": 100},
        "farm": "farm-a", "plot": "plot-x1",
    })
    assert response.status_code == 422, response.text
    assert world["history"].count(farm="farm-a", plot="plot-x1") == before


def test_a_cadence_restart_still_recorded_the_reading_that_caused_it(world):
    """A 202 says the reading *was* stored. The buffer is a model input; history is not
    rewound by a cadence break, and the restart reading is not silently dropped."""
    # Its own plot, seeded once, then a forward jump that the buffer answers with 202.
    seed = datetime.now(timezone.utc) - timedelta(minutes=30)
    first = _ingest(world, _reading(seed, 0, plot="plot-r1"))
    assert first.status_code == 200, first.text
    before = world["history"].count(farm="farm-a", plot="plot-r1")
    response = _ingest(world, _reading(seed, 5, plot="plot-r1"))
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "buffer_restarted"
    assert response.json()["current_reading_stored"] is True
    # …and the acknowledgement carries the receipt for that claim, not just the claim.
    receipt = response.json()["observation"]
    assert receipt and receipt["observationId"].startswith("obs-")
    assert receipt["stored"] is True
    after = world["history"].count(farm="farm-a", plot="plot-r1")
    assert after == before + 1
    assert world["history"].query(farm="farm-a", plot="plot-r1")[-1]["observationId"] \
        == receipt["observationId"]


def test_a_reading_without_a_scope_is_not_stored_anywhere(world):
    """The legacy default buffer has no farm and no plot, so it has no address to file under."""
    total = world["history"].count()
    response = world["client"].post("/api/v1/readings", headers=TRUSTED, json={
        "Tair": 25, "Rhair": 60, "CO2air": 480, "VentLee": 0, "Ventwind": 0,
        "timestamp": (datetime.now(timezone.utc) - timedelta(minutes=3)).isoformat(),
        "external": {"Tout": 18, "Rhout": 55, "Windsp": 1, "Rain": 0, "Iglob": 90},
    })
    assert response.status_code == 200, response.text
    assert "observation" not in response.json()
    assert world["history"].count() == total


# --------------------------------------------------------------------------- #
# 2. real, synthetic and unspecified are three different things
# --------------------------------------------------------------------------- #
def test_a_synthetic_sample_is_stored_as_synthetic(world):
    start = datetime.now(timezone.utc) - timedelta(hours=3)
    responses = [_ingest(world, _reading(start, index, farm="farm-b", plot="plot-9",
                                         origin="synthetic_demo"))
                 for index in range(2)]
    assert [response.status_code for response in responses] == [200, 200]
    rows = world["history"].query(farm="farm-b", plot="plot-9",
                                  since=start - timedelta(minutes=1))
    assert {row["origin"] for row in rows} == {"synthetic_demo"}


def test_an_unlabelled_sample_is_recorded_as_unspecified_not_as_a_measurement(world):
    start = datetime.now(timezone.utc) - timedelta(hours=2)
    # Its own plot: a buffer is a cadence-ordered sequence, and one test's clock must not
    # decide another test's acceptance.
    response = _ingest(world, _reading(start, 0, farm="farm-a", plot="plot-u1"))
    assert response.status_code in (200, 202), response.text
    rows = world["history"].query(farm="farm-a", plot="plot-u1",
                                  since=start - timedelta(seconds=1),
                                  until=start + timedelta(seconds=1))
    assert len(rows) == 1
    assert rows[0]["origin"] == "unspecified"


def test_the_ledger_refuses_a_wildcard_and_a_missing_place(world):
    from services.observations import ObservationHistoryError

    ledger = world["history"]
    with pytest.raises(ObservationHistoryError):
        ledger.record(farm="*", plot="plot-1", observed_at=datetime.now(timezone.utc),
                      values={"Tair": 1.0})
    with pytest.raises(ObservationHistoryError):
        ledger.record(farm="farm-a", plot="", observed_at=datetime.now(timezone.utc),
                      values={"Tair": 1.0})
    with pytest.raises(ObservationHistoryError):
        ledger.record(farm="farm-a", plot="plot-1", observed_at=datetime.now(timezone.utc),
                      values={})


# --------------------------------------------------------------------------- #
# 3. the read surface
# --------------------------------------------------------------------------- #
def test_the_read_route_needs_a_session(world):
    response = world["anonymous"].get("/api/v1/observations",
                                      params={"farm": "farm-a", "plot": "plot-1"})
    assert response.status_code in (401, 403), response.text


def test_a_farm_outside_the_membership_is_refused(world):
    operator = _headers(_login(world, "cp03a-operator"))
    response = world["client"].get("/api/v1/observations", headers=operator,
                                   params={"farm": "farm-b", "plot": "plot-9"})
    assert response.status_code == 403, response.text
    # The refusal names the membership rule and no row of farm-b's history.
    assert "farm='farm-b'" in response.json()["detail"]
    assert "observations" not in response.text


def test_the_wildcard_is_not_an_address(world):
    response = world["client"].get("/api/v1/observations", headers=_headers(world["owner_token"]),
                                   params={"farm": "*", "plot": "*"})
    assert response.status_code == 422, response.text
    assert "'*' is not an identity" in response.json()["detail"]


def test_a_scope_must_be_concrete(world):
    response = world["client"].get("/api/v1/observations",
                                   headers=_headers(world["owner_token"]),
                                   params={"farm": "farm-a"})
    assert response.status_code == 422, response.text


def test_the_window_is_bounded_in_both_directions(world):
    headers = _headers(world["owner_token"])
    now = datetime.now(timezone.utc)
    backwards = world["client"].get("/api/v1/observations", headers=headers, params={
        "farm": "farm-a", "plot": "plot-1",
        "start": now.isoformat(), "end": (now - timedelta(hours=1)).isoformat()})
    assert backwards.status_code == 422, backwards.text

    too_wide = world["client"].get("/api/v1/observations", headers=headers, params={
        "farm": "farm-a", "plot": "plot-1",
        "start": (now - timedelta(days=90)).isoformat(), "end": now.isoformat()})
    assert too_wide.status_code == 422, too_wide.text
    assert "at most 31 days" in too_wide.json()["detail"]

    naive = world["client"].get("/api/v1/observations", headers=headers, params={
        "farm": "farm-a", "plot": "plot-1", "start": "2026-12-01T00:00:00"})
    assert naive.status_code == 422, naive.text


def test_the_window_actually_filters_and_is_echoed(world):
    headers = _headers(world["owner_token"])
    now = datetime.now(timezone.utc)
    response = world["client"].get("/api/v1/observations", headers=headers, params={
        "farm": "farm-a", "plot": "plot-1",
        "start": (now - timedelta(minutes=20)).isoformat(), "end": now.isoformat()})
    body = response.json()
    assert response.status_code == 200, response.text
    assert body["window"]["startUtc"].endswith("Z")
    # Assert against the window the server *applied*, which is echoed back, not against the
    # one this test typed a moment earlier.
    applied_start = datetime.fromisoformat(body["window"]["startUtc"].replace("Z", "+00:00"))
    applied_end = datetime.fromisoformat(body["window"]["endUtc"].replace("Z", "+00:00"))
    for row in body["observations"]:
        observed = datetime.fromisoformat(row["observedAtUtc"].replace("Z", "+00:00"))
        assert applied_start <= observed <= applied_end


def test_an_empty_window_says_EMPTY_and_invents_nothing(world):
    headers = _headers(world["owner_token"])
    start = datetime(2021, 1, 1, tzinfo=timezone.utc)
    response = world["client"].get("/api/v1/observations", headers=headers, params={
        "farm": "farm-a", "plot": "plot-1", "start": start.isoformat(),
        "end": (start + timedelta(hours=1)).isoformat()})
    body = response.json()
    assert response.status_code == 200, response.text
    assert body["state"] == "EMPTY"
    assert body["count"] == 0
    assert body["observations"] == []
    assert body["latest"] is None


def test_history_survives_a_restart(world):
    """A new process opens the same file and reads the same rows: the ledger is on disk."""
    from services.observations import ObservationHistory

    before = world["history"].count(farm="farm-a", plot="plot-1")
    reopened = ObservationHistory(world["db_path"])
    assert reopened.count(farm="farm-a", plot="plot-1") == before
    latest = reopened.latest(farm="farm-a", plot="plot-1")
    assert latest is not None and latest["farm"] == "farm-a"
    # The migration is idempotent: opening again does not duplicate or rewrite anything.
    again = ObservationHistory(world["db_path"])
    assert again.count(farm="farm-a", plot="plot-1") == before


def test_the_same_instant_delivered_twice_stays_one_measurement(world):
    """Re-delivery is normal on a field link. The buffer refuses a repeat of the instant it
    already holds, so the second delivery never becomes history — and the ledger keeps the
    single row rather than a duplicate dressed as a second measurement."""
    start = datetime.now(timezone.utc) - timedelta(minutes=20)
    first = _ingest(world, _reading(start, 0, plot="plot-d1"))
    assert first.status_code == 200, first.text
    assert first.json()["observation"]["stored"] is True
    again = _ingest(world, _reading(start, 0, plot="plot-d1"))
    assert again.status_code == 422, again.text
    assert "later than the previous" in again.json()["detail"]
    assert world["history"].count(farm="farm-a", plot="plot-d1") == 1
    assert world["history"].query(farm="farm-a", plot="plot-d1")[0]["observationId"] \
        == first.json()["observation"]["observationId"]
