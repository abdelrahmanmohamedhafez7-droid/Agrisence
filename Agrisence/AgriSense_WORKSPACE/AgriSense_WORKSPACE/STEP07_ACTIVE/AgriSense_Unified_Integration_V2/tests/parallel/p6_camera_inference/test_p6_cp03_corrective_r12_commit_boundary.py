"""P6 CP03 Directive 05 — R12: commit-boundary time + authority revalidation.

THE DEFECT UNDER TEST
---------------------
Entry-code `_finish` sampled `completed_at` BEFORE `before_publish_hook` and
before entering `InferenceJobStore.complete()`. `complete()` then compared the
lease expiry against that early instant, so a trusted clock that advanced past
the lease expiry between sampling and the publication transaction was ignored
and a stale publication succeeded. Likewise, a grant/lease revoked during
inference was never rechecked at the publication transaction boundary.

THE CORRECTION
--------------
* the commit instant is sampled INSIDE the `BEGIN IMMEDIATE` publication
  transaction (trusted clock), and the payload completion instant is stamped
  with that commit instant;
* `complete(..., precommit_revalidate=...)` re-checks LEASE + FENCING + THE
  INFERENCE GRANT at the exact commit boundary before any write; a refusal
  rolls back (no result row, nothing written);
* deterministic failpoints:
  - lease expires after compute before publish (`before_publish_hook`),
  - grant revoked before publish,
  - expiry while waiting for the commit lock (`before_commit_hook`),
  - takeover before the old worker publishes,
  - the new owner completes,
  - exactly one terminal result is published;
* crash controls (SIGKILL after claim / before publish, fresh-process
  recovery + takeover) are preserved (see group E);
* exactly-once PUBLICATION is asserted; exactly-once COMPUTATION is NOT
  claimed (two attempts may each compute; one publication wins).

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION / SYNTHETIC_FIXTURE_CONTROL.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402

W = SUP03.W
ADM = SUP03.ADM


def _setup(tmp_path, *, clock=None, ttl=60.0, before_publish=None, before_commit=None):
    clock = clock if clock is not None else SUP03._ListClock()
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    admission, payload, result = SUP03.ingest_valid(service)
    assert result.accepted is True, (result.reason_code, result.detail)
    grant_authority = SUP03.default_inference_authority(result.receipt)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=grant_authority,
        predictor=SUP03.FixturePredictor(), service=service, enforce_cpu_policy=False,
        lease_ttl_seconds=ttl,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
        before_publish_hook=before_publish, before_commit_hook=before_commit,
    )
    return {
        "clock": clock, "service": service, "bs": bs, "rs": rs, "js": js,
        "root": root, "admission": admission, "payload": payload, "result": result,
        "worker": worker, "grant_authority": grant_authority,
    }


def _job_id(s):
    return W.deterministic_job_id(s["result"].receipt, "cucumber-model-v1.0.0")[0]


# --------------------------------------------------------------------------- #
# Failpoint 1: lease expires after compute, before publish
# --------------------------------------------------------------------------- #
def test_r12_lease_expires_after_compute_before_publish_refused(tmp_path):
    clock = SUP03._ListClock()
    holder = {}

    def before_publish():
        clock.set("2026-12-14T12:05:00Z")  # 60s lease claimed at 12:00 expires 12:01

    s = _setup(tmp_path, clock=clock, ttl=60.0, before_publish=before_publish)
    holder["s"] = s
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    assert run.outcome == "LEASE_EXPIRED_FENCED_OUT", (run.outcome, run.detail)
    assert run.published is False
    assert s["js"].result_count() == 0
    assert s["js"].get_result(run.job_id) is None
    job = s["js"].get_job(run.job_id)
    assert job.state == W.STATE_CLAIMED and job.terminal is False


def test_r12_completion_instant_equals_commit_instant(tmp_path):
    """The payload completion instant is sampled inside the commit transaction."""
    clock = SUP03._ListClock()
    calls = {"n": 0}

    def before_publish():
        # Advance the clock ONCE, before the commit; publication succeeds only
        # because the lease is still live at the commit instant.
        calls["n"] += 1
        clock.set("2026-12-14T12:00:02Z")

    s = _setup(tmp_path, clock=clock, ttl=60.0, before_publish=before_publish)
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    assert run.outcome == W.STATE_SUCCEEDED and run.published is True
    assert calls["n"] == 1
    payload = run.result
    assert payload["attempt"]["started_at_utc"] == "2026-12-14T12:00:00Z"
    # The completion instant is the trusted clock value at the commit, NOT the
    # earlier claim/sample instant.
    assert payload["attempt"]["completed_at_utc"] == "2026-12-14T12:00:02Z"
    record = s["js"].get_result(run.job_id)
    assert record.payload_json == __import__("json").dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    assert record.published_at_utc == "2026-12-14T12:00:02Z"
    # Digest is valid over the stamped payload.
    assert W.compute_result_digest(payload) == payload["result_digest"] == run.result_digest


# --------------------------------------------------------------------------- #
# Failpoint 2: grant revoked before publish
# --------------------------------------------------------------------------- #
def test_r12_grant_revoked_before_publish_refused(tmp_path):
    clock = SUP03._ListClock()
    state = {}

    def before_publish():
        ga = state["s"]["grant_authority"]
        for grant in list(ga.grants.values()):
            ga.revoke_grant(grant.grant_id)

    s = _setup(tmp_path, clock=clock, ttl=300.0, before_publish=before_publish)
    state["s"] = s
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    assert run.outcome.startswith("INFERENCE_GRANT_REFUSED_AT_COMMIT")
    assert "INFERENCE_GRANT_REVOKED" in run.outcome
    assert run.published is False
    assert s["js"].result_count() == 0
    job = s["js"].get_job(run.job_id)
    assert job.terminal is False and job.state == W.STATE_CLAIMED


def test_r12_grant_revoked_during_inference_refused(tmp_path):
    """Revocation inside the predictor (after claim, before publication)."""
    clock = SUP03._ListClock()
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    admission, payload, result = SUP03.ingest_valid(service)
    ga = SUP03.default_inference_authority(result.receipt)

    class RevokeDuringPredictor(SUP03.FixturePredictor):
        def predict(self, *, crop, raw_bytes):
            for grant in list(ga.grants.values()):
                ga.revoke_grant(grant.grant_id)
            return super().predict(crop=crop, raw_bytes=raw_bytes)

    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=ga,
        predictor=RevokeDuringPredictor(), service=service, enforce_cpu_policy=False,
        lease_ttl_seconds=300.0,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.published is False
    assert "INFERENCE_GRANT_REFUSED_AT_COMMIT" in run.outcome
    assert js.result_count() == 0


# --------------------------------------------------------------------------- #
# Failpoint 3: grant expires while waiting for the commit lock
# --------------------------------------------------------------------------- #
def test_r12_grant_expires_while_waiting_for_commit_lock(tmp_path):
    clock = SUP03._ListClock()
    state = {}

    def before_commit():
        # The deterministic "waiting for the lock" failpoint: time advances
        # AFTER the payload is built and BEFORE the commit transaction samples
        # its trusted clock.
        clock.set("2026-12-14T12:00:31Z")

    s = _setup(tmp_path, clock=clock, ttl=300.0, before_commit=before_commit)
    # Grant expires at 12:00:30; commit instant is 12:00:31.
    s["grant_authority"].grants.clear()
    for grant in SUP03.default_inference_authority(
        s["result"].receipt, expires_at_utc="2026-12-14T12:00:30Z"
    ).grants.values():
        s["grant_authority"].add_grant(grant)
    s["worker"].inference_authority = s["grant_authority"]
    state["s"] = s
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    assert run.published is False
    assert "INFERENCE_GRANT_REFUSED_AT_COMMIT" in run.outcome
    assert "INFERENCE_GRANT_EXPIRED" in run.outcome
    assert s["js"].result_count() == 0


# --------------------------------------------------------------------------- #
# Failpoint 4-5: takeover before old worker publishes; new owner completes
# --------------------------------------------------------------------------- #
def test_r12_takeover_before_old_worker_publishes_new_owner_completes(tmp_path):
    clock = SUP03._ListClock()
    state = {}

    def before_publish_takeover():
        s = state["s"]
        # The old worker's lease expired at 12:01; worker-2 takes over and
        # completes FIRST, publishing the single terminal result.
        clock.set("2026-12-14T12:01:05Z")
        takeover_claim = s["js"].claim(
            _job_id(s), worker_id="worker-2", lease_ttl_seconds=60.0,
            now_iso="2026-12-14T12:01:05Z",
        )
        assert takeover_claim.ok is True and takeover_claim.fencing_token == 2
        job = s["js"].get_job(_job_id(s))
        new_payload = W.seal_result_payload({
            "result_contract_version": W.RESULT_CONTRACT_VERSION,
            "execution_class": W.EXECUTION_CLASS_FIXTURE,
            "predictor": "FixturePredictor",
            "state": W.STATE_SUCCEEDED,
            "job_id": job.job_id, "capture_id": job.capture_id,
            "receipt_id": job.receipt_id,
            "scope": {"tenant_id": job.scope[0], "farm_id": job.scope[1],
                      "plot_id": job.scope[2], "crop": job.scope[3]},
            "crop": job.crop,
            "expected_model_version": job.expected_model_version,
            "jpeg": {"bytes_sha256": job.bytes_sha256, "byte_length": job.byte_length,
                     "media_type": job.media_type,
                     "protected_object_key": job.protected_object_key},
            "model": None, "runtime": None,
            "attempt": {"number": 2, "fencing_token": 2, "worker_id": "worker-2",
                        "lease_id": takeover_claim.lease_id,
                        "started_at_utc": "2026-12-14T12:01:05Z",
                        "completed_at_utc": "2026-12-14T12:01:06Z"},
            "prediction": SUP03.cucumber_prediction(),
            "decode": None, "failure": None,
        })
        comp = s["js"].complete(
            job.job_id, fencing_token=2, outcome=W.STATE_SUCCEEDED,
            payload=new_payload, now_iso="2026-12-14T12:01:06Z",
        )
        assert comp.ok is True and comp.published is True
        state["winner_digest"] = comp.result_digest

    s = _setup(tmp_path, clock=clock, ttl=60.0, before_publish=before_publish_takeover)
    state["s"] = s
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    # The stale worker's publication is refused; exactly one result remains,
    # and it is the new owner's.
    assert run.published is False
    assert run.outcome in ("FENCED_OUT", "ALREADY_TERMINAL", "LEASE_EXPIRED_FENCED_OUT")
    assert s["js"].result_count() == 1
    record = s["js"].get_result(_job_id(s))
    assert record.result_digest == state["winner_digest"]
    assert record.fencing_token == 2 and record.worker_id == "worker-2"
    job = s["js"].get_job(_job_id(s))
    assert job.state == W.STATE_SUCCEEDED and job.terminal is True
    assert job.fencing_token == 2


def test_r12_stale_worker_computed_but_fenced_single_result(tmp_path):
    """The old worker completes compute, then loses the lease; new owner wins."""
    clock = SUP03._ListClock()
    calls = []
    s = _setup(tmp_path, clock=clock)
    s["worker"].predictor = SUP03.FixturePredictor(calls=calls)

    def before_publish():
        # Lease expiry + takeover happen after the old worker's compute.
        clock.set("2026-12-14T12:02:00Z")
        claim = s["js"].claim(_job_id(s), worker_id="owner-2", lease_ttl_seconds=60.0,
                              now_iso="2026-12-14T12:02:00Z")
        assert claim.ok is True

    s["worker"]._before_publish_hook = before_publish
    # Old worker's compute happened once.
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    assert len(calls) == 1
    assert run.published is False
    # The new owner (same worker object, new call) re-claims after the old
    # attempt was fenced and publishes exactly one result.
    # Old attempt remains CLAIMED under owner-2's lease; recover at expiry.
    clock.set("2026-12-14T12:03:01Z")
    recovered = s["worker"].recover_expired()
    assert recovered == [_job_id(s)]
    # Remove the failpoint before the legitimate new owner's attempt.
    s["worker"]._before_publish_hook = None
    run2 = s["worker"].process(s["result"].handoff, admission=s["admission"],
                               worker_id="owner-2")
    assert run2.outcome == W.STATE_SUCCEEDED and run2.published is True
    assert s["js"].result_count() == 1
    assert len(calls) == 2  # computation repeated -> exactly-once NOT claimed


# --------------------------------------------------------------------------- #
# Store-level commit-boundary clock semantics (direct `complete()` API)
# --------------------------------------------------------------------------- #
def test_r12_store_complete_with_trusted_clock_samples_commit_instant(tmp_path):
    clock = SUP03._ListClock()
    s = _setup(tmp_path, clock=clock)
    acc = s["worker"].accept_handoff(s["result"].handoff, admission=s["admission"])
    job_id = acc.job.job_id
    claim = s["js"].claim(job_id, worker_id="worker-1", lease_ttl_seconds=60.0,
                          now_iso="2026-12-14T12:00:00Z")
    assert claim.ok is True
    job = s["js"].get_job(job_id)
    payload = W.seal_result_payload({
        "result_contract_version": W.RESULT_CONTRACT_VERSION,
        "execution_class": W.EXECUTION_CLASS_FIXTURE, "predictor": "FixturePredictor",
        "state": W.STATE_SUCCEEDED, "job_id": job_id,
        "capture_id": job.capture_id, "receipt_id": job.receipt_id,
        "attempt": {"number": 1, "fencing_token": 1, "worker_id": "worker-1",
                    "lease_id": claim.lease_id,
                    "started_at_utc": "2026-12-14T12:00:00Z",
                    "completed_at_utc": "2026-12-14T12:00:00Z"},
    })
    # The stored `now_iso` is early (12:00:10) but the trusted clock is past
    # the lease expiry (12:01:05): the commit instant governs -> refused.
    clock.set("2026-12-14T12:01:05Z")
    refused = s["js"].complete(
        job_id, fencing_token=1, outcome=W.STATE_SUCCEEDED, payload=payload,
        now_iso="2026-12-14T12:00:10Z", clock=clock,
    )
    assert refused.ok is False
    assert refused.code == "LEASE_EXPIRED_FENCED_OUT"
    assert s["js"].result_count() == 0


def test_r12_store_precommit_revalidate_refusal_rolls_back(tmp_path):
    clock = SUP03._ListClock()
    s = _setup(tmp_path, clock=clock)
    acc = s["worker"].accept_handoff(s["result"].handoff, admission=s["admission"])
    job_id = acc.job.job_id
    claim = s["js"].claim(job_id, worker_id="worker-1", lease_ttl_seconds=60.0,
                          now_iso="2026-12-14T12:00:00Z")
    job = s["js"].get_job(job_id)
    payload = W.seal_result_payload({
        "result_contract_version": W.RESULT_CONTRACT_VERSION,
        "execution_class": W.EXECUTION_CLASS_FIXTURE, "predictor": "FixturePredictor",
        "state": W.STATE_SUCCEEDED, "job_id": job_id,
        "capture_id": job.capture_id, "receipt_id": job.receipt_id,
        "attempt": {"number": 1, "fencing_token": 1, "worker_id": "worker-1"},
    })

    def refuse(job_row, now_iso):
        return False, "PRECOMMIT_TEST_REFUSAL", "simulated revocation at commit"

    comp = s["js"].complete(
        job_id, fencing_token=claim.fencing_token, outcome=W.STATE_SUCCEEDED,
        payload=payload, now_iso="2026-12-14T12:00:10Z", clock=clock,
        precommit_revalidate=refuse,
    )
    assert comp.ok is False and comp.code == "PRECOMMIT_TEST_REFUSAL"
    assert s["js"].result_count() == 0
    assert s["js"].get_job(job_id).state == W.STATE_CLAIMED
    assert s["js"].get_job(job_id).terminal is False


# --------------------------------------------------------------------------- #
# Causal discriminator: sampling time before the commit is caught
# --------------------------------------------------------------------------- #
def test_r12_discriminator_early_time_sample_is_caught(tmp_path):
    """A mutant that commits with a pre-sampled instant is discriminated."""
    clock = SUP03._ListClock()
    s = _setup(tmp_path, clock=clock, ttl=60.0)
    acc = s["worker"].accept_handoff(s["result"].handoff, admission=s["admission"])
    job_id = acc.job.job_id
    claim = s["js"].claim(job_id, worker_id="worker-1", lease_ttl_seconds=60.0,
                          now_iso="2026-12-14T12:00:00Z")
    job = s["js"].get_job(job_id)
    payload = W.seal_result_payload({
        "result_contract_version": W.RESULT_CONTRACT_VERSION,
        "execution_class": W.EXECUTION_CLASS_FIXTURE, "predictor": "FixturePredictor",
        "state": W.STATE_SUCCEEDED, "job_id": job_id,
        "capture_id": job.capture_id, "receipt_id": job.receipt_id,
        "attempt": {"number": 1, "fencing_token": 1, "worker_id": "worker-1"},
    })
    # Trusted clock advanced past lease expiry; early-sample commit uses
    # now_iso=12:00:10 (the entry-code defect) and would wrongly succeed.
    clock.set("2026-12-14T12:05:00Z")
    early = s["js"].complete(
        job_id, fencing_token=1, outcome=W.STATE_SUCCEEDED, payload=payload,
        now_iso="2026-12-14T12:00:10Z",
    )
    assert early.ok is True  # the mutant (no clock, early sample) publishes
    assert s["js"].result_count() == 1
    # The corrected call (trusted clock) refuses the same publication.
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        clock2 = SUP03._ListClock()
        s2 = _setup(Path(td), clock=clock2, ttl=60.0)
        acc2 = s2["worker"].accept_handoff(s2["result"].handoff, admission=s2["admission"])
        jid2 = acc2.job.job_id
        s2["js"].claim(jid2, worker_id="worker-1", lease_ttl_seconds=60.0,
                       now_iso="2026-12-14T12:00:00Z")
        job2 = s2["js"].get_job(jid2)
        p2 = W.seal_result_payload({
            "result_contract_version": W.RESULT_CONTRACT_VERSION,
            "execution_class": W.EXECUTION_CLASS_FIXTURE, "predictor": "FixturePredictor",
            "state": W.STATE_SUCCEEDED, "job_id": jid2,
            "capture_id": job2.capture_id, "receipt_id": job2.receipt_id,
            "attempt": {"number": 1, "fencing_token": 1, "worker_id": "worker-1"},
        })
        clock2.set("2026-12-14T12:05:00Z")
        corrected = s2["js"].complete(
            jid2, fencing_token=1, outcome=W.STATE_SUCCEEDED, payload=p2,
            now_iso="2026-12-14T12:00:10Z", clock=clock2,
        )
        assert corrected.ok is False and corrected.code == "LEASE_EXPIRED_FENCED_OUT"
        assert s2["js"].result_count() == 0
