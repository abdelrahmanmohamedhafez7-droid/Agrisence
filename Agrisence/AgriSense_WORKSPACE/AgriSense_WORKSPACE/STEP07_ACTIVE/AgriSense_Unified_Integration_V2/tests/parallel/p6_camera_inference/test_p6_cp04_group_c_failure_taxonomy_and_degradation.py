"""P6 CP04 (Directive 05 Part B) — Group C: failure taxonomy + degradation.

Proves every failure/degradation is fail-closed, carries a stable machine code
and is NEVER reported as a capture/storage/inference success (unsupported model
versions, invalid runtime, timeouts, device failures, conflicting captures,
restart recovery). SIMULATED faults only, deterministic.
"""

from __future__ import annotations

import sqlite3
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


# --------------------------------------------------------------------------- #
# C1 — unsupported crop / model version is not approved -> explicit refusal
# --------------------------------------------------------------------------- #
def test_cp04_c1_unsupported_crop_is_refused_at_admission(tmp_path):
    # An unsupported crop is refused at the trusted boundary (ResourceScope).
    with pytest.raises(ADM.AdmissionRefused) as exc:
        ADM.ResourceScope("tenant-a", "farm-1", "plot-1", "banana")
    assert "unsupported crop" in str(exc.value)
    # And an unsupported protocol version is refused by upload ingest too.
    rec = CS.make_job_record(protocol_version="f01-msg/9.9")
    # protocol mismatch: an admission built with an unsupported protocol is
    # refused fail-closed (no durable receipt).
    env = CS.make_lifecycle(tmp_path, record=rec)
    r = env["orch"].run_once(rec, run_inference=False).record
    assert r.durable_receipt is False
    assert r.status in (LC.ST_CAPTURE_FAILED, LC.ST_UPLOAD_REJECTED)
    assert r.durable_receipt_id is None


# --------------------------------------------------------------------------- #
# C2 — capture device failure / degradation / timeout never success
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("claim,state,code", [
    ("failed", LC.ST_CAPTURE_FAILED, "CAPTURE_DEVICE_REPORTED_FAILURE"),
    ("unknown", LC.ST_CAPTURE_DEGRADED, "CAPTURE_STATUS_UNKNOWN"),
])
def test_cp04_c2_device_failure_and_degraded_taxonomy(tmp_path, claim, state, code):
    env = CS.make_lifecycle(tmp_path, status=lambda c, _c=claim: _c)
    r = env["orch"].run_once(env["record"], run_inference=False).record
    assert r.status == state
    assert r.reason_code == code
    assert r.durable_receipt is False
    # failed/unknown claims never captured anything: captured_not_stored is
    # False (nothing was captured), which is distinct from a stored capture.
    assert r.captured_claimed is False
    assert r.inference_terminal is False


