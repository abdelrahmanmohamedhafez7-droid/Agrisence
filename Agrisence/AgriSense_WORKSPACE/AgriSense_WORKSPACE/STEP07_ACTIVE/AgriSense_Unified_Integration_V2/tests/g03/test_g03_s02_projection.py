"""GC-G03-S02 / CP02.5 — the consumer projection: six states, one read-only view.

The failure this section exists to prevent is a consumer that cannot tell "nothing yet" from
"the model refused" from "here is a result" -- and a boundary that answers such questions by
writing something. So every control here (a) drives the lifecycle into one specific state, (b)
checks the projection names exactly that state with the guidance a consumer would need, and (c)
checks that projecting changed nothing in G03 or G02.

G02 ownership is checked structurally: the G02 request row is digested before and after, and the
projection's store operations are censused, so a write by the view would be visible even if the
values happened to match.
"""
from __future__ import annotations

import hashlib
import json
import os

import pytest

from services.g03 import projection as P
from services.g03.census import OperationCensus
from services.g03.constants import (EXECUTION_SYNTHETIC, OP_G03_OBJECT_READ, OP_G03_STATE_READ)
from services.g03.errors import G03Unavailable
from services.g03.model import SyntheticFixturePredictor, load_approved_pin
from tests.g03 import _support as S

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _projection(lifecycle, *, source=None, p6_audit=None):
    return P.ConsumerProjection(lifecycle.store, source=source, p6_audit=p6_audit)


