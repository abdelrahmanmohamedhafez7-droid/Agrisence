"""P6 CP03 (Directive 04) — Group B: durable job states, lease, fencing, stale workers.

Directive 04 job states: PENDING, CLAIMED_OR_RUNNING, RETRY_PENDING, SUCCEEDED,
INCONCLUSIVE, UNAVAILABLE_OR_DEGRADED, TERMINAL_FAILURE. Claims increment a
monotonic fencing token and attempt; publications require the current token and
a live lease; expired leases are recovered to RETRY_PENDING and a stale worker
is fenced out.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION with SYNTHETIC_FIXTURE_CONTROL
prediction doubles (no real model executed in this group).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402

W = SUP03.W
SUP = SUP03.SUP
STORE = SUP03.STORE


def _setup(tmp_path, *, clock=None):
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    admission, payload, result = SUP03.ingest_valid(service)
    assert result.accepted is True, (result.reason_code, result.detail)
    clock_obj = clock if clock is not None else SUP03._ListClock()
    inference_authority = SUP03.default_inference_authority(result.receipt)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock_obj,
        authority=SUP03.default_authority(),
        inference_authority=inference_authority,
        predictor=SUP03.FixturePredictor(),
        service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    acc = worker.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is True, (acc.reason_code, acc.detail)
    return {
        "service": service, "bs": bs, "rs": rs, "js": js, "root": root,
        "admission": admission, "payload": payload, "ingest": result,
        "clock": clock_obj, "worker": worker, "job": acc.job,
        "ia": inference_authority,
    }


# --------------------------------------------------------------------------- #
# State constants + legal transition inventory
# --------------------------------------------------------------------------- #
def test_cp03_group_b_state_constants_exact():
    assert W.ALL_STATES == (
        "PENDING", "CLAIMED_OR_RUNNING", "RETRY_PENDING", "SUCCEEDED",
        "INCONCLUSIVE", "UNAVAILABLE_OR_DEGRADED", "TERMINAL_FAILURE",
    )
    assert set(W.TERMINAL_STATES) == {"SUCCEEDED", "INCONCLUSIVE", "TERMINAL_FAILURE"}
    assert set(W.CLAIMABLE_STATES) == {"PENDING", "RETRY_PENDING", "UNAVAILABLE_OR_DEGRADED"}
    assert W.TERMINAL_STATES + () == ("SUCCEEDED", "INCONCLUSIVE", "TERMINAL_FAILURE")
    assert not set(W.TERMINAL_STATES) & set(W.CLAIMABLE_STATES)
    assert set(W.ALL_STATES) == set(W.TERMINAL_STATES) | set(W.CLAIMABLE_STATES) | {"CLAIMED_OR_RUNNING"}


def test_cp03_group_b_registered_job_starts_pending_durable(tmp_path):
    s = _setup(tmp_path)
    job = s["js"].get_job(s["job"].job_id)
    assert job.state == W.STATE_PENDING
    assert job.terminal is False
    assert job.fencing_token == 0 and job.attempt == 0
    assert job.lease_id is None and job.worker_id is None
    events = s["js"].list_events(job.job_id)
    assert [(e["event"], e["from_state"], e["to_state"]) for e in events] == [
        ("JOB_REGISTERED", "", "PENDING")
    ]


def test_cp03_group_b_state_persists_across_store_reopen(tmp_path):
    s = _setup(tmp_path)
    job_id = s["job"].job_id
    s["js"].close()
    reopened = W.InferenceJobStore(s["root"].parent / "p6jobs")
    job = reopened.get_job(job_id)
    assert job is not None and job.state == W.STATE_PENDING
    assert job.job_id == job_id
    reopened.close()


# --------------------------------------------------------------------------- #
# Claim: lease + fencing token + attempt increment
# --------------------------------------------------------------------------- #
def test_cp03_group_b_claim_sets_lease_fence_and_attempt(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    claim = js.claim(s["job"].job_id, worker_id="worker-1", lease_ttl_seconds=300.0,
                     now_iso="2026-12-14T12:00:00Z")
    assert claim.ok is True and claim.code == "OK"
    assert claim.fencing_token == 1 and claim.attempt == 1
    assert claim.lease_id and claim.lease_id.startswith("ilease-")
    job = js.get_job(s["job"].job_id)
    assert job.state == W.STATE_CLAIMED
    assert job.terminal is False
    assert job.worker_id == "worker-1"
    assert job.lease_id == claim.lease_id
    assert job.fencing_token == 1 and job.attempt == 1
    assert job.lease_expires_at_utc == "2026-12-14T12:05:00Z"
    attempts = js.list_attempts(s["job"].job_id)
    assert len(attempts) == 1
    assert attempts[0]["attempt"] == 1 and attempts[0]["fencing_token"] == 1
    assert attempts[0]["worker_id"] == "worker-1"
    assert attempts[0]["started_at_utc"] == "2026-12-14T12:00:00Z"
    assert attempts[0]["finished_at_utc"] is None


def test_cp03_group_b_second_claim_while_lease_live_is_refused(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    first = js.claim(job_id, worker_id="worker-1", lease_ttl_seconds=300.0,
                     now_iso="2026-12-14T12:00:00Z")
    assert first.ok is True
    second = js.claim(job_id, worker_id="worker-2", lease_ttl_seconds=300.0,
                      now_iso="2026-12-14T12:04:59Z")
    assert second.ok is False and second.code == "LEASE_HELD"
    job = js.get_job(job_id)
    assert job.worker_id == "worker-1" and job.fencing_token == 1 and job.attempt == 1


def test_cp03_group_b_claim_unknown_job_refused(tmp_path):
    s = _setup(tmp_path)
    claim = s["js"].claim("infjob-" + "0" * 64, worker_id="worker-1",
                          lease_ttl_seconds=300.0, now_iso="2026-12-14T12:00:00Z")
    assert claim.ok is False and claim.code == "JOB_NOT_FOUND"


def test_cp03_group_b_claim_validation_fail_closed(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    bad_worker = js.claim(job_id, worker_id="", lease_ttl_seconds=300.0,
                          now_iso="2026-12-14T12:00:00Z")
    assert bad_worker.ok is False and bad_worker.code == "INVALID_WORKER_ID"
    for ttl in (0, -1, 0.0):
        bad_ttl = js.claim(job_id, worker_id="worker-1", lease_ttl_seconds=ttl,
                           now_iso="2026-12-14T12:00:00Z")
        assert bad_ttl.ok is False and bad_ttl.code == "INVALID_LEASE_TTL"
    assert js.get_job(job_id).state == W.STATE_PENDING


def test_cp03_group_b_claim_requires_utc_instant(tmp_path):
    s = _setup(tmp_path)
    with pytest.raises(ValueError):
        s["js"].claim(s["job"].job_id, worker_id="worker-1", lease_ttl_seconds=300.0,
                      now_iso="2026-12-14T12:00:00+00:00")
    with pytest.raises(ValueError):
        s["js"].claim(s["job"].job_id, worker_id="worker-1", lease_ttl_seconds=300.0,
                      now_iso="not-a-time")


# --------------------------------------------------------------------------- #
# Lease expiry takeover + recovery
# --------------------------------------------------------------------------- #
def test_cp03_group_b_expired_lease_recovered_to_retry_pending(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    claim = js.claim(job_id, worker_id="worker-1", lease_ttl_seconds=60.0,
                     now_iso="2026-12-14T12:00:00Z")
    assert claim.ok is True
    # Not expired yet at 12:00:59.
    assert js.recover_expired("2026-12-14T12:00:59Z") == []
    assert js.get_job(job_id).state == W.STATE_CLAIMED
    # Expired at 12:01:00 (inclusive boundary: now >= expires).
    recovered = js.recover_expired("2026-12-14T12:01:00Z")
    assert recovered == [job_id]
    job = js.get_job(job_id)
    assert job.state == W.STATE_RETRY
    assert job.terminal is False
    assert job.lease_id is None and job.worker_id is None
    assert job.reason_code == "LEASE_EXPIRED"
    attempts = js.list_attempts(job_id)
    assert attempts[0]["finished_at_utc"] == "2026-12-14T12:01:00Z"
    assert attempts[0]["outcome"] == "LEASE_EXPIRED"
    events = [e["event"] for e in js.list_events(job_id)]
    assert "LEASE_EXPIRED_RECOVERED" in events


def test_cp03_group_b_claim_after_expiry_takes_over_with_new_fence(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    first = js.claim(job_id, worker_id="worker-1", lease_ttl_seconds=60.0,
                     now_iso="2026-12-14T12:00:00Z")
    assert first.ok is True and first.fencing_token == 1
    second = js.claim(job_id, worker_id="worker-2", lease_ttl_seconds=60.0,
                      now_iso="2026-12-14T12:01:00Z")
    assert second.ok is True
    assert second.fencing_token == 2 and second.attempt == 2
    assert second.lease_id != first.lease_id
    job = js.get_job(job_id)
    assert job.worker_id == "worker-2" and job.fencing_token == 2
    attempts = js.list_attempts(job_id)
    assert len(attempts) == 2
    assert attempts[0]["outcome"] == "LEASE_EXPIRED"
    assert attempts[1]["worker_id"] == "worker-2" and attempts[1]["finished_at_utc"] is None


def test_cp03_group_b_worker_recover_expired_uses_trusted_clock(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    js.claim(job_id, worker_id="worker-1", lease_ttl_seconds=60.0,
             now_iso="2026-12-14T12:00:00Z")
    s["clock"].set("2026-12-14T12:00:30Z")
    assert s["worker"].recover_expired() == []
    s["clock"].set("2026-12-14T12:02:00Z")
    assert s["worker"].recover_expired() == [job_id]
    assert js.get_job(job_id).state == W.STATE_RETRY


# --------------------------------------------------------------------------- #
# Fencing: stale worker cannot publish
# --------------------------------------------------------------------------- #
def _claimed(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    claim = js.claim(job_id, worker_id="worker-1", lease_ttl_seconds=60.0,
                     now_iso="2026-12-14T12:00:00Z")
    assert claim.ok is True
    s.update({"job_id": job_id, "claim": claim})
    return s


def _payload_for(s, *, state, token, attempt, worker="worker-1", lease="ilease-x"):
    job = s["js"].get_job(s["job_id"])
    return W.seal_result_payload({
        "result_contract_version": W.RESULT_CONTRACT_VERSION,
        "execution_class": W.EXECUTION_CLASS_FIXTURE,
        "predictor": "FixturePredictor",
        "state": state,
        "job_id": job.job_id,
        "capture_id": job.capture_id,
        "receipt_id": job.receipt_id,
        "scope": {"tenant_id": job.scope[0], "farm_id": job.scope[1],
                  "plot_id": job.scope[2], "crop": job.scope[3]},
        "crop": job.crop,
        "expected_model_version": job.expected_model_version,
        "jpeg": {"bytes_sha256": job.bytes_sha256, "byte_length": job.byte_length,
                 "media_type": job.media_type, "protected_object_key": job.protected_object_key},
        "model": None, "runtime": None,
        "attempt": {"number": attempt, "fencing_token": token, "worker_id": worker,
                    "lease_id": lease, "started_at_utc": "2026-12-14T12:00:00Z",
                    "completed_at_utc": "2026-12-14T12:00:10Z"},
        "prediction": SUP03.cucumber_prediction(),
        "decode": None, "failure": None,
    })


def test_cp03_group_b_stale_fencing_token_publication_refused(tmp_path):
    s = _claimed(tmp_path)
    js = s["js"]
    # worker-2 takes over after expiry -> fence 2.
    second = js.claim(s["job_id"], worker_id="worker-2", lease_ttl_seconds=60.0,
                      now_iso="2026-12-14T12:01:00Z")
    assert second.ok is True and second.fencing_token == 2
    stale = _payload_for(s, state=W.STATE_SUCCEEDED, token=1, attempt=1)
    comp = js.complete(s["job_id"], fencing_token=1, outcome=W.STATE_SUCCEEDED,
                       payload=stale, now_iso="2026-12-14T12:01:10Z")
    assert comp.ok is False and comp.code == "FENCED_OUT"
    assert js.result_count() == 0
    job = js.get_job(s["job_id"])
    assert job.state == W.STATE_CLAIMED and job.terminal is False
    assert job.worker_id == "worker-2"
    events = [e["event"] for e in js.list_events(s["job_id"])]
    assert "FENCED_OUT_PUBLICATION_REFUSED" in events


def test_cp03_group_b_stale_worker_cannot_overwrite_current_terminal(tmp_path):
    s = _claimed(tmp_path)
    js = s["js"]
    second = js.claim(s["job_id"], worker_id="worker-2", lease_ttl_seconds=60.0,
                      now_iso="2026-12-14T12:01:00Z")
    live = _payload_for(s, state=W.STATE_SUCCEEDED, token=2, attempt=2, worker="worker-2",
                        lease=second.lease_id)
    ok = js.complete(s["job_id"], fencing_token=2, outcome=W.STATE_SUCCEEDED,
                     payload=live, now_iso="2026-12-14T12:01:10Z")
    assert ok.ok is True and ok.published is True
    # Stale worker-1 (token 1) now tries to publish: refused, result unchanged.
    stale = _payload_for(s, state=W.STATE_SUCCEEDED, token=1, attempt=1)
    refused = js.complete(s["job_id"], fencing_token=1, outcome=W.STATE_SUCCEEDED,
                          payload=stale, now_iso="2026-12-14T12:01:20Z")
    assert refused.ok is False
    assert refused.code in ("ALREADY_TERMINAL", "FENCED_OUT")
    assert js.result_count() == 1
    rb = js.read_result(s["job_id"])
    assert rb.payload["attempt"]["worker_id"] == "worker-2"
    assert rb.payload["attempt"]["fencing_token"] == 2
    assert rb.digest_ok is True


def test_cp03_group_b_publication_after_lease_expiry_refused(tmp_path):
    s = _claimed(tmp_path)
    js = s["js"]
    payload = _payload_for(s, state=W.STATE_SUCCEEDED, token=1, attempt=1)
    # Lease expired 12:01:00; publication attempted at exactly 12:01:00.
    comp = js.complete(s["job_id"], fencing_token=1, outcome=W.STATE_SUCCEEDED,
                       payload=payload, now_iso="2026-12-14T12:01:00Z")
    assert comp.ok is False and comp.code == "LEASE_EXPIRED_FENCED_OUT"
    assert js.result_count() == 0
    assert js.get_job(s["job_id"]).state == W.STATE_CLAIMED
    events = [e["event"] for e in js.list_events(s["job_id"])]
    assert "LEASE_EXPIRED_PUBLICATION_REFUSED" in events


def test_cp03_group_b_publication_before_expiry_succeeds(tmp_path):
    s = _claimed(tmp_path)
    js = s["js"]
    payload = _payload_for(s, state=W.STATE_SUCCEEDED, token=1, attempt=1)
    comp = js.complete(s["job_id"], fencing_token=1, outcome=W.STATE_SUCCEEDED,
                       payload=payload, now_iso="2026-12-14T12:00:59Z")
    assert comp.ok is True and comp.published is True
    job = js.get_job(s["job_id"])
    assert job.state == W.STATE_SUCCEEDED and job.terminal is True
    # Lease cleared; the publishing worker id is retained as provenance.
    assert job.lease_id is None
    assert job.worker_id == "worker-1"
    assert job.lease_expires_at_utc is None


# --------------------------------------------------------------------------- #
# Illegal transitions
# --------------------------------------------------------------------------- #
def test_cp03_group_b_complete_requires_claimed_state(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    payload = W.seal_result_payload({
        "result_contract_version": W.RESULT_CONTRACT_VERSION, "state": W.STATE_SUCCEEDED,
        "job_id": job_id, "capture_id": s["job"].capture_id, "receipt_id": s["job"].receipt_id,
        "attempt": {"number": 1, "fencing_token": 1, "worker_id": "w"},
    })
    comp = js.complete(job_id, fencing_token=1, outcome=W.STATE_SUCCEEDED,
                       payload=payload, now_iso="2026-12-14T12:00:10Z")
    assert comp.ok is False and comp.code == "ILLEGAL_TRANSITION"
    assert js.result_count() == 0


def test_cp03_group_b_complete_unknown_job_refused(tmp_path):
    s = _setup(tmp_path)
    comp = s["js"].complete("infjob-" + "1" * 64, fencing_token=1, outcome=W.STATE_SUCCEEDED,
                            payload={}, now_iso="2026-12-14T12:00:10Z")
    assert comp.ok is False and comp.code == "JOB_NOT_FOUND"


def test_cp03_group_b_complete_illegal_outcome_refused(tmp_path):
    s = _claimed(tmp_path)
    payload = _payload_for(s, state=W.STATE_CLAIMED, token=1, attempt=1)
    comp = s["js"].complete(s["job_id"], fencing_token=1, outcome=W.STATE_CLAIMED,
                            payload=payload, now_iso="2026-12-14T12:00:10Z")
    assert comp.ok is False and comp.code == "ILLEGAL_OUTCOME"
    assert s["js"].result_count() == 0


def test_cp03_group_b_terminal_job_cannot_be_claimed_again(tmp_path):
    s = _claimed(tmp_path)
    js = s["js"]
    payload = _payload_for(s, state=W.STATE_SUCCEEDED, token=1, attempt=1)
    done = js.complete(s["job_id"], fencing_token=1, outcome=W.STATE_SUCCEEDED,
                       payload=payload, now_iso="2026-12-14T12:00:10Z")
    assert done.published is True
    again = js.claim(s["job_id"], worker_id="worker-9", lease_ttl_seconds=60.0,
                     now_iso="2026-12-14T12:05:00Z")
    assert again.ok is False and again.code == "ALREADY_TERMINAL"


def test_cp03_group_b_terminal_job_cannot_transition_again(tmp_path):
    s = _claimed(tmp_path)
    js = s["js"]
    payload = _payload_for(s, state=W.STATE_SUCCEEDED, token=1, attempt=1)
    assert js.complete(s["job_id"], fencing_token=1, outcome=W.STATE_SUCCEEDED,
                       payload=payload, now_iso="2026-12-14T12:00:10Z").published is True
    second = js.complete(s["job_id"], fencing_token=1, outcome=W.STATE_INCONCLUSIVE,
                         payload=_payload_for(s, state=W.STATE_INCONCLUSIVE, token=1, attempt=1),
                         now_iso="2026-12-14T12:00:11Z")
    assert second.ok is False and second.code == "ALREADY_TERMINAL"
    assert js.result_count() == 1
    assert js.read_result(s["job_id"]).state == W.STATE_SUCCEEDED


# --------------------------------------------------------------------------- #
# Non-terminal outcomes: RETRY_PENDING and UNAVAILABLE_OR_DEGRADED
# --------------------------------------------------------------------------- #
def test_cp03_group_b_retry_pending_allows_reclaim_with_new_attempt(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    predictor = SUP03.FixturePredictor(error=RuntimeError("transient boom"))
    worker = W.P6InferenceWorker(
        byte_store=s["bs"], receipt_store=s["rs"], job_store=js, clock=s["clock"],
        authority=SUP03.default_authority(), inference_authority=s["ia"],
        predictor=predictor, service=s["service"],
        lease_ttl_seconds=60.0, max_attempts=3, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    run1 = worker.process(s["ingest"].handoff, admission=s["admission"])
    assert run1.outcome == W.STATE_RETRY
    assert run1.state == W.STATE_RETRY and run1.published is False
    assert run1.result_digest == ""
    job = js.get_job(job_id)
    assert job.state == W.STATE_RETRY and job.attempt == 1 and job.terminal is False
    assert js.result_count() == 0
    # A healthy predictor on the second attempt publishes SUCCEEDED.
    worker.predictor = SUP03.FixturePredictor()
    run2 = worker.process(s["ingest"].handoff, admission=s["admission"])
    assert run2.outcome == W.STATE_SUCCEEDED and run2.published is True
    assert run2.attempt == 2
    final = js.get_job(job_id)
    assert final.state == W.STATE_SUCCEEDED and final.attempt == 2 and final.terminal is True
    attempts = js.list_attempts(job_id)
    assert [a["outcome"] for a in attempts] == [W.STATE_RETRY, W.STATE_SUCCEEDED]
    # Only the terminal attempt produced a result row.
    assert js.result_count() == 1
    rb = js.read_result(job_id)
    assert rb.payload["attempt"]["number"] == 2
    assert rb.payload["attempt"]["fencing_token"] == 2
    assert rb.digest_ok is True


def test_cp03_group_b_unavailable_or_degraded_allows_reclaim(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    from agrisense.adapters import ModelUnavailable

    worker = W.P6InferenceWorker(
        byte_store=s["bs"], receipt_store=s["rs"], job_store=js, clock=s["clock"],
        authority=SUP03.default_authority(), inference_authority=s["ia"],
        predictor=SUP03.FixturePredictor(error=ModelUnavailable("weights absent")),
        service=s["service"], lease_ttl_seconds=60.0, max_attempts=3,
        enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    run = worker.process(s["ingest"].handoff, admission=s["admission"])
    assert run.outcome == W.STATE_UNAVAILABLE
    assert run.reason_code == "MODEL_UNAVAILABLE"
    assert run.published is False
    job = js.get_job(job_id)
    assert job.state == W.STATE_UNAVAILABLE and job.terminal is False
    assert job.reason_code == "MODEL_UNAVAILABLE"
    assert js.result_count() == 0
    # Still claimable once the runtime is restored.
    worker.predictor = SUP03.FixturePredictor()
    run2 = worker.process(s["ingest"].handoff, admission=s["admission"])
    assert run2.outcome == W.STATE_SUCCEEDED and run2.attempt == 2
    assert js.result_count() == 1


def test_cp03_group_b_attempts_exhausted_publishes_terminal_failure(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    worker = W.P6InferenceWorker(
        byte_store=s["bs"], receipt_store=s["rs"], job_store=js, clock=s["clock"],
        authority=SUP03.default_authority(), inference_authority=s["ia"],
        predictor=SUP03.FixturePredictor(error=RuntimeError("persistent boom")),
        service=s["service"], lease_ttl_seconds=60.0, max_attempts=2,
        enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    r1 = worker.process(s["ingest"].handoff, admission=s["admission"])
    assert r1.outcome == W.STATE_RETRY and r1.attempt == 1
    r2 = worker.process(s["ingest"].handoff, admission=s["admission"])
    assert r2.outcome == W.STATE_TERMINAL_FAILURE
    assert r2.reason_code == "ATTEMPTS_EXHAUSTED"
    assert r2.published is True and r2.attempt == 2
    job = js.get_job(job_id)
    assert job.state == W.STATE_TERMINAL_FAILURE and job.terminal is True
    assert job.attempt == 2
    rb = js.read_result(job_id)
    assert rb.found is True and rb.digest_ok is True
    assert rb.payload["state"] == W.STATE_TERMINAL_FAILURE
    assert rb.payload["failure"]["reason_code"] == "ATTEMPTS_EXHAUSTED"
    assert rb.payload["prediction"] is None
    # A further process call is a no-op ALREADY_TERMINAL.
    r3 = worker.process(s["ingest"].handoff, admission=s["admission"])
    assert r3.outcome == "ALREADY_TERMINAL"
    assert js.result_count() == 1
    # Max attempts at registration boundary also triggers the reserved failure
    # path without claiming a new attempt.
    assert js.result_count() == 1


def test_cp03_group_b_max_attempts_zero_publishes_reserved_failure(tmp_path):
    s = _setup(tmp_path)
    js = s["js"]
    job_id = s["job"].job_id
    worker = W.P6InferenceWorker(
        byte_store=s["bs"], receipt_store=s["rs"], job_store=js, clock=s["clock"],
        authority=SUP03.default_authority(), inference_authority=s["ia"],
        predictor=SUP03.FixturePredictor(),
        service=s["service"], max_attempts=0, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    run = worker.process(s["ingest"].handoff, admission=s["admission"])
    assert run.outcome == W.STATE_TERMINAL_FAILURE
    assert run.reason_code == "ATTEMPTS_EXHAUSTED"
    assert run.published is True and run.attempt == 0
    job = js.get_job(job_id)
    assert job.state == W.STATE_TERMINAL_FAILURE and job.terminal is True
    rb = js.read_result(job_id)
    assert rb.found and rb.digest_ok
    assert rb.payload["prediction"] is None
    # No lease was ever taken.
    assert js.list_attempts(job_id) == []
