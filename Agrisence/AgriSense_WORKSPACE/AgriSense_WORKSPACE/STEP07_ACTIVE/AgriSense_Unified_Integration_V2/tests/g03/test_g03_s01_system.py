"""GC-G03-S01 / CP01 — the system controls: ordering under revocation, crash recovery,
the A6 operation census, and the promise that G02's accounting is untouched.

None of these are unit conveniences: each one is a property the G03 boundary claims in its own
documentation, exercised against real processes, real SQLite files and the real authority store.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import textwrap

import pytest

from services.g03 import admission as admission_module
from services.g03.census import OperationCensus, runtime_identity
from services.g03.constants import (
    AUTHORITY_REVOKED,
    DECLARED_OPERATIONS,
    OP_G02_REQUEST_READ,
    OP_G03_OBJECT_WRITE,
    OP_G03_STATE_WRITE,
    STATE_RETRY,
)
from services.g03.errors import G03Refused
from tests.g03 import _support as S

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OPERATION_ROOT = os.path.join(REPO_ROOT, "services", "g03")


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _digest(path: str) -> str:
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def _run_child(code: str, *args, timeout: int = 120):
    return subprocess.run(
        [sys.executable, "-B", "-c", textwrap.dedent(code), *args],
        capture_output=True, text=True, timeout=timeout,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "PYTHONPATH": os.pathsep.join((REPO_ROOT, os.path.join(REPO_ROOT, "tests")))})


# --------------------------------------------------------------------------- #
# ordering: a revocation that lands between admission and commit
# --------------------------------------------------------------------------- #
def test_a_revocation_between_admission_and_commit_refuses_the_receipt(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    admitted = admission_module.admit(lifecycle.source,
                                      request_id=world["request"]["request_id"],
                                      binding=world["binding"], clock=lifecycle.clock,
                                      authority=lifecycle.authority)
    from services.g03.jpeg import inspect_jpeg

    evidence = inspect_jpeg(S.jpeg_bytes())
    object_key = lifecycle.bytes.put(admitted.scope, S.jpeg_bytes(), evidence.bytes_sha256)

    def precommit(_connection) -> None:
        S.revoke(world, reason="revocation inside the receipt transaction")
        admission_module.admit(lifecycle.source, request_id=admitted.request_id,
                               binding=world["binding"], clock=lifecycle.clock,
                               authority=lifecycle.authority)

    with pytest.raises(G03Refused) as refused:
        lifecycle.store.commit_receipt(admission=admitted, evidence=evidence,
                                       object_key=object_key, moment=lifecycle.clock.utc(),
                                       precommit=precommit)
    assert refused.value.code == AUTHORITY_REVOKED
    # the transaction rolled back: no capture, no image row, no receipt
    assert lifecycle.store.capture(admitted.capture_id) is None
    assert lifecycle.store.receipt(admitted.capture_id) is None


def test_the_recording_of_a_receipt_is_ordered_after_its_own_admission(world, tmp_path):
    """The counter-control: with no revocation, the same path commits."""
    lifecycle = S.lifecycle(world, tmp_path)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    assert lifecycle.store.receipt(result["capture_id"])["state"] == "DURABLE_UPLOAD_RECEIPT"


# --------------------------------------------------------------------------- #
# crash recovery
# --------------------------------------------------------------------------- #
CRASH_BEFORE_COMMIT = """
    import os, sys
    sys.path.insert(0, sys.argv[1])
    sys.path.insert(0, os.path.join(sys.argv[1], "tests"))
    from tests.g03 import _support as S
    from services.g03.bytes_store import ProtectedByteStore
    from services.g03.jpeg import inspect_jpeg

    store = ProtectedByteStore(os.path.join(sys.argv[2], "protected"))
    store.install()
    raw = S.jpeg_bytes()
    evidence = inspect_jpeg(raw)
    key = store.put({"farm": "farm-a", "plot": "plot-1"}, raw, evidence.bytes_sha256)
    print(key, flush=True)
    os._exit(9)                       # die after the object, before any receipt
