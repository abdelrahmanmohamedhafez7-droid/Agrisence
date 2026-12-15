"""P6 CP04 (Directive 05 Part B) — out-of-process camera lifecycle helper.

Run as a REAL separate Linux process by the CP04 group F restart / concurrency
tests. Never collected by pytest (name does not start with ``test_``).

Modes
-----
* ``phase1 <config.json>`` — capture_request -> capture_status -> upload ->
  durable receipt; prints ONE JSON line (receipt id/sha/len, durable flag).
* ``register <config.json>`` — registers the deterministic PENDING inference job
  from the durable receipt (the only step holding the upload handoff).
* ``phase2 <config.json>`` — independent consumer: builds NO handoff, receives
  ONLY the deterministic job id (recomputing it from the trusted receipt in
  the durable store) plus owner grants (from the fixture config), calls
  ``process_persisted_job`` on a FRESH worker, optionally reads the terminal
  result; prints ONE JSON line.
* ``verify <config.json>`` — FRESH process: reopens the CP02 + CP03 durable
  stores from disk and prints job/result counts, the job row state and a
  digest-verified authorized readback; NEVER mutates.

Fixture control only: the SYNTHETIC_FIXTURE_CONTROL predictor is used and the
CPU-masked policy is unset; this helper is NEVER real-model evidence.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402
import p6_cp04_support as CS  # noqa: E402

LC = CS.LC
W = SUP03.W
STORE = SUP03.STORE
SVC = SUP03.SVC
ADM = SUP03.ADM


def _emit(doc: dict) -> None:
    sys.stdout.write(json.dumps(doc, default=str) + "\n")
    sys.stdout.flush()


def _load(argv) -> dict:
    with open(argv[2], "r", encoding="utf-8") as fh:
        return json.load(fh)


def _open(cfg: dict):
    root = Path(cfg["root"])
    jobs_root = Path(cfg["job_root"])
    bs = STORE.ProtectedByteStore(root)
    rs = STORE.ReceiptStore(root)
    js = W.InferenceJobStore(jobs_root)
    return bs, rs, js


def _close(js, rs, bs) -> None:
    for store in (js, rs, bs):
        close = getattr(store, "close", None)
        if callable(close):
            close()


def _clock(cfg: dict):
    return SUP03._ListClock(cfg.get("clock_utc", SUP03.NOW_UTC))


def _record(cfg: dict):
    return CS.make_job_record(
        job_id=cfg.get("job_id", "cj-1"),
        trigger=cfg.get("trigger", LC.TRIGGER_ON_DEMAND),
        capture_id=cfg.get("capture_id", "cap-1"),
        capture_job_id=cfg.get("capture_job_id", "job-1"),
        lease_id=cfg.get("lease_id", "lease-1"),
        protocol_version=cfg.get("protocol_version", CS.V2),
    )


def _payload(cfg: dict) -> bytes:
    kind = cfg.get("payload", "valid_jpeg")
    if kind.startswith("color:"):
        r, g, b = (int(x) for x in kind.split(":", 1)[1].split(","))
        return SUP03.generate_valid_jpeg(color=(r, g, b))
    if kind == "malformed":
        return SUP03.SUP.generate_malformed_truncated_with_eoi()
    return SUP03.generate_valid_jpeg()


def _build_service(cfg: dict, bs, rs, js, clock, record, ga):
    iface = LC.OwnerCameraFixtureInterface(jobs=[record])
    service = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=clock,
        authority=iface.capture_authority(record),
    )
    worker = SUP03.make_worker(
        service, bs, rs, js, clock,
        authority=iface.capture_authority(record),
        inference_authority=ga,
        enforce_cpu_policy=False,
    )
    orch = LC.CameraLifecycleOrchestrator(
        interface=iface, worker=worker, service=service, clock=clock,
        inference_authority=ga,
        payload_provider=lambda r: _payload(cfg),
        status_provider=lambda r: cfg.get("capture_status", "captured"),
    )
    return iface, service, worker, orch


def _grant_authority(cfg: dict, receipt=None):
    ga = ADM.OwnerInferenceGrantAuthorityFixture()
    if receipt is not None:
        for op in (ADM.GRANT_OPERATION_INFER, ADM.GRANT_OPERATION_READ_RESULT):
            ga.add_grant(SUP03.grant_for_receipt(receipt, operation=op))
    return ga


def cmd_phase1(cfg: dict) -> int:
    bs, rs, js = _open(cfg)
    clock = _clock(cfg)
    record = _record(cfg)
    ga = ADM.OwnerInferenceGrantAuthorityFixture()
    iface, service, worker, orch = _build_service(cfg, bs, rs, js, clock, record, ga)
    run = orch.run_once(record, run_inference=False)
    rec = run.record
    _emit({
        "phase": "phase1",
        "status": rec.status,
        "durable_receipt": rec.durable_receipt,
        "durable_receipt_id": rec.durable_receipt_id,
        "upload_bytes_sha256": rec.upload_bytes_sha256,
        "upload_byte_length": rec.upload_byte_length,
        "captured_claimed": rec.captured_claimed,
        "upload_rejected": rec.upload_rejected,
        "reason_code": rec.reason_code,
        "pid": os.getpid(),
    })
    _close(js, rs, bs)
    return 0


def cmd_register(cfg: dict) -> int:
    """Register the deterministic inference job (pending) from the durable receipt.

    This is the only step that holds the upload handoff; afterwards the job is
    persisted and an independent consumer needs ONLY the job id.
    """
    bs, rs, js = _open(cfg)
    clock = _clock(cfg)
    record = _record(cfg)
    iface = LC.OwnerCameraFixtureInterface(jobs=[record])
    service = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=clock,
        authority=iface.capture_authority(record),
    )
    receipt = rs.lookup(record.scope, record.capture_id)
    if receipt is None:
        _emit({"phase": "register", "error": "RECEIPT_NOT_FOUND", "pid": os.getpid()})
        _close(js, rs, bs)
        return 1
    ga = _grant_authority(cfg, receipt)
    worker = SUP03.make_worker(
        service, bs, rs, js, clock,
        authority=iface.capture_authority(record),
        inference_authority=ga,
        enforce_cpu_policy=False,
    )
    payload = _payload(cfg)
    envelope = SUP03.make_upload_envelope(
        payload, capture_id=record.capture_id, node_id=record.node_id,
        boot_id=record.boot_id, session_id=record.session_id,
        binding_revision=record.binding_revision,
    )
    admission = LC.build_admission_for(record)
    ingest = service.ingest(envelope, payload, admission=admission)
    if not ingest.accepted or ingest.handoff is None:
        _emit({"phase": "register", "error": f"INGEST_FAILED:{ingest.reason_code}", "pid": os.getpid()})
        _close(js, rs, bs)
        return 1
    acc = worker.accept_handoff(
        ingest.handoff, admission=admission,
        authority=iface.capture_authority(record), inference_authority=ga,
    )
    _emit({
        "phase": "register",
        "accepted": bool(acc.accepted),
        "reason_code": acc.reason_code,
        "detail": acc.detail,
        "job_id": acc.job.job_id if acc.job else None,
        "job_terminal": bool(acc.job.terminal) if acc.job else None,
        "result_published": bool(js.get_result(acc.job.job_id)) if acc.job else None,
        "pid": os.getpid(),
    })
    _close(js, rs, bs)
    return 0 if acc.accepted else 1


def cmd_phase2(cfg: dict) -> int:
    bs, rs, js = _open(cfg)
    clock = _clock(cfg)
    record = _record(cfg)
    iface = LC.OwnerCameraFixtureInterface(jobs=[record])
    service = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=clock,
        authority=iface.capture_authority(record),
    )
    receipt = rs.lookup(record.scope, record.capture_id)
    if receipt is None:
        _emit({"phase": "phase2", "error": "RECEIPT_NOT_FOUND", "pid": os.getpid()})
        _close(js, rs, bs)
        return 1
    ga = _grant_authority(cfg, receipt)
    worker = SUP03.make_worker(
        service, bs, rs, js, clock,
        authority=iface.capture_authority(record),
        inference_authority=ga,
        enforce_cpu_policy=False,
        worker_id=cfg.get("worker_id", "worker-1"),
    )
    # The independent consumer receives ONLY the deterministic job id; NO handoff.
    job_id, _ = W.deterministic_job_id(
        receipt, ADM.REGISTRY_ACTIVE_VERSIONS[receipt.scope[3]]
    )
    run = worker.process_persisted_job(job_id)
    read_grant_id = SUP03.explicit_grant_id(
        ga, job_id, operation=ADM.GRANT_OPERATION_READ_RESULT,
    )
    rb = worker.read_terminal_result(job_id, grant_id=read_grant_id) if run.job_id else None
    _emit({
        "phase": "phase2",
        "job_id": job_id,
        "outcome": run.outcome,
        "reason_code": run.reason_code,
        "detail": run.detail,
        "published": run.published,
        "result_digest": run.result_digest,
        "readback_found": bool(rb and rb.found),
        "readback_digest_ok": bool(rb and rb.digest_ok),
        "payload_state": (rb.payload or {}).get("state") if rb else None,
        "pid": os.getpid(),
    })
    _close(js, rs, bs)
    return 0


def cmd_verify(cfg: dict) -> int:
    bs, rs, js = _open(cfg)
    clock = _clock(cfg)
    record = _record(cfg)
    iface = LC.OwnerCameraFixtureInterface(jobs=[record])
    receipt = rs.lookup(record.scope, record.capture_id)
    out = {
        "phase": "verify",
        "job_count": js.job_count(),
        "result_count": js.result_count(),
        "receipt_found": receipt is not None,
        "receipt_id": receipt.receipt_id if receipt else None,
        "receipt_status": receipt.status if receipt else None,
        "readback": None,
        "pid": os.getpid(),
    }
    with js._lock:
        rows = js._conn.execute(
            "SELECT job_id, state, terminal, attempt, reason_code FROM inference_jobs"
        ).fetchall()
    out["jobs"] = [dict(r) for r in rows]
    if rows:
        job_id = rows[0]["job_id"]
        service = SVC.P6UploadIngestionService(
            byte_store=bs, receipt_store=rs, clock=clock,
            authority=iface.capture_authority(record),
        )
        ga = _grant_authority(cfg, receipt)
        worker = SUP03.make_worker(
            service, bs, rs, js, clock,
            authority=iface.capture_authority(record),
            inference_authority=ga,
            enforce_cpu_policy=False,
        )
        read_grant_id = SUP03.explicit_grant_id(
            ga, job_id, operation=ADM.GRANT_OPERATION_READ_RESULT,
        )
        rb = worker.read_terminal_result(job_id, grant_id=read_grant_id)
        out["readback"] = {
            "found": rb.found, "digest_ok": rb.digest_ok,
            "authorized": rb.authorized, "reason_code": rb.reason_code,
            "state": rb.state,
            "stored_digest": rb.stored_digest,
            "computed_digest": rb.computed_digest,
            "payload_state": (rb.payload or {}).get("state") if rb.payload else None,
            "prediction_status": ((rb.payload or {}).get("prediction") or {}).get("status")
            if rb.payload else None,
        }
    _close(js, rs, bs)
    _emit(out)
    return 0


def main(argv) -> int:
    if len(argv) < 3 or argv[1] not in ("phase1", "register", "phase2", "verify"):
        sys.stderr.write(
            "usage: p6_cp04_worker.py phase1|register|phase2|verify <config.json>\n")
        return 2
    cfg = _load(argv)
    if argv[1] == "phase1":
        return cmd_phase1(cfg)
    if argv[1] == "register":
        return cmd_register(cfg)
    if argv[1] == "phase2":
        return cmd_phase2(cfg)
    return cmd_verify(cfg)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