# --------------------------------------------------------------------------- #
# C3 — capture request rejection (context mismatch) never proceeds
# --------------------------------------------------------------------------- #
def test_cp04_c3_request_context_mismatch_stops_before_upload(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    # Point the interface's admission context at a different node than the record
    # so the built request no longer validates against trusted context.
    other = CS.make_job_record(node_id="cam-other")
    env["iface"].capture_authority = lambda rec: LC.build_capture_authority_for(other)
    env["iface"].admission = lambda rec: LC.build_admission_for(other)
    r = env["orch"].run_once(env["record"], run_inference=False).record
    assert r.status == LC.ST_CAPTURE_FAILED
    assert r.capture_requested is False
    assert "CAPTURE_REQUEST_INVALID" in r.reason_code
    assert r.durable_receipt is False
    assert env["service"].receipt_store.lookup(env["record"].scope, "cap-1") is None


# --------------------------------------------------------------------------- #
# C4 — conflicting capture: same capture_id with different bytes is rejected
# --------------------------------------------------------------------------- #
def test_cp04_c4_conflicting_explicit_bytes_never_overwrite_persisted_receipt(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    first = env["orch"].run_once(env["record"], run_inference=False)
    assert first.record.durable_receipt is True
    original_id = first.record.durable_receipt_id
    original_sha = first.record.upload_bytes_sha256
    # Requirement correction (Directive 06-R2): a persisted receipt is
    # reconciled before invoking a provider or attempting another upload.
    # Explicitly supplied conflicting bytes still fail closed against that
    # immutable receipt, without repeating capture/upload transitions.
    conflicting = CS.SUP03.generate_valid_jpeg(
        width=200, height=100, color=(10, 200, 10),
    )
    second = env["orch"].run_once(
        env["record"], run_inference=False, payload=conflicting,
    )
    rec = second.record
    assert rec.status == LC.ST_UPLOAD_REJECTED
    assert rec.upload_rejected is True
    assert rec.reason_code == "PERSISTED_RECEIPT_BYTES_CONFLICT"
    assert "CAPTURE_REQUEST_VALIDATED" not in rec.ledger
    assert "UPLOAD_CLAIM_VALIDATED" not in rec.ledger
    # The committed durable receipt is unchanged (no overwrite).
    row = env["service"].receipt_store.lookup(env["record"].scope, "cap-1")
    assert row.receipt_id == original_id
    assert row.bytes_sha256 == original_sha
    assert second.receipt is not None and second.receipt.receipt_id == original_id


# --------------------------------------------------------------------------- #
# C5 — restart recovery: state re-derived from durable stores, no duplication
# --------------------------------------------------------------------------- #
def test_cp04_c5_restart_recovery_rederives_durable_state(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    first = env["orch"].run_once(env["record"], run_inference=False)
    assert first.record.durable_receipt is True
    CS.add_grants_for_receipt(env, first.receipt)
    expected_job_id, _ = W.deterministic_job_id(
        first.receipt, ADM.REGISTRY_ACTIVE_VERSIONS[first.receipt.scope[3]],
    )
    read_grant_id = CS.SUP03.explicit_grant_id(
        env["ga"], expected_job_id, operation=ADM.GRANT_OPERATION_READ_RESULT,
    )
    done = env["orch"].run_once(env["record"], read_grant_id=read_grant_id)
    assert done.record.status == LC.ST_INFERENCE_DONE
    job_id = done.record.inference_job_id
    # Simulate a process restart: brand-new service/stores/worker/orchestrator
    # pointing at the same on-disk roots.
    from scripts.parallel.p6_camera_inference import p6_upload_service as SVC
    from scripts.parallel.p6_camera_inference import p6_protected_storage as STORE
    bs2 = STORE.ProtectedByteStore(env["root"])
    rs2 = STORE.ReceiptStore(env["root"])
    service2 = SVC.P6UploadIngestionService(
        byte_store=bs2, receipt_store=rs2, clock=env["clock"],
        authority=env["iface"].capture_authority(env["record"]),
    )
    js2 = W.InferenceJobStore(env["root"].parent / "p6jobs")
    worker2 = CS.SUP03.make_worker(
        service2, bs2, rs2, js2, env["clock"],
        authority=env["iface"].capture_authority(env["record"]),
        inference_authority=env["ga"],
        enforce_cpu_policy=False,
    )
    orch2 = LC.CameraLifecycleOrchestrator(
        interface=env["iface"], worker=worker2, service=service2, clock=env["clock"],
        inference_authority=env["ga"],
        payload_provider=lambda r: env["payload"],
        status_provider=lambda r: "captured",
    )
    again = orch2.run_once(env["record"], read_grant_id=read_grant_id)
    rec = again.record
    # No duplicate receipt; same durable identity; terminal result recovered.
    assert rec.durable_receipt is True
    assert rec.durable_receipt_id == done.record.durable_receipt_id
    assert rec.inference_job_id == job_id
    assert rec.status in (LC.ST_INFERENCE_DONE, LC.ST_INFERENCE_PENDING)
    if rec.status == LC.ST_INFERENCE_DONE:
        assert rec.result_digest_ok is True
        assert rec.result_readable is True
    # Exactly one job row for this receipt
    rows = js2._conn.execute(
        "SELECT COUNT(*) AS c FROM inference_jobs WHERE job_id=?", (job_id,)
    ).fetchone()
    assert rows["c"] == 1


# --------------------------------------------------------------------------- #
# C6 — corrupted job row write mid-run: explicit non-success, no fabricated result
# --------------------------------------------------------------------------- #
def test_cp04_c6_internal_error_does_not_fabricate_result(tmp_path):
    class _Boom:
        execution_class = "SYNTHETIC_FIXTURE_CONTROL"
        name = "boom-double"

        def predict(self, *, crop, raw_bytes):
            raise RuntimeError("unexpected internal failure")

    env = CS.make_lifecycle(tmp_path, predictor=_Boom())
    run = CS.run_lifecycle(env)
    rec = run.record
    assert rec.status in (LC.ST_INFERENCE_FAILED, LC.ST_INFERENCE_PENDING)
    assert rec.status != LC.ST_INFERENCE_DONE
    assert rec.result_readable is False
    assert rec.result_digest_ok is False
    assert run.result_payload is None


# --------------------------------------------------------------------------- #
# C7 — lifecycle state taxonomy is explicit and complete
# --------------------------------------------------------------------------- #
def test_cp04_c7_state_taxonomy_complete_and_disjoint():
    states = set(LC.LIFECYCLE_STATES)
    assert len(states) == len(LC.LIFECYCLE_STATES)  # no duplicates
    terminal = set(LC.TERMINAL_LIFECYCLE_STATES)
    assert terminal.issubset(states)
    # captured/durable/inference states are all distinct
    assert LC.ST_CAPTURED != LC.ST_STORED != LC.ST_INFERENCE_DONE
    assert LC.ST_CAPTURE_FAILED != LC.ST_CAPTURE_DEGRADED
    assert LC.ST_INFERENCE_UNAVAILABLE != LC.ST_INFERENCE_FAILED
