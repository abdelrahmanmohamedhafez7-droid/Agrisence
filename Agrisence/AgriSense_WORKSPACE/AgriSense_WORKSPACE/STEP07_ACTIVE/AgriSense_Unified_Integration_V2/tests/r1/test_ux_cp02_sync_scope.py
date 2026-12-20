"""UX-CP02 P0 (B) — the requested scope selects the G03 sweep, on both paths.

CP01-A closed the *read* oracle: an actor holding two scopes asking for one scope received
only that scope's rows. The write path was left open, and it was open in two places:

* the automatic sweep (`capture_ids` omitted) enumerated every capture in the caller's whole
  membership and promoted each one, so a caller that named `farm-a/plot-1` could make G04
  create a durable `farm-b/plot-9` alert;
* an explicit `capture_ids` entry was resolved by id alone and then reported back either as
  admitted or as `SCOPE_NOT_VISIBLE` — a refusal that means "this exists and is not yours",
  which is exactly the existence oracle the read boundary had just removed.

These are controls, not fixtures: a real G01 authority (real enrolment, a real second
membership granted over HTTP, real logins), a real installed scheduler store, real uploads
through the real capture route, the real inference route, and the real G04 store on disk.
Nothing here stands in for durability, and nothing asserts on a value the app computes for
the test alone.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PASSWORD = "ux-cp02-p0b-owner-password"
BOOTSTRAP = "ux-cp02-p0b-bootstrap-token-01"

FARM_A_PLOT_1 = {"farm": "farm-a", "plot": "plot-1"}
FARM_A_PLOT_2 = {"farm": "farm-a", "plot": "plot-2"}
FARM_B_PLOT_9 = {"farm": "farm-b", "plot": "plot-9"}
SCOPES = (FARM_A_PLOT_1, FARM_A_PLOT_2, FARM_B_PLOT_9)  # iterated, never keyed


def _now():
    return datetime.now(timezone.utc)


def jpeg() -> bytes:
    sys.path.insert(0, ROOT)
    from tests.g03._support import jpeg_bytes

    return jpeg_bytes(160, 160)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("ux-cp02-p0b")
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
    os.environ["AGRISENSE_TENANT_ID"] = "tenant-ux-cp02-p0b"

    from services.g01 import api_scope

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="p0b-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("p0b-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)
    authority.enroll_user(owner, username="p0b-operator", password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")
    operator_token = authority.authenticate("p0b-operator", PASSWORD)
    operator = authority.resolve_session(operator_token)

    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # a genuinely two-scope human: enrolled in farm-a, granted farm-b over the real route
    two_scope_id = authority.enroll_user(owner, username="p0b-two-scope", password=PASSWORD,
                                         farm="farm-a", plot="plot-1", role="OPERATOR")
    granted = client.post("/api/v1/g01/memberships",
                          json={"user_id": two_scope_id, "farm": "farm-b", "plot": "plot-9",
                                "role": "OPERATOR"},
                          headers=owner_headers)
    assert granted.status_code == 200, granted.text
    two_token = authority.authenticate("p0b-two-scope", PASSWORD)

    from services.g02 import camera
    from services.g02.store import SchedulerStore

    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=_now())

    # UX-CP04-A (F-02): every capture now resolves its crop from the real crop session for
    # its own scope. Opening those seasons is the grower's normal act, and it keeps this
    # control about scope selection rather than about crop identity.
    # farm-a/plot-2 becomes an authoritative resource the way any scope does: someone is
    # enrolled in it. Then each scope is sown on its own plot, so every capture resolves the
    # crop of the ground it was taken on.
    authority.enroll_user(owner, username="p0b-plot2", password=PASSWORD,
                          farm="farm-a", plot="plot-2", role="OPERATOR")
    seasons = ({"farm": "farm-a", "plot": "plot-1", "crop": "tomato"},
               {"farm": "farm-a", "plot": "plot-2", "crop": "cucumber"},
               {"farm": "farm-b", "plot": "plot-9", "crop": "tomato"})
    for season in seasons:
        opened = client.post("/api/v1/g01/crops/sessions", json=season, headers=owner_headers)
        assert opened.status_code == 200, opened.text

    requests: dict[tuple[str, str], str] = {}
    captures: dict[tuple[str, str], str] = {}
    for index, scope in enumerate(SCOPES):
        created = store.enqueue(job_family="camera.capture.request",
                                payload={"scope": dict(scope)},
                                idempotency_key=f"ux-cp02-p0b-{index}",
                                subject=owner.user_id, authz_session=owner.session_id,
                                mode="automate", farm=scope["farm"], plot=scope["plot"],
                                now=_now())
        job = store.job(created["job"]["job_id"])
        claim = store.claim("p0b-worker", lease_s=600.0, now=_now())
        assert claim is not None
        record = camera.request_capture(store=store, job=job, scope=dict(scope),
                                        consumer_state=camera.consumer_state(), claim=claim,
                                        now=_now())
        requests[(scope["farm"], scope["plot"])] = record["request_id"]

        # one real frame per request, through the real multipart route
        uploaded = client.post("/api/v1/captures",
                               files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
                               data={"request_id": record["request_id"],
                                     "media_type": "image/jpeg"},
                               headers=owner_headers)
        assert uploaded.status_code == 200, uploaded.text
        capture_id = uploaded.json()["capture_id"]
        captures[(scope["farm"], scope["plot"])] = capture_id
        if scope == FARM_A_PLOT_1:
            # UX-CP04-A: this scope's inference runs after its durable frame was lost, which is
            # a real failure the lifecycle settles as TERMINAL_FAILURE (STORED_BYTES_MISSING)
            # rather than a made-up producer record. That gives G04 one honest degradation fact
            # in this scope; the other two keep healthy, crop-bound captures that yield none.
            # The fault is injected in the store, not in the assertion: the code that notices
            # it is the same code that would notice it in production.
            from api import g0_lifecycle as _lifecycle_route

            lifecycle = _lifecycle_route._camera_lifecycle(str(allocation))
            stored = lifecycle.store.receipt(capture_id)["identity"]["storage_object_key"]
            os.remove(os.path.join(lifecycle.bytes.root, stored))
        ran = client.post(f"/api/v1/captures/{capture_id}/inference", headers=owner_headers)
        assert ran.status_code == 200, ran.text

    yield {
        "client": client, "authority": authority, "store": store, "owner": owner,
        "operator": operator, "requests": requests, "captures": captures,
        "allocation": str(allocation),
        "owner_headers": owner_headers,
        "operator_headers": {"Authorization": f"Bearer {operator_token}"},
        "two_scope_headers": {"Authorization": f"Bearer {two_token}"},
    }

    from api import g0_lifecycle

    g0_lifecycle._CAMERA.clear()
    g0_lifecycle._ALERTS.clear()
    api_scope.reset_authority()
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def _alerts(world, scope, headers=None):
    response = world["client"].get(
        "/api/v1/alerts", params=dict(scope), headers=headers or world["owner_headers"])
    assert response.status_code == 200, response.text
    return response.json()["alerts"]


# --------------------------------------------------------------------------- #
# 1. the automatic sweep
# --------------------------------------------------------------------------- #
def test_the_automatic_sweep_reads_only_the_scope_it_was_given(world):
    """The defect: a two-scope caller naming farm-a/plot-1 promoted farm-b/plot-9."""
    response = world["client"].post("/api/v1/alerts/sync", json=dict(FARM_A_PLOT_1),
                                    headers=world["two_scope_headers"])
    assert response.status_code == 200, response.text
    body = response.json()

    # exactly one capture is in the named scope, though the caller holds three
    assert body["captures_considered"] == 1, body["captures_considered"]
    assert body["admitted"], body
    assert {row["severity"] for row in body["admitted"]}
    for scope in (FARM_A_PLOT_2, FARM_B_PLOT_9):
        assert _alerts(world, scope) == [], f"the sweep reached {scope}"
    assert "farm-b" not in json.dumps(body) and "plot-2" not in json.dumps(body)


def test_an_explicit_scope_still_narrows_a_global_actor(world):
    swept = world["client"].post("/api/v1/alerts/sync", json={"farm": "farm-a"},
                                 headers=world["owner_headers"])
    assert swept.status_code == 200, swept.text
    # both farm-a plots, never farm-b: a farm-wide filter is not a wildcard identity
    assert swept.json()["captures_considered"] == 2, swept.json()["captures_considered"]
    assert _alerts(world, FARM_B_PLOT_9) == []


def test_the_wildcard_is_not_an_identity_a_caller_may_name(world):
    """`*` is the authority's internal spelling of the global lane, not a browser identity."""
    for headers in (world["owner_headers"], world["operator_headers"],
                    world["two_scope_headers"]):
        refused = world["client"].post("/api/v1/alerts/sync", json={"farm": "*"},
                                       headers=headers)
        assert refused.status_code == 422, refused.text
        assert "'*' is not an identity" in refused.text
        read = world["client"].get("/api/v1/alerts?farm=*", headers=headers)
        assert read.status_code == 422, read.text


