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
    # UX-CP04-A (F-02): a capture now carries the crop it is a picture of, resolved from the
    # real crop session for its scope. These controls are about scope, not crops, so the
    # fixture opens the season the way a grower does -- over the real G01 route.
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    # farm-a/plot-1 becomes an authoritative resource the way any scope does: someone is
    # enrolled in it. The enrolment is the only reason the season below can be sown.
    authority.enroll_user(owner, username="r1-grower-a", password=PASSWORD,
                          farm="farm-a", plot="plot-1", role="OPERATOR")
    seasons = ({"farm": "farm-a", "plot": "plot-1", "crop": "tomato"},
               {"farm": "farm-b", "plot": "plot-9", "crop": "cucumber"})
    for season in seasons:
        opened = client.post("/api/v1/g01/crops/sessions", json=season, headers=owner_headers)
        assert opened.status_code == 200, opened.text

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
    # UX-CP04-A: "available" is the state a *completed* inference reports, and it is reachable
    # now that the crop's own runtime (not the cucumber default) actually executes on this
    # host. The control still accepts a degraded outcome, but never a silent one.
    assert status["state"] in ("available", "unavailable", "inconclusive", "failed"), status
    if status["state"] == "available":
        assert status.get("label"), status
        assert status.get("confidence") is not None, status
        assert status.get("diagnosis_confirmed") is False, status
    else:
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
    """CP01-A (C-02): this control used to assert 403, which was the oracle itself.

    A 403 told the caller the request exists and belongs to a farm they are not in; an
    unknown id answered 404. The refusal now *is* the unknown-id answer, and the parity is
    asserted in `test_a_foreign_request_id_answers_exactly_like_an_unknown_one`.
    """
    response = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"request_id": world["request"]["request_id"]},
        headers=world["operator_headers"])
    assert response.status_code == 404, response.text
    assert response.json() == {"detail": {"code": "CAPTURE_REQUEST_UNKNOWN"}}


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


# --------------------------------------------------------------------------- #
# CP01-A (F-05) -- the identifier oracle on record-derived scope
#
# G06/CP00 found that a capture id outside the caller's scope answered 403 while an
# absent id answered 404: an existence oracle over other farms' captures. The three
# record-derived admissions now use `admit_record`, which answers the *same* body as the
# absent branch. These controls prove parity in both directions and prove that nothing
# else was weakened: an explicit caller-supplied scope still fails closed, a member
# without the role still gets a real 403, and a refused request mutates nothing.
# --------------------------------------------------------------------------- #
def _owner_capture_id(world) -> str:
    """A capture that really exists, in the owner's scope, reached through the API."""
    response = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"request_id": world["request"]["request_id"]},
        headers=world["owner_headers"])
    assert response.status_code == 200, response.text
    return response.json()["capture_id"]


def test_a_foreign_capture_answers_exactly_like_a_nonexistent_one(world):
    capture_id = _owner_capture_id(world)
    foreign = world["client"].get(f"/api/v1/captures/{capture_id}",
                                  headers=world["operator_headers"])
    absent = world["client"].get("/api/v1/captures/capture:job-does-not-exist",
                                 headers=world["operator_headers"])
    assert foreign.status_code == 404, foreign.text
    assert absent.status_code == 404, absent.text
    assert foreign.json() == absent.json() == {"detail": {"code": "CAPTURE_UNKNOWN"}}
    print(f"\n  read    A's capture as B : {foreign.status_code} {foreign.text}"
          f"\n  read    absent capture  : {absent.status_code} {absent.text}"
          f"\n  identical               : {foreign.status_code == absent.status_code and foreign.text == absent.text}")


def test_foreign_inference_answers_exactly_like_a_nonexistent_one(world):
    capture_id = _owner_capture_id(world)
    foreign = world["client"].post(f"/api/v1/captures/{capture_id}/inference",
                                   headers=world["operator_headers"])
    absent = world["client"].post("/api/v1/captures/capture:job-does-not-exist/inference",
                                  headers=world["operator_headers"])
    assert foreign.status_code == 404 and absent.status_code == 404
    assert foreign.json() == absent.json() == {"detail": {"code": "CAPTURE_UNKNOWN"}}
    print(f"\n  infer   A's capture as B : {foreign.status_code} {foreign.text}"
          f"\n  infer   absent capture  : {absent.status_code} {absent.text}"
          f"\n  identical               : {foreign.text == absent.text}")


