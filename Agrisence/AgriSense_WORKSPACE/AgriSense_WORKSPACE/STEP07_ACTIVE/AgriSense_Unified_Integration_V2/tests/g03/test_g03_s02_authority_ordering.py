"""GC-G03-S02 / CP02.1 — protected-effect ordering, proven with real competing processes.

Central's finding was precise: a transaction on ``g03.sqlite3`` does not exclude writers to the
separate G01 authority store, so authority could be read, authorize a capture, and a revocation
could commit before the receipt. Every control here uses a **real second process** against the
same on-disk stores; nothing is simulated with threads or with a stubbed lock.

The two directions of the same claim:

* a revocation that commits *before* the guard is observed *inside* it and refuses the receipt;
* a revocation *attempted* inside the guard cannot commit at all, so the effect it would have
  forbidden commits on authority state that was valid for the whole interval.

The third control closes the tempting escape: if the exclusion cannot be acquired, the effect is
refused. A boundary that proceeded anyway would have exactly the hole Central described.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import time

import pytest

from services.g03 import admission as admission_module
from services.g03.constants import AUTHORITY_REVOKED, GUARD_NOT_ACQUIRED
from services.g03.errors import G03Refused
from services.g03.exclusion import authority_exclusion
from services.g03.jpeg import inspect_jpeg
from tests.g03 import _support as S

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

#: A real revocation in a real second process. It reports what it did and how long it waited.
REVOKE_CHILD = """
    import json, os, sys, time
    sys.path.insert(0, sys.argv[1])
    sys.path.insert(0, os.path.join(sys.argv[1], "tests"))
    from services.g01.identity import G01Authority, VerifiedActor

    spec = json.loads(sys.argv[2])
    store = G01Authority(os.path.join(spec["root"], "authority.sqlite3"))
    actor = VerifiedActor(user_id=spec["provisioner_subject"],
                          session_id=spec["provisioner_session"], domain="human")
    started = time.time()
    try:
        store.revoke_session(actor, spec["target_session"], reason=spec["reason"])
        outcome = {"revoked": True}
    except Exception as exc:
        outcome = {"revoked": False, "error": type(exc).__name__, "detail": str(exc)[:200]}
    outcome["seconds"] = round(time.time() - started, 3)
    print(json.dumps(outcome), flush=True)
"""

#: A real process that holds the authority store's writer exclusion for a while.
HOLD_CHILD = """
    import json, os, sys, time
    sys.path.insert(0, sys.argv[1])
    from services.g03.exclusion import authority_exclusion

    spec = json.loads(sys.argv[2])
    with authority_exclusion(db_path=spec["db_path"], timeout_s=10.0,
                             caller="g03-control-holder") as (record, connection):
        print(json.dumps({"held": True, "wait": record.wait_seconds}), flush=True)
        time.sleep(float(spec["hold"]))
    print(json.dumps({"released": True}), flush=True)
