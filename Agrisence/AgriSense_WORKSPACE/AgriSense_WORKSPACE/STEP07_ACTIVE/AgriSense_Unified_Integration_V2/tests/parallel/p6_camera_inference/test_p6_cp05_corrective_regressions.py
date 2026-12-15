"""P6 CP05 (Directive 06) — corrected R14–R16 regression discriminators.

These tests exercise the isolated P6 candidate only. They retain the valid
continuations alongside each corrected refusal, and use only generated JPEGs
and SYNTHETIC_FIXTURE_CONTROL predictors except for the separately gated CP04
real-model suite.
"""

from __future__ import annotations

import copy
import dataclasses
import datetime
import sqlite3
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
EV = CS.EV
RT = CS.RT
STORE = CS.STORE
SVC = CS.SUP03.SVC
SUP03 = CS.SUP03


def _stored_env(tmp_path, **kwargs):
    """Commit one receipt, register the owner grants, and return its handoff."""
    env = CS.make_lifecycle(tmp_path, **kwargs)
    phase1 = env["orch"].run_once(env["record"], run_inference=False)
    assert phase1.receipt is not None, phase1.record.as_dict()
    CS.add_grants_for_receipt(env, phase1.receipt)
    record = env["record"]
    admission = LC.build_admission_for(record)
    envelope = SUP03.make_upload_envelope(
        env["payload"], capture_id=record.capture_id, node_id=record.node_id,
        boot_id=record.boot_id, session_id=record.session_id,
        binding_revision=record.binding_revision,
    )
    ingest = env["service"].ingest(
        envelope, env["payload"], admission=admission,
        authority=env["iface"].capture_authority(record),
    )
    assert ingest.accepted is True and ingest.handoff is not None, (
        ingest.reason_code, ingest.detail,
    )
    return env, phase1, ingest.handoff


def _read_grant_id(env, job_id):
    return SUP03.explicit_grant_id(
        env["ga"], job_id, operation=ADM.GRANT_OPERATION_READ_RESULT,
    )


def _restart_lifecycle_without_capture_providers(env):
    """Rebuild the consumer/orchestrator around the persisted SQLite stores."""
    record = env["record"]
    calls = {"payload": 0, "status": 0}

    def forbidden_payload(_record):
        calls["payload"] += 1
        raise RuntimeError("payload provider must not be used for a persisted receipt")

    def forbidden_status(_record):
        calls["status"] += 1
        raise RuntimeError("capture status must not be queried for a persisted receipt")

    worker = SUP03.make_worker(
        env["service"], env["bs"], env["rs"], env["js"], env["clock"],
        authority=env["iface"].capture_authority(record),
        inference_authority=env["ga"], predictor=SUP03.FixturePredictor(),
        enforce_cpu_policy=False,
    )
    orch = LC.CameraLifecycleOrchestrator(
        interface=env["iface"], worker=worker, service=env["service"],
        clock=env["clock"], inference_authority=env["ga"],
        payload_provider=forbidden_payload, status_provider=forbidden_status,
    )
    env["worker"] = worker
    env["orch"] = orch
    env["restart_provider_calls"] = calls
    return worker, orch


def test_cp05_r14_a_identity_policy_ignores_legacy_metadata_but_rejects_identity_tamper(tmp_path):
    env, _phase1, handoff = _stored_env(tmp_path)

    # Positive control: a valid handoff and legacy non-identity fields remain
    # consumable under the single CP02 identity policy.
    accepted = env["worker"].accept_handoff(handoff)
    assert accepted.accepted is True and accepted.reason_code == "OK"
    for field, value in (
        ("authority_id", None),
        ("authority_id", "NOT_AN_IDENTITY_FIELD"),
        ("lease_id", "lease-tampered"),
    ):
        changed = copy.deepcopy(handoff)
        changed[field] = value
        replay = env["worker"].accept_handoff(changed)
        assert replay.accepted is True, (field, replay.reason_code, replay.detail)
        assert replay.job.job_id == accepted.job.job_id
    assert env["js"].job_count() == 1

    # Corrected rejection: a true receipt-identity field is still refused.
    env2, _phase12, handoff2 = _stored_env(tmp_path / "identity-mismatch")
    changed = copy.deepcopy(handoff2)
    changed["node_id"] = "cam-tampered"
    refused = env2["worker"].accept_handoff(changed)
    assert refused.accepted is False
    assert refused.reason_code == "HANDOFF_RECEIPT_MISMATCH"
    assert "node_id" in refused.detail
    assert env2["js"].job_count() == 0