# --------------------------------------------------------------------------- #
# 2. explicitly supplied capture ids
# --------------------------------------------------------------------------- #
def test_a_foreign_capture_and_a_capture_that_never_existed_answer_the_same(world):
    foreign = world["captures"][("farm-b", "plot-9")]
    absent = "capture:never-existed-ux-cp02"

    before = [(scope, _alerts(world, scope)) for scope in SCOPES]
    other = world["client"].post("/api/v1/alerts/sync",
                                 json={"capture_ids": [foreign], **FARM_A_PLOT_1},
                                 headers=world["two_scope_headers"])
    missing = world["client"].post("/api/v1/alerts/sync",
                                   json={"capture_ids": [absent], **FARM_A_PLOT_1},
                                   headers=world["two_scope_headers"])
    assert other.status_code == missing.status_code == 200, (other.text, missing.text)

    assert other.json() == missing.json(), (
        "a foreign capture and a nonexistent one must be indistinguishable: "
        f"{other.json()} vs {missing.json()}")
    body = other.json()
    assert body["admitted"] == [] and body["captures_considered"] == 0
    assert [row["reason"] for row in body["skipped"]] == ["CAPTURE_NOT_IN_SELECTED_SCOPE"]
    # the refusal names neither the id it was given nor any scope
    assert "capture_id" not in json.dumps(body["skipped"])
    assert "farm-b" not in json.dumps(body["skipped"])

    # and nothing durable moved
    for scope, rows in before:
        assert _alerts(world, scope) == rows, f"{scope} changed on a masked refusal"


