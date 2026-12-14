"""P6 CP02-CORRECTIVE (P6-R09) — crash consistency across REAL separate
Linux worker processes with deterministic pipe failpoints.

Each crash case starts a real child process (`p6_cp02_worker.py ingest`), lets
it reach a deterministic failpoint reported over a pipe, kills it with SIGKILL
(actual process death, never an in-process Python exception), and then
inspects the on-disk state from a FRESH process (`p6_cp02_worker.py verify`).
Concurrent races use FIFO gate barriers (no timing sleeps).

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION (real processes + SQLite +
filesystem in a disposable tmp directory). Only process death and subsequent
filesystem state are qualified; NO power-loss qualification is claimed.
"""

from __future__ import annotations

import hashlib
import json
import os
import select
import shutil
import signal
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

BACKEND = SUP.BACKEND
WORKER = HERE / "p6_cp02_worker.py"
F01 = SUP.F01
V2 = F01.PROTOCOL_VERSION_V2
V3 = F01.PROTOCOL_VERSION_V3


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


@pytest.fixture(scope="module")
def valid_digest(valid_jpeg) -> str:
    return hashlib.sha256(valid_jpeg).hexdigest()


def _worker_env() -> dict:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(BACKEND)
    return env


def _fresh_root(tmp_path, name="store") -> Path:
    root = tmp_path / name
    root.mkdir(mode=0o700, parents=True)
    os.chmod(root, 0o700)
    return root


def _write_cfg(tmp_path, name: str, cfg: dict) -> Path:
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def _spawn_worker(mode: str, cfg_path: Path) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, str(WORKER), mode, str(cfg_path)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=str(BACKEND), env=_worker_env(),
        start_new_session=True,
    )


def _wait_line(proc: subprocess.Popen, timeout: float = 60.0) -> dict:
    ready, _, _ = select.select([proc.stdout], [], [], timeout)
    assert ready, "worker produced no failpoint line in time"
    line = proc.stdout.readline()
    assert line, "worker closed stdout before signalling the failpoint"
    return json.loads(line)


