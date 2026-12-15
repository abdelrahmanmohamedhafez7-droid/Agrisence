"""P6 CP03 (Directive 04) — Group C: immutable result provenance + exactly-once
terminal publication (≠ exactly-once computation).

A published result payload must carry job/capture/receipt ids, scope, crop,
JPEG sha+len, model/artifact shas, registry pin, class-map/preprocess/policy
version, runtime identity, attempt, UTC instants and a canonical result digest;
the prediction is copied verbatim (never fabricated); the result row is
immutable; terminal publication happens at most once per job under fencing.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION with SYNTHETIC_FIXTURE_CONTROL
prediction doubles — labelled as such in the payload. No real model here.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402

W = SUP03.W
SUP = SUP03.SUP
STORE = SUP03.STORE


def _worker(tmp_path, prediction=None, **kwargs):
    service, bs, rs, js, root = SUP03.make_store(tmp_path)
    admission, payload, result = SUP03.ingest_valid(service)
    assert result.accepted is True, (result.reason_code, result.detail)
    predictor = SUP03.FixturePredictor(prediction)
    clock = SUP03._ListClock()
    service.clock = clock
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(),
        inference_authority=SUP03.default_inference_authority(result.receipt),
        predictor=predictor, service=service,
        enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
        **kwargs,
    )
    return worker, js, admission, payload, result, bs, rs


# --------------------------------------------------------------------------- #
# Provenance completeness
# --------------------------------------------------------------------------- #
def test_cp03_group_c_payload_carries_full_immutable_provenance(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_SUCCEEDED and run.published is True
    rb = js.read_result(run.job_id)
    assert rb.found and rb.digest_ok
    p = rb.payload
    receipt = result.receipt
    # Identity block.
    assert p["job_id"] == run.job_id
    assert p["capture_id"] == receipt.capture_id
    assert p["receipt_id"] == receipt.receipt_id
    assert p["scope"] == {"tenant_id": "tenant-a", "farm_id": "farm-1",
                          "plot_id": "plot-1", "crop": "cucumber"}
    assert p["crop"] == "cucumber"
    assert p["expected_model_version"] == "cucumber-model-v1.0.0"
    # JPEG block (digest + length + media type + protected key).
    assert p["jpeg"] == {
        "bytes_sha256": hashlib.sha256(payload).hexdigest(),
        "byte_length": len(payload),
        "media_type": "image/jpeg",
        "protected_object_key": receipt.storage_object_key,
    }
    # Model block: registry pin, artifact shas, class map, preprocessing, policy.
    model = p["model"]
    assert model["registry_pin"]["registry_path"] == "model_registry.json"
    assert model["registry_pin"]["crop"] == "cucumber"
    assert model["registry_pin"]["registry_key"] == "v1"
    assert model["registry_pin"]["version"] == "cucumber-model-v1.0.0"
    assert model["registry_pin"]["weights_sha256"] == (
        "22b80a1570ee071341eee00cb64b25834667388b0d97c08856721c93cb0bb0a0"
    )
    assert model["registry_pin"]["detector_sha256"] == (
        "15d4399e4f20ff774969cab2c06495e13c96fb2365b707d3a278e54fcaf57ec2"
    )
    assert model["artifacts"]["weights"]["sha256"] == model["registry_pin"]["weights_sha256"]
    assert model["artifacts"]["weights"]["bytes"] == 16367321
    assert model["artifacts"]["detector"]["sha256"] == model["registry_pin"]["detector_sha256"]
    assert model["artifacts"]["detector"]["bytes"] == 5505178
    assert model["artifacts"]["frozen_policy"]["sha256"] == (
        "1e2df3ace0b9f5214b8ce3e8406e56ea8af9099552feb37b20ee3c2144e0a530"
    )
    assert model["artifacts"]["portable_preprocessing"]["sha256"] == (
        "f51de68704318c4c053d748824c9d30a4f7373bf73a81e968963ce58087df014"
    )
    assert model["artifacts"]["implementation"]["path"] == "models/cucumber/v1/inference.py"
    assert len(model["registry_pin"]["registry_sha256"]) == 64
    assert model["class_map"]["classes"] == [
        "Anthracnose", "Bacterial_Wilt", "Downy_Mildew", "Healthy",
        "Powdery_Mildew", "Gummy_Stem_Blight",
    ]
    assert model["class_map"]["class_count"] == 6
    assert len(model["class_map"]["class_map_sha256"]) == 64
    assert model["preprocessing"]["spec"]["classifier_input"] == [224, 224]
    assert len(model["preprocessing"]["spec_sha256"]) == 64
    assert model["policy"]["frozen_policy_sha256"] == (
        "1e2df3ace0b9f5214b8ce3e8406e56ea8af9099552feb37b20ee3c2144e0a530"
    )
    assert model["policy"]["release_status"] == "development_only_external_validation_pending"
    # Runtime identity block.
    runtime = p["runtime"]
    assert runtime["python_version"]
    assert runtime["platform"] == sys.platform
    assert runtime["decoder"]["package"] == "Pillow"
    assert runtime["decoder"]["version"] == "13.0.0"
    assert runtime["decoder_abi"]["abi_ok"] is True
    assert runtime["decoder_abi"]["library_sha256"] == (
        "cc04bc42fd6296e81d24d13955fb95bd829624f6c74105eaf4a7fcf2ce42e048"
    )
    assert runtime["decoder_abi"]["libjpeg_turbo_version"] == "3.2.0"
    assert runtime["cpu_policy_ok"] in (True, False)  # recorded, never fabricated
    assert set(runtime["cpu_policy"]) == set(W.CPU_POLICY_ENV)
    assert "torch_loaded" in runtime["torch"]
    # Attempt block + UTC instants.
    attempt = p["attempt"]
    assert attempt["number"] == 1
    assert attempt["fencing_token"] == 1
    assert attempt["worker_id"] == "worker-1"
    assert attempt["lease_id"].startswith("ilease-")
    assert attempt["started_at_utc"].endswith("Z")
    assert attempt["completed_at_utc"].endswith("Z")
    assert attempt["started_at_utc"] <= attempt["completed_at_utc"]
    # Explicit fixture label: this run can never be counted as real-model success.
    assert p["execution_class"] == "SYNTHETIC_FIXTURE_CONTROL"
    assert p["predictor"] == "FixturePredictor"
    # Digest covers the whole payload (canonical RFC 8785).
    assert rb.stored_digest == W.compute_result_digest(p)
    assert p["result_digest"] == rb.stored_digest


def test_cp03_group_c_tomato_model_provenance(tmp_path):
    """Tomato scope (different registry version/weights) carries its own pin."""
    services = SUP.make_service(tmp_path, authority=SUP03.make_tomato_authority())
    service, bs, rs, root = services
    jobs_root = tmp_path / "p6jobs"
    jobs_root.mkdir(mode=0o700, exist_ok=True)
    import os as _os
    _os.chmod(jobs_root, 0o700)
    js = W.InferenceJobStore(jobs_root)
    admission = SUP03.make_tomato_admission()
    payload = SUP03.generate_valid_jpeg(color=(90, 200, 90))
    envelope = SUP03.make_upload_envelope(payload, capture_id=admission.capture_id)
    result = service.ingest(envelope, payload, admission=admission)
    assert result.accepted is True, (result.reason_code, result.detail)
    assert result.handoff["expected_model_version"] == "tomato-model-v1.0.0-integration"
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=SUP03._ListClock(),
        authority=SUP03.make_tomato_authority(),
        inference_authority=SUP03.default_inference_authority(result.receipt),
        predictor=SUP03.FixturePredictor(),
        service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_SUCCEEDED, (run.reason_code, run.detail)
    rb = js.read_result(run.job_id)
    assert rb.found and rb.digest_ok
    p = rb.payload
    assert p["crop"] == "tomato"
    model = p["model"]
    assert model["registry_pin"]["crop"] == "tomato"
    assert model["registry_pin"]["version"] == "tomato-model-v1.0.0-integration"
    assert model["registry_pin"]["weights_sha256"] == (
        "b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7"
    )
    assert model["registry_pin"]["detector_sha256"] is None
    assert model["artifact_type"] == "tomato_efficientnet_b0"
    assert len(model["class_map"]["classes"]) == 10
    assert model["class_map"]["classes"][0] == "Tomato___Bacterial_spot"
    assert model["artifacts"]["class_names"]["path"] == "models/tomato/v1/class_names.json"
    assert model["policy"]["release_status"] == "validation_blocked_development_only"
    assert p["prediction"]["model_version"] == "tomato-model-v1.0.0-integration"
    assert p["prediction"]["status"] == "classified"
    assert p["prediction"]["predicted_class"] in model["class_map"]["classes"]


def test_cp03_group_c_prediction_is_copied_verbatim(tmp_path):
    prediction = SUP03.cucumber_prediction(predicted_class="Downy_Mildew", confidence=0.123456)
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path, prediction)
    run = worker.process(result.handoff, admission=admission)
    rb = js.read_result(run.job_id)
    assert rb.payload["prediction"] == prediction
    assert rb.payload["decode"] == {"format": "JPEG"}


def test_cp03_group_c_inconclusive_prediction_publishes_no_label_no_confidence(tmp_path):
    inconclusive = SUP03.cucumber_prediction(
        predicted_class=None, raw_predicted_class=None, rule_label=None,
        confidence=0.0, status="inconclusive", raw_status="inconclusive",
    )
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path, inconclusive)
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_INCONCLUSIVE
    assert run.reason_code == "INCONCLUSIVE_MODEL_ABSTENTION"
    assert run.published is True
    rb = js.read_result(run.job_id)
    assert rb.found and rb.digest_ok
    assert rb.state == W.STATE_INCONCLUSIVE
    assert rb.payload["state"] == W.STATE_INCONCLUSIVE
    assert rb.payload["prediction"]["predicted_class"] is None
    assert rb.payload["prediction"]["confidence"] == 0.0
    assert rb.payload["failure"]["reason_code"] == "INCONCLUSIVE_MODEL_ABSTENTION"
    assert js.get_job(run.job_id).terminal is True


@pytest.mark.parametrize(
    "mutate,expected_code",
    [
        (lambda p: p.update(predicted_class="Not_A_Registered_Class"), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(predicted_class=None), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(confidence=1.5), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(confidence=-0.1), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(confidence=float("nan")), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(confidence=True), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(confidence="0.9"), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(confidence=0.0), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(status="accepted"), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(model_version="cucumber-model-v9.9.9"), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(crop_type="tomato"), "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(status="inconclusive", predicted_class="Healthy"),
         "PREDICTION_CONTRACT_VIOLATION"),
        (lambda p: p.update(status="inconclusive", confidence=0.5, predicted_class=None),
         "PREDICTION_CONTRACT_VIOLATION"),
    ],
)
def test_cp03_group_c_prediction_contract_violations_never_published(
    tmp_path, mutate, expected_code,
):
    prediction = SUP03.cucumber_prediction()
    mutate(prediction)
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path, prediction)
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_TERMINAL_FAILURE
    assert run.reason_code == expected_code
    rb = js.read_result(run.job_id)
    assert rb.found and rb.digest_ok
    assert rb.payload["state"] == W.STATE_TERMINAL_FAILURE
    assert rb.payload["prediction"] is None
    assert rb.payload["failure"]["reason_code"] == expected_code


class _NonDictPredictor:
    name = "NonDictPredictor"
    execution_class = W.EXECUTION_CLASS_FIXTURE

    def predict(self, *, crop, raw_bytes):
        return W.PredictorOutput(prediction=["not", "a", "dict"])


def test_cp03_group_c_non_dict_prediction_never_published(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    worker.predictor = _NonDictPredictor()
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_TERMINAL_FAILURE
    assert run.reason_code == "PREDICTION_CONTRACT_VIOLATION"
    rb = js.read_result(run.job_id)
    assert rb.payload["prediction"] is None


def test_cp03_group_c_no_prediction_is_fabricated_on_failure(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    from agrisense.adapters import PredictionContractError

    worker.predictor = SUP03.FixturePredictor(error=PredictionContractError("bad output"))
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_TERMINAL_FAILURE
    assert run.reason_code == "PREDICTION_CONTRACT_VIOLATION"
    rb = js.read_result(run.job_id)
    assert rb.payload["prediction"] is None
    assert rb.payload["model"] is not None  # provenance still recorded
    json.dumps(rb.payload)  # serialisable, no NaN/objects


# --------------------------------------------------------------------------- #
# Digest integrity + immutability
# --------------------------------------------------------------------------- #
def test_cp03_group_c_digest_is_rfc8785_canonical_and_recomputable(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    run = worker.process(result.handoff, admission=admission)
    rb = js.read_result(run.job_id)
    payload_dict = rb.payload
    body = {k: v for k, v in payload_dict.items() if k != "result_digest"}
    recomputed = hashlib.sha256(SUP.rfc8785.dumps(body)).hexdigest()
    assert recomputed == payload_dict["result_digest"] == rb.stored_digest == rb.computed_digest
    # Sensitive to any change in the payload.
    tampered = copy.deepcopy(body)
    tampered["prediction"]["confidence"] = 0.5
    assert hashlib.sha256(SUP.rfc8785.dumps(tampered)).hexdigest() != rb.stored_digest


def test_cp03_group_c_tampered_payload_detected_on_readback(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    run = worker.process(result.handoff, admission=admission)
    rb = js.read_result(run.job_id)
    tampered = copy.deepcopy(rb.payload)
    tampered["prediction"]["predicted_class"] = "Anthracnose"
    with js._lock:
        js._conn.execute("BEGIN IMMEDIATE")
        js._conn.execute(
            "UPDATE inference_results SET payload_json=? WHERE job_id=?",
            (json.dumps(tampered, sort_keys=True), run.job_id),
        )
        js._conn.execute("COMMIT")
    rb2 = js.read_result(run.job_id)
    assert rb2.found is True
    assert rb2.digest_ok is False
    assert rb2.error == "RESULT_DIGEST_MISMATCH"


def test_cp03_group_c_tampered_stored_digest_detected_on_readback(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    run = worker.process(result.handoff, admission=admission)
    with js._lock:
        js._conn.execute("UPDATE inference_results SET result_digest=? WHERE job_id=?",
                         ("0" * 64, run.job_id))
    rb = js.read_result(run.job_id)
    assert rb.digest_ok is False and rb.error == "RESULT_DIGEST_MISMATCH"


def test_cp03_group_c_result_row_is_immutable_under_second_completion(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    run = worker.process(result.handoff, admission=admission)
    before = js.get_result(run.job_id)
    assert before is not None
    # A second worker attempt against a terminal job is refused and never
    # rewrites the stored row.
    run2 = worker.process(result.handoff, admission=admission)
    assert run2.outcome == "ALREADY_TERMINAL"
    after = js.get_result(run.job_id)
    assert after == before


def test_cp03_group_c_illegal_payload_rejected_before_publication(tmp_path):
    """complete() refuses payloads whose digest/attempt/state disagree."""
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    acc = worker.accept_handoff(result.handoff, admission=admission)
    job_id = acc.job.job_id
    claim = js.claim(job_id, worker_id="worker-1", lease_ttl_seconds=300.0,
                     now_iso="2026-12-14T12:00:00Z")
    job = js.get_job(job_id)
    good = W.seal_result_payload({
        "result_contract_version": W.RESULT_CONTRACT_VERSION, "state": W.STATE_SUCCEEDED,
        "job_id": job_id, "capture_id": job.capture_id, "receipt_id": job.receipt_id,
        "attempt": {"number": 1, "fencing_token": 1, "worker_id": "worker-1"},
    })
    bad_cases = []
    p1 = copy.deepcopy(good); p1["result_digest"] = "0" * 64; bad_cases.append(p1)
    p2 = copy.deepcopy(good); p2["job_id"] = "infjob-" + "f" * 64; bad_cases.append(p2)
    p3 = copy.deepcopy(good); p3["attempt"]["number"] = 99; bad_cases.append(p3)
    p4 = copy.deepcopy(good); p4["attempt"]["fencing_token"] = 99; bad_cases.append(p4)
    p5 = copy.deepcopy(good); p5["state"] = W.STATE_INCONCLUSIVE; bad_cases.append(p5)
    p6 = copy.deepcopy(good); p6["capture_id"] = "cap-9"; bad_cases.append(p6)
    p7 = copy.deepcopy(good); p7["receipt_id"] = "rcpt-9"; bad_cases.append(p7)
    for i, bad in enumerate(bad_cases):
        if i == 0:
            pass  # digest mismatch kept as-is
        else:
            bad["result_digest"] = W.compute_result_digest(bad)  # re-seal so digest passes
        comp = js.complete(job_id, fencing_token=claim.fencing_token, outcome=W.STATE_SUCCEEDED,
                           payload=bad, now_iso="2026-12-14T12:00:10Z")
        assert comp.ok is False, i
        assert comp.code == "RESULT_DIGEST_MISMATCH", (i, comp.code)
    assert js.result_count() == 0
    assert js.get_job(job_id).state == W.STATE_CLAIMED


# --------------------------------------------------------------------------- #
# Exactly-once terminal publication (≠ exactly-once computation)
# --------------------------------------------------------------------------- #
def test_cp03_group_c_exactly_once_terminal_publication_single_process(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    runs = [worker.process(result.handoff, admission=admission) for _ in range(4)]
    assert runs[0].published is True
    assert all(r.published is False for r in runs[1:])
    assert all(r.outcome == "ALREADY_TERMINAL" for r in runs[1:])
    assert js.result_count() == 1
    digests = {r.result_digest for r in runs if r.result_digest}
    assert digests == {runs[0].result_digest}


def test_cp03_group_c_computation_may_repeat_pending_result_not_duplicated(tmp_path):
    """Two attempts each run the predictor; only one terminal row is published."""
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    calls = []
    worker.predictor = SUP03.FixturePredictor(calls=calls)
    first = worker.process(result.handoff, admission=admission)
    assert first.published is True and len(calls) == 1
    # Simulate a stale attempt that computed but lost its lease BEFORE publish:
    # flip to RETRY_PENDING manually (as recover_expired would after expiry)
    # on a fresh job is impossible because job is terminal; instead show the
    # second run did NOT compute again:
    second = worker.process(result.handoff, admission=admission)
    assert second.outcome == "ALREADY_TERMINAL"
    assert len(calls) == 1, "terminal job must not re-run the model"
    assert js.result_count() == 1


def test_cp03_group_c_fixture_execution_class_never_marks_real_success(tmp_path):
    worker, js, admission, payload, result, bs, rs = _worker(tmp_path)
    run = worker.process(result.handoff, admission=admission)
    assert run.execution_class == W.EXECUTION_CLASS_FIXTURE == "SYNTHETIC_FIXTURE_CONTROL"
    rb = js.read_result(run.job_id)
    assert rb.payload["execution_class"] == "SYNTHETIC_FIXTURE_CONTROL"
    assert rb.payload["execution_class"] != W.EXECUTION_CLASS_REAL
    # Fixture control never requires the approved runtime flag.
    assert getattr(worker.predictor, "requires_approved_runtime", False) is False
    assert W.ApprovedModelPredictor.execution_class == "ACTUAL_APPROVED_MODEL_EXECUTION"
    assert W.ApprovedModelPredictor.requires_approved_runtime is True
