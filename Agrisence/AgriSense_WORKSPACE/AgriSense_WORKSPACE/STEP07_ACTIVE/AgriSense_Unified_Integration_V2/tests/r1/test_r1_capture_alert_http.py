"""GC-M4-B05-S01-R1 (R1.3) — the capture and alert adapters, over real authority and real stores.

Every control here runs against the actual FastAPI application, a real G01 authority (real
login, real sessions), a real installed scheduler store and the real G03/G04 stores. There is
no injected principal, no stubbed lifecycle and no fixture standing in for durability.

What is asserted, in the order the operator meets it:

* nothing is reachable without a session;
* a pending capture request is visible only in the caller's own scope, and its *binding* is
  never handed to the browser;
* an upload produces a durable receipt and a registered inference job, and the inference
  route reports whatever the approved runtime actually did — including "unavailable";
* an alert can be read, acknowledged and resolved through HTTP, with version fencing;
* a record outside the caller's scope answers exactly like a record that does not exist.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PASSWORD = "m4b05-r1-owner-password"
BOOTSTRAP = "m4b05-r1-bootstrap-token-01"

CAPTURE_ROUTES = [
    ("GET", "/api/v1/captures/requests", None),
    ("GET", "/api/v1/captures/capture:absent", None),
    ("POST", "/api/v1/captures", None),
    ("POST", "/api/v1/captures/capture:absent/inference", None),
    ("GET", "/api/v1/alerts", None),
    ("GET", "/api/v1/alerts/summary", None),
    ("GET", "/api/v1/alerts/alr-absent", None),
    ("POST", "/api/v1/alerts/sync", {}),
    ("POST", "/api/v1/alerts/alr-absent/acknowledge", {}),
    ("POST", "/api/v1/alerts/alr-absent/resolve", {}),
    ("GET", "/api/v1/notifications", None),
]


def _now():
    return datetime.now(timezone.utc)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("m4b05-r1")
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
    os.environ["AGRISENSE_TENANT_ID"] = "tenant-r1"

    from services.g01 import api_scope

    api_scope.reset_authority()
    authority = api_scope.authority()
    if not authority.membership_rows():
        authority.bootstrap_owner(username="r1-owner", password=PASSWORD,
                                  authority_token=BOOTSTRAP)
    owner_token = authority.authenticate("r1-owner", PASSWORD)
    owner = authority.resolve_session(owner_token)
    # a farm-scoped operator: its own membership is the only scope it may act in
    authority.enroll_user(owner, username="r1-operator", password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")
    operator_token = authority.authenticate("r1-operator", PASSWORD)
    operator = authority.resolve_session(operator_token)

    from services.g02 import camera
    from services.g02.store import SchedulerStore

    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=_now())

    # the accepted handoff, composed exactly as the qualified suites compose it: one real
    # job under the owner's real grant, one real claim, one durable pending request
    created = store.enqueue(job_family="camera.capture.request",
                            payload={"scope": {"farm": "farm-a", "plot": "plot-1"}},
                            idempotency_key="r1-camera-1", subject=owner.user_id,
                            authz_session=owner.session_id, mode="automate",
                            farm="farm-a", plot="plot-1", now=_now())
    job = store.job(created["job"]["job_id"])
    claim = store.claim("r1-test-worker", lease_s=600.0, now=_now())
    assert claim is not None
    record = camera.request_capture(store=store, job=job,
                                    scope={"farm": "farm-a", "plot": "plot-1"},
                                    consumer_state=camera.consumer_state(), claim=claim,
                                    now=_now())

    from fastapi.testclient import TestClient

    from api.app import app

    client = TestClient(app)
    yield {
        "client": client, "authority": authority, "store": store,
        "allocation": str(allocation), "owner": owner, "operator": operator,
        "request": record,
        "owner_headers": {"Authorization": f"Bearer {owner_token}"},
        "operator_headers": {"Authorization": f"Bearer {operator_token}"},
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


def jpeg(width: int = 160, height: int = 160) -> bytes:
    sys.path.insert(0, ROOT)
    from tests.g03._support import jpeg_bytes

    return jpeg_bytes(width, height)


# --------------------------------------------------------------------------- #
# authentication and scope
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("method,template,body", CAPTURE_ROUTES)
def test_no_capture_or_alert_route_is_reachable_without_a_session(world, method, template, body):
    response = world["client"].request(method, template, json=body)
    assert response.status_code in (401, 403), (method, template, response.status_code)


def test_capture_requests_are_visible_only_in_the_callers_scope(world):
    owner = world["client"].get("/api/v1/captures/requests", headers=world["owner_headers"])
    assert owner.status_code == 200, owner.text
    mine = owner.json()
    assert mine["contract"] == "g0-capture-http/1"
    assert [row["request_id"] for row in mine["requests"]] == [world["request"]["request_id"]]
    # the binding is the server's own; a browser never receives it
    assert "capture_binding" not in json.dumps(mine)
    assert mine["physical_capture_claimed"] is False

    # a farm-scoped principal must name its own scope; there is no implicit default
    unscoped = world["client"].get("/api/v1/captures/requests", headers=world["operator_headers"])
    assert unscoped.status_code == 403
    assert "explicit farm scope is required" in unscoped.text

    own = world["client"].get("/api/v1/captures/requests?farm=farm-b&plot=plot-9",
                              headers=world["operator_headers"])
    assert own.status_code == 200, own.text
    assert own.json()["requests"] == []

    scoped = world["client"].get("/api/v1/captures/requests?farm=farm-a&plot=plot-1",
                                 headers=world["operator_headers"])
    assert scoped.status_code == 403, "a non-member may not even ask for another farm's scope"


# --------------------------------------------------------------------------- #
# upload → receipt → inference → status
# --------------------------------------------------------------------------- #
def test_upload_produces_a_durable_receipt_and_a_registered_job(world):
    request_id = world["request"]["request_id"]
    response = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"request_id": request_id, "media_type": "image/jpeg"},
        headers=world["owner_headers"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["capture_id"] and body["receipt_id"] and body["job_id"]
    assert body["evidence_tier"] == "DURABLE_UPLOAD_RECEIPT"
    assert body["physical_capture_claimed"] is False
    assert body["image"]["byte_length"] > 0 and len(body["image"]["bytes_sha256"]) == 64
    world["capture_id"] = body["capture_id"]
    world["inference_job"] = body["job_id"]

    status = world["client"].get(f"/api/v1/captures/{body['capture_id']}",
                                 headers=world["owner_headers"])
    assert status.status_code == 200, status.text
    assert status.json()["capture"]["receipt_id"] == body["receipt_id"]
    assert status.json()["receipt_scope"] == {"farm": "farm-a", "plot": "plot-1"}


def test_inference_reports_what_the_runtime_actually_did(world):
    response = world["client"].post(f"/api/v1/captures/{world['capture_id']}/inference",
                                    headers=world["owner_headers"])
    assert response.status_code == 200, response.text
    body = response.json()
    outcome = body["outcome"]
    assert outcome["state"], body
    status = body["status"]
    assert status["state"] in ("completed", "unavailable", "inconclusive", "failed"), status
    if status["state"] != "completed":
        # a degraded capture must say why, and must never carry an invented label
        assert status.get("label") is None
        assert status.get("reason"), status
    world["stage"] = status["state"]


def test_capture_status_of_an_unknown_capture_is_404(world):
    response = world["client"].get("/api/v1/captures/capture:absent",
                                   headers=world["owner_headers"])
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "CAPTURE_UNKNOWN"


def test_the_operator_cannot_upload_against_another_farms_request(world):
    response = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"request_id": world["request"]["request_id"]},
        headers=world["operator_headers"])
    assert response.status_code == 403, response.text


def test_an_unknown_request_id_is_refused(world):
    response = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"request_id": "cam-does-not-exist"},
        headers=world["owner_headers"])
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "CAPTURE_REQUEST_UNKNOWN"


def test_a_non_image_upload_is_refused_by_g03_not_by_the_adapter(world):
    """The refusal must be G03's own; an adapter that "validates images" would be a second
    opinion about a domain rule the qualified service already owns."""
    store = world["store"]
    from services.g02 import camera

    created = store.enqueue(job_family="camera.capture.request",
                            payload={"scope": {"farm": "farm-a", "plot": "plot-1"}},
                            idempotency_key="r1-camera-2", subject=world["owner"].user_id,
                            authz_session=world["owner"].session_id, mode="automate",
                            farm="farm-a", plot="plot-1", now=_now())
    job = store.job(created["job"]["job_id"])
    claim = store.claim("r1-test-worker-2", lease_s=600.0, now=_now())
    record = camera.request_capture(store=store, job=job,
                                    scope={"farm": "farm-a", "plot": "plot-1"},
                                    consumer_state=camera.consumer_state(), claim=claim,
                                    now=_now())
    response = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.jpg", b"this is not a jpeg", "image/jpeg")},
        data={"request_id": record["request_id"]},
        headers=world["owner_headers"])
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"]


def test_a_media_type_outside_the_admitted_set_is_415(world):
    response = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.gif", b"GIF89a", "image/gif")},
        data={"request_id": world["request"]["request_id"], "media_type": "image/gif"},
        headers=world["owner_headers"])
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "CAPTURE_MEDIA_TYPE_REFUSED"


# --------------------------------------------------------------------------- #
# alerts: read, acknowledge, resolve, notify
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def alert_id(world):
    """One real G04 alert, admitted through the HTTP route from the durable capture.

    G04 only derives an alert from a capture that *degraded* (`inference_degraded`); a
    completed prediction is not an alert. On a host where the approved runtime executes,
    that is the correct outcome and there is nothing to acknowledge -- the control says so
    instead of inventing a fact.
    """
    capture_id = world.get("capture_id")
    if not capture_id:
        pytest.skip("no capture was uploaded in this run")
    response = world["client"].post("/api/v1/alerts/sync", json={"capture_ids": [capture_id]},
                                    headers=world["owner_headers"])
    assert response.status_code == 200, response.text
    admitted = response.json()["admitted"]
    if not admitted:
        pytest.skip(f"capture stage {world.get('stage')!r} derives no alert; "
                    "the approved runtime executed, or the evidence was not degraded")
    return admitted[0]["alert_id"]


def test_alerts_are_readable_in_scope_and_refused_outside_it(world, alert_id):
    owner = world["client"].get("/api/v1/alerts", headers=world["owner_headers"])
    assert owner.status_code == 200, owner.text
    rows = owner.json()["alerts"]
    assert any(row["alert_id"] == alert_id for row in rows)
    assert owner.json()["delivery"] == "disabled"

    single = world["client"].get(f"/api/v1/alerts/{alert_id}", headers=world["owner_headers"])
    assert single.status_code == 200
    assert single.json()["alert"]["scope"] == {"farm": "farm-a", "plot": "plot-1"}

    foreign = world["client"].get(f"/api/v1/alerts/{alert_id}", headers=world["operator_headers"])
    assert foreign.status_code == 404
    assert foreign.json()["detail"]["code"] == "ALERT_UNKNOWN"
    listing = world["client"].get("/api/v1/alerts?farm=farm-b&plot=plot-9",
                                  headers=world["operator_headers"])
    assert listing.status_code == 200
    assert all(row["scope"]["farm"] != "farm-a" for row in listing.json()["alerts"])


def test_summary_reports_an_audit_chain_head(world, alert_id):
    response = world["client"].get("/api/v1/alerts/summary", headers=world["owner_headers"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["contract"] == "g0-alert-http/1"
    assert sum(body["counts"].values()) >= 1
    assert body["audit"]["entries"] >= 1
    head = body["audit"].get("head")
    assert isinstance(head, str) and len(head) >= 16


def test_acknowledge_is_a_fenced_durable_transition(world, alert_id):
    ack = world["client"].post(f"/api/v1/alerts/{alert_id}/acknowledge", json={},
                               headers=world["owner_headers"])
    assert ack.status_code == 200, ack.text
    assert ack.json()["alert"]["state"] == "ACKNOWLEDGED"
    assert ack.json()["alert"]["acked_by"] == world["owner"].user_id
    version = ack.json()["alert"]["state_version"]

    # a writer that did not observe the current version is refused, not merged
    stale = world["client"].post(f"/api/v1/alerts/{alert_id}/acknowledge",
                                 json={"expected_version": version - 1},
                                 headers=world["owner_headers"])
    assert stale.status_code == 409, stale.text
    assert stale.json()["detail"]["code"] == "STATE_CONFLICT"

    # ... and an already-acknowledged alert is not "re-acknowledged" silently
    again = world["client"].post(f"/api/v1/alerts/{alert_id}/acknowledge",
                                 json={"expected_version": version},
                                 headers=world["owner_headers"])
    assert again.status_code == 409, again.text
    assert again.json()["detail"]["code"] == "ALERT_NOT_OPEN"
    assert world["client"].get(f"/api/v1/alerts/{alert_id}",
                               headers=world["owner_headers"]).json()["alert"]["state"] \
        == "ACKNOWLEDGED"


def test_resolution_without_durable_recovery_evidence_is_refused(world, alert_id):
    """The studio cannot resolve an alert by asserting that it is resolved.

    G04 takes its resolution evidence from the producer's own durable recovery record. This
    alert's producer recorded no recovery, so the answer is a refusal -- and that refusal is
    the control: an operator action alone never closes an incident here.
    """
    response = world["client"].post(f"/api/v1/alerts/{alert_id}/resolve", json={},
                                    headers=world["owner_headers"])
    assert response.status_code in (409, 422), response.text
    detail = response.json()["detail"]
    assert detail["boundary"] == "g04-resolve"
    assert detail["code"] in ("EVIDENCE_NOT_DURABLE", "RECOVERY_STALE", "PRODUCER_UNVERIFIED",
                             "NO_RECOVERY_EVENT")
    assert world["client"].get(f"/api/v1/alerts/{alert_id}",
                               headers=world["owner_headers"]).json()["alert"]["state"] \
        == "ACKNOWLEDGED", "a refused resolution must not change the state"

    # free-text "evidence" is refused outright rather than accepted and dropped
    note = world["client"].post(f"/api/v1/alerts/{alert_id}/resolve",
                                json={"note": "trust me"}, headers=world["owner_headers"])
    assert note.status_code == 422


def test_a_non_member_cannot_acknowledge_at_all(world, alert_id):
    response = world["client"].post(f"/api/v1/alerts/{alert_id}/acknowledge", json={},
                                    headers=world["operator_headers"])
    assert response.status_code == 404
    assert world["client"].get("/api/v1/alerts", headers=world["owner_headers"]).status_code == 200


def test_sync_answers_in_contract_form(world):
    response = world["client"].post("/api/v1/alerts/sync", json={},
                                    headers=world["owner_headers"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["contract"] == "g0-alert-http/1"
    assert isinstance(body["admitted"], list) and isinstance(body["skipped"], list)
    assert body["delivery"] == "disabled"
    assert body["captures_considered"] >= 1


def test_notifications_are_administrative_state_only(world):
    owner = world["client"].get("/api/v1/notifications", headers=world["owner_headers"])
    assert owner.status_code == 200, owner.text
    assert owner.json()["delivery"] == "disabled"
    assert owner.json()["notifications"] == []
    operator = world["client"].get("/api/v1/notifications", headers=world["operator_headers"])
    assert operator.status_code == 403


# --------------------------------------------------------------------------- #
# the durable worker is not the API's job
# --------------------------------------------------------------------------- #
def test_the_durable_worker_alone_creates_the_pending_request(world):
    """A second capture request appears with no HTTP call: enqueue, then one worker process.

    This is the R1.2 boundary in executable form -- durable execution is the worker's, and
    the studio can only read what it produced.
    """
    store = world["store"]
    before = {row["request_id"] for row in store.camera_requests()}
    created = store.enqueue(job_family="camera.capture.request",
                            payload={"scope": {"farm": "farm-a", "plot": "plot-1"}},
                            idempotency_key="r1-camera-worker", subject=world["owner"].user_id,
                            authz_session=world["owner"].session_id, mode="automate",
                            farm="farm-a", plot="plot-1",
                            available_at=_now(), now=_now())
    assert created["job"]["state"] in ("pending", "retry_wait")

    completed = subprocess.run(
        [sys.executable, "-m", "services.g02", "--root", world["allocation"],
         "--environment", "broker", "--once"],
        cwd=ROOT, capture_output=True, text=True, timeout=180)
    assert completed.returncode == 0, completed.stderr
    summary = json.loads(completed.stdout.strip().splitlines()[-1])["G02_CYCLE"]
    # the camera family has no physical consumer on this host, so the *job* is honestly
    # reported as blocked; the durable request is still written, which is the point
    assert summary["claimed"] == 1, summary
    assert summary["completed"] + summary["failed"] + summary["blocked"] == 1, summary
    if summary["blocked"]:
        assert summary["jobs"][0]["code"] == "CAMERA_CONSUMER_UNAVAILABLE", summary

    after = {row["request_id"] for row in store.camera_requests()}
    assert after - before, "the worker cycle did not produce a durable capture request"