def _g02_digest(world) -> str:
    row = S.request_row(world)
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# 1. every stage is distinguishable
# --------------------------------------------------------------------------- #
def test_the_projection_distinguishes_every_state_of_one_capture(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    view = _projection(lifecycle)
    # nothing admitted yet
    assert view.project("capture:does-not-exist")["stage"] == P.STAGE_NOT_ADMITTED
    # a receipt exists, but no job has been registered: durable, execution not started
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    assert view.project(ingested["capture_id"])["stage"] in (P.STAGE_DURABLE_RECEIPT,
                                                             P.STAGE_INFERENCE_PENDING)
    # a job that is claimed but unpublished is "pending", not "available"
    job = lifecycle.store.jobs()[0]
    lifecycle.store.claim(job["job_id"], worker_id="g03-view", lease_s=1.0,
                          moment=lifecycle.clock.utc())
    pending = view.project(ingested["capture_id"])
    assert pending["stage"] == P.STAGE_INFERENCE_PENDING
    assert pending["label_visible"] is False and pending["result"] is None
    assert pending["inference"]["claimed_by"] == "g03-view"
    # after publication the projection shows the result with its classification
    from datetime import timedelta

    lifecycle.store.recover_expired(moment=lifecycle.clock.utc() + timedelta(seconds=30))
    lifecycle.run_inference(job["job_id"], worker_id="g03-view-2", lease_s=600.0)
    published = view.project(ingested["capture_id"])
    assert published["stage"] in (P.STAGE_RESULT_AVAILABLE, P.STAGE_INCONCLUSIVE,
                                  P.STAGE_UNAVAILABLE)
    assert published["result"] is not None
    assert published["result"]["result_digest"] == lifecycle.store.result(job["job_id"])[
        "result_digest"]
    assert published["label_visible"] is (
        published["stage"] == P.STAGE_RESULT_AVAILABLE)
    if published["stage"] == P.STAGE_RESULT_AVAILABLE:
        assert published["result"]["label"] in load_approved_pin(
        REPO_ROOT, crop="cucumber").classes
        assert published["result"]["model_version"] == load_approved_pin(
            REPO_ROOT, crop="cucumber").version
        assert published["result"]["release_status"] == \
            "development_only_external_validation_pending"
        assert published["result"]["model_qualification_claimed"] is False
        assert published["result"]["image_sha256"] == ingested["image"]["bytes_sha256"]
        assert published["result"]["attribution"]["fencing_token"] >= 1


def test_an_unavailable_capture_is_projected_as_unavailable_with_its_reason(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    lifecycle._approved_runtime = None          # drop the cache opened during ingest

    def no_runtime(root, *, crop=None):
        raise G03Unavailable("approved runtime withheld by the projection control")

    import services.g03.lifecycle as lifecycle_module

    original = lifecycle_module.ApprovedModelRuntime.open
    lifecycle_module.ApprovedModelRuntime.open = staticmethod(no_runtime)
    try:
        lifecycle.drain(worker_id="g03-unavailable")
    finally:
        lifecycle_module.ApprovedModelRuntime.open = original
    projection = _projection(lifecycle).project(world["binding"]["capture_id"])
    assert projection["stage"] == P.STAGE_UNAVAILABLE
    assert projection["label_visible"] is False and projection["result"] is None
    assert projection["degraded_reason"]
    assert "do not show a label" in projection["consumer_guidance"].lower()


def test_an_inconclusive_result_is_not_a_label(world, tmp_path):
    predictor = SyntheticFixturePredictor(inconclusive=True)
    lifecycle = S.lifecycle(world, tmp_path, predictor=predictor, require_actual=False)
    lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    lifecycle.drain(worker_id="g03-inconclusive")
    projection = _projection(lifecycle).project(world["binding"]["capture_id"])
    assert projection["stage"] == P.STAGE_INCONCLUSIVE
    assert projection["label_visible"] is False
    assert projection["result"]["label"] is None
    assert projection["result"]["execution_class"] == EXECUTION_SYNTHETIC
    assert projection["result"]["operational"] is False
    assert projection["degraded_reason"]


def test_a_retry_pending_job_is_projected_as_pending_not_as_a_result(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    job = lifecycle.store.jobs()[0]
    from datetime import timedelta

    lifecycle.store.claim(job["job_id"], worker_id="g03-lapsing", lease_s=1.0,
                          moment=lifecycle.clock.utc())
    lifecycle.store.recover_expired(moment=lifecycle.clock.utc() + timedelta(seconds=30))
    projection = _projection(lifecycle).project(ingested["capture_id"])
    assert projection["stage"] == P.STAGE_INFERENCE_RETRY
    assert projection["label_visible"] is False and projection["result"] is None
    assert projection["inference"]["attempt"] == 1


# --------------------------------------------------------------------------- #
# 2. the projection reads and never writes -- in G03 or in G02
# --------------------------------------------------------------------------- #
def test_projection_uses_only_read_operations_and_leaves_both_stores_untouched(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    lifecycle.drain(worker_id="g03-worker")
    before_g02 = _g02_digest(world)
    before_job = lifecycle.store.job(ingested["job_id"])
    before_result = lifecycle.store.result(ingested["job_id"])
    census = OperationCensus(campaign_id="g03-projection-read")
    # a second, census-instrumented view onto the same durable state: the projection must read
    reading = S.lifecycle(world, tmp_path, observer=census)
    view = _projection(reading, source=reading.source)
    census.records = []          # opening a store is not the projection's work: census the view
    projection = view.project(ingested["capture_id"])
    request_projection = view.project_request(world["request"]["request_id"])
    observed = set(census.summary()["operations"])
    assert observed, "the projection performed no observed operation: the census is blind"
    assert observed <= {OP_G03_STATE_READ, OP_G03_OBJECT_READ,
                        "g03-g02-camera-request-read"}, observed
    assert census.summary()["undeclared_operations"] == []
    # exactly the same rows afterwards, field for field
    assert _g02_digest(world) == before_g02
    assert lifecycle.store.job(ingested["job_id"]) == before_job
    assert lifecycle.store.result(ingested["job_id"]) == before_result
    assert projection["mutates_g02_state"] is False
    assert request_projection["request_id"] == world["request"]["request_id"]
    assert request_projection["capture_id"] == ingested["capture_id"]


def test_the_projection_states_what_it_does_not_emit(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    projection = _projection(lifecycle).project(ingested["capture_id"])
    for absent in ("notification", "delivery", "physical_capture", "hardware_activation"):
        assert absent in projection["not_emitted_by_this_boundary"]
    assert projection["projection_version"] == P.PROJECTION_VERSION
    # the digest is a function of the content: projecting twice gives the same answer
    again = _projection(lifecycle).project(ingested["capture_id"])
    assert again["projection_digest"] == projection["projection_digest"]


def test_p6_correspondence_is_reported_only_where_it_was_actually_audited(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    ingested = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    unaudited = _projection(lifecycle).project(ingested["capture_id"])["p6_correspondence"]
    assert unaudited["audited"] is False and unaudited["reason"]
    audit = {"verdict": "P6_AUDIT_CLEAN", "pin": "refs/g03/p6-pin", "sources": [
        {"path": "p6_camera_lifecycle.py", "sha256": "a" * 64, "published_sha256": "a" * 64,
         "matches_published": True}]}
    audited = _projection(lifecycle, p6_audit=audit).project(ingested["capture_id"])[
        "p6_correspondence"]
    assert audited["audited"] is True and audited["verdict"] == "P6_AUDIT_CLEAN"
    assert audited["artifact_manifest_correspondence"][0]["matches_manifest"] is True


def test_the_projection_vocabulary_is_stable_and_read_only():
    tokens = P.status_tokens()
    assert set(tokens) == {"available", "inconclusive", "unavailable", "failed", "pending"}
    assert "notification" in P.NOT_EMITTED and "delivery" in P.NOT_EMITTED
    assert set(P.CONSUMER_GUIDANCE) == {P.STAGE_NOT_ADMITTED, P.STAGE_PENDING_CAPTURE,
                                       P.STAGE_DURABLE_RECEIPT, P.STAGE_INFERENCE_PENDING,
                                       P.STAGE_INFERENCE_RETRY, P.STAGE_RESULT_AVAILABLE,
                                       P.STAGE_INCONCLUSIVE, P.STAGE_UNAVAILABLE,
                                       P.STAGE_FAILED}
