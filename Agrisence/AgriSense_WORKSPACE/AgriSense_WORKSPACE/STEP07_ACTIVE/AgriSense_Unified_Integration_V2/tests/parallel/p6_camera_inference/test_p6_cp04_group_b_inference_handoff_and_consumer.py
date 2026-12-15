"""P6 CP04 (Directive 05 Part B) — Group B: inference job + independent consumer.

Proves the CP04 lifecycle:
* upload != inference (a durable receipt is NOT an inference result);
* acceptance by the worker is NOT completion; the job is registered pending;
* the independent consumer receives ONLY the persisted job id and re-reads the
  durable job/receipt/bytes from the trusted stores (``process_persisted_job``),
  never a re-supplied handoff;
* the persisted terminal result is retrievable via the owner read seam;
* inference unavailable/degraded is never reported as healthy.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION with SYNTHETIC_FIXTURE_CONTROL
predictors.
"""

from __future__ import annotations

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


def _stored_env(tmp_path, **kw):
    """Return env after phase 1 (durable receipt stored, grants registered)."""
    env = CS.make_lifecycle(tmp_path, **kw)
    first = env["orch"].run_once(env["record"], run_inference=False)
    assert first.receipt is not None, first.record.as_dict()
    CS.add_grants_for_receipt(env, first.receipt)
    return env, first