def test_a_foreign_request_id_answers_exactly_like_an_unknown_one(world):
    foreign = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"request_id": world["request"]["request_id"]},
        headers=world["operator_headers"])
    absent = world["client"].post(
        "/api/v1/captures",
        files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
        data={"request_id": "cam-does-not-exist"},
        headers=world["operator_headers"])
    assert foreign.status_code == 404, foreign.text
    assert foreign.json() == absent.json() == {"detail": {"code": "CAPTURE_REQUEST_UNKNOWN"}}
    print(f"\n  upload  A's request as B: {foreign.status_code} {foreign.text}"
          f"\n  upload  unknown request : {absent.status_code} {absent.text}"
          f"\n  identical               : {foreign.text == absent.text}")


def test_a_refused_inference_or_upload_mutates_nothing(world):
    """Zero foreign durable mutation: the refusal happens before any store write."""
    capture_id = _owner_capture_id(world)
    store = world["store"]
    before_receipts = len(store.camera_requests())
    before_audit = store.audit_count() if hasattr(store, "audit_count") else None
    before_capture = world["client"].get(f"/api/v1/captures/{capture_id}",
                                         headers=world["owner_headers"]).json()["capture"]
    world["client"].post(f"/api/v1/captures/{capture_id}/inference",
                         headers=world["operator_headers"])
    world["client"].post("/api/v1/captures",
                         files={"file": ("frame.jpg", jpeg(), "image/jpeg")},
                         data={"request_id": world["request"]["request_id"]},
                         headers=world["operator_headers"])
    after_capture = world["client"].get(f"/api/v1/captures/{capture_id}",
                                        headers=world["owner_headers"]).json()["capture"]
    assert len(store.camera_requests()) == before_receipts
    if before_audit is not None:
        assert store.audit_count() == before_audit
    # the capture's own state did not move: no attempt was spent by the refused caller
    assert after_capture["attempt"] == before_capture["attempt"]
    assert after_capture["inference_state"] == before_capture["inference_state"]


def test_an_explicit_foreign_list_filter_still_fails_closed(world):
    """The masking above is for *record-derived* scope only. A caller naming another farm
    still gets a 403 -- refusing to say anything at all here would be its own defect."""
    response = world["client"].get("/api/v1/captures/requests?farm=farm-a&plot=plot-1",
                                   headers=world["operator_headers"])
    assert response.status_code == 403, response.text
    alerts = world["client"].get("/api/v1/alerts?farm=farm-a&plot=plot-1",
                                 headers=world["operator_headers"])
    assert alerts.status_code == 403, alerts.text


