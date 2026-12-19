"""GC-G03-S01 / CP01 — inference: one job per receipt, one result per job, and no invention.

The approved disease models cannot run here (no torch / ultralytics), so the honest outcome is
``UNAVAILABLE_OR_DEGRADED``. The controls below prove three things separately: that absence is
reported rather than filled in, that a synthetic control can never publish an operational
result, and that the lease/fence/exactly-once machinery holds whatever the predictor does.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

from services.g03.constants import (
    ALREADY_PUBLISHED,
    EXECUTION_SYNTHETIC,
    FENCED_OUT,
    LEASE_HELD,
    MODEL_RUNTIME_UNAVAILABLE,
    STATE_INCONCLUSIVE,
    STATE_SUCCEEDED,
    STATE_UNAVAILABLE,
)
from services.g03.errors import G03Refused
from services.g03.lifecycle import inference_job_id
from services.g03.model import (
    RegistryPin,
    SyntheticFixturePredictor,
    load_approved_pin,
    publishable,
)
from tests.g03 import _support as S

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


@pytest.fixture()
def ingested(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path, require_actual=False,
                            predictor=SyntheticFixturePredictor())
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    return world, lifecycle, result


def test_capture_and_inference_identities_are_distinct_and_stable(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path, require_actual=False,
                            predictor=SyntheticFixturePredictor())
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    assert result["capture_identity"].startswith("capture:")
    assert result["inference_identity"].startswith("infjob-")
    assert result["capture_identity"] != result["inference_identity"]
    again = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    assert again["job_id"] == result["job_id"]
    assert again["capture_identity"] == result["capture_identity"]


def test_the_job_identity_is_deterministic_across_processes():
    code = (
        "import sys, json;"
        f"sys.path.insert(0, {REPO_ROOT!r});"
        "from services.g03.lifecycle import inference_job_id;"
        "print(inference_job_id(receipt_id='rcpt-x', capture_id='capture:job-1',"
        " scope={'farm': 'farm-a', 'plot': 'plot-1', 'resource': None},"
        " identity={'identity_digest': 'deadbeef'}, model_version='cucumber-model-v1.0.0'))"
    )
    completed = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True,
                               text=True, timeout=120)
    assert completed.returncode == 0, completed.stderr[-800:]
    local = inference_job_id(receipt_id="rcpt-x", capture_id="capture:job-1",
                             scope={"farm": "farm-a", "plot": "plot-1", "resource": None},
                             identity={"identity_digest": "deadbeef"},
                             model_version="cucumber-model-v1.0.0")
    assert completed.stdout.strip() == local


def test_the_approved_model_is_pinned_but_its_runtime_is_absent(world, tmp_path):
    pin = load_approved_pin(REPO_ROOT)
    assert pin.crop == "cucumber" and pin.version
    assert pin.weights_sha256 and len(pin.weights_sha256) == 64
    assert pin.release_status  # recorded, whatever it says
    assert pin.runtime_available is False
    assert set(pin.missing_modules) == {"torch", "ultralytics"}


def test_no_prediction_is_fabricated_when_the_model_runtime_is_absent(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)          # operational: no predictor composed
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    outcomes = lifecycle.drain(worker_id="g03-worker")
    assert outcomes and outcomes[0]["state"] == STATE_UNAVAILABLE
    assert lifecycle.store.result(result["job_id"]) is None
    status = lifecycle.status(result["capture_id"])
    assert status["state"] == "unavailable" and status["label"] is None
    assert status["confidence"] is None


def test_a_synthetic_predictor_cannot_publish_an_operational_result(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path, predictor=SyntheticFixturePredictor(),
                            require_actual=True)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    outcomes = lifecycle.drain(worker_id="g03-worker")
    assert outcomes[0]["state"] == STATE_UNAVAILABLE
    assert lifecycle.store.result(result["job_id"]) is None
    with pytest.raises(G03Refused):
        publishable(EXECUTION_SYNTHETIC, require_actual=True)


def test_a_labelled_synthetic_control_completes_the_pipeline_and_says_so(ingested):
    _, lifecycle, result = ingested
    outcomes = lifecycle.drain(worker_id="g03-control")
    assert outcomes[0]["state"] == STATE_SUCCEEDED, outcomes
    stored = lifecycle.store.result(result["job_id"])
    assert stored["execution_class"] == EXECUTION_SYNTHETIC
    payload = stored["payload"]
    assert payload["execution_class"] == EXECUTION_SYNTHETIC
    assert payload["prediction"]["label"] == "synthetic-fixture-class"
    assert payload["diagnosis_confirmed"] is False
    assert payload["automatic_treatment"] is False
    assert payload["result_digest"] == stored["result_digest"]
    status = lifecycle.status(result["capture_id"])
    assert status["state"] == "available"
    assert status["execution_class"] == EXECUTION_SYNTHETIC
    assert status["diagnosis_confirmed"] is False


def test_an_abstention_is_inconclusive_not_a_label(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path, predictor=SyntheticFixturePredictor(
        inconclusive=True), require_actual=False)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    outcomes = lifecycle.drain(worker_id="g03-control")
    assert outcomes[0]["state"] == STATE_INCONCLUSIVE
    status = lifecycle.status(result["capture_id"])
    assert status["state"] == "inconclusive"
    assert status["label"] is None and status["confidence"] == 0.0


def test_a_second_worker_cannot_take_a_live_lease(ingested):
    _, lifecycle, result = ingested
    first = lifecycle.store.claim(result["job_id"], worker_id="worker-1", lease_s=600.0,
                                  moment=lifecycle.clock.utc())
    assert first["fencing_token"] == 1
    with pytest.raises(G03Refused) as refused:
        lifecycle.store.claim(result["job_id"], worker_id="worker-2", lease_s=600.0,
                              moment=lifecycle.clock.utc())
    assert refused.value.code == LEASE_HELD


def test_a_stale_fence_cannot_publish(ingested):
    _, lifecycle, result = ingested
    moment = lifecycle.clock.utc()
    stale = lifecycle.store.claim(result["job_id"], worker_id="worker-1", lease_s=0.0,
                                  moment=moment)
    lifecycle.store.recover_expired(moment=moment)
    fresh = lifecycle.store.claim(result["job_id"], worker_id="worker-2", lease_s=600.0,
                                  moment=moment)
    assert fresh["fencing_token"] == stale["fencing_token"] + 1
    with pytest.raises(G03Refused) as refused:
        lifecycle.store.complete(result["job_id"], attempt=stale, state=STATE_SUCCEEDED,
                                 moment=moment, payload={})
    assert refused.value.code == FENCED_OUT


def test_a_terminal_result_is_published_exactly_once(ingested):
    _, lifecycle, result = ingested
    moment = lifecycle.clock.utc()
    attempt = lifecycle.store.claim(result["job_id"], worker_id="w", lease_s=600.0,
                                    moment=moment)
    payload = {"execution_class": EXECUTION_SYNTHETIC, "prediction": {"label": "x"}}
    first = lifecycle.store.complete(result["job_id"], attempt=attempt, state=STATE_SUCCEEDED,
                                     payload=payload, moment=moment)
    with pytest.raises(G03Refused) as refused:
        lifecycle.store.complete(result["job_id"], attempt=attempt, state=STATE_SUCCEEDED,
                                 payload=payload, moment=moment)
    assert refused.value.code in (ALREADY_PUBLISHED, "ALREADY_TERMINAL")
    stored = lifecycle.store.result(result["job_id"])
    assert stored["result_digest"] == first["result_digest"]
    assert lifecycle.reconcile()["results"] == 1


def test_the_result_digest_covers_the_payload_it_publishes(ingested):
    _, lifecycle, result = ingested
    lifecycle.drain(worker_id="g03-control")
    stored = lifecycle.store.result(result["job_id"])
    payload = json.loads(json.dumps(stored["payload"]))
    recorded = payload.pop("result_digest")
    from services.g03.store import result_digest

    assert result_digest(payload) == recorded
    payload["prediction"]["label"] = "tampered"
    assert result_digest(payload) != recorded


def test_the_registry_pin_travels_with_the_result(ingested):
    _, lifecycle, result = ingested
    lifecycle.drain(worker_id="g03-control")
    payload = lifecycle.store.result(result["job_id"])["payload"]
    pin = payload["registry_pin"]
    assert pin["crop"] == "cucumber" and pin["weights_sha256"]
    assert payload["receipt_identity_policy"]
    assert payload["attempt"]["fencing_token"] >= 1
    assert payload["attempt"]["worker_id"] == "g03-control"


def test_an_approved_pin_that_drifts_is_refused(tmp_path):
    root = tmp_path / "registry"
    root.mkdir()
    (root / "model_registry.json").write_text(json.dumps({
        "schema_version": "1.0", "active": {"cucumber": "v1"},
        "models": {"cucumber": {"v1": {"weights": "w.pt", "weights_sha256": "0" * 64}}}}))
    (root / "w.pt").write_bytes(b"not the pinned artifact")
    from services.g03.constants import MODEL_NOT_APPROVED

    with pytest.raises(G03Refused) as refused:
        load_approved_pin(str(root))
    assert refused.value.code == MODEL_NOT_APPROVED


def test_the_pin_reader_reports_a_missing_runtime_honestly(tmp_path):
    pin = RegistryPin(crop="cucumber", key="cucumber", version="v1", registry_sha256="a" * 64,
                      weights_path="w.pt", weights_sha256="b" * 64, classes=(),
                      classes_sha256=None, runtime_available=False,
                      missing_modules=("torch",), release_status="development_only")
    described = pin.describe()
    assert described["runtime_available"] is False
    assert described["missing_modules"] == ["torch"]
    assert MODEL_RUNTIME_UNAVAILABLE  # the code the lifecycle records
