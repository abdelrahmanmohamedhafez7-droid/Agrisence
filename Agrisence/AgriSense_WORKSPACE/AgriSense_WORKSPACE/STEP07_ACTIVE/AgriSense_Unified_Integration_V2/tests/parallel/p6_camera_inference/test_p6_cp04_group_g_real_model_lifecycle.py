"""P6 CP04 (Directive 05 Part B) — Group G: approved real-model lifecycle.

Two evidence classes are separated:
* ACTUAL_APPROVED_MODEL_EXECUTION — runs the approved wrapper (cucumber +
  tomato classifier via `agrisense.images.read_upload` / `agrisense.adapters.
  predict`) through the CP04 lifecycle under the CPU-masked policy. REQUIRES
  the qualified consuming runtime (torch/torchvision/ultralytics/numpy/Pillow)
  and the CPU-masked env; skipped with the missing dependency otherwise
  (never faked).
* SYNTHETIC_FIXTURE_CONTROL — CPU-policy refusal / provenance tests that hold
  everywhere (never real-model evidence).

Generated deterministic JPEGs only; predictions are verbatim model outputs and
NOT diagnoses.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp04_support as CS  # noqa: E402

LC = CS.LC
W = CS.W
ADM = CS.ADM
SUP = CS.SUP
SUP03 = CS.SUP03

REAL_MODEL = "ACTUAL_APPROVED_MODEL_EXECUTION"


def _approved_runtime_state() -> tuple[bool, str]:
    for module_name in ("torch", "torchvision", "ultralytics", "numpy"):
        if importlib.util.find_spec(module_name) is None:
            return False, f"approved runtime dependency missing: {module_name}"
    return True, ""


def _require_real_execution():
    ok_runtime, why = _approved_runtime_state()
    if not ok_runtime:
        pytest.skip(why)
    ok_policy, violations = W.cpu_policy_check()
    if not ok_policy:
        pytest.skip("CPU-masked policy env not set: " + "; ".join(violations))


def _masked_env(monkeypatch):
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "-1")
    monkeypatch.setenv("YOLO_AUTOINSTALL", "False")
    monkeypatch.setenv("OMP_NUM_THREADS", "1")
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "1")
    monkeypatch.setenv("AGRISENSE_TORCH_THREADS", "1")


def _real_lifecycle(tmp_path, *, crop="cucumber", capture_id="cap-1",
                    capture_job_id="job-1"):
    from scripts.parallel.p6_camera_inference import p6_upload_service as SVC
    from scripts.parallel.p6_camera_inference import p6_protected_storage as STORE
    record = CS.make_job_record(
        job_id=f"cj-{crop}", trigger=LC.TRIGGER_ON_DEMAND,
        scope=ADM.ResourceScope("tenant-a", "farm-1", "plot-1", crop),
        capture_id=capture_id, capture_job_id=capture_job_id,
    )
    clock = SUP03._ListClock()
    iface = LC.OwnerCameraFixtureInterface(jobs=[record])
    root = tmp_path / "p6store"
    tmp_path.mkdir(mode=0o700, parents=True, exist_ok=True)
    root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(root, 0o700)
    bs = STORE.ProtectedByteStore(root)
    rs = STORE.ReceiptStore(root)
    service = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=clock,
        authority=iface.capture_authority(record),
    )
    jobs_root = tmp_path / "p6jobs"
    jobs_root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(jobs_root, 0o700)
    js = W.InferenceJobStore(jobs_root)
    ga = ADM.OwnerInferenceGrantAuthorityFixture()
    payload = SUP03.generate_valid_jpeg()
    worker = SUP03.make_worker(
        service, bs, rs, js, clock,
        authority=iface.capture_authority(record),
        inference_authority=ga,
        approved=True,
        enforce_cpu_policy=True,
    )
    orch = LC.CameraLifecycleOrchestrator(
        interface=iface, worker=worker, service=service, clock=clock,
        inference_authority=ga,
        payload_provider=lambda r: payload,
        status_provider=lambda r: "captured",
        enforce_cpu_policy=True,
    )
    env = {
        "record": record, "clock": clock, "service": service, "bs": bs,
        "rs": rs, "js": js, "root": root, "iface": iface, "payload": payload,
        "ga": ga, "worker": worker, "orch": orch,
        "grant_operations": (ADM.GRANT_OPERATION_INFER, ADM.GRANT_OPERATION_READ_RESULT),
    }
    return env


# --------------------------------------------------------------------------- #
# G1 — real cucumber + tomato lifecycle via approved path
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("crop", ["cucumber", "tomato"])
def test_cp04_g1_real_model_lifecycle_approved_path(tmp_path, monkeypatch, crop):
    _require_real_execution()
    _masked_env(monkeypatch)
    env = _real_lifecycle(tmp_path, crop=crop)
    run = CS.run_lifecycle(env)
    rec = run.record
    assert rec.status == LC.ST_INFERENCE_DONE, (rec.status, rec.reason_code, rec.detail)
    assert rec.durable_receipt is True
    assert rec.inference_terminal is True
    assert rec.inference_state == W.STATE_SUCCEEDED
    assert rec.result_readable is True and rec.result_digest_ok is True
    payload = run.result_payload
    assert payload is not None
    exec_info = payload.get("execution") or {}
    # The persisted provenance binds the trusted approved path; the declared
    # class matches the trusted class (R13).
    assert exec_info.get("declared_execution_class") == W.EXECUTION_CLASS_REAL
    assert exec_info.get("declared_matches_trusted") is True
    assert payload.get("execution_class") == W.EXECUTION_CLASS_REAL
    # verbatim model prediction (NOT a diagnosis); must be classified/inconclusive
    pred = payload.get("prediction") or {}
    assert pred.get("status") in ("classified", "inconclusive")
    assert pred.get("crop_type") == crop
    if pred.get("status") == "classified":
        # verbatim model output: predicted_class is a registry class
        assert isinstance(pred.get("predicted_class"), str) and pred["predicted_class"]
        assert isinstance(pred.get("confidence"), (int, float)) and pred["confidence"] > 0.0


# --------------------------------------------------------------------------- #
# G2 — CPU policy violation refuses real-model execution (never healthy)
# --------------------------------------------------------------------------- #
def test_cp04_g2_cpu_policy_violation_refuses_real_model(tmp_path, monkeypatch):
    if W.cpu_policy_check()[0]:
        pytest.skip("CPU-masked policy already satisfied in this environment")
    # A real-model worker (approved predictor + enforce_cpu_policy=True) must
    # refuse with RUNTIME_POLICY_VIOLATION and record no healthy inference.
    from scripts.parallel.p6_camera_inference import p6_upload_service as SVC
    from scripts.parallel.p6_camera_inference import p6_protected_storage as STORE
    record = CS.make_job_record()
    clock = SUP03._ListClock()
    iface = LC.OwnerCameraFixtureInterface(jobs=[record])
    root = tmp_path / "p6store"
    tmp_path.mkdir(mode=0o700, parents=True, exist_ok=True)
    root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(root, 0o700)
    bs = STORE.ProtectedByteStore(root)
    rs = STORE.ReceiptStore(root)
    service = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=clock,
        authority=iface.capture_authority(record),
    )
    jobs_root = tmp_path / "p6jobs"
    jobs_root.mkdir(mode=0o700, exist_ok=True)
    os.chmod(jobs_root, 0o700)
    js = W.InferenceJobStore(jobs_root)
    ga = ADM.OwnerInferenceGrantAuthorityFixture()
    payload = SUP03.generate_valid_jpeg()
    worker = SUP03.make_worker(
        service, bs, rs, js, clock,
        authority=iface.capture_authority(record),
        inference_authority=ga,
        approved=True,
        enforce_cpu_policy=True,
    )
    orch = LC.CameraLifecycleOrchestrator(
        interface=iface, worker=worker, service=service, clock=clock,
        inference_authority=ga,
        payload_provider=lambda r: payload,
        status_provider=lambda r: "captured",
        enforce_cpu_policy=True,
    )
    env = {
        "record": record, "clock": clock, "service": service, "bs": bs,
        "rs": rs, "js": js, "root": root, "iface": iface, "payload": payload,
        "ga": ga, "worker": worker, "orch": orch,
        "grant_operations": (ADM.GRANT_OPERATION_INFER, ADM.GRANT_OPERATION_READ_RESULT),
    }
    run = CS.run_lifecycle(env)
    rec = run.record
    # Receipt still durable; inference refused as unavailable/degraded.
    assert rec.durable_receipt is True
    assert rec.inference_healthy is not True
    assert rec.status != LC.ST_INFERENCE_DONE or rec.inference_state != W.STATE_SUCCEEDED
    assert run.result_payload is None or rec.reason_code == "RUNTIME_POLICY_VIOLATION"
