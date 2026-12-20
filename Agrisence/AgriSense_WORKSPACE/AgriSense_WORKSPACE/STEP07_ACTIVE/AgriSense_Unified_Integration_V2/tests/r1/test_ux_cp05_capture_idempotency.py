"""UX-CP05-C review (finding 4) — upload idempotency across a crop-session change.

The lifecycle already proves, in isolation, that a duplicate delivery is a replay. This control
asks the harder question over the real HTTP boundary: what happens when the *season* changes
between the original delivery and the replay?

Three answers have to hold, and each is a refusal to guess:

* a replay returns the receipt it recorded — same capture, same receipt, same identity, same
  binding — even after the plot's crop session has ended and a different crop was sown;
* a *new* request issued after the change binds the new season, because a binding that never
  moved would be as wrong as one that moved under an existing receipt;
* authorization is the request's own: a caller outside the request's scope cannot replay it, and
  cannot read the capture, before or after the season changes.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PASSWORD = "ux-cp05c-idem-password"
BOOTSTRAP = "ux-cp05c-idem-bootstrap"


def _now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("ux-cp05c-idem")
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
    os.environ["AGRISENSE_TENANT_ID"] = "tenant-ux-cp05c-idem"

    from services.g01 import api_scope

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="idem-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("idem-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)
    authority.enroll_user(owner, username="idem-grower", password=PASSWORD,
                          farm="farm-a", plot="plot-1", role="OPERATOR")
    authority.enroll_user(owner, username="idem-foreign", password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")
    foreign_token = authority.authenticate("idem-foreign", PASSWORD)
    foreign = authority.resolve_session(foreign_token)

    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {owner_token}"}
    for farm, plot in (("farm-a", "plot-1"), ("farm-b", "plot-9")):
        written = client.put(f"/api/v1/g01/farms/{farm}", headers=headers,
                             json={"label": "North field", "timezone_name": "Africa/Cairo"})
        assert written.status_code == 200, written.text
        shelter = "greenhouse" if farm == "farm-a" else "open_field"
        plot_written = client.put(f"/api/v1/g01/farms/{farm}/plots/{plot}", headers=headers,
                                  json={"label": "Plot", "environment": shelter})
        assert plot_written.status_code == 200, plot_written.text

    opened = client.post("/api/v1/g01/crops/sessions", headers=headers,
                         json={"farm": "farm-a", "plot": "plot-1", "crop": "tomato"})
    assert opened.status_code == 200, opened.text
    season = opened.json()

    from services.g02 import camera
    from services.g02.store import SchedulerStore

    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=_now())

    def new_request(key: str) -> dict:
        created = store.enqueue(job_family="camera.capture.request",
                                payload={"scope": {"farm": "farm-a", "plot": "plot-1"}},
                                idempotency_key=key, subject=owner.user_id,
                                authz_session=owner.session_id, mode="automate",
                                farm="farm-a", plot="plot-1", now=_now())
        job = store.job(created["job"]["job_id"])
        claim = store.claim(f"idem-worker-{key}", lease_s=600.0, now=_now())
        assert claim is not None
        return camera.request_capture(store=store, job=job,
                                      scope={"farm": "farm-a", "plot": "plot-1"},
                                      consumer_state=camera.consumer_state(), claim=claim,
                                      now=_now())

    yield {"client": client, "headers": headers, "authority": authority, "store": store,
           "season": season, "new_request": new_request,
           "foreign_headers": {"Authorization": f"Bearer {foreign_token}"},
           "owner": owner, "foreign": foreign}

    from api import g0_lifecycle

    g0_lifecycle._CAMERA.clear()
    g0_lifecycle._ALERTS.clear()
    api_scope.reset_authority()
    for name, value in previous.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def _jpeg():
    from tests.g03._support import jpeg_bytes

    return jpeg_bytes(160, 160)


def _upload(world, request_id: str, data: bytes | None = None, crop: str | None = None):
    payload = {"request_id": request_id, "media_type": "image/jpeg"}
    if crop is not None:
        payload["crop"] = crop
    return world["client"].post("/api/v1/captures", data=payload,
                                files={"file": ("leaf.jpg", data or _jpeg(), "image/jpeg")},
                                headers=world["headers"])


def test_a_replay_after_the_season_changed_returns_the_recorded_receipt(world):
    request = world["new_request"]("idem-camera-1")
    first = _upload(world, request["request_id"])
    assert first.status_code == 200, first.text
    original = first.json()
    assert original["crop_binding"]["crop"] == "tomato"
    assert original["crop_binding"]["crop_session_id"] == world["season"]["crop_session_id"]
    assert original["idempotent"] is False

    # The season ends and a different crop is sown on the same plot.
    closed = world["client"].post(
        f"/api/v1/g01/crops/sessions/{world['season']['crop_session_id']}/close",
        headers=world["headers"])
    assert closed.status_code == 200, closed.text
    opened = world["client"].post("/api/v1/g01/crops/sessions", headers=world["headers"],
                                  json={"farm": "farm-a", "plot": "plot-1", "crop": "cucumber"})
    assert opened.status_code == 200, opened.text

    replay = _upload(world, request["request_id"])
    assert replay.status_code == 200, replay.text
    again = replay.json()
    assert again["idempotent"] is True
    assert again["capture_id"] == original["capture_id"]
    assert again["receipt_id"] == original["receipt_id"]
    assert again["capture_identity"] == original["capture_identity"]
    assert again["image"]["bytes_sha256"] == original["image"]["bytes_sha256"]
    # P0-2's promise: the binding the receipt recorded, not the one this request resolved.
    assert again["crop_binding"]["crop"] == "tomato"
    assert again["crop_binding"]["crop_session_id"] == world["season"]["crop_session_id"]


def test_a_declaration_that_disagrees_with_the_new_season_is_refused_not_replayed(world):
    request = world["new_request"]("idem-camera-2")
    # The plot is now cucumber. Declaring tomato is a disagreement with the record, not a
    # second opinion — and it must not be absorbed into an idempotent replay either.
    refused = _upload(world, request["request_id"], crop="tomato")
    assert refused.status_code in (409, 422), refused.text
    accepted = _upload(world, request["request_id"])
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["crop_binding"]["crop"] == "cucumber"
    assert accepted.json()["idempotent"] is False


def test_a_caller_outside_the_request_scope_cannot_replay_or_read_it(world):
    request = world["new_request"]("idem-camera-3")
    accepted = _upload(world, request["request_id"])
    assert accepted.status_code == 200, accepted.text
    capture_id = accepted.json()["capture_id"]

    foreign_replay = world["client"].post(
        "/api/v1/captures",
        data={"request_id": request["request_id"], "media_type": "image/jpeg"},
        files={"file": ("leaf.jpg", _jpeg(), "image/jpeg")},
        headers=world["foreign_headers"])
    assert foreign_replay.status_code == 404, foreign_replay.text
    unknown_replay = world["client"].post(
        "/api/v1/captures",
        data={"request_id": "cam-not-a-request", "media_type": "image/jpeg"},
        files={"file": ("leaf.jpg", _jpeg(), "image/jpeg")},
        headers=world["foreign_headers"])
    # The foreign caller cannot tell a request that exists from one that does not.
    assert unknown_replay.status_code == foreign_replay.status_code
    assert unknown_replay.json().get("detail") == foreign_replay.json().get("detail")

    assert world["client"].get(f"/api/v1/captures/{capture_id}",
                               headers=world["foreign_headers"]).status_code == 404
    assert world["client"].get(f"/api/v1/captures/{capture_id}",
                               headers=world["headers"]).status_code == 200