"""


def test_a_writer_killed_before_the_receipt_leaves_an_orphan_and_no_false_durability(
        world, tmp_path):
    completed = _run_child(CRASH_BEFORE_COMMIT, REPO_ROOT, str(tmp_path / "g03"))
    assert completed.returncode == 9, completed.stderr[-1200:]
    key = completed.stdout.strip().splitlines()[-1]
    assert ".jpg" in key

    lifecycle = S.lifecycle(world, tmp_path)
    summary = lifecycle.reconcile()
    assert summary["orphan_objects"] == [key]
    assert summary["receipts"] == 0 and summary["results"] == 0
    assert lifecycle.store.receipt(world["binding"]["capture_id"]) is None


def test_an_expired_lease_is_recovered_not_completed(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path, require_actual=False,
                            predictor=None)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    moment = lifecycle.clock.utc()
    lifecycle.store.claim(result["job_id"], worker_id="crashed-worker", lease_s=0.0,
                          moment=moment)
    summary = lifecycle.reconcile()
    assert [item["job_id"] for item in summary["recovered_jobs"]] == [result["job_id"]]
    job = lifecycle.store.job(result["job_id"])
    assert job["state"] == STATE_RETRY and job["worker_id"] is None
    assert lifecycle.store.result(result["job_id"]) is None


# --------------------------------------------------------------------------- #
# A6 operation census and runtime identity
# --------------------------------------------------------------------------- #
def test_every_g03_store_operation_is_declared_and_censused(world, tmp_path):
    census = OperationCensus(campaign_id="g03-s01-cp01")
    lifecycle = S.lifecycle(world, tmp_path, observer=census, require_actual=False,
                            predictor=None)
    lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    lifecycle.drain(worker_id="g03-census")
    qualification = census.qualify()
    assert qualification["verdict"] == "CENSUS_CLEAN", qualification
    assert qualification["undeclared_operations"] == []
    assert set(qualification["operations"]) <= set(DECLARED_OPERATIONS)
    assert qualification["operations"][OP_G02_REQUEST_READ] >= 1
    assert qualification["operations"][OP_G03_STATE_WRITE] >= 1
    assert qualification["operations"][OP_G03_OBJECT_WRITE] >= 1
    assert any(name.endswith(".sqlite3") for name in qualification["paths"]) or \
        any(name.startswith("g03") for name in qualification["paths"])


def test_the_g03_package_never_opens_sqlite_outside_the_managed_opener():
    """GC-G03-S02: every G03 open goes through the accepted ``ManagedSqliteOpener``.

    The CP01 form of this control allowed two files to call ``sqlite3.connect`` and checked
    that they named a declared operation. That permitted exactly the gap Central found: an
    *unauthorized direct authoritative open* that no reconciled population could observe. The
    property is now stronger -- G03 may not open SQLite directly at all -- and the operation
    ids it delegates to the opener must be declared ones.
    """
    import re

    from services.g03.constants import DECLARED_OPERATIONS

    direct, managed = {}, {}
    for name in sorted(os.listdir(OPERATION_ROOT)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(OPERATION_ROOT, name), "r", encoding="utf-8") as handle:
            text = handle.read()
        if re.search(r"sqlite3\.connect\s*\(", text):
            direct[name] = text
        if "managed_connection(" in text:
            managed[name] = text
    assert direct == {}, sorted(direct)
    assert {"store.py", "g02_source.py"} <= set(managed), sorted(managed)
    # every operation id these two components hand the opener is a declared operation
    for name in ("store.py", "g02_source.py"):
        for token in re.findall(r"OP_[A-Z0-9_]+", managed[name]):
            assert token in ("OP_G03_STATE_READ", "OP_G03_STATE_WRITE", "OP_G02_REQUEST_READ"), \
                (name, token)
    assert set(DECLARED_OPERATIONS) == {"g03-g02-camera-request-read", "g03-state-read",
                                        "g03-state-write", "g03-protected-object-write",
                                        "g03-protected-object-read", "g03-protected-object-scan"}


def test_the_runtime_identity_is_computed_and_reports_capability_honestly():
    """The identity must correspond to the runtime that produced it, in either direction."""
    import importlib.util

    identity = runtime_identity(repo_root=REPO_ROOT)
    assert identity["python"] and identity["implementation"]
    assert identity["dependency_rfc8785"] is True
    assert identity["decoder"] is not None
    present = {name for name in ("torch", "ultralytics")
               if importlib.util.find_spec(name) is not None}
    assert identity["approved_model_executable"] is (present == {"torch", "ultralytics"})
    for name in ("torch", "ultralytics"):
        recorded = identity["model_runtime"][name]
        assert (recorded is not None) is (name in present), (name, recorded)
    from services.g03.census import _registry_digest

    assert identity["registry_sha256"] == _registry_digest(REPO_ROOT)
    assert len(identity["identity_digest"]) == 64


# --------------------------------------------------------------------------- #
# G02 preservation
# --------------------------------------------------------------------------- #
def test_g03_never_writes_the_scheduler_store_and_g02_keeps_its_own_accounting(world,
                                                                              tmp_path):
    from services.g02 import camera
    from services.g02.camera_contract import G03_STARTED
    from services.g02.schema import STORE_FILENAME

    scheduler_path = os.path.join(world["root"], STORE_FILENAME)
    before = _digest(scheduler_path)
    lifecycle = S.lifecycle(world, tmp_path, require_actual=False,
                            predictor=None)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    lifecycle.drain(worker_id="g03-worker")
    assert _digest(scheduler_path) == before

    row = S.request_row(world)
    assert row["state"] == "pending_consumer"
    detail = json.loads(row["detail_json"])
    assert detail["image_state"] == "NONE"
    assert detail["inference_state"] == "NONE"
    assert detail["delivery"] == "NOT_AUTHORIZED"
    # G02's own declaration is unchanged: this lane does not promote its consumer state
    assert G03_STARTED is False
    assert camera.consumer_state() == "UNAVAILABLE"
    # and G03's own accounting holds the downstream facts
    assert lifecycle.store.receipt(result["capture_id"]) is not None
    status = lifecycle.status(result["capture_id"])
    assert status["state"] in ("pending", "unavailable", "available", "inconclusive", "failed")
    if status["state"] == "available":
        # if a result was published, it says which class executed it
        assert status["execution_class"] == "ACTUAL_APPROVED_MODEL_EXECUTION"


def test_the_g02_request_row_still_carries_the_pinned_binding(world):
    from services.g02.camera_contract import CAPTURE_BINDING_FIELDS, INTERFACE_ID

    binding = S.request_row(world)
    detail = json.loads(binding["detail_json"])
    assert set(detail["capture_binding"]) == set(CAPTURE_BINDING_FIELDS)
    assert detail["capture_binding"]["capture_id"] == world["binding"]["capture_id"]
    assert INTERFACE_ID == "IF-G02-01"
