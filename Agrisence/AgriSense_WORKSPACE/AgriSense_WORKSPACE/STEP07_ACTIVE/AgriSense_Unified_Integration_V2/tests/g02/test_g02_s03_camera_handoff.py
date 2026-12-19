"""GC-G02 S03 / CP05 — P6 camera interface conformance and the P7 producer handoff.

Central's S02 findings, each with the control that fails if it regresses:

* readiness was "a module name imports" — ``json`` made the scheduler claim a camera
  consumer -> ``test_an_importable_module_is_refused_by_name_not_promoted``;
* the request identity was random per call, so the same occurrence could mint several
  requests -> ``test_the_request_identity_is_stable_and_creation_is_one_time``;
* the binding was not the one the pinned interface declares -> 
  ``test_the_request_carries_the_pinned_capture_binding``;
* pending requests were indistinguishable from produced captures ->
  ``test_a_pending_request_is_not_an_effect_and_fabricates_nothing``;
* terminal/uncertain outcomes never reached a consumer boundary ->
  ``test_a_blocked_outcome_is_offered_exactly_once`` and the rest of the P7 group;
* ``g02_audit`` ids were random, so a re-emitted handoff duplicated ->
  ``test_re_emission_is_deduplicated_by_identity``.

The P6 interface is consulted **read-only from the pinned Git object** (``P6_PIN``); the P7
lane is never merged and no notification is ever delivered here.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from services.g02 import camera, camera_contract, handoff, handlers
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests.g02 import _support


def _now():
    return datetime.now(timezone.utc)


@pytest.fixture()
def world(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=_now())
    auth = _support.provision_authority(str(allocation))
    store.grant = auth["grant"]
    store.auth = auth
    return {"store": store, "allocation": str(allocation), "auth": auth}


def _worker(world, *, worker_id="cp05-worker", families=None, **kwargs):
    store = world["store"]
    return Worker(WorkerConfig(root=store.root, environment="broker", worker_id=worker_id,
                               families=families or ()),
                  store=store, clock=_now,
                  authority=_support.operational_authority(
                      world["allocation"], binding_reader=lambda node: None),
                  binding_reader=lambda node: None,
                  sensor_reader=_support.sensor_reader(now=_now()), **kwargs)


def _camera_job(world, *, key="cam-cp05", farm="farm-a", plot="plot-1", payload=None):
    store = world["store"]
    created = store.enqueue(job_family="camera.capture.request",
                            payload=payload or {"scope": {"farm": farm, "plot": plot}},
                            idempotency_key=key, **store.grant, farm=farm, plot=plot,
                            now=_now())
    return store.job(created["job"]["job_id"])


# --------------------------------------------------------------------------- #
# P6: the consumer exists or it does not. Import-ability was never evidence.
# --------------------------------------------------------------------------- #
def test_the_pinned_interface_verifies_and_reports_its_own_maturity():
    interface = camera_contract.resolve()
    assert interface["pin"] == camera_contract.P6_PIN
    assert interface["interface"] == camera_contract.INTERFACE_ID == "IF-G02-01"
    assert tuple(interface["fields"]) == camera_contract.CAPTURE_BINDING_FIELDS
    # P6 published these as proposed; the scheduler may not upgrade that on P6's behalf
    assert interface["status"] == "PROPOSED_NONDEPLOYABLE"


def test_an_importable_module_is_refused_by_name_not_promoted(monkeypatch):
    monkeypatch.setenv(camera_contract.CONSUMER_ENV, "json")
    report = camera_contract.consumer_state()
    assert report["state"] == camera_contract.UNAVAILABLE
    assert report["declared_module"] == "json"
    assert report["module_refused"] == "CONSUMER_MODULE_REFUSED"
    assert report["contract"]["verified"] is True      # the interface is not the problem
    assert report["g03_started"] is False
    assert camera.consumer_state() == "UNAVAILABLE"


def test_an_unverifiable_pin_is_reported_as_unverifiable_never_assumed(monkeypatch,
                                                                      tmp_path):
    empty = tmp_path / "not-a-repo"
    empty.mkdir()
    monkeypatch.setattr(camera_contract, "P6_PIN",
                        "0" * 40)
    with pytest.raises(camera_contract.ContractUnavailable) as excinfo:
        camera_contract.resolve(repo=str(empty))
    assert excinfo.value.code in ("P6_PIN_UNREADABLE", "P6_PIN_NOT_A_COMMIT")
    report = camera_contract.consumer_state()
    assert report["state"] == camera_contract.UNAVAILABLE
    assert report["contract"]["verified"] is False
    assert report["contract"]["code"]


def test_the_request_carries_the_pinned_capture_binding(world):
    job = _camera_job(world)
    claim = world["store"].claim("cam-worker", lease_s=30.0, now=_now())
    record = camera.request_capture(store=world["store"], job=job,
                                    scope={"farm": "farm-a", "plot": "plot-1"},
                                    consumer_state="UNAVAILABLE", claim=claim, now=_now())
    binding = record["detail"]["capture_binding"]
    assert set(binding) == set(camera_contract.CAPTURE_BINDING_FIELDS)
    # absolute expiry, from the lease — never a relative "some seconds from now"
    assert binding["expires_at"] == claim["lease_expires_at_utc"]
    assert binding["capture_id"] == f"capture:{job['job_id']}"
    assert binding["job_id"] == job["job_id"]
    # the two identities are distinct: one capture, a separate inference request
    assert record["capture_identity"] != record["inference_identity"]
    assert record["detail"]["contract_version"] == camera_contract.CONTRACT_VERSION


def test_the_request_scope_comes_from_the_job_not_the_payload(world):
    job = _camera_job(world, farm="farm-a", plot="plot-1",
                      payload={"scope": {"farm": "farm-b", "plot": "plot-9"}})
    claim = world["store"].claim("cam-worker", lease_s=30.0, now=_now())
    record = camera.request_capture(store=world["store"], job=job,
                                    scope={"farm": "farm-b", "plot": "plot-9"},
                                    consumer_state="UNAVAILABLE", claim=claim, now=_now())
    assert (record["farm"], record["plot"]) == ("farm-a", "plot-1")


def test_the_request_identity_is_stable_and_creation_is_one_time(world):
    store = world["store"]
    job = _camera_job(world)
    first = camera.request_identity(job)
    assert first == camera.request_identity(store.job(job["job_id"]))
    claim = store.claim("cam-worker", lease_s=30.0, now=_now())
    once = camera.request_capture(store=store, job=job, scope={}, claim=claim,
                                  consumer_state="UNAVAILABLE", now=_now())
    twice = camera.request_capture(store=store, job=job, scope={}, claim=claim,
                                   consumer_state="IS INSTALLED-ish", now=_now())
    assert once["request_id"] == twice["request_id"] == first
    assert len(store.camera_requests()) == 1
    # the second call read the row that exists; it did not rewrite its state
    assert twice["state"] == "pending_consumer"
    assert twice["consumer_state"] == "UNAVAILABLE"


def test_a_pending_request_is_not_an_effect_and_fabricates_nothing(world):
    store = world["store"]
    _camera_job(world, key="cam-pending")
    summary = _worker(world, worker_id="cam-worker").run_once()
    assert summary["blocked"] == 1 and summary["completed"] == 0
    request = store.camera_requests()[0]
    assert request["state"] == "pending_consumer"
    assert request["detail"]["image_state"] == "NONE"
    assert request["detail"]["inference_state"] == "NONE"
    assert request["detail"]["delivery"] == "NOT_AUTHORIZED"
    assert store.receipt_for("cam-pending") is None
    assert store.jobs()[0]["effect_state"] in ("NO_EFFECT", None)


def test_an_expired_capture_cannot_be_issued(world):
    """IF-G02-01: expired capture rejects. At the producer boundary that means: no request.

    The request is created under the job's *live* claim, so a claim whose lease has already
    expired cannot mint one — the same fenced write that refuses a stale worker refuses an
    expired capture.
    """
    store = world["store"]
    job = _camera_job(world, key="cam-expired")
    claim = store.claim("cam-worker", lease_s=0.5, now=_now())
    expired_at = _now() + timedelta(seconds=5)
    with pytest.raises(Exception) as excinfo:
        camera.request_capture(store=store, job=job, scope={}, claim=claim,
                              consumer_state="UNAVAILABLE", now=expired_at)
    assert type(excinfo.value).__name__ in ("LeaseExpiredRefused", "StaleWorkerRefused")
    assert store.camera_requests() == []


IRRIGATION = {
    "crop": "tomato", "stage": "vegetative", "medium": "mineral_soil",
    "method": "capacitive_calibrated", "environment": "open_field",
    "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300, "max_daily_ml": 400,
             "max_run_s": 300, "flow_ml_per_min": 105},
    "state": {"daily_used_ml": 0, "cycle_used_ml": 0, "irrigating": False},
}


def test_an_unavailable_camera_does_not_block_irrigation(world):
    """IF-P5/G01-01 failure/degradation: camera unavailability must not block irrigation."""
    store = world["store"]
    _camera_job(world, key="cam-nonblocking")
    store.enqueue(job_family="soil.irrigation.advisory", payload=dict(IRRIGATION),
                  idempotency_key="irr-after-camera", **store.grant,
                  farm="farm-a", plot="plot-1", now=_now())
    summary = _worker(world, worker_id="mix-worker").run_once()
    states = {job["job_family"]: job["state"] for job in store.jobs()}
    assert states["camera.capture.request"] == "blocked"
    assert states["soil.irrigation.advisory"] == "completed"
    assert summary["blocked"] == 1 and summary["completed"] == 1


def test_reconciliation_reads_requests_and_promotes_none_of_them(world):
    store = world["store"]
    _camera_job(world, key="cam-reconcile")
    _worker(world, worker_id="cam-worker").run_once()
    before = camera.reconcile(store=store)
    after = camera.reconcile(store=store)
    assert before == after
    assert before == {"requests": 1, "pending": 1, "consumed": 0,
                      "consumer_states": ["UNAVAILABLE"]}


# --------------------------------------------------------------------------- #
# P7: the producer half. Durable, scoped, versioned, deduplicated — and silent.
# --------------------------------------------------------------------------- #
def _terminal_job(world, *, key="handoff-1", family="monitoring.projection"):
    """A job that reaches a terminal *blocked* state through the real worker path."""
    store = world["store"]
    store.enqueue(job_family=family, payload={}, idempotency_key=key, **store.grant,
                  farm="farm-a", plot="plot-1", now=_now())
    _worker(world, worker_id="ho-worker").run_once()
    return store


def test_a_blocked_outcome_is_offered_exactly_once(world):
    store = _terminal_job(world)
    events = store.handoff_events()
    assert len(events) == 1
    event = events[0]
    assert event["handoff_version"] == handoff.HANDOFF_VERSION
    assert event["kind"] in handoff.KINDS
    assert event["event_id"] == event["dedup_identity"]
    assert event["source"]["job_id"] == store.jobs()[0]["job_id"]
    assert event["authority_scope"]["farm"] == "farm-a"
    assert event["provenance"]["worker_id"] == "ho-worker"
    assert event["provenance"]["p7_target"]["pin"] == handoff.P7_PIN
    # producer-side only: no severity, no recipients, no channel, no delivery
    for absent in ("severity", "recipients", "channel", "delivered_at_utc"):
        assert event[absent] is None


def test_re_emission_is_deduplicated_by_identity(world):
    store = _terminal_job(world, key="handoff-dedup")
    job = store.jobs()[0]
    again = handoff.emit(store, job, kind=handoff.KIND_BLOCKED_DEPENDENCY,
                         now=_now(), worker_id="ho-worker")
    assert again["event_id"] == store.handoff_events()[0]["event_id"]
    assert len(store.handoff_events()) == 1
    # and a *different* kind for the same job is a different event, not a duplicate
    other = handoff.emit(store, job, kind=handoff.KIND_RECOVERY, now=_now())
    assert other["event_id"] != again["event_id"]
    assert len(store.handoff_events()) == 2


def test_the_crosswalk_emits_only_for_terminal_or_uncertain_states(world):
    store = world["store"]
    completed = store.job(_camera_job(world, key="handoff-cam")["job_id"])
    assert handoff.from_job_state(store, completed, now=_now()) is None  # pending, not news
    uncertain = dict(completed, state="failed", effect_state="EFFECT_OUTCOME_UNCERTAIN",
                     outcome_code="EFFECT_UNPROVEN")
    event = handoff.from_job_state(store, uncertain, now=_now())
    assert event["kind"] == handoff.KIND_OUTCOME_UNCERTAIN


def test_export_and_readback_round_trip_a_versioned_stream(world, tmp_path):
    store = _terminal_job(world, key="handoff-export")
    target = tmp_path / "export" / "g02_handoff.jsonl"
    manifest = handoff.export(store, str(target))
    assert manifest["events"] == 1 and manifest["consumer"] == "PENDING_G04"
    assert oct(os.stat(target).st_mode & 0o777) == "0o600"
    read_back = handoff.readback(str(target))
    assert [event["event_id"] for event in read_back] == \
        [event["event_id"] for event in store.handoff_events()]
    lines = target.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace(handoff.HANDOFF_VERSION, "g02-p7-handoff/0")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(handoff.HandoffRefused):
        handoff.readback(str(target))


def test_the_handoff_stream_is_scoped(world):
    store = _terminal_job(world, key="handoff-scope")
    assert len(store.handoff_events(farm="farm-a")) == 1
    assert store.handoff_events(farm="farm-z") == []


def test_the_handoff_survives_a_restart_and_stays_deduplicated(world):
    store = _terminal_job(world, key="handoff-restart")
    before = store.handoff_events()
    reopened = SchedulerStore(world["allocation"], environment="broker")
    reopened.install(now=_now())
    assert [event["event_id"] for event in reopened.handoff_events()] == \
        [event["event_id"] for event in before]
    job = reopened.jobs()[0]
    handoff.emit(reopened, job, kind=before[0]["kind"], now=_now())
    assert len(reopened.handoff_events()) == len(before)


def test_this_lane_never_claims_a_consumer_or_a_delivery():
    status = handoff.status()
    assert status["G02_P7_PRODUCER_HANDOFF"] == "IMPLEMENTED_DURABLE_SCOPED_VERSIONED"
    assert status["G04_CONSUMER_ADOPTION"] == "PENDING_G04"
    assert status["LIVE_NOTIFICATION_DELIVERY"] == "NOT_AUTHORIZED"
    assert status["merged"] is False


def test_the_camera_family_is_still_declared_and_not_producing_effects(world):
    """The family stays registered; what it produces is a pending request, not an effect."""
    assert handlers.handler_for("camera.capture.request") is not None
    store = _terminal_job(world, key="handoff-cam-family",
                          family="camera.capture.request")
    assert store.jobs()[0]["outcome_code"] == "CAMERA_CONSUMER_UNAVAILABLE"
    assert store.camera_requests()[0]["state"] == "pending_consumer"
    assert json.loads(json.dumps(store.camera_requests()[0]["detail"]))["g03_started"] is False
