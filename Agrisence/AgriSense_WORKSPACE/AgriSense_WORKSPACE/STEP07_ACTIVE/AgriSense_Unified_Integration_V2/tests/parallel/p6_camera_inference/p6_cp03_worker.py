"""P6 CP03 (Directive 04) — out-of-process inference worker helper.

Run as a REAL separate Linux process by
`test_p6_cp03_worker_concurrency_and_crash.py`. Never collected by pytest
(name does not start with `test_`).

Modes
-----
* `run <config.json>` — ingest (idempotent) the deterministic fixture JPEG,
  receive the CP02 `p6-cp03-handoff/1.0`, run the CP03 worker with a
  SYNTHETIC_FIXTURE_CONTROL predictor and print one JSON result line.
  Deterministic failpoints use pipes only (no sleeps):
    `gate_stdin`  — print `{"ready": true}`, block on a 1-byte stdin read
                    (`G` releases) so N processes start together.
    `failpoint`   — `after_claim` / `before_publish`: print
                    `{"failpoint": <stage>, "pid": ...}` then block on stdin;
                    the parent delivers SIGKILL (real process death).
* `verify <config.json>` — FRESH process: opens the CP02 store and the CP03 job
  store from disk and prints the durable job state, attempt rows, event log,
  result count and a digest-verified authoritative readback.
* `recover <config.json>` — FRESH process at the configured clock runs
  `recover_expired()` and prints the recovered job ids.

The helper runs with the CPU-masked policy unset (fixture control only); it
passes `enforce_cpu_policy=False` explicitly and labels its predictor
SYNTHETIC_FIXTURE_CONTROL — it is NEVER real-model evidence.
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

SUP = SUP03.SUP
W = SUP03.W
STORE = SUP.STORE
SVC = SUP.SVC


def _emit(doc: dict) -> None:
    sys.stdout.write(json.dumps(doc, default=str) + "\n")
    sys.stdout.flush()


def _load(argv) -> dict:
    with open(argv[2], "r", encoding="utf-8") as fh:
        return json.load(fh)


def _clock(cfg: dict):
    return SUP.make_manual_clock(cfg.get("clock_utc", SUP.NOW_UTC))


def _make_failpoint(stage: str):
    def _callback():
        _emit({"failpoint": stage, "pid": os.getpid()})
        try:
            sys.stdin.buffer.read(1)
        except Exception:
            pass
        os._exit(88)

    return _callback


def _admission(cfg: dict):
    return SUP.make_admission(**(cfg.get("admission") or {}))


def _payload(cfg: dict) -> bytes:
    kind = cfg.get("payload", "valid_jpeg")
    if kind == "alt":
        return SUP.generate_valid_jpeg(color=(200, 30, 30))
    if kind.startswith("color:"):
        r, g, b = (int(x) for x in kind.split(":", 1)[1].split(","))
        return SUP.generate_valid_jpeg(color=(r, g, b))
    return SUP.generate_valid_jpeg()


def _open(cfg: dict):
    root = Path(cfg["root"])
    jobs_root = Path(cfg["job_root"])
    bs = STORE.ProtectedByteStore(root)
    rs = STORE.ReceiptStore(root)
    js = W.InferenceJobStore(jobs_root)
    return bs, rs, js


def cmd_run(cfg: dict) -> int:
    if cfg.get("gate_stdin"):
        _emit({"ready": True, "pid": os.getpid()})
        token = sys.stdin.buffer.read(1)
        if token != b"G":
            _emit({"error": "gate_closed_without_go", "token": token.hex()})
            return 3
    bs, rs, js = _open(cfg)
    clock = _clock(cfg)
    authority = SUP.default_authority()
    service = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=clock, authority=authority
    )
    admission = _admission(cfg)
    payload = _payload(cfg)
    envelope = SUP.make_upload_envelope(
        payload, version=admission.protocol_version,
        capture_id=admission.capture_id, node_id=admission.context.node_id,
        boot_id=admission.context.boot_id, session_id=admission.context.session_id,
        binding_revision=admission.context.binding_revision,
    )
    ingest = service.ingest(envelope, payload, admission=admission)
    if not ingest.accepted:
        _emit({"ingest_accepted": False, "reason_code": ingest.reason_code})
        js.close()
        rs.close()
        return 1
    stage = cfg.get("failpoint")
    predictor = SUP03.FixturePredictor(
        SUP03.prediction_for_crop(admission.scope.crop),
        crop=admission.scope.crop,
    )
    inference_authority = SUP03.default_inference_authority(ingest.receipt)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock, authority=authority,
        inference_authority=inference_authority,
        predictor=predictor, service=service,
        worker_id=cfg.get("worker_id", "worker-1"),
        lease_ttl_seconds=cfg.get("lease_ttl_seconds", 300.0),
        max_attempts=cfg.get("max_attempts", 3),
        enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
        after_claim_hook=_make_failpoint("after_claim") if stage == "after_claim" else None,
        before_publish_hook=_make_failpoint("before_publish") if stage == "before_publish" else None,
    )
    run = worker.process(ingest.handoff, admission=admission)
    read_grant_id = SUP03.explicit_grant_id(
        inference_authority, run.job_id, operation=SUP03.ADM.GRANT_OPERATION_READ_RESULT,
    ) if run.job_id else None
    rb = worker.read_terminal_result(run.job_id, grant_id=read_grant_id) if run.job_id else None
    _emit({
        "ingest_accepted": True,
        "ingest_idempotent": ingest.idempotent,
        "outcome": run.outcome,
        "reason_code": run.reason_code,
        "detail": run.detail,
        "state": run.state,
        "job_id": run.job_id,
        "attempt": run.attempt,
        "published": run.published,
        "result_digest": run.result_digest,
        "execution_class": run.execution_class,
        "readback_found": bool(rb and rb.found),
        "readback_digest_ok": bool(rb and rb.digest_ok),
        "readback_error": (rb.error if rb else ""),
        "payload_state": (rb.payload or {}).get("state") if rb else None,
        "job_state_now": (js.get_job(run.job_id).state if run.job_id and js.get_job(run.job_id) else None),
        "attempts_used": (js.get_job(run.job_id).attempt if run.job_id and js.get_job(run.job_id) else None),
    })
    js.close()
    rs.close()
    return 0


def cmd_verify(cfg: dict) -> int:
    bs, rs, js = _open(cfg)
    jobs = []
    with js._lock:
        rows = js._conn.execute(
            "SELECT job_id, state, terminal, fencing_token, attempt, worker_id, lease_id, "
            "reason_code FROM inference_jobs ORDER BY job_id"
        ).fetchall()
        for row in rows:
            jobs.append(dict(row))
    out = {
        "job_count": js.job_count(),
        "result_count": js.result_count(),
        "jobs": jobs,
        "attempts": {},
        "readback": None,
        "events": {},
    }
    for job in jobs:
        out["attempts"][job["job_id"]] = js.list_attempts(job["job_id"])
        out["events"][job["job_id"]] = [
            {"event": e["event"], "from": e["from_state"], "to": e["to_state"],
             "fencing_token": e["fencing_token"], "attempt": e["attempt"]}
            for e in js.list_events(job["job_id"])
        ]
    if jobs:
        rb = js.read_result(jobs[0]["job_id"])
        out["readback"] = {
            "found": rb.found,
            "digest_ok": rb.digest_ok,
            "state": rb.state,
            "stored_digest": rb.stored_digest,
            "computed_digest": rb.computed_digest,
            "error": rb.error,
            "payload_state": (rb.payload or {}).get("state") if rb.payload else None,
            "payload_execution_class": (rb.payload or {}).get("execution_class") if rb.payload else None,
            "payload_job_id": (rb.payload or {}).get("job_id") if rb.payload else None,
            "prediction_status": ((rb.payload or {}).get("prediction") or {}).get("status") if rb.payload else None,
        }
    js.close()
    rs.close()
    _emit(out)
    return 0


def cmd_recover(cfg: dict) -> int:
    bs, rs, js = _open(cfg)
    clock = _clock(cfg)
    recovered = js.recover_expired(W._utc_iso(clock.now()))
    _emit({"recovered": recovered, "job_count": js.job_count(), "result_count": js.result_count()})
    js.close()
    rs.close()
    return 0


def main(argv) -> int:
    if len(argv) < 3 or argv[1] not in ("run", "verify", "recover"):
        sys.stderr.write("usage: p6_cp03_worker.py run|verify|recover <config.json>\n")
        return 2
    cfg = _load(argv)
    if argv[1] == "run":
        return cmd_run(cfg)
    if argv[1] == "verify":
        return cmd_verify(cfg)
    return cmd_recover(cfg)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