def _verify(tmp_path, root: Path, *, digest=None, capture_id="cap-1", name="verify") -> dict:
    cfg = {"root": str(root), "digest": digest, "capture_id": capture_id}
    cfg_path = _write_cfg(tmp_path, name, cfg)
    proc = subprocess.run(
        [sys.executable, str(WORKER), "verify", str(cfg_path)],
        capture_output=True, text=True, cwd=str(BACKEND), env=_worker_env(), timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _run_ingest(tmp_path, root: Path, *, payload_kind="valid_jpeg", admission=None,
                failpoint=None, clock_utc=None, name="ingest") -> dict:
    cfg = {"root": str(root), "payload": payload_kind, "admission": admission or {}}
    if failpoint:
        cfg["failpoint"] = failpoint
    if clock_utc:
        cfg["clock_utc"] = clock_utc
    cfg_path = _write_cfg(tmp_path, name, cfg)
    proc = subprocess.run(
        [sys.executable, str(WORKER), "ingest", str(cfg_path)],
        capture_output=True, text=True, cwd=str(BACKEND), env=_worker_env(), timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _crash_at(tmp_path, root: Path, stage: str, *, payload_kind="valid_jpeg",
              admission=None, name=None) -> dict:
    cfg = {"root": str(root), "payload": payload_kind, "admission": admission or {},
           "failpoint": stage}
    cfg_path = _write_cfg(tmp_path, name or f"crash_{stage}", cfg)
    proc = _spawn_worker("ingest", cfg_path)
    marker = _wait_line(proc)
    assert marker.get("failpoint") == stage, marker
    os.kill(proc.pid, signal.SIGKILL)
    proc.wait(timeout=30)
    assert proc.returncode == -signal.SIGKILL, (
        f"expected real SIGKILL death, got returncode {proc.returncode}"
    )
    return marker


# --------------------------------------------------------------------------- #
# Case A — process death before receipt commit
# --------------------------------------------------------------------------- #
def test_r09_case_a_crash_before_receipt_commit_real_process(tmp_path, valid_jpeg, valid_digest):
    root = _fresh_root(tmp_path)
    _crash_at(tmp_path, root, "before_receipt_commit")
    snap = _verify(tmp_path, root, digest=valid_digest)
    # Bytes were published (orphan) but NO receipt exists.
    assert snap["open_error"] is None
    assert snap["row_count"] == 0
    assert snap["receipt"] is None
    assert snap["bytes_present"] is True
    assert snap["bytes_sha_match"] is True
    assert snap["orphan_count"] >= 1
    # A fresh worker retry commits the receipt; state is then fully consistent.
    out = _run_ingest(tmp_path, root, name="retry")
    assert out["accepted"] is True
    snap2 = _verify(tmp_path, root, digest=valid_digest, name="verify2")
    assert snap2["row_count"] == 1
    assert snap2["receipt"]["receipt_id"] == out["receipt_id"]
    assert snap2["bytes_present"] and snap2["bytes_sha_match"]


# --------------------------------------------------------------------------- #
# Case B — process death before byte publication
# --------------------------------------------------------------------------- #
def test_r09_case_b_crash_before_byte_store_real_process(tmp_path, valid_digest):
    root = _fresh_root(tmp_path)
    _crash_at(tmp_path, root, "before_byte_store")
    snap = _verify(tmp_path, root, digest=valid_digest)
    assert snap["row_count"] == 0
    assert snap["receipt"] is None
    assert snap["bytes_present"] is False
    assert snap["bytes_error"] == "MISSING_OBJECT"
    out = _run_ingest(tmp_path, root, name="retry")
    assert out["accepted"] is True
    snap2 = _verify(tmp_path, root, digest=valid_digest, name="verify2")
    assert snap2["row_count"] == 1 and snap2["bytes_sha_match"]


# --------------------------------------------------------------------------- #
# Case C — process death mid-transaction after INSERT before COMMIT
# --------------------------------------------------------------------------- #
def test_r09_case_c_crash_after_insert_before_commit_rolls_back(tmp_path, valid_jpeg, valid_digest):
    root = _fresh_root(tmp_path)
    _crash_at(tmp_path, root, "after_receipt_insert")
    # The killed process leaves a hot SQLite journal; a fresh process opens the
    # DB and the uncommitted INSERT is rolled back — never a durable receipt.
    snap = _verify(tmp_path, root, digest=valid_digest)
    assert snap["open_error"] is None
    assert snap["row_count"] == 0
    assert snap["receipt"] is None
    assert snap["bytes_present"] is True  # bytes published before the transaction
    out = _run_ingest(tmp_path, root, name="retry")
    assert out["accepted"] is True
    snap2 = _verify(tmp_path, root, digest=valid_digest, name="verify2")
    assert snap2["row_count"] == 1
    assert snap2["receipt"]["receipt_id"] == out["receipt_id"]


# --------------------------------------------------------------------------- #
# Case D — process death after durable commit before response
# --------------------------------------------------------------------------- #
def test_r09_case_d_crash_before_response_leaves_durable_receipt(tmp_path, valid_digest):
    root = _fresh_root(tmp_path)
    _crash_at(tmp_path, root, "before_response")
    snap = _verify(tmp_path, root, digest=valid_digest)
    assert snap["row_count"] == 1
    assert snap["receipt"] is not None
    assert snap["receipt"]["status"] == "durable"
    assert snap["bytes_present"] and snap["bytes_sha_match"]
    first_receipt_id = snap["receipt"]["receipt_id"]
    # Retry from a fresh process is IDEMPOTENT with the same stable receipt.
    out = _run_ingest(tmp_path, root, name="retry")
    assert out["accepted"] is True
    assert out["idempotent"] is True
    assert out["receipt_id"] == first_receipt_id
    snap2 = _verify(tmp_path, root, digest=valid_digest, name="verify2")
    assert snap2["row_count"] == 1


# --------------------------------------------------------------------------- #
# Case E — concurrent cross-identity race with FIFO start barrier
# --------------------------------------------------------------------------- #
def test_r09_case_e_concurrent_conflicting_workers_real_processes(tmp_path, valid_digest):
    root = _fresh_root(tmp_path)
    cfg_a = _write_cfg(tmp_path, "race_a", {
        "root": str(root), "payload": "valid_jpeg", "gate_stdin": True,
        "admission": {"node_id": "cam-1", "boot_id": "cb1", "binding_revision": 1},
    })
    cfg_b = _write_cfg(tmp_path, "race_b", {
        "root": str(root), "payload": "alt", "gate_stdin": True,
        "admission": {"node_id": "cam-1", "boot_id": "cb1", "binding_revision": 1},
    })
    proc_a = _spawn_worker("ingest", cfg_a)
    proc_b = _spawn_worker("ingest", cfg_b)
    # Both workers signal ready and block on their stdin pipe; only then release.
    marker_a = _wait_line(proc_a)
    marker_b = _wait_line(proc_b)
    assert marker_a.get("ready") and marker_b.get("ready")
    for proc in (proc_a, proc_b):
        proc.stdin.write(b"G")
        proc.stdin.flush()
    out_a = json.loads(proc_a.stdout.readline())
    out_b = json.loads(proc_b.stdout.readline())
    proc_a.wait(timeout=60)
    proc_b.wait(timeout=60)
    assert proc_a.returncode == 0 and proc_b.returncode == 0

    accepted = [o for o in (out_a, out_b) if o["accepted"]]
    rejected = [o for o in (out_a, out_b) if not o["accepted"]]
    assert len(accepted) == 1, (out_a, out_b)
    assert len(rejected) == 1
    assert rejected[0]["reason_code"] == "CAPTURE_CONFLICT"
    assert rejected[0]["conflict_recorded"] is True
    # Deterministic policy order: `byte_length` precedes `bytes_sha256` in
    # RECEIPT_IDENTITY_FIELDS, and the two fixtures differ in both.
    assert rejected[0]["conflict_field"] == "byte_length"
    assert rejected[0]["conflict_field"] in SUP.STORE.RECEIPT_IDENTITY_FIELDS

    snap = _verify(tmp_path, root, digest=accepted[0]["bytes_sha256"])
    assert snap["row_count"] == 1
    assert snap["conflict_count"] == 1
    assert snap["receipt"]["receipt_id"] == accepted[0]["receipt_id"]
    assert snap["bytes_present"] and snap["bytes_sha_match"]
    assert snap["receipt"]["bytes_sha256"] == accepted[0]["bytes_sha256"]


# --------------------------------------------------------------------------- #
# Case F — malformed JPEG and corrupt stored bytes, verified from new processes
# --------------------------------------------------------------------------- #
def test_r09_case_f_malformed_jpeg_rejected_in_worker_no_durable_state(tmp_path):
    root = _fresh_root(tmp_path)
    out = _run_ingest(tmp_path, root, payload_kind="malformed", name="malformed")
    assert out["accepted"] is False
    assert out["reason_code"] == "JPEG_DECODER_WARNINGS"
    assert out["receipt_id"] is None
    snap = _verify(tmp_path, root, digest=SUP.MALFORMED_TRUNCATED_WITH_EOI_SHA256)
    assert snap["row_count"] == 0
    assert snap["receipt"] is None
    assert snap["bytes_present"] is False
    # Also: a failpoint configured before byte store is NEVER reached for
    # malformed bytes because validation rejects them first (the worker exits
    # normally with the rejection result; no process-kill marker appears).
    cfg = {"root": str(root), "payload": "malformed", "admission": {},
           "failpoint": "before_byte_store"}
    cfg_path = _write_cfg(tmp_path, "malformed_failpoint", cfg)
    proc = _spawn_worker("ingest", cfg_path)
    result = _wait_line(proc)
    assert "failpoint" not in result
    assert result["accepted"] is False
    assert result["reason_code"] == "JPEG_DECODER_WARNINGS"
    proc.wait(timeout=30)
    assert proc.returncode == 0


def test_r09_case_f_corrupt_stored_bytes_detected_by_fresh_process(tmp_path, valid_jpeg, valid_digest):
    root = _fresh_root(tmp_path)
    out = _run_ingest(tmp_path, root, name="ingest")
    assert out["accepted"] is True
    snap = _verify(tmp_path, root, digest=valid_digest, name="verify_before")
    assert snap["bytes_present"] and snap["bytes_sha_match"]
    obj = root / snap["receipt"]["storage_object_key"]
    assert obj.is_file()
    data = obj.read_bytes()
    obj.write_bytes(data[::-1])
    os.chmod(obj, 0o600)
    snap2 = _verify(tmp_path, root, digest=valid_digest, name="verify_after")
    assert snap2["bytes_present"] is False
    assert snap2["bytes_error"] == "CORRUPT_STORED_BYTES"
    # A fresh worker retry must not report success from the receipt row alone.
    retry = _run_ingest(tmp_path, root, name="retry")
    assert retry["accepted"] is False
    assert retry["reason_code"] in (
        "CORRUPT_EXISTING_OBJECT", "COMMITTED_RECEIPT_STORED_BYTES_UNREADABLE",
        "COMMITTED_RECEIPT_STORED_BYTES_INCONSISTENT",
    )