def test_cp05_r14_b_persisted_job_identity_refuses_then_valid_identity_continues(tmp_path):
    env, phase1, handoff = _stored_env(tmp_path)
    accepted = env["worker"].accept_handoff(handoff)
    assert accepted.accepted is True
    job_id = accepted.job.job_id
    expected_job_id, expected_identity = W.deterministic_job_id(
        phase1.receipt, ADM.REGISTRY_ACTIVE_VERSIONS[phase1.receipt.scope[3]],
    )
    assert job_id == expected_job_id

    # Tamper the persisted identity digest: no claim, execution, or result.
    with sqlite3.connect(str(env["js"].path)) as conn:
        conn.execute(
            "UPDATE inference_jobs SET job_identity_sha256=? WHERE job_id=?",
            ("0" * 64, job_id),
        )
    refused = env["worker"].process_persisted_job(job_id)
    assert refused.outcome == "REJECTED"
    assert refused.reason_code == "PERSISTED_JOB_IDENTITY_MISMATCH"
    assert refused.published is False
    assert env["js"].result_count() == 0

    # Positive continuation after restoring the one deterministic identity.
    with sqlite3.connect(str(env["js"].path)) as conn:
        conn.execute(
            "UPDATE inference_jobs SET job_identity_sha256=? WHERE job_id=?",
            (expected_identity, job_id),
        )
    resumed = env["worker"].process_persisted_job(job_id)
    assert resumed.outcome == W.STATE_SUCCEEDED, (resumed.reason_code, resumed.detail)
    assert resumed.published is True and resumed.job_id == expected_job_id
    assert env["js"].result_count() == 1


