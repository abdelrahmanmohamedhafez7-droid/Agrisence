"""GC-G03-S02 / CP02.2 — durability across real process death, with real dying processes.

Every control here kills a real child process at a named point in the pipeline and then asks
the surviving store what it is actually holding. Nothing is simulated: the child ``os._exit``s,
its SQLite handles die with it, uncommitted work rolls back, and whatever survived is what the
parent has to reconcile with.

The point of the section is Central's condition: *exactly-once publication must be proven, not
inferred from leases*. A lease says who may write; it does not say how many writes happened. So
each control counts rows and digests in the committed result, and the last control counts
publications for one job across a death, a recovery and three competing claimants.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from datetime import timedelta

import pytest

from services.g03.constants import (ALREADY_TERMINAL, ATTEMPTS_EXHAUSTED, FENCED_OUT,
                                    CAPTURE_CONFLICT)
from services.g03.store import verify_stored
from tests.g03 import _support as S

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
       "PYTHONPATH": os.pathsep.join((REPO_ROOT, os.path.join(REPO_ROOT, "tests")))}

#: One child program, several death points. It prints what it committed before it dies, so the
#: parent can compare the store against what the dead process claimed to have done.
CHILD = """
    import json, os, sys
    sys.path.insert(0, sys.argv[1])
    sys.path.insert(0, os.path.join(sys.argv[1], "tests"))
    from tests.g03 import _support as S
    from services.g03.errors import G03Refused

    spec = json.loads(sys.argv[2])
    world = S.world_at(spec["stash"])
    lifecycle = S.lifecycle_at(allocation_root=world["root"], g03_root=world["g03_root"])
    mode = spec["mode"]
    out = {"mode": mode, "pid": os.getpid()}

    if mode == "upload":
        try:
            result = lifecycle.ingest(binding=world["binding"],
                                      raw_bytes=S.jpeg_bytes(variant=spec.get("variant", 0)))
            out.update({"ok": True, "receipt_id": result["receipt_id"],
                        "job_id": result["job_id"],
                        "bytes_sha256": result["image"]["bytes_sha256"]})
        except G03Refused as exc:
            out.update({"ok": False, "code": exc.code, "detail": exc.detail})
        print(json.dumps(out), flush=True)

    elif mode == "die_after_object":
        real_put = lifecycle.bytes.put
        def put_then_die(scope, payload, digest):
            real_put(scope, payload, digest)
            os._exit(9)
        lifecycle.bytes.put = put_then_die
        try:
            lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
        finally:
            os._exit(9)

    elif mode == "die_after_receipt":
        lifecycle.store.enqueue_inference = lambda **kwargs: os._exit(9)
        try:
            lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
        finally:
            os._exit(9)

    elif mode == "die_in_inference":
        job = [j for j in lifecycle.store.jobs() if j["state"] == "PENDING"][0]
        attempt = lifecycle.store.claim(job["job_id"], worker_id=spec["worker"],
                                       lease_s=spec["lease_s"],
                                       moment=lifecycle.clock.utc())
        out.update({"claimed": True, "job_id": job["job_id"],
                    "fencing_token": attempt["fencing_token"],
                    "attempt": attempt["attempt"], "worker": spec["worker"]})
        print(json.dumps(out), flush=True)
        os._exit(9)

    else:
        print(json.dumps({"ok": False, "code": "UNKNOWN_MODE"}), flush=True)
