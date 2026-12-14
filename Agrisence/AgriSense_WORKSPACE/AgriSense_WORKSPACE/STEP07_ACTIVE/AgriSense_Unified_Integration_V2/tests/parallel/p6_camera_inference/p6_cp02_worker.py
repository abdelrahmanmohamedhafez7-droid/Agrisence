"""P6 CP02-CORRECTIVE (P6-R09) — out-of-process ingestion/verification worker.

Run as a REAL separate Linux process by
`test_p6_cp02_corrective_process_crash_consistency.py`. It is never collected
by pytest (the name does not start with `test_`).

Modes
-----
* `ingest <config.json>` — builds the stores from disk, performs ONE real
  `P6UploadIngestionService.ingest`, optionally with a deterministic
  failpoint. Failpoint staging uses pipes only (no sleeps):
    1. write one JSON line `{"failpoint": <stage>, "pid": ...}` to stdout and
       flush (the parent blocks on `select`+readline until it arrives);
    2. block on `stdin` read (the parent holds the write end open and then
       delivers SIGKILL — real process death, not a Python exception).
  With `gate_stdin`, the worker prints `{"ready": true}`, then blocks on a
  1-byte stdin read until the parent writes the go byte (deterministic start
  barrier over pipes for the concurrent cases; no timing sleeps).
* `verify <config.json>` — a FRESH process opens the stores from disk and
  prints a JSON snapshot: receipt row, stored-byte digest/length, orphan scan,
  conflict count, DB row count, remaining files. Crash state is therefore
  verified from a new process, never from in-memory state of the dead one.

No power-loss qualification is claimed: only process death + filesystem state
as observed by a subsequent process.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

STORE = SUP.STORE
SVC = SUP.SVC


def _load_config(argv) -> dict:
    with open(argv[2], "r", encoding="utf-8") as fh:
        return json.load(fh)


def _emit(doc: dict) -> None:
    sys.stdout.write(json.dumps(doc) + "\n")
    sys.stdout.flush()


def _make_failpoint(stage: str):
    def _callback():
        # Stage marker over a pipe, then block on stdin until the parent kills
        # this process with SIGKILL (never a Python exception).
        _emit({"failpoint": stage, "pid": os.getpid()})
        try:
            sys.stdin.buffer.read(1)
        except Exception:
            pass
        # Parent closed stdin without a kill: still die hard inside the
        # failpoint so the on-disk state is identical to a crash.
        os._exit(88)

    return _callback


def _payload(cfg: dict) -> bytes:
    kind = cfg.get("payload", "valid_jpeg")
    if kind == "malformed":
        return SUP.generate_malformed_truncated_with_eoi()
    if kind == "alt":
        return SUP.generate_valid_jpeg(color=(200, 30, 30))
    return SUP.generate_valid_jpeg()


def _admission(cfg: dict):
    return SUP.make_admission(**cfg.get("admission", {}))


def cmd_ingest(cfg: dict) -> int:
    root = Path(cfg["root"])
    if cfg.get("gate_stdin"):
        # Deterministic start barrier over stdin/stdout pipes (no timing sleep):
        # signal readiness, then block until the parent writes one go byte.
        _emit({"ready": True, "pid": os.getpid()})
        token = sys.stdin.buffer.read(1)
        if token != b"G":
            _emit({"error": "gate_closed_without_go", "token": token.hex()})
            return 3
    stage = cfg.get("failpoint")
    failpoints = {}
    if stage:
        failpoints[stage] = _make_failpoint(stage)
    clock = SUP.make_clock(cfg.get("clock_utc", SUP.NOW_UTC))
    authority = SUP.default_authority()
    bs = STORE.ProtectedByteStore(root)
    rs = STORE.ReceiptStore(root)
    service = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=clock, authority=authority,
        before_byte_store=failpoints.get("before_byte_store"),
        before_receipt_commit=failpoints.get("before_receipt_commit"),
        after_receipt_insert=failpoints.get("after_receipt_insert"),
        before_response=failpoints.get("before_response"),
    )
    admission = _admission(cfg)
    payload = _payload(cfg)
    env = SUP.make_upload_envelope(
        payload, version=admission.protocol_version,
        capture_id=admission.capture_id, node_id=admission.context.node_id,
        boot_id=admission.context.boot_id, session_id=admission.context.session_id,
        binding_revision=admission.context.binding_revision,
    )
    result = service.ingest(env, payload, admission=admission)
    _emit({
        "accepted": result.accepted,
        "reason_code": result.reason_code,
        "idempotent": result.idempotent,
        "conflict_recorded": result.conflict_recorded,
        "conflict_field": result.conflict_field,
        "receipt_id": result.receipt.receipt_id if result.receipt else None,
        "bytes_sha256": hashlib.sha256(payload).hexdigest(),
        "byte_length": len(payload),
    })
    rs.close()
    return 0


def cmd_verify(cfg: dict) -> int:
    root = Path(cfg["root"])
    files_before = sorted(p.name for p in root.iterdir())
    out: dict = {"files_before": files_before}
    try:
        bs = STORE.ProtectedByteStore(root)
    except STORE.StorageError as exc:
        out.update({"open_error": exc.code, "detail": exc.detail})
        _emit(out)
        return 0
    try:
        rs = STORE.ReceiptStore(root)
    except STORE.StorageError as exc:
        out.update({"open_error": exc.code, "detail": exc.detail})
        _emit(out)
        return 0
    scope = SUP.make_scope(**cfg.get("scope", {}))
    capture_id = cfg.get("capture_id", "cap-1")
    digest = cfg.get("digest")
    receipt = rs.lookup(scope, capture_id)
    row_count = rs._conn.execute("SELECT COUNT(*) AS c FROM receipts").fetchone()["c"]
    conflict_count = rs.conflict_count(scope, capture_id)
    out.update({
        "open_error": None,
        "row_count": int(row_count),
        "conflict_count": int(conflict_count),
        "receipt": None,
        "bytes_present": False,
        "bytes_sha_match": False,
        "bytes_length": 0,
        "orphan_count": len(bs.find_orphan_objects(scope)),
        "orphans": bs.find_orphan_objects(scope),
    })
    if receipt is not None:
        out["receipt"] = {
            "receipt_id": receipt.receipt_id,
            "status": receipt.status,
            "bytes_sha256": receipt.bytes_sha256,
            "byte_length": receipt.byte_length,
            "storage_object_key": receipt.storage_object_key,
            "job_id": receipt.job_id,
            "node_id": receipt.node_id,
            "protocol_version": receipt.protocol_version,
            "image_contract_version": receipt.image_contract_version,
            "receipt_time_utc": receipt.receipt_time_utc,
        }
        digest = receipt.bytes_sha256
    if digest:
        try:
            data = bs.get_bytes(scope, digest)
            out["bytes_present"] = True
            out["bytes_length"] = len(data)
            out["bytes_sha_match"] = hashlib.sha256(data).hexdigest() == digest
        except STORE.StorageError as exc:
            out["bytes_error"] = exc.code
    rs.close()
    out["files_after"] = sorted(p.name for p in root.iterdir())
    _emit(out)
    return 0


def main(argv) -> int:
    if len(argv) < 3 or argv[1] not in ("ingest", "verify"):
        sys.stderr.write("usage: p6_cp02_worker.py ingest|verify <config.json>\n")
        return 2
    cfg = _load_config(argv)
    if argv[1] == "ingest":
        return cmd_ingest(cfg)
    return cmd_verify(cfg)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