def test_cp05_r15_c_result_read_operation_and_grant_reference_are_fixed(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    run = CS.run_lifecycle(env)
    job_id = run.record.inference_job_id
    infer_grant_id = SUP03.explicit_grant_id(
        env["ga"], job_id, operation=ADM.GRANT_OPERATION_INFER,
    )
    read_grant_id = _read_grant_id(env, job_id)
    assert infer_grant_id and read_grant_id

    confused = env["worker"].read_terminal_result(
        job_id, grant_id=infer_grant_id, operation=ADM.GRANT_OPERATION_INFER,
    )
    assert confused.found is False and confused.reason_code == "READ_OPERATION_INVALID"
    implicit = env["worker"].read_terminal_result(job_id)
    assert implicit.found is False and implicit.reason_code == "INFERENCE_GRANT_MISSING"
    valid = env["worker"].read_terminal_result(job_id, grant_id=read_grant_id)
    assert valid.found is True and valid.authorized is True and valid.digest_ok is True


def test_cp05_r15_d_caller_authority_override_refuses_then_configured_worker_continues(tmp_path):
    env, _phase1, handoff = _stored_env(tmp_path)
    accepted = env["worker"].accept_handoff(handoff)
    assert accepted.accepted is True
    job_id = accepted.job.job_id
    receipt = env["service"].receipt_store.lookup_by_receipt_id(accepted.job.receipt_id)
    minted_infer = SUP03.inference_authority_with(
        SUP03.grant_for_receipt(receipt, operation=ADM.GRANT_OPERATION_INFER),
    )
    minted_read = SUP03.inference_authority_with(
        SUP03.grant_for_receipt(receipt, operation=ADM.GRANT_OPERATION_READ_RESULT),
    )

    bare = SUP03.make_worker(
        env["service"], env["bs"], env["rs"], env["js"], env["clock"],
        authority=None, inference_authority=None, enforce_cpu_policy=False,
    )
    refused_process = bare.process_persisted_job(job_id, inference_authority=minted_infer)
    assert refused_process.outcome == "REJECTED"
    assert refused_process.reason_code == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED"
    refused_read = bare.read_terminal_result(
        job_id, grant_authority=minted_read,
        grant_id=SUP03.explicit_grant_id(
            minted_read, job_id, operation=ADM.GRANT_OPERATION_READ_RESULT,
        ),
    )
    assert refused_read.found is False
    assert refused_read.reason_code == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED"

    continued = env["worker"].process_persisted_job(job_id)
    assert continued.outcome == W.STATE_SUCCEEDED and continued.published is True
    read_id = _read_grant_id(env, job_id)
    valid_read = env["worker"].read_terminal_result(job_id, grant_id=read_id)
    assert valid_read.found is True and valid_read.digest_ok is True
    overridden = env["worker"].read_terminal_result(
        job_id, grant_authority=minted_read, grant_id=read_id,
    )
    assert overridden.found is False
    assert overridden.reason_code == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED"


def test_cp05_r15_e_unconfigured_service_is_explicit_owner_seam_not_worker_authority(tmp_path):
    """Keep the R11 unconfigured-service owner seam; workers stay strict."""
    env, phase1, _handoff = _stored_env(tmp_path)
    assert env["service"].inference_authority is None
    job_id, _ = W.deterministic_job_id(
        phase1.receipt, ADM.REGISTRY_ACTIVE_VERSIONS[phase1.receipt.scope[3]],
    )
    infer_grant_id = SUP03.explicit_grant_id(
        env["ga"], job_id, operation=ADM.GRANT_OPERATION_INFER,
    )
    with pytest.raises(STORE.StorageError) as missing:
        env["service"].read_bytes_for_inference(
            grant_authority=env["ga"], receipt_id=phase1.receipt.receipt_id,
            inference_job_id=job_id, authorized_operation=ADM.GRANT_OPERATION_INFER,
            model_version=ADM.REGISTRY_ACTIVE_VERSIONS[phase1.receipt.scope[3]],
        )
    assert missing.value.code == "INFERENCE_GRANT_MISSING"

    data = env["service"].read_bytes_for_inference(
        grant_authority=env["ga"], grant_id=infer_grant_id,
        receipt_id=phase1.receipt.receipt_id, inference_job_id=job_id,
        authorized_operation=ADM.GRANT_OPERATION_INFER,
        model_version=ADM.REGISTRY_ACTIVE_VERSIONS[phase1.receipt.scope[3]],
    )
    assert data == env["payload"]

    # Once the service itself has a configured authority, a different object
    # cannot replace it, even when it carries a matching grant record.
    configured = SVC.P6UploadIngestionService(
        byte_store=env["bs"], receipt_store=env["rs"], clock=env["clock"],
        inference_authority=env["ga"],
    )
    alternate = SUP03.inference_authority_with(
        next(g for g in env["ga"].grants.values()
             if g.inference_job_id == job_id
             and g.authorized_operation == ADM.GRANT_OPERATION_INFER),
    )
    with pytest.raises(STORE.StorageError) as exc:
        configured.read_bytes_for_inference(
            grant_authority=alternate, grant_id=infer_grant_id,
            receipt_id=phase1.receipt.receipt_id, inference_job_id=job_id,
            authorized_operation=ADM.GRANT_OPERATION_INFER,
            model_version=ADM.REGISTRY_ACTIVE_VERSIONS[phase1.receipt.scope[3]],
        )
    assert exc.value.code == "INFERENCE_AUTHORITY_OVERRIDE_REFUSED"


def test_cp05_r15_f_already_terminal_honors_read_result_false_and_resumes_receipt_first(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    first = env["orch"].run_once(env["record"], run_inference=False)
    assert first.receipt is not None
    CS.add_grants_for_receipt(env, first.receipt)
    job_id, _ = W.deterministic_job_id(
        first.receipt, ADM.REGISTRY_ACTIVE_VERSIONS[first.receipt.scope[3]],
    )
    read_id = _read_grant_id(env, job_id)
    completed = env["orch"].run_once(env["record"], read_grant_id=read_id)
    assert completed.record.status == LC.ST_INFERENCE_DONE
    assert completed.record.result_readable is True
    receipt_id = completed.record.durable_receipt_id

    # Requirement correction: a persisted receipt is reconciled BEFORE any
    # capture/upload transition. It is not weakened into another idempotent
    # upload attempt; the same receipt/job identities are resumed directly.
    # The terminal branch must still honor read_result=False without a hidden
    # result read.
    replay = env["orch"].run_once(env["record"], read_result=False)
    assert replay.record.reason_code == "ALREADY_TERMINAL"
    assert replay.record.durable_receipt_id == receipt_id
    assert replay.record.inference_job_id == job_id
    assert "PERSISTED_RECEIPT_RECONCILED" in replay.record.ledger
    assert "UPLOAD_IDEMPOTENT_REPLAY" not in replay.record.ledger
    assert "CAPTURE_REQUEST_VALIDATED" not in replay.record.ledger
    assert "UPLOAD_CLAIM_VALIDATED" not in replay.record.ledger
    assert replay.record.result_readable is False
    assert replay.record.result_digest_ok is False
    assert replay.result_payload is None
    assert not any(item.startswith("RESULT_RETRIEVAL:") for item in replay.record.ledger)
    assert "RESULT_RETRIEVED:OK" not in replay.record.ledger
    assert env["js"].job_count() == 1

    unauthorized = env["orch"].run_once(
        env["record"], read_result=True, read_grant_id="grant-not-owned",
    )
    assert unauthorized.record.inference_state == W.STATE_SUCCEEDED
    assert unauthorized.record.status == LC.ST_INFERENCE_DONE
    assert unauthorized.record.result_readable is False
    assert unauthorized.record.result_digest_ok is False
    assert unauthorized.result_payload is None

    # Digest-tampered readback is not surfaced as readable even though the
    # persisted worker row remains terminal SUCCEEDED.
    with env["js"]._lock:
        env["js"]._conn.execute(
            "UPDATE inference_results SET result_digest=? WHERE job_id=?",
            ("0" * 64, job_id),
        )
    tampered = env["orch"].run_once(
        env["record"], read_result=True, read_grant_id=read_id,
    )
    assert tampered.record.inference_state == W.STATE_SUCCEEDED
    assert tampered.record.status == LC.ST_INFERENCE_DONE
    assert tampered.record.result_readable is False
    assert tampered.record.result_digest_ok is False
    assert tampered.result_payload is None


def test_cp05_r16_f_durable_and_yellow_proposals_require_persisted_receipt(tmp_path):
    env, phase1, _handoff = _stored_env(tmp_path)
    receipt = phase1.receipt
    committed = receipt.receipt_time_utc

    good = EV.yellow_led_eligibility(
        verified_durable_receipt=receipt, receipt_store=env["rs"], now_utc=committed,
    )
    assert good.eligible is True
    event = EV.propose_durable_upload_receipt(
        receipt, receipt_store=env["rs"], now_utc=committed,
    )
    assert event.receipt_durable is True and event.yellow_led_eligible is True

    forged_time = dataclasses.replace(receipt, receipt_time_utc="2020-01-01T00:00:00Z")
    refused_time = EV.yellow_led_eligibility(
        verified_durable_receipt=forged_time, receipt_store=env["rs"], now_utc=committed,
    )
    assert refused_time.eligible is False
    assert refused_time.reason_code == "YELLOW_RECEIPT_IDENTITY_MISMATCH"
    with pytest.raises(ValueError, match="persisted row"):
        EV.propose_durable_upload_receipt(
            forged_time, receipt_store=env["rs"], now_utc=committed,
        )

    nonpersisted = dataclasses.replace(receipt, receipt_id="rcpt-not-persisted")
    refused_ref = EV.yellow_led_eligibility(
        verified_durable_receipt=nonpersisted, receipt_store=env["rs"], now_utc=committed,
    )
    assert refused_ref.eligible is False
    assert refused_ref.reason_code == "YELLOW_RECEIPT_NOT_PERSISTED"

    class _DuckReceipt:
        status = "durable"
        receipt_id = receipt.receipt_id
        receipt_time_utc = receipt.receipt_time_utc

    duck = EV.yellow_led_eligibility(
        verified_durable_receipt=_DuckReceipt(), receipt_store=env["rs"], now_utc=committed,
    )
    assert duck.eligible is False
    assert duck.reason_code == "YELLOW_REQUIRES_VERIFIED_DURABLE_RECEIPT"


def test_cp05_r16_g_lifecycle_yellow_uses_store_identity_and_trusted_time(tmp_path):
    env, phase1, _handoff = _stored_env(tmp_path)
    receipt = phase1.receipt
    future = dataclasses.replace(
        receipt,
        receipt_time_utc=(W.parse_utc(receipt.receipt_time_utc)
                          + datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    now = W._utc_iso(env["clock"].now())
    policy = EV.yellow_led_eligibility(
        verified_durable_receipt=future, receipt_store=env["rs"], now_utc=now,
    )
    lifecycle = env["orch"]._yellow_eligible(future)
    assert policy.eligible is False
    assert policy.reason_code == "YELLOW_RECEIPT_IDENTITY_MISMATCH"
    assert lifecycle is False
    assert env["orch"]._yellow_eligible(receipt) is True


def test_cp05_r16_h_retention_rejects_bool_and_cross_scope_but_keeps_valid_dry_run():
    with pytest.raises(ValueError, match="positive integer"):
        RT.Cp04LifecycleRetentionPolicyProposal(
            policy_version="owner-retention/1.0", tenant_id="tenant-a", farm_id="farm-1",
            plot_id="plot-1", crop="cucumber", subject_class="durable_receipt",
            retention_seconds=True,
        )
    policy = RT.Cp04LifecycleRetentionPolicyProposal(
        policy_version="owner-retention/1.0", tenant_id="tenant-a", farm_id="farm-1",
        plot_id="plot-1", crop="cucumber", subject_class="durable_receipt",
        retention_seconds=60,
    )
    report = RT.dry_run_evaluate(
        policies=(policy,), now_utc="2027-01-01T00:00:00Z",
        subject_times_utc={
            "tenant-b/farm-9/plot-9/tomato/rcpt-x": "2026-12-01T00:00:00Z",
            "tenant-a/farm-1/plot-1/cucumber/rcpt-good": "2026-12-01T00:00:00Z",
        },
    )
    by_reason = {entry.reason_code: entry for entry in report.entries}
    out_of_scope = by_reason["RETENTION_SUBJECT_OUT_OF_POLICY_SCOPE"]
    valid = by_reason["RETENTION_DRY_RUN_ELIGIBLE_REPORT_ONLY"]
    assert out_of_scope.eligible is False
    assert valid.eligible is True
    assert report.mutated_anything is False and report.deletions_performed == 0


def test_cp05_r16_inference_proposal_binds_stored_digest_state_and_transition_utc(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    run = CS.run_lifecycle(env)
    job_id = run.record.inference_job_id
    result = env["js"].get_result(job_id)
    job = env["js"].get_job(job_id)
    assert result is not None and job is not None

    proposal = EV.propose_inference_status_or_result(
        job_id=job_id, job_store=env["js"], receipt_store=env["rs"],
    )
    receipt = env["rs"].lookup_by_receipt_id(job.receipt_id)
    assert receipt is not None
    assert proposal.inference_state == job.state == result.state
    assert proposal.result_digest == result.result_digest
    assert proposal.transition_at_utc == result.published_at_utc == job.updated_at_utc
    assert proposal.capture_job_id == receipt.job_id
    assert proposal.job_id == receipt.job_id
    assert proposal.inference_job_id == job.job_id
    assert proposal.capture_job_id != proposal.inference_job_id
    replay = EV.propose_inference_status_or_result(
        job_id=job_id, job_store=env["js"], receipt_store=env["rs"],
    )
    assert replay.as_dict() == proposal.as_dict()
    assert replay.dedup_key == proposal.dedup_key

    # A corrupted persisted digest is not proposed as a trusted result.
    with env["js"]._lock:
        env["js"]._conn.execute(
            "UPDATE inference_results SET result_digest=? WHERE job_id=?",
            ("0" * 64, job_id),
        )
    with pytest.raises(ValueError, match="digest-verified"):
        EV.propose_inference_status_or_result(
            job_id=job_id, job_store=env["js"], receipt_store=env["rs"],
        )

    # Restore the digest and tamper only the publication UTC. It must agree
    # with the persisted terminal job transition, not a caller-supplied time.
    with env["js"]._lock:
        env["js"]._conn.execute(
            "UPDATE inference_results SET result_digest=?, published_at_utc=? WHERE job_id=?",
            (result.result_digest, "2027-01-01T00:00:00Z", job_id),
        )
    with pytest.raises(ValueError, match="publication UTC"):
        EV.propose_inference_status_or_result(
            job_id=job_id, job_store=env["js"], receipt_store=env["rs"],
        )


def test_cp05_r14_persisted_receipt_resumes_after_capture_and_upload_expiry(tmp_path):
    env, phase1, handoff = _stored_env(tmp_path)
    receipt = phase1.receipt
    accepted = env["worker"].accept_handoff(handoff)
    assert accepted.accepted and accepted.job is not None
    job_id = accepted.job.job_id
    assert accepted.job.state == W.STATE_PENDING

    # The upload/capture authority has expired; the independent inference
    # grant remains valid and must be the only byte-read authorization used.
    env["clock"].set(W._utc_iso(env["clock"].now() + datetime.timedelta(hours=2)))
    with pytest.raises(STORE.StorageError) as upload_read:
        env["service"].read_scoped_bytes(
            admission=LC.build_admission_for(env["record"]),
            receipt_id=receipt.receipt_id,
            authority=env["iface"].capture_authority(env["record"]),
        )
    assert upload_read.value.code == "READ_NOT_AUTHORIZED"
    assert "CAPTURE_EXPIRED" in upload_read.value.detail or "AUTHORIZATION_EXPIRED" in upload_read.value.detail

    _worker, orch = _restart_lifecycle_without_capture_providers(env)
    read_id = _read_grant_id(env, job_id)
    resumed = orch.run_once(env["record"], read_grant_id=read_id)
    assert resumed.record.status == LC.ST_INFERENCE_DONE
    assert resumed.record.inference_state == W.STATE_SUCCEEDED
    assert resumed.record.durable_receipt_id == receipt.receipt_id
    assert resumed.record.inference_job_id == job_id
    assert resumed.record.result_readable is True
    assert "PERSISTED_RECEIPT_RECONCILED" in resumed.record.ledger
    assert "CAPTURE_REQUEST_VALIDATED" not in resumed.record.ledger
    assert not any(item.startswith("CAPTURE_STATUS:") for item in resumed.record.ledger)
    assert "UPLOAD_CLAIM_VALIDATED" not in resumed.record.ledger
    assert "UPLOAD_IDEMPOTENT_REPLAY" not in resumed.record.ledger
    assert env["rs"].lookup(env["record"].scope, env["record"].capture_id).receipt_id == receipt.receipt_id
    assert env["js"].job_count() == 1 and env["js"].result_count() == 1
    assert env["restart_provider_calls"] == {"payload": 0, "status": 0}


def test_cp05_r14_verified_persisted_image_does_not_require_payload_provider(tmp_path):
    env, phase1, _handoff = _stored_env(tmp_path)
    receipt = phase1.receipt
    job_id, _identity = W.deterministic_job_id(
        receipt, ADM.REGISTRY_ACTIVE_VERSIONS[receipt.scope[3]],
    )
    _worker, orch = _restart_lifecycle_without_capture_providers(env)
    resumed = orch.run_once(env["record"], read_grant_id=_read_grant_id(env, job_id))
    assert resumed.record.status == LC.ST_INFERENCE_DONE
    assert resumed.record.durable_receipt_id == receipt.receipt_id
    assert resumed.record.inference_job_id == job_id
    assert env["restart_provider_calls"] == {"payload": 0, "status": 0}


def test_cp05_r14_restart_resumes_persisted_pending_inference_job(tmp_path):
    env, phase1, handoff = _stored_env(tmp_path)
    receipt = phase1.receipt
    pending = env["worker"].accept_handoff(handoff)
    assert pending.accepted and pending.created and pending.job is not None
    assert pending.job.state == W.STATE_PENDING
    job_id = pending.job.job_id

    worker, orch = _restart_lifecycle_without_capture_providers(env)
    assert worker.job_store.get_job(job_id).state == W.STATE_PENDING
    resumed = orch.run_once(env["record"], read_grant_id=_read_grant_id(env, job_id))
    assert resumed.record.inference_job_id == job_id
    assert resumed.record.durable_receipt_id == receipt.receipt_id
    assert resumed.record.inference_state == W.STATE_SUCCEEDED
    assert resumed.record.status == LC.ST_INFERENCE_DONE
    assert env["js"].job_count() == 1 and env["js"].result_count() == 1
    assert env["restart_provider_calls"] == {"payload": 0, "status": 0}


def test_cp05_r14_persisted_receipt_and_job_identity_conflicts_refuse_resume(tmp_path):
    env, _phase1, _handoff = _stored_env(tmp_path / "receipt-conflict")
    conflicting_record = dataclasses.replace(
        env["record"], capture_job_id="capture-job-conflict",
    )
    refused_receipt = env["orch"].run_once(conflicting_record, read_result=False)
    assert refused_receipt.record.status == LC.ST_UPLOAD_REJECTED
    assert refused_receipt.record.reason_code == "PERSISTED_RECEIPT_IDENTITY_MISMATCH"
    assert "job_id" in refused_receipt.record.detail
    assert "CAPTURE_REQUEST_VALIDATED" not in refused_receipt.record.ledger

    env2, _phase2, handoff2 = _stored_env(tmp_path / "job-conflict")
    accepted = env2["worker"].accept_handoff(handoff2)
    assert accepted.accepted and accepted.job is not None
    job_id = accepted.job.job_id
    with sqlite3.connect(str(env2["js"].path)) as conn:
        conn.execute(
            "UPDATE inference_jobs SET job_identity_sha256=? WHERE job_id=?",
            ("0" * 64, job_id),
        )
    _worker, orch = _restart_lifecycle_without_capture_providers(env2)
    refused_job = orch.run_once(env2["record"], read_result=False)
    assert refused_job.record.status == LC.ST_STORED
    assert "JOB_IDENTITY_CONFLICT" in refused_job.record.reason_code
    assert refused_job.record.inference_registered is False
    assert env2["js"].result_count() == 0
    assert env2["restart_provider_calls"] == {"payload": 0, "status": 0}


@pytest.mark.parametrize(
    ("object_state", "expected_code"),
    (("missing", "MISSING_OBJECT"), ("corrupt", "CORRUPT_STORED_BYTES")),
)
def test_cp05_r14_missing_or_corrupt_persisted_bytes_refuse_resume(
    tmp_path, object_state, expected_code,
):
    env, phase1, _handoff = _stored_env(tmp_path)
    obj = env["bs"].root / phase1.receipt.storage_object_key
    if object_state == "missing":
        obj.unlink()
    else:
        obj.write_bytes(b"not-the-committed-jpeg")
    _worker, orch = _restart_lifecycle_without_capture_providers(env)
    refused = orch.run_once(env["record"], read_result=False)
    assert refused.record.status == LC.ST_UPLOAD_REJECTED
    assert refused.record.reason_code == expected_code
    assert refused.record.durable_receipt is False
    assert "PERSISTED_RECEIPT_RECONCILED" not in refused.record.ledger
    assert env["js"].job_count() == 0
    assert env["restart_provider_calls"] == {"payload": 0, "status": 0}


@pytest.mark.parametrize("outcome", ("success", "inconclusive", "failure", "unavailable"))
def test_cp05_r15_replay_preserves_actual_terminal_or_unavailable_state(tmp_path, outcome):
    if outcome == "success":
        predictor = SUP03.FixturePredictor()
        expected_state = W.STATE_SUCCEEDED
        expected_status = LC.ST_INFERENCE_DONE
        expected_health = True
        expected_terminal = True
        expected_readable = True
    elif outcome == "inconclusive":
        prediction = SUP03.cucumber_prediction(
            predicted_class=None, raw_predicted_class=None, rule_label=None,
            confidence=0.0, status="inconclusive", raw_status="inconclusive",
        )
        predictor = SUP03.FixturePredictor(prediction=prediction)
        expected_state = W.STATE_INCONCLUSIVE
        expected_status = LC.ST_INFERENCE_INCONCLUSIVE
        expected_health = None
        expected_terminal = True
        expected_readable = True
    elif outcome == "failure":
        predictor = SUP03.FixturePredictor(prediction={})
        expected_state = W.STATE_TERMINAL_FAILURE
        expected_status = LC.ST_INFERENCE_FAILED
        expected_health = False
        expected_terminal = True
        expected_readable = True
    else:
        predictor = SUP03.FixturePredictor(
            error=W.APPROVED_ADAPTERS.ModelUnavailable("fixture model unavailable"),
        )
        expected_state = W.STATE_UNAVAILABLE
        expected_status = LC.ST_INFERENCE_UNAVAILABLE
        expected_health = False
        expected_terminal = False
        expected_readable = False

    env = CS.make_lifecycle(tmp_path, predictor=predictor)
    phase1 = env["orch"].run_once(env["record"], run_inference=False)
    assert phase1.receipt is not None
    CS.add_grants_for_receipt(env, phase1.receipt)
    job_id, _identity = W.deterministic_job_id(
        phase1.receipt, ADM.REGISTRY_ACTIVE_VERSIONS[phase1.receipt.scope[3]],
    )
    read_id = _read_grant_id(env, job_id)

    first = env["orch"].run_once(env["record"], read_grant_id=read_id)
    assert first.record.inference_state == expected_state
    assert first.record.status == expected_status
    assert first.record.inference_terminal is expected_terminal
    assert first.record.inference_healthy is expected_health
    assert first.record.result_readable is expected_readable

    replay = env["orch"].run_once(env["record"], read_grant_id=read_id)
    assert replay.record.inference_job_id == job_id
    assert replay.record.durable_receipt_id == phase1.receipt.receipt_id
    assert replay.record.inference_state == expected_state
    assert replay.record.status == expected_status
    assert replay.record.inference_terminal is expected_terminal
    assert replay.record.inference_healthy is expected_health
    assert replay.record.result_readable is expected_readable
    if outcome in ("success", "inconclusive", "failure"):
        assert replay.inference_run.outcome == "ALREADY_TERMINAL"
    assert replay.record.status != LC.ST_INFERENCE_DONE or outcome == "success"