def test_an_in_scope_explicit_capture_still_promotes(world):
    own = world["captures"][("farm-a", "plot-1")]
    response = world["client"].post("/api/v1/alerts/sync",
                                    json={"capture_ids": [own], **FARM_A_PLOT_1},
                                    headers=world["two_scope_headers"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["captures_considered"] == 1
    assert body["admitted"], body
    rows = _alerts(world, FARM_A_PLOT_1, headers=world["two_scope_headers"])
    assert rows and all(row["scope"] == dict(FARM_A_PLOT_1) for row in rows)


def test_a_sibling_plot_is_not_reachable_through_a_farm_wide_capture_list(world):
    """A capture in plot-2 supplied while asking for plot-1 is a foreign id, not a hit."""
    sibling = world["captures"][("farm-a", "plot-2")]
    before = _alerts(world, FARM_A_PLOT_2)
    response = world["client"].post("/api/v1/alerts/sync",
                                    json={"capture_ids": [sibling], **FARM_A_PLOT_1},
                                    headers=world["owner_headers"])
    assert response.status_code == 200, response.text
    assert response.json()["captures_considered"] == 0
    assert _alerts(world, FARM_A_PLOT_2) == before


# --------------------------------------------------------------------------- #
# 3. the handoff version report
# --------------------------------------------------------------------------- #
def test_a_foreign_handoff_version_skip_is_not_reported(world):
    """CP01-B reports unreadable handoff versions by name. Not another farm's, though."""
    store = world["store"]
    moment = _now()
    event = {
        "handoff_version": "g02-p7-handoff/0",
        "event_id": "g02-handoff-future-ux-cp02",
        "dedup_identity": "g02-handoff-future-ux-cp02",
        "kind": "terminal_failure",
        "source": {"job_id": "job-future", "state": "FAILED", "outcome_code": "FUTURE"},
        "authority_scope": {"farm": "farm-b", "plot": "plot-9"},
        "provenance": {"producer": "g02-durable-scheduler"},
        "occurred_at_utc": moment.isoformat().replace("+00:00", "Z"),
        "recorded_at_utc": moment.isoformat().replace("+00:00", "Z"),
    }
    store.record_handoff(event, now=moment)

    foreign = world["client"].post("/api/v1/alerts/sync", json=dict(FARM_A_PLOT_1),
                                   headers=world["two_scope_headers"])
    assert foreign.status_code == 200, foreign.text
    assert foreign.json()["g02"]["skipped"] == [], foreign.json()["g02"]
    assert event["event_id"] not in json.dumps(foreign.json())

    # the same event, asked for by the scope that owns it, is reported by name
    mine = world["client"].post("/api/v1/alerts/sync", json=dict(FARM_B_PLOT_9),
                                headers=world["operator_headers"])
    assert mine.status_code == 200, mine.text
    assert [row["reason"] for row in mine.json()["g02"]["skipped"]] == \
        ["HANDOFF_VERSION_UNSUPPORTED"], mine.json()["g02"]
    assert mine.json()["g02"]["skipped"][0]["event_id"] == event["event_id"]


def test_the_operator_cannot_promote_another_farms_capture_at_all(world):
    foreign = world["captures"][("farm-a", "plot-1")]
    refused = world["client"].post("/api/v1/alerts/sync",
                                   json={"capture_ids": [foreign], **FARM_A_PLOT_1},
                                   headers=world["operator_headers"])
    assert refused.status_code == 403, refused.text
    assert "explicit farm scope is required" not in refused.text