"""


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _spec(world) -> dict:
    return {"root": world["root"],
            "provisioner_subject": world["auth"]["subject"],
            "provisioner_session": world["auth"]["session"],
            "target_session": world["principal"]["session"],
            "reason": "cross-process G03 ordering control"}


def _spawn(code: str, *args) -> subprocess.Popen:
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
                   "PYTHONPATH": os.pathsep.join((REPO_ROOT, os.path.join(REPO_ROOT, "tests")))}
    return subprocess.Popen([sys.executable, "-B", "-c", textwrap.dedent(code), *args],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env=environment)


def _revoke_in_another_process(world) -> dict:
    completed = subprocess.run(
        [sys.executable, "-B", "-c", textwrap.dedent(REVOKE_CHILD), REPO_ROOT,
         json.dumps(_spec(world))],
        capture_output=True, text=True, timeout=180,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "PYTHONPATH": os.pathsep.join((REPO_ROOT, os.path.join(REPO_ROOT, "tests")))})
    assert completed.returncode == 0, completed.stderr[-1500:]
    return json.loads(completed.stdout.strip().splitlines()[-1])


# --------------------------------------------------------------------------- #
# 1. the interval actually exists and covers the commit
# --------------------------------------------------------------------------- #
def test_the_receipt_commits_inside_the_authority_exclusion(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    interval = result["exclusion"]
    assert interval["acquired"] is True and interval["released"] is True
    assert interval["revalidations"] >= 2          # once inside the interval, once in the txn
    assert interval["effects_committed"] == 1
    assert "final-authorization-read" in interval["events"]
    assert "receipt-committed" in interval["events"]
    assert interval["mechanism"].startswith("g01 binding_ordering_guard")
    # the receipt is durable, and it is the one the guarded commit produced
    assert lifecycle.store.receipt(result["capture_id"])["state"] == "DURABLE_UPLOAD_RECEIPT"


# --------------------------------------------------------------------------- #
# 2. a revocation that lands before the guard is observed inside it
# --------------------------------------------------------------------------- #
def test_a_revocation_after_the_first_read_is_observed_inside_the_guard(world, tmp_path,
                                                                       monkeypatch):
    """The deterministic form of Central's causal case.

    The unprotected read happens first and authorizes. Then a *real second process* revokes the
    capture principal. Then the guarded interval re-reads authority and refuses. Without the
    in-interval read this capture would have committed a receipt for a revoked principal --
    which is exactly what the CP01 boundary could not prevent.
    """
    lifecycle = S.lifecycle(world, tmp_path)
    raw = S.jpeg_bytes()
    evidence = inspect_jpeg(raw)
    real_put = lifecycle.bytes.put
    observed = {}

    def put_then_revoke(scope, payload, digest):
        key = real_put(scope, payload, digest)
        observed["revocation"] = _revoke_in_another_process(world)
        observed["object_key"] = key
        return key

    monkeypatch.setattr(lifecycle.bytes, "put", put_then_revoke)
    with pytest.raises(G03Refused) as refused:
        lifecycle.ingest(binding=world["binding"], raw_bytes=raw)
    assert refused.value.code == AUTHORITY_REVOKED
    assert observed["revocation"]["revoked"] is True
    # the interval WAS held, and refused at its first read: no revalidation counted
    interval = lifecycle.last_exclusion
    assert interval["acquired"] is True
    assert interval["revalidations"] == 0
    assert interval["effects_committed"] == 0
    # nothing was committed for the revoked capture
    assert lifecycle.store.receipt(world["binding"]["capture_id"]) is None
    assert lifecycle.store.capture(world["binding"]["capture_id"]) is None
    # the bytes that were written before the guard are reported as what they are
    assert lifecycle.reconcile()["orphan_objects"] == [observed["object_key"]]
    assert evidence.bytes_sha256 in observed["object_key"]


# --------------------------------------------------------------------------- #
# 3. a revocation cannot commit inside the guard
# --------------------------------------------------------------------------- #
def test_a_revocation_cannot_commit_while_the_exclusion_is_held(world, tmp_path):
    """A real second process blocks on the G01 writer lock until G03 releases it."""
    lifecycle = S.lifecycle(world, tmp_path)
    spec = json.dumps(_spec(world))
    with authority_exclusion(db_path=lifecycle._authority_path(), timeout_s=10.0,
                             caller="g03-control-parent") as (record, _connection):
        assert record.acquired is True
        child = _spawn(REVOKE_CHILD, REPO_ROOT, spec)
        time.sleep(1.2)
        # while the parent holds the exclusion, the revocation has NOT committed
        assert child.poll() is None, "the revocation committed inside the exclusion"
        # inside the exclusion the capture principal is still authorized: the revocation that
        # the other process is trying to commit has not been able to land
        from services.g01.identity import VerifiedActor

        connection = _connection
        connection.row_factory = __import__("sqlite3").Row
        actor = VerifiedActor(user_id=world["principal"]["subject"],
                              session_id=world["principal"]["session"], domain="human")
        actor_now = lifecycle.authority.revalidate(
            actor, "device:manage", connection=connection, farm="farm-a", plot="plot-1")
        assert actor_now.user_id == world["principal"]["subject"]
    # ... and once released, it commits
    out, err = child.communicate(timeout=60)
    assert child.returncode == 0, err[-800:]
    reported = json.loads(out.strip().splitlines()[-1])
    assert reported["revoked"] is True
    assert reported["seconds"] >= 0.8, reported        # it really waited for the lock


def test_a_capture_refused_by_a_revoked_authority_cannot_be_retried_into_a_receipt(
        world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    _revoke_in_another_process(world)
    for _ in range(2):
        with pytest.raises(G03Refused) as refused:
            lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
        assert refused.value.code == AUTHORITY_REVOKED
    assert lifecycle.store.receipt(world["binding"]["capture_id"]) is None


# --------------------------------------------------------------------------- #
# 4. no exclusion, no protected effect
# --------------------------------------------------------------------------- #
def test_an_unavailable_exclusion_refuses_the_effect_instead_of_proceeding(world, tmp_path):
    """While another process holds the writer lock, G03 refuses rather than commits blind.

    The holder keeps the lock past G03's own connection timeout, so the refusal is what the
    caller sees rather than a queue that ends in a commit. A boundary that waited indefinitely
    would be a boundary that eventually commits an effect it could not order -- which is the
    failure mode Central described, merely delayed.
    """
    lifecycle = S.lifecycle(world, tmp_path, exclusion_timeout_s=0.5)
    holder = _spawn(HOLD_CHILD, REPO_ROOT,
                    json.dumps({"db_path": lifecycle._authority_path(), "hold": 6.5}))
    try:
        first = json.loads(holder.stdout.readline())
        assert first["held"] is True
        started = time.monotonic()
        with pytest.raises(G03Refused) as refused:
            lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
        elapsed = time.monotonic() - started
    finally:
        holder.communicate(timeout=60)
    assert refused.value.code == GUARD_NOT_ACQUIRED
    assert elapsed >= 0.4, elapsed                    # it waited for the timeout, then refused
    assert lifecycle.store.receipt(world["binding"]["capture_id"]) is None
    # and once the holder is gone, the same capture is admissible: the refusal was the lock,
    # not a permanent state
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    assert result["receipt_id"].startswith("rcpt-")


# --------------------------------------------------------------------------- #
# 5. the same ordering protects the RESULT, not just the receipt
# --------------------------------------------------------------------------- #
def test_a_revocation_before_result_publication_prevents_the_result(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)          # the approved runtime, no control
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    _revoke_in_another_process(world)
    outcomes = lifecycle.drain(worker_id="g03-revoked-worker")
    assert outcomes and outcomes[0]["state"] == "REFUSED", outcomes
    assert outcomes[0]["code"] == AUTHORITY_REVOKED
    # no result was published for a revoked capture, and the claim is recoverable rather than
    # silently completed
    assert lifecycle.store.result(result["job_id"]) is None
    assert lifecycle.store.job(result["job_id"])["state"] == "CLAIMED_OR_RUNNING"
    status = lifecycle.status(result["capture_id"])
    assert status["label"] is None and status["confidence"] is None


def test_a_result_cannot_be_republished_after_a_revocation(world, tmp_path):
    lifecycle = S.lifecycle(world, tmp_path)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    first = lifecycle.drain(worker_id="g03-worker")
    assert first and first[0]["state"] in ("SUCCEEDED", "INCONCLUSIVE", "UNAVAILABLE_OR_DEGRADED")
    published = lifecycle.store.result(result["job_id"])
    _revoke_in_another_process(world)
    again = lifecycle.drain(worker_id="g03-worker-2")
    assert again == []                                # nothing claimable: the result is terminal
    after = lifecycle.store.result(result["job_id"])
    assert (after is None) == (published is None)
    if published is not None:
        assert after["result_digest"] == published["result_digest"]