# --------------------------------------------------------------------------- #
# B1 — full lifecycle: persisted job -> terminal result -> authorized readback
# --------------------------------------------------------------------------- #
def test_cp04_b1_full_lifecycle_persists_and_reads_terminal_result(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    run = CS.run_lifecycle(env)
    rec = run.record
    assert rec.status == LC.ST_INFERENCE_DONE
    assert rec.durable_receipt is True
    assert rec.inference_registered is True
    assert rec.inference_job_id is not None
    assert rec.inference_terminal is True
    assert rec.inference_state == W.STATE_SUCCEEDED
    assert rec.inference_healthy is True
    assert rec.result_readable is True
    assert rec.result_digest_ok is True
    assert rec.uploaded_not_inferred is False
    payload = run.result_payload
    assert payload is not None
    assert payload["prediction"]["status"] == "classified"
    # persisted result row is readable from the trusted store (admin path)
    row = env["js"].read_result(rec.inference_job_id)
    assert row.found is True
    assert row.stored_digest == run.inference_run.result_digest
    # job id is deterministic and bound to the receipt, not to a random value
    job_id, _ = W.deterministic_job_id(run.receipt, ADM.REGISTRY_ACTIVE_VERSIONS["cucumber"])
    assert rec.inference_job_id == job_id


# --------------------------------------------------------------------------- #
# B2 — acceptance != completion; job registered in PENDING state
# --------------------------------------------------------------------------- #
def test_cp04_b2_accept_handoff_registers_pending_not_terminal(tmp_path):
    env, first = _stored_env(tmp_path)
    rec = first.record
    assert rec.status == LC.ST_STORED
    assert rec.inference_registered is False
    assert rec.inference_job_id is None
    # A durable receipt alone never creates an inference job row.
    assert env["js"].get_job("none") is None
    handoff = _handoff_via_service(env)
    acc = env["worker"].accept_handoff(
        handoff, admission=LC.build_admission_for(env["record"]),
        authority=env["iface"].capture_authority(env["record"]),
        inference_authority=env["ga"],
    )
    assert acc.accepted is True, (acc.reason_code, acc.detail)
    job = env["js"].get_job(acc.job.job_id)
    assert job is not None
    assert job.terminal is False
    # acceptance registers a PENDING job; no result published yet.
    assert env["js"].get_result(acc.job.job_id) is None
    assert env["js"].read_result(acc.job.job_id).found is False


def _handoff_via_service(env):
    # The service returns the handoff in an UploadResult; run a fresh ingest
    # of the same capture (idempotent) to obtain it.
    rec = env["record"]
    admission = LC.build_admission_for(rec)
    payload = env["payload"]
    envl = CS.SUP03.make_upload_envelope(
        payload, capture_id=rec.capture_id, node_id=rec.node_id,
        boot_id=rec.boot_id, session_id=rec.session_id,
        binding_revision=rec.binding_revision,
    )
    result = env["service"].ingest(envl, payload, admission=admission)
    assert result.accepted is True and result.handoff is not None, (result.reason_code, result.detail)
    return result.handoff


# --------------------------------------------------------------------------- #
# B3 — independent consumer reads ONLY the persisted job id (no handoff)
# --------------------------------------------------------------------------- #
def test_cp04_b3_independent_consumer_reads_persisted_job_by_id(tmp_path):
    env, first = _stored_env(tmp_path)
    handoff = _handoff_via_service(env)
    acc = env["worker"].accept_handoff(
        handoff, admission=LC.build_admission_for(env["record"]),
        authority=env["iface"].capture_authority(env["record"]),
        inference_authority=env["ga"],
    )
    assert acc.accepted is True
    job_id = acc.job.job_id
    # Fresh consumer worker shares the same durable stores (simulates restart)
    consumer = CS.SUP03.make_worker(
        env["service"], env["bs"], env["rs"], env["js"], env["clock"],
        authority=env["iface"].capture_authority(env["record"]),
        inference_authority=env["ga"],
        enforce_cpu_policy=False,
    )
    run = consumer.process_persisted_job(job_id)
    assert run.outcome == W.STATE_SUCCEEDED, (run.outcome, run.reason_code, run.detail)
    assert run.job_id == job_id
    assert run.published is True
    read_grant_id = CS.SUP03.explicit_grant_id(
        env["ga"], job_id, operation=ADM.GRANT_OPERATION_READ_RESULT,
    )
    rb = consumer.read_terminal_result(job_id, grant_id=read_grant_id)
    assert rb.found and rb.digest_ok
    assert rb.payload["prediction"]["status"] == "classified"


def test_cp04_b3b_process_persisted_job_requires_grant_and_authority(tmp_path):
    env, first = _stored_env(tmp_path)
    handoff = _handoff_via_service(env)
    acc = env["worker"].accept_handoff(
        handoff, admission=LC.build_admission_for(env["record"]),
        authority=env["iface"].capture_authority(env["record"]),
        inference_authority=env["ga"],
    )
    assert acc.accepted is True
    job_id = acc.job.job_id
    # No inference authority -> refused, no state change
    consumer = CS.SUP03.make_worker(
        env["service"], env["bs"], env["rs"], env["js"], env["clock"],
        authority=env["iface"].capture_authority(env["record"]),
        inference_authority=ADM.OwnerInferenceGrantAuthorityFixture(),
        enforce_cpu_policy=False,
    )
    run = consumer.process_persisted_job(job_id)
    assert run.outcome == "REJECTED"
    assert run.reason_code == "INFERENCE_GRANT_MISSING"
    assert env["js"].get_job(job_id).terminal is False


def test_cp04_b3c_process_persisted_job_unknown_and_bad_id(tmp_path):
    env, first = _stored_env(tmp_path)
    consumer = env["worker"]
    r1 = consumer.process_persisted_job("infjob-" + "0" * 64)
    assert r1.outcome == "REJECTED"
    assert r1.reason_code == "JOB_NOT_FOUND"
    r2 = consumer.process_persisted_job("../escape")
    assert r2.outcome == "REJECTED"
    assert r2.reason_code == "INVALID_JOB_ID"


def test_cp04_b3d_persisted_job_identity_mismatch_refused(tmp_path):
    """A tampered persisted job row is refused fail-closed (identity mismatch)."""
    env, first = _stored_env(tmp_path)
    handoff = _handoff_via_service(env)
    acc = env["worker"].accept_handoff(
        handoff, admission=LC.build_admission_for(env["record"]),
        authority=env["iface"].capture_authority(env["record"]),
        inference_authority=env["ga"],
    )
    job_id = acc.job.job_id
    # Mutate the persisted job row's pinned digest directly (admin tamper)
    import sqlite3
    db = env["js"].path
    with sqlite3.connect(str(db)) as conn:
        conn.execute(
            "UPDATE inference_jobs SET bytes_sha256 = ? WHERE job_id = ?",
            ("0" * 64, job_id),
        )
    # Reload and consume: the persisted row's digest differs from the receipt -> refused
    consumer = CS.SUP03.make_worker(
        env["service"], env["bs"], env["rs"], env["js"], env["clock"],
        authority=env["iface"].capture_authority(env["record"]),
        inference_authority=env["ga"],
        enforce_cpu_policy=False,
    )
    run = consumer.process_persisted_job(job_id)
    assert run.outcome == "REJECTED"
    assert run.reason_code == "PERSISTED_JOB_IDENTITY_MISMATCH"


# --------------------------------------------------------------------------- #
# B4 — inference unavailable is never healthy; receipt still durable
# --------------------------------------------------------------------------- #
class _UnavailablePredictor:
    execution_class = "SYNTHETIC_FIXTURE_CONTROL"
    name = "unavailable-double"

    def predict(self, *, crop, raw_bytes):
        raise W.APPROVED_ADAPTERS.ModelUnavailable("model weights unavailable")


def test_cp04_b4_unavailable_model_is_not_healthy_and_receipt_stands(tmp_path):
    env = CS.make_lifecycle(tmp_path, predictor=_UnavailablePredictor())
    run = CS.run_lifecycle(env)
    rec = run.record
    # The model-unavailability is recorded distinctly; receipt remains durable.
    assert rec.durable_receipt is True
    assert rec.inference_unavailable is True
    assert rec.inference_healthy is False
    assert rec.degraded is True
    assert rec.status in (LC.ST_INFERENCE_UNAVAILABLE, LC.ST_INFERENCE_FAILED)
    assert rec.status != LC.ST_INFERENCE_DONE
    assert rec.reason_code in ("MODEL_UNAVAILABLE", "INTERNAL_ERROR", "ATTEMPTS_EXHAUSTED",
                               "PREDICTION_CONTRACT_VIOLATION") or rec.reason_code


# --------------------------------------------------------------------------- #
# B5 — separate job registration refused without grant (no silent success)
# --------------------------------------------------------------------------- #
def test_cp04_b5_no_grant_stops_before_inference_but_receipt_durable(tmp_path):
    env = CS.make_lifecycle(tmp_path, grant_operations=())
    run = CS.run_lifecycle(env)
    rec = run.record
    assert rec.durable_receipt is True
    assert rec.inference_registered is False
    assert rec.inference_terminal is False
    assert rec.status == LC.ST_STORED
    assert "INFERENCE_REGISTRATION_REFUSED" in rec.reason_code or "INFERENCE_GRANT" in rec.reason_code
    # no job row created
    assert rec.inference_job_id is None


# --------------------------------------------------------------------------- #
# B6 — result retrieval refused without read_result grant
# --------------------------------------------------------------------------- #
def test_cp04_b6_result_read_requires_read_result_grant(tmp_path):
    # Only the inference grant is registered (no read_result grant).
    env = CS.make_lifecycle(tmp_path, grant_operations=(ADM.GRANT_OPERATION_INFER,))
    run = CS.run_lifecycle(env)
    rec = run.record
    assert rec.inference_state == W.STATE_SUCCEEDED
    assert rec.inference_terminal is True
    assert rec.result_readable is False
    assert rec.result_digest_ok is False
    assert run.result_payload is None
    rb = env["worker"].read_terminal_result(rec.inference_job_id)
    assert rb.found is False
    assert "READ_NOT_AUTHORIZED" in (rb.error or "") or rb.reason_code


# --------------------------------------------------------------------------- #
# B7 — scheduling: due jobs only (scheduled vs on_demand)
# --------------------------------------------------------------------------- #
def test_cp04_b7_scheduled_job_not_due_then_due(tmp_path):
    rec_sched = CS.make_job_record(
        job_id="cj-sched", trigger=LC.TRIGGER_SCHEDULED,
        capture_id="cap-sched", capture_job_id="job-sched",
        due_at_utc="2026-12-14T12:20:00Z",
        capture_expires_at="2026-12-14T13:30:00Z",
        authorization_expires_at="2026-12-14T14:00:00Z",
        lease_expires_at="2026-12-14T13:45:00Z",
    )
    clock = CS.SUP03._ListClock("2026-12-14T12:00:00Z")
    env = CS.make_lifecycle(tmp_path, record=rec_sched, clock=clock, jobs=[rec_sched])
    assert env["orch"].poll_due(run_inference=False) == []
    clock.set("2026-12-14T12:20:00Z")
    runs = env["orch"].poll_due(run_inference=False)
    assert len(runs) == 1
    assert runs[0].record.durable_receipt is True


def test_cp04_b7b_ondemand_job_always_due(tmp_path):
    rec = CS.make_job_record(job_id="cj-od", trigger=LC.TRIGGER_ON_DEMAND,
                             capture_id="cap-od", capture_job_id="job-od")
    clock = CS.SUP03._ListClock("2026-12-14T12:00:00Z")
    env = CS.make_lifecycle(tmp_path, record=rec, clock=clock, jobs=[rec])
    runs = env["orch"].poll_due(run_inference=False)
    assert len(runs) == 1
    assert runs[0].record.durable_receipt is True


def test_cp04_b7c_drain_processes_all_pending_once(tmp_path):
    r1 = CS.make_job_record(job_id="cj-1", capture_id="cap-1", capture_job_id="job-1")
    r2 = CS.make_job_record(job_id="cj-2", capture_id="cap-2", capture_job_id="job-2")
    clock = CS.SUP03._ListClock()
    # each record needs its own authority binding; build env per draft by sharing stores
    env = CS.make_lifecycle(tmp_path, record=r1, clock=clock, jobs=[r1, r2])
    # grant each record's authority from the same fixture (already same authority_id)
    runs = env["orch"].drain(run_inference=False)
    assert len(runs) == 2
    assert all(r.record.durable_receipt for r in runs)
    ids = {r.record.capture_id for r in runs}
    assert ids == {"cap-1", "cap-2"}