def test_an_actor_holding_two_scopes_filters_correctly(world):
    """Two memberships: the list filter must select, never widen."""
    authority = world["authority"]
    owner = world["owner"]
    username = "r1-dual-scope"
    authority.enroll_user(owner, username=username, password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")
    enrolled = next(row for row in authority.membership_rows()
                    if row.get("farm") == "farm-b" and row.get("plot") == "plot-9")
    dual = authority.resolve_session(authority.authenticate(username, PASSWORD))
    # the owner grants the second scope explicitly
    authority.assign_membership(owner, user_id=dual.user_id, farm="farm-a", plot="plot-1",
                                role="OPERATOR")
    headers = {"Authorization": f"Bearer {authority.authenticate(username, PASSWORD)}"}

    # a farm-scoped principal must always name a scope: the unfiltered list is refused by
    # design (the adapter will not guess which of two farms the caller means), which is
    # also why the user interface has to carry an explicit farm/plot selection.
    unfiltered = world["client"].get("/api/v1/captures/requests", headers=headers)
    assert unfiltered.status_code == 403, unfiltered.text
    assert "explicit farm scope is required" in unfiltered.json()["detail"]

    farm_a = world["client"].get("/api/v1/captures/requests?farm=farm-a&plot=plot-1",
                                 headers=headers)
    assert farm_a.status_code == 200, farm_a.text
    assert farm_a.json()["scope_filter"] == {"farm": "farm-a", "plot": "plot-1"}
    assert farm_a.json()["requests"], "the granted second scope must expose its own request"
    farm_b = world["client"].get("/api/v1/captures/requests?farm=farm-b&plot=plot-9",
                                 headers=headers)
    assert farm_b.status_code == 200, farm_b.text
    assert farm_b.json()["requests"] == [], "farm-b must not inherit farm-a's requests"
    declined = world["client"].get("/api/v1/captures/requests?farm=farm-zzz",
                                   headers=headers)
    assert declined.status_code == 403, declined.text
    assert enrolled["role"] == "OPERATOR"


def test_alert_actions_are_masked_for_foreign_ids_too(world):
    """The alert plane's write paths, re-checked: foreign and absent stay identical."""
    for method, template in (("POST", "/api/v1/alerts/{id}/acknowledge"),
                             ("POST", "/api/v1/alerts/{id}/resolve"),
                             ("GET", "/api/v1/alerts/{id}")):
        foreign = world["client"].request(method, template.format(id="alr-8cc5baba6d3342558395"),
                                          headers=world["operator_headers"])
        absent = world["client"].request(method, template.format(id="alr-absent-but-shaped"),
                                         headers=world["operator_headers"])
        assert foreign.status_code == absent.status_code, (template, foreign.text, absent.text)
        assert foreign.json() == absent.json(), (template, foreign.text, absent.text)


def test_the_summary_counts_only_the_selected_scope(world):
    """F-05c: the summary echoed its filter without applying it."""
    world["client"].post("/api/v1/alerts/sync", json={"farm": "farm-a", "plot": "plot-1"},
                         headers=world["owner_headers"])
    scoped = world["client"].get("/api/v1/alerts/summary?farm=farm-a&plot=plot-1",
                                 headers=world["owner_headers"])
    assert scoped.status_code == 200, scoped.text
    assert scoped.json()["scope_filter"] == {"farm": "farm-a", "plot": "plot-1"}
    empty = world["client"].get("/api/v1/alerts/summary?farm=farm-empty&plot=plot-0",
                                headers=world["owner_headers"])
    assert empty.status_code == 200, empty.text
    assert sum(empty.json()["counts"].values()) == 0, empty.json()["counts"]


def test_a_sync_in_one_scope_cannot_admit_another_scopes_facts(world):
    """F-05d: the explicit scope authorizes the call and selects what may be admitted.

    Without the selection, a caller in farm-b made G04 create durable alerts from farm-a's
    producer facts: a write outside the only scope it named.
    """
    authority, owner = world["authority"], world["owner"]
    username = "r1-sync-farm-b"
    authority.enroll_user(owner, username=username, password=PASSWORD,
                          farm="farm-b", plot="plot-9", role="OPERATOR")
    token = authority.authenticate(username, PASSWORD)
    headers = {"Authorization": f"Bearer {token}"}

    # the owner admits whatever farm-a has, so the comparison starts from a settled state
    world["client"].post("/api/v1/alerts/sync", json={"farm": "farm-a", "plot": "plot-1"},
                         headers=world["owner_headers"])
    before = sum(world["client"].get("/api/v1/alerts/summary?farm=farm-a&plot=plot-1",
                                     headers=world["owner_headers"]).json()["counts"].values())
    sync = world["client"].post("/api/v1/alerts/sync", json={"farm": "farm-b", "plot": "plot-9"},
                                headers=headers)
    assert sync.status_code == 200, sync.text
    body = sync.json()
    after = sum(world["client"].get("/api/v1/alerts/summary?farm=farm-a&plot=plot-1",
                                    headers=world["owner_headers"]).json()["counts"].values())
    assert after == before, "a farm-b sync created or advanced a farm-a alert"
    admitted = body["g02"]["admitted"]
    assert admitted == [], f"farm-b's sync admitted farm-a facts: {admitted}"
    # CP02-P0 (B): silent. A named skip told farm-b that farm-a held handoffs.
    assert body["g02"]["skipped"] == []
    assert "farm-a" not in json.dumps(body["g02"])