"""


@pytest.fixture()
def world(tmp_path):
    return S.provision(tmp_path)


def _spawn(world, tmp_path, mode: str, **extra) -> subprocess.Popen:
    stash = S.stash_world(world, str(tmp_path / "g03"))
    spec = {"mode": mode, "stash": stash, **extra}
    return subprocess.Popen([sys.executable, "-B", "-c", textwrap.dedent(CHILD), REPO_ROOT,
                             json.dumps(spec)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            env=ENV)


def _await(process: subprocess.Popen, timeout: float = 240) -> tuple[int, list[dict]]:
    out, err = process.communicate(timeout=timeout)
    lines = [json.loads(line) for line in out.strip().splitlines() if line.startswith("{")]
    if process.returncode not in (0, 9):
        raise AssertionError(f"child failed ({process.returncode}): {err[-1200:]}")
    return process.returncode, lines


def _parent(world, tmp_path, **kwargs):
    return S.lifecycle_at(allocation_root=world["root"], g03_root=str(tmp_path / "g03"),
                          **kwargs)


# --------------------------------------------------------------------------- #
# 1. two processes, identical bytes -> one receipt, one inference identity
# --------------------------------------------------------------------------- #
def test_two_processes_uploading_identical_bytes_produce_one_receipt_and_one_job(
        world, tmp_path):
    first, second = _spawn(world, tmp_path, "upload"), _spawn(world, tmp_path, "upload")
    (code_a, lines_a), (code_b, lines_b) = _await(first), _await(second)
    assert code_a == 0 and code_b == 0, (lines_a, lines_b)
    a, b = lines_a[-1], lines_b[-1]
    assert a["ok"] is True and b["ok"] is True, (a, b)
    assert a["receipt_id"] == b["receipt_id"]          # same capture, same bytes: same receipt
    assert a["job_id"] == b["job_id"]
    lifecycle = _parent(world, tmp_path)
    audit = lifecycle.store.reconcile(byte_store=lifecycle.bytes,
                                      moment=lifecycle.clock.utc())
    assert audit["receipts"] == 1
    assert len(lifecycle.store.jobs()) == 1
    # draining publishes exactly one result, which a second drain cannot duplicate
    outcomes = lifecycle.drain(worker_id="g03-parent")
    assert len(outcomes) == 1
    assert lifecycle.drain(worker_id="g03-parent") == []
    assert lifecycle.store.reconcile(byte_store=lifecycle.bytes,
                                     moment=lifecycle.clock.utc())["results"] == 1


# --------------------------------------------------------------------------- #
# 2. two processes, different bytes -> original preserved, deterministic conflict
# --------------------------------------------------------------------------- #
def test_two_processes_uploading_different_bytes_preserve_the_first_and_refuse_the_second(
        world, tmp_path):
    code_a, lines_a = _await(_spawn(world, tmp_path, "upload", variant=0))
    accepted = lines_a[-1]
    assert code_a == 0 and accepted["ok"] is True, lines_a
    code_b, lines_b = _await(_spawn(world, tmp_path, "upload", variant=2))
    refused = lines_b[-1]
    assert code_b == 0, lines_b
    assert refused["ok"] is False and refused["code"] == CAPTURE_CONFLICT, refused
    lifecycle = _parent(world, tmp_path)
    receipt = lifecycle.store.receipt(world["binding"]["capture_id"])
    assert receipt["identity"]["bytes_sha256"] == accepted["bytes_sha256"]
    assert verify_stored(receipt, byte_store=lifecycle.bytes)     # the original survives
    audit = lifecycle.store.reconcile(byte_store=lifecycle.bytes,
                                      moment=lifecycle.clock.utc())
    assert audit["receipts"] == 1
    assert len(audit["conflicts"]) == 1 and audit["conflicts"][0]["capture_id"] == \
        world["binding"]["capture_id"]
    assert len(lifecycle.store.jobs()) == 1


# --------------------------------------------------------------------------- #
# 3. death after the object, before any row
# --------------------------------------------------------------------------- #
def test_a_death_after_writing_the_object_leaves_no_receipt_and_the_bytes_are_orphaned(
        world, tmp_path):
    code, _lines = _await(_spawn(world, tmp_path, "die_after_object"))
    assert code == 9
    lifecycle = _parent(world, tmp_path)
    assert lifecycle.store.receipt(world["binding"]["capture_id"]) is None
    audit = lifecycle.store.reconcile(byte_store=lifecycle.bytes,
                                      moment=lifecycle.clock.utc())
    assert audit["receipts"] == 0
    assert len(audit["orphan_objects"]) == 1
    # the retry adopts the orphan object rather than writing a second one, and receipts it
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    assert result["image"]["object_key"] == audit["orphan_objects"][0]
    after = lifecycle.store.reconcile(byte_store=lifecycle.bytes,
                                      moment=lifecycle.clock.utc())
    assert after["orphan_objects"] == [] and after["receipts"] == 1


# --------------------------------------------------------------------------- #
# 4. death after the receipt, before the job -> exactly one recovered job
# --------------------------------------------------------------------------- #
def test_a_death_between_the_receipt_and_the_job_recovers_exactly_one_job(world, tmp_path):
    code, _lines = _await(_spawn(world, tmp_path, "die_after_receipt"))
    assert code == 9
    lifecycle = _parent(world, tmp_path)
    assert lifecycle.store.receipt(world["binding"]["capture_id"]) is not None   # durable
    assert lifecycle.store.jobs() == []                                          # no job
    assert len(lifecycle.store.receipts_without_jobs()) == 1
    recovered = lifecycle.recover_missing_inference_jobs()
    assert len(recovered) == 1 and recovered[0]["derived_identity"] is True
    job_id = recovered[0]["job_id"]
    assert job_id.startswith("infjob-") and len(lifecycle.store.jobs()) == 1
    # idempotent: a second recovery (or a second recoverer) adds nothing
    assert lifecycle.recover_missing_inference_jobs() == []
    assert [job["job_id"] for job in lifecycle.store.jobs()] == [job_id]
    # and the recovered job is a first-class job: it drains and publishes exactly one result
    outcomes = lifecycle.drain(worker_id="g03-recovery-worker")
    assert len(outcomes) == 1 and outcomes[0]["job_id"] == job_id
    assert lifecycle.store.reconcile(byte_store=lifecycle.bytes,
                                     moment=lifecycle.clock.utc())["results"] == 1


def test_the_recovered_job_identity_is_the_one_ingest_would_have_written(world, tmp_path):
    code, _lines = _await(_spawn(world, tmp_path, "die_after_receipt"))
    assert code == 9
    lifecycle = _parent(world, tmp_path)
    recovered = lifecycle.recover_missing_inference_jobs()[0]["job_id"]
    receipt = lifecycle.store.receipt(world["binding"]["capture_id"])
    identity = receipt["identity"]
    from services.g03.lifecycle import inference_job_id

    pin, _predictor = lifecycle._model_context("cucumber")
    expected = inference_job_id(receipt_id=receipt["receipt_id"],
                                capture_id=world["binding"]["capture_id"],
                                scope=identity["scope"], identity=identity,
                                model_version=pin.version if pin else "unavailable")
    assert recovered == expected


# --------------------------------------------------------------------------- #
# 5. death during inference -> expired lease -> replacement claimant
# --------------------------------------------------------------------------- #
def test_a_death_during_inference_leaves_an_expired_claim_that_a_replacement_can_take(
        world, tmp_path):
    lifecycle = _parent(world, tmp_path)
    lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    code, lines = _await(_spawn(world, tmp_path, "die_in_inference", worker="g03-doomed",
                                lease_s=120.0))
    assert code == 9 and lines[-1]["claimed"] is True, lines
    dead = lines[-1]
    job = lifecycle.store.job(dead["job_id"])
    assert job["state"] == "CLAIMED_OR_RUNNING" and job["worker_id"] == "g03-doomed"
    assert lifecycle.store.result(dead["job_id"]) is None
    # the attempt is visible as unfinished, not silently completed
    assert [a["worker_id"] for a in lifecycle.store.orphan_attempts()] == ["g03-doomed"]
    # nothing may publish until the deadline has actually passed
    assert lifecycle.store.recover_expired(moment=lifecycle.clock.utc()) == []
    later = lifecycle.clock.utc() + timedelta(seconds=600)
    assert [r["job_id"] for r in lifecycle.store.recover_expired(moment=later)] == \
        [dead["job_id"]]
    assert lifecycle.store.job(dead["job_id"])["state"] == "RETRY_PENDING"
    # the replacement claimant publishes exactly one result
    replacement = lifecycle.run_inference(dead["job_id"], worker_id="g03-replacement",
                                          lease_s=600.0)
    assert replacement["job_id"] == dead["job_id"]
    assert lifecycle.store.result(dead["job_id"]) is not None
    assert lifecycle.store.reconcile(byte_store=lifecycle.bytes, moment=later)["results"] == 1


# --------------------------------------------------------------------------- #
# 6. stale completion and stale retry settlement are both refused
# --------------------------------------------------------------------------- #
def test_a_dead_attempt_cannot_publish_after_the_job_moved_on(world, tmp_path):
    lifecycle = _parent(world, tmp_path)
    lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    code, lines = _await(_spawn(world, tmp_path, "die_in_inference", worker="g03-doomed",
                                lease_s=120.0))
    assert code == 9
    dead = lines[-1]
    stale_attempt = {"job_id": dead["job_id"], "attempt": dead["attempt"],
                     "fencing_token": dead["fencing_token"], "worker_id": "g03-doomed"}
    later = lifecycle.clock.utc() + timedelta(seconds=600)
    lifecycle.store.recover_expired(moment=later)
    lifecycle.run_inference(dead["job_id"], worker_id="g03-replacement", lease_s=600.0)
    published = lifecycle.store.result(dead["job_id"])
    assert published is not None
    with pytest.raises(Exception) as refused:
        lifecycle.store.complete(dead["job_id"], attempt=stale_attempt, state="SUCCEEDED",
                                 payload={"prediction": {"label": "Bacterial_Spot"}},
                                 moment=later)
    assert getattr(refused.value, "code", "") in (FENCED_OUT, ALREADY_TERMINAL,
                                                  "ALREADY_PUBLISHED",
                                                  "CLAIM_NO_LONGER_CURRENT",
                                                  "LEASE_EXPIRED_FENCED_OUT")
    assert lifecycle.store.result(dead["job_id"])["result_digest"] == published["result_digest"]
    # and a stale retry settlement cannot reopen a terminal job either
    with pytest.raises(Exception) as retry_refused:
        lifecycle.store.complete(dead["job_id"], attempt=stale_attempt,
                                 state="UNAVAILABLE_OR_DEGRADED", payload=None, moment=later)
    assert getattr(retry_refused.value, "code", "") in (FENCED_OUT, ALREADY_TERMINAL,
                                                        "ALREADY_PUBLISHED",
                                                        "CLAIM_NO_LONGER_CURRENT",
                                                        "LEASE_EXPIRED_FENCED_OUT")
    assert lifecycle.store.job(dead["job_id"])["state"] in ("SUCCEEDED", "INCONCLUSIVE",
                                                            "UNAVAILABLE_OR_DEGRADED")


# --------------------------------------------------------------------------- #
# 7. a stale recovery snapshot may not reset a freshly claimed job
# --------------------------------------------------------------------------- #
def test_a_stale_recovery_snapshot_cannot_reset_a_newly_claimed_job(world, tmp_path):
    lifecycle = _parent(world, tmp_path)
    lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    code, lines = _await(_spawn(world, tmp_path, "die_in_inference", worker="g03-doomed",
                                lease_s=120.0))
    assert code == 9
    job_id = lines[-1]["job_id"]
    later = lifecycle.clock.utc() + timedelta(seconds=600)
    competitor = _parent(world, tmp_path)
    real_write = lifecycle.store._write
    interleaved = {"done": False}

    def write_after_competitor_acts():
        if not interleaved["done"]:
            interleaved["done"] = True
            # another process recovers the expired lease and claims the job for itself, between
            # this recoverer's snapshot and its update
            competitor.store.recover_expired(moment=later)
            competitor.store.claim(job_id, worker_id="g03-competitor", lease_s=600.0,
                                   moment=later)
        return real_write()

    lifecycle.store._write = write_after_competitor_acts
    # the slow recoverer still believes the dead claim is live and tries to reset it
    assert lifecycle.store.recover_expired(moment=later) == []
    after = lifecycle.store.job(job_id)
    assert after["state"] == "CLAIMED_OR_RUNNING"
    assert after["worker_id"] == "g03-competitor"
    assert after["fencing_token"] > int(lines[-1]["fencing_token"])
    assert lifecycle.store.result(job_id) is None


# --------------------------------------------------------------------------- #
# 8. retry exhaustion is a visible, truthful disposition
# --------------------------------------------------------------------------- #
def test_retry_exhaustion_produces_a_visible_terminal_disposition(world, tmp_path):
    lifecycle = _parent(world, tmp_path)
    result = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    job_id = result["job_id"]
    later = lifecycle.clock.utc()
    for _ in range(3):
        lifecycle.store.claim(job_id, worker_id="g03-lapsing", lease_s=60.0,
                              moment=later, max_attempts=3)
        later = later + timedelta(seconds=120)
        assert lifecycle.store.recover_expired(moment=later)            # the attempt lapses
    # a fourth claimant cannot be handed the job: exhaustion is written as a disposition
    with pytest.raises(Exception) as exhausted:
        lifecycle.store.claim(job_id, worker_id="g03-late", lease_s=3600.0, moment=later,
                              max_attempts=3)
    assert getattr(exhausted.value, "code", "") == ATTEMPTS_EXHAUSTED
    job = lifecycle.store.job(job_id)
    assert job["state"] == "TERMINAL_FAILURE", job
    terminal = lifecycle.store.result(job_id)
    assert terminal is not None
    assert terminal["payload"]["failure_code"] == ATTEMPTS_EXHAUSTED
    assert terminal["payload"]["attempts_used"] == job["attempt"]
    status = lifecycle.status(world["binding"]["capture_id"])
    assert status["state"] == "failed" and status["label"] is None   # STATUS_FAILED
    assert status["reason"] == ATTEMPTS_EXHAUSTED


# --------------------------------------------------------------------------- #
# 9. exactly-once publication, counted
# --------------------------------------------------------------------------- #
def test_publication_happens_exactly_once_across_death_recovery_and_replacement(
        world, tmp_path):
    lifecycle = _parent(world, tmp_path)
    ingest = lifecycle.ingest(binding=world["binding"], raw_bytes=S.jpeg_bytes())
    job_id = ingest["job_id"]
    code, lines = _await(_spawn(world, tmp_path, "die_in_inference", worker="g03-doomed",
                                lease_s=120.0))
    assert code == 9 and lines[-1]["job_id"] == job_id
    later = lifecycle.clock.utc() + timedelta(seconds=600)
    lifecycle.store.recover_expired(moment=later)
    published = []
    for worker in ("g03-a", "g03-b", "g03-c"):
        try:
            published.append(lifecycle.run_inference(job_id, worker_id=worker, lease_s=600.0))
        except Exception as exc:                      # a losing racer must refuse, not rewrite
            published.append({"state": "REFUSED", "code": getattr(exc, "code", None)})
    successes = [p for p in published
                 if p.get("state") in ("SUCCEEDED", "INCONCLUSIVE", "UNAVAILABLE_OR_DEGRADED")]
    assert len(successes) == 1, published
    audit = lifecycle.store.reconcile(byte_store=lifecycle.bytes, moment=later)
    assert audit["results"] == 1                      # ONE committed publication, counted
    row = lifecycle.store.result(job_id)
    assert lifecycle.store.result(job_id)["result_digest"] == row["result_digest"]
    assert audit["orphan_attempts"] == [] and audit["receipts_without_jobs"] == []
