"""P6 CP03 (Directive 04) — Group D: CPU-masked real-model execution + real
worker path per crop.

Two evidence classes are deliberately separated here:

* `ACTUAL_APPROVED_MODEL_EXECUTION` — tests that run the approved wrapper
  (`agrisense.images.read_upload` + `agrisense.adapters.predict`: cucumber
  classifier + YOLO detector, tomato classifier) through the CP03 worker under
  the CPU-masked policy (`CUDA_VISIBLE_DEVICES=-1`, `YOLO_AUTOINSTALL=False`,
  `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`,
  `AGRISENSE_TORCH_THREADS=1`). They REQUIRE the qualified consuming runtime
  (torch/torchvision/ultralytics/numpy/Pillow installed) and the CPU-masked
  environment; in an environment without the approved runtime they are marked
  **skipped** with the missing dependency — never faked, never mocked.
* `SYNTHETIC_FIXTURE_CONTROL` — CPU-policy refusal tests that must hold in
  every environment (missing/mutated policy vars refuse real-model execution).

Test JPEGs are GENERATED_DETERMINISTIC_TEST_INPUT (Pillow 13.0.0), not leaf
photos; results are verbatim model outputs and are NOT diagnoses.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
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

REAL_MODEL_PREDICTION = "ACTUAL_APPROVED_MODEL_EXECUTION"


def _approved_runtime_state() -> tuple[bool, str]:
    """Whether the qualified approved runtime (torch+ultralytics) is importable."""
    for module_name in ("torch", "torchvision", "ultralytics", "numpy"):
        if importlib.util.find_spec(module_name) is None:
            return False, f"approved runtime dependency missing: {module_name}"
    return True, ""


def _cpu_policy_ready() -> tuple[bool, list[str]]:
    return W.cpu_policy_check()


def _require_real_execution():
    ok_runtime, why_runtime = _approved_runtime_state()
    if not ok_runtime:
        pytest.skip(why_runtime)
    ok_policy, violations = _cpu_policy_ready()
    if not ok_policy:
        pytest.skip("CPU-masked policy env not set: " + "; ".join(violations))


def _real_store(tmp_path, *, authority=None, crop="cucumber", capture_id="cap-1",
                job_id="job-1", lease_id="lease-1"):
    authority = authority if authority is not None else SUP03.default_authority()
    service, bs, rs, root = SUP.make_service(tmp_path, authority=authority)
    jobs_root = tmp_path / "p6jobs"
    jobs_root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(jobs_root, 0o700)
    js = W.InferenceJobStore(jobs_root)
    admission = SUP.make_admission(
        crop=crop, capture_id=capture_id, job_id=job_id, lease_id=lease_id,
        expected_job_id=job_id,
    )
    return service, bs, rs, js, admission, authority


def _ingest(service, admission, raw):
    envelope = SUP03.make_upload_envelope(
        raw, version=admission.protocol_version,
        capture_id=admission.capture_id, node_id=admission.context.node_id,
        boot_id=admission.context.boot_id, session_id=admission.context.session_id,
        binding_revision=admission.context.binding_revision,
    )
    result = service.ingest(envelope, raw, admission=admission)
    assert result.accepted is True, (result.reason_code, result.detail)
    return result


# --------------------------------------------------------------------------- #
# CPU-masked policy: refuse when the environment is not compliant (any env)
# --------------------------------------------------------------------------- #
def test_cp03_group_d_cpu_policy_check_requires_every_masked_variable():
    expected = {
        "CUDA_VISIBLE_DEVICES": "-1",
        "YOLO_AUTOINSTALL": "False",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "AGRISENSE_TORCH_THREADS": "1",
    }
    assert W.CPU_POLICY_ENV == expected
    ok, violations = W.cpu_policy_check(dict(expected))
    assert ok is True and violations == []
    # YOLO_AUTOINSTALL is matched case-insensitively for the boolean spelling.
    ok2, _ = W.cpu_policy_check(dict(expected, YOLO_AUTOINSTALL="false"))
    assert ok2 is True
    # Every missing/wrong variable is a violation.
    for key, value in expected.items():
        without = {k: v for k, v in expected.items() if k != key}
        ok3, v3 = W.cpu_policy_check(without)
        assert ok3 is False and any(key in item for item in v3), key
        wrong = dict(expected)
        wrong[key] = "0" if value == "-1" else ("1" if key == "CUDA_VISIBLE_DEVICES" else "nope")
        ok4, v4 = W.cpu_policy_check(wrong)
        assert ok4 is False and any(key in item for item in v4), key


def test_cp03_group_d_approved_predictor_refuses_without_cpu_policy(monkeypatch):
    """The approved predictor itself fails closed on a non-masked environment."""
    for key in W.CPU_POLICY_ENV:
        monkeypatch.delenv(key, raising=False)
    predictor = W.ApprovedModelPredictor()
    assert predictor.execution_class == REAL_MODEL_PREDICTION == "ACTUAL_APPROVED_MODEL_EXECUTION"
    assert predictor.requires_approved_runtime is True
    with pytest.raises(W.RuntimePolicyViolation) as exc:
        predictor.predict(crop="cucumber", raw_bytes=b"\xff\xd8\xff\xd9")
    assert "CUDA_VISIBLE_DEVICES" in str(exc.value)


def test_cp03_group_d_worker_refuses_real_pipeline_when_policy_violated(tmp_path, monkeypatch):
    """A worker enforcing the CPU policy registers no claim/result on violation."""
    for key in W.CPU_POLICY_ENV:
        monkeypatch.delenv(key, raising=False)
    service, bs, rs, js, root = SUP03.make_store(tmp_path)
    admission, payload, result = SUP03.ingest_valid(service)
    assert result.accepted is True
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=SUP03._ListClock(),
        authority=SUP03.default_authority(),
        inference_authority=SUP03.default_inference_authority(result.receipt),
        predictor=SUP03.FixturePredictor(),
        service=service, enforce_cpu_policy=True,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == "REFUSED"
    assert run.reason_code == "RUNTIME_POLICY_VIOLATION"
    assert run.published is False
    # Job was registered by the handoff acceptance but NOT claimed and no result.
    assert js.result_count() == 0
    job = js.get_job(run.job_id)
    assert job.state == W.STATE_PENDING and job.attempt == 0


def test_cp03_group_d_missing_dependency_maps_to_unavailable(tmp_path, monkeypatch):
    """A missing model runtime dependency is UNAVAILABLE_OR_DEGRADED (no result)."""
    # Fixture predictor raising ModuleNotFoundError proves the mapping without
    # needing to uninstall the real runtime.
    service, bs, rs, js, root = SUP03.make_store(tmp_path)
    admission, payload, result = SUP03.ingest_valid(service)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=SUP03._ListClock(),
        authority=SUP03.default_authority(),
        inference_authority=SUP03.default_inference_authority(result.receipt),
        predictor=SUP03.FixturePredictor(error=ModuleNotFoundError("No module named 'ultralytics'")),
        service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_UNAVAILABLE
    assert run.reason_code == "MODEL_RUNTIME_DEPENDENCY_MISSING"
    assert run.published is False
    assert js.result_count() == 0
    job = js.get_job(run.job_id)
    assert job.state == W.STATE_UNAVAILABLE and job.terminal is False


# --------------------------------------------------------------------------- #
# Approved-model execution (requires qualified runtime + CPU-masked env)
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def real_jpeg() -> bytes:
    return SUP.generate_valid_jpeg(width=320, height=240, color=(40, 160, 60))


def test_cp03_group_d_cucumber_classifier_and_detector_execute(real_jpeg):
    _require_real_execution()
    predictor = W.ApprovedModelPredictor()
    out = predictor.predict(crop="cucumber", raw_bytes=real_jpeg)
    prediction = out.prediction
    assert prediction["status"] == "classified"
    assert prediction["crop_type"] == "cucumber"
    assert prediction["model_version"] == "cucumber-model-v1.0.0"
    assert prediction["model_registry_key"] == "v1"
    assert prediction["predicted_class"] in (
        "Anthracnose", "Bacterial_Wilt", "Downy_Mildew", "Healthy",
        "Powdery_Mildew", "Gummy_Stem_Blight",
    )
    assert isinstance(prediction["confidence"], float)
    assert 0.0 < prediction["confidence"] <= 1.0
    assert out.decode["format"] == "JPEG"
    assert out.decode["oriented_width"] == 320 and out.decode["oriented_height"] == 240
    # Runtime identity confirms torch ran CPU-only with a single thread.
    runtime = W.runtime_identity()
    assert runtime["torch"]["torch_loaded"] is True
    assert runtime["torch"]["torch_cuda_available"] is False
    assert runtime["torch"]["torch_num_threads"] == 1
    assert runtime["cpu_policy_ok"] is True
    assert runtime["decoder"]["approved"] is True
    assert runtime["decoder_abi"]["abi_ok"] is True


def test_cp03_group_d_tomato_classifier_executes(real_jpeg):
    _require_real_execution()
    predictor = W.ApprovedModelPredictor()
    out = predictor.predict(crop="tomato", raw_bytes=real_jpeg)
    prediction = out.prediction
    assert prediction["status"] == "classified"
    assert prediction["crop_type"] == "tomato"
    assert prediction["model_version"] == "tomato-model-v1.0.0-integration"
    assert prediction["predicted_class"].startswith("Tomato___")
    assert isinstance(prediction["confidence"], float)
    assert 0.0 < prediction["confidence"] <= 1.0


def test_cp03_group_d_real_worker_path_cucumber(tmp_path, real_jpeg):
    """valid JPEG -> durable receipt -> admission -> claim -> real inference ->
    persisted terminal result -> authoritative readback."""
    _require_real_execution()
    service, bs, rs, js, admission, authority = _real_store(tmp_path, crop="cucumber")
    ingest = _ingest(service, admission, real_jpeg)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=SUP03._ListClock(),
        authority=authority,
        inference_authority=SUP03.default_inference_authority(ingest.receipt),
        predictor=W.ApprovedModelPredictor(), service=service,
        worker_id="worker-real-cucumber", lease_ttl_seconds=300.0,
    )
    run = worker.process(ingest.handoff, admission=admission)
    assert run.outcome == W.STATE_SUCCEEDED, (run.reason_code, run.detail)
    assert run.published is True and run.execution_class == REAL_MODEL_PREDICTION
    assert run.attempt == 1
    read_grant_id = SUP03.explicit_grant_id(
        worker.inference_authority, run.job_id,
        operation=SUP03.ADM.GRANT_OPERATION_READ_RESULT,
    )
    rb = worker.read_terminal_result(run.job_id, grant_id=read_grant_id)
    assert rb.found is True and rb.digest_ok is True
    payload = rb.payload
    assert payload["execution_class"] == REAL_MODEL_PREDICTION
    assert payload["predictor"] == "ApprovedModelPredictor"
    assert payload["state"] == W.STATE_SUCCEEDED
    assert payload["crop"] == "cucumber"
    assert payload["job_id"] == run.job_id
    assert payload["receipt_id"] == ingest.receipt.receipt_id
    assert payload["jpeg"]["bytes_sha256"] == hashlib.sha256(real_jpeg).hexdigest()
    assert payload["jpeg"]["byte_length"] == len(real_jpeg)
    assert payload["model"]["registry_pin"]["version"] == "cucumber-model-v1.0.0"
    assert payload["model"]["registry_pin"]["weights_sha256"] == (
        "22b80a1570ee071341eee00cb64b25834667388b0d97c08856721c93cb0bb0a0"
    )
    assert payload["model"]["registry_pin"]["detector_sha256"] == (
        "15d4399e4f20ff774969cab2c06495e13c96fb2365b707d3a278e54fcaf57ec2"
    )
    assert payload["model"]["artifacts"]["weights"]["sha256"] == (
        payload["model"]["registry_pin"]["weights_sha256"]
    )
    assert payload["runtime"]["torch"]["torch_cuda_available"] is False
    assert payload["runtime"]["torch"]["torch_num_threads"] == 1
    assert payload["runtime"]["cpu_policy_ok"] is True
    prediction = payload["prediction"]
    assert prediction["status"] == "classified"
    assert prediction["crop_type"] == "cucumber"
    assert prediction["predicted_class"] in payload["model"]["class_map"]["classes"]
    assert 0.0 < prediction["confidence"] <= 1.0
    # Durable job row is terminal with the exact attempts and fencing token.
    job = js.get_job(run.job_id)
    assert job.state == W.STATE_SUCCEEDED and job.terminal is True
    assert job.attempt == 1 and job.fencing_token == 1
    attempts = js.list_attempts(run.job_id)
    assert len(attempts) == 1 and attempts[0]["outcome"] == W.STATE_SUCCEEDED
    assert js.result_count() == 1
    # Second invocation is ALREADY_TERMINAL and publishes nothing new.
    again = worker.process(ingest.handoff, admission=admission)
    assert again.outcome == "ALREADY_TERMINAL"
    assert js.result_count() == 1


def test_cp03_group_d_real_worker_path_tomato(tmp_path, real_jpeg):
    _require_real_execution()
    authority = SUP03.make_tomato_authority()
    service, bs, rs, js, admission, authority = _real_store(
        tmp_path, authority=authority, crop="tomato",
        capture_id="cap-tomato-1", job_id="job-tomato-1", lease_id="lease-tomato-1",
    )
    ingest = _ingest(service, admission, real_jpeg)
    assert ingest.handoff["expected_model_version"] == "tomato-model-v1.0.0-integration"
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=SUP03._ListClock(),
        authority=authority,
        inference_authority=SUP03.default_inference_authority(ingest.receipt),
        predictor=W.ApprovedModelPredictor(), service=service,
        worker_id="worker-real-tomato", lease_ttl_seconds=300.0,
    )
    run = worker.process(ingest.handoff, admission=admission)
    assert run.outcome == W.STATE_SUCCEEDED, (run.reason_code, run.detail)
    assert run.published is True and run.execution_class == REAL_MODEL_PREDICTION
    read_grant_id = SUP03.explicit_grant_id(
        worker.inference_authority, run.job_id,
        operation=SUP03.ADM.GRANT_OPERATION_READ_RESULT,
    )
    rb = worker.read_terminal_result(run.job_id, grant_id=read_grant_id)
    assert rb.found is True and rb.digest_ok is True
    payload = rb.payload
    assert payload["execution_class"] == REAL_MODEL_PREDICTION
    assert payload["crop"] == "tomato"
    assert payload["model"]["registry_pin"]["version"] == "tomato-model-v1.0.0-integration"
    assert payload["model"]["registry_pin"]["weights_sha256"] == (
        "b5c498e22a2162f6a6ba84e45a7747426f65f1181325594dc771f0a9fa1184c7"
    )
    assert payload["runtime"]["torch"]["torch_cuda_available"] is False
    prediction = payload["prediction"]
    assert prediction["status"] == "classified"
    assert prediction["crop_type"] == "tomato"
    assert prediction["model_version"] == "tomato-model-v1.0.0-integration"
    assert prediction["predicted_class"] in payload["model"]["class_map"]["classes"]
    assert 0.0 < prediction["confidence"] <= 1.0
    assert js.result_count() == 1


def test_cp03_group_d_real_model_failure_never_fabricates_success(tmp_path, monkeypatch):
    """A model contract violation is a TERMINAL_FAILURE with null prediction."""
    _require_real_execution()
    service, bs, rs, js, admission, authority = _real_store(tmp_path, crop="cucumber")
    raw = SUP.generate_valid_jpeg()
    ingest = _ingest(service, admission, raw)
    # Force the approved wrapper to report a mismatched model version: the
    # worker must fail closed and publish NO prediction, not a corrected one.
    import agrisense.adapters as ADAPTERS

    real_predict = ADAPTERS.predict

    def wrong_version_predict(crop, image, version=None):
        result = real_predict(crop, image, version)
        result = dict(result)
        result["model_version"] = "cucumber-model-v0.0.0"
        return result

    monkeypatch.setattr(ADAPTERS, "predict", wrong_version_predict)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=SUP03._ListClock(),
        authority=authority,
        inference_authority=SUP03.default_inference_authority(ingest.receipt),
        predictor=W.ApprovedModelPredictor(), service=service,
    )
    run = worker.process(ingest.handoff, admission=admission)
    assert run.outcome == W.STATE_TERMINAL_FAILURE
    assert run.reason_code == "PREDICTION_CONTRACT_VIOLATION"
    read_grant_id = SUP03.explicit_grant_id(
        worker.inference_authority, run.job_id,
        operation=SUP03.ADM.GRANT_OPERATION_READ_RESULT,
    )
    rb = worker.read_terminal_result(run.job_id, grant_id=read_grant_id)
    assert rb.found and rb.digest_ok
    assert rb.payload["prediction"] is None
    assert rb.payload["execution_class"] == REAL_MODEL_PREDICTION
    assert rb.payload["failure"]["reason_code"] == "PREDICTION_CONTRACT_VIOLATION"
