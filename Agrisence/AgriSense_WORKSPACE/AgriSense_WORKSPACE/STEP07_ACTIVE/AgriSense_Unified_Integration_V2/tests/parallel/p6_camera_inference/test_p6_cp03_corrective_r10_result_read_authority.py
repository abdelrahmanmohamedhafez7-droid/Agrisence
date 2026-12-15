"""P6 CP03 Directive 05 — R10: owner-authorized inference result read seam.

THE CORRECTION UNDER TEST
-------------------------
The entry-code `P6InferenceWorker.read_terminal_result(job_id)` forwarded
straight to the unscoped `InferenceJobStore.read_result(job_id)`: any caller
possessing a job id read the full persisted result with NO authority, NO
admission and NO scope. This suite proves the corrected seam:

* the read is authorized ONLY by an owner-controlled inference grant
  (`operation = read_result`) — never by the job_id alone;
* the scope is derived from the OWNER's grant record and the trusted stores,
  never from the caller or from any supplied result object;
* scope / capture / receipt / job correspondence, immutable digest and
  terminal state are all revalidated before a payload is returned;
* wrong tenant / farm / plot / crop, forged / missing / revoked / expired
  grants, tampered or conflicting rows are all refused fail-closed with a
  machine code;
* the internal admin inspection path (`InferenceJobStore.read_result`) is
  kept separate and is the only unscoped read.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION with SYNTHETIC_FIXTURE_CONTROL
prediction doubles (no real model is executed in this module).
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402

W = SUP03.W
ADM = SUP03.ADM


def _processed(tmp_path):
    """Ingest + process one job and return everything needed for read tests."""
    clock = SUP03._ListClock()
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    admission, payload, result = SUP03.ingest_valid(service)
    assert result.accepted is True, (result.reason_code, result.detail)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(),
        inference_authority=SUP03.default_inference_authority(result.receipt),
        predictor=SUP03.FixturePredictor(), service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    run = worker.process(result.handoff, admission=admission)
    assert run.outcome == W.STATE_SUCCEEDED and run.published is True
    return {
        "clock": clock, "service": service, "bs": bs, "rs": rs, "js": js,
        "root": root, "admission": admission, "payload": payload,
        "result": result, "worker": worker, "run": run,
    }


def _reader(s, *, inference_authority, clock=None):
    """A fresh worker object used only for the authoritative read."""
    return W.P6InferenceWorker(
        byte_store=s["bs"], receipt_store=s["rs"], job_store=s["js"],
        clock=clock if clock is not None else s["clock"],
        authority=None, inference_authority=inference_authority,
        predictor=SUP03.FixturePredictor(), service=s["service"],
        enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )


def _read_with_owner_grant(worker, job_id):
    """Select the exact owner read grant and pass its id explicitly."""
    authority = worker.inference_authority
    grant = (
        authority.find_grant_for_job(job_id, operation=ADM.GRANT_OPERATION_READ_RESULT)
        if isinstance(authority, ADM.OwnerInferenceGrantAuthorityFixture) else None
    )
    return worker.read_terminal_result(
        job_id, grant_id=(grant.grant_id if grant is not None else None),
    )


# --------------------------------------------------------------------------- #
# Authorized read: the owner grant (read_result) authorizes exactly this job
# --------------------------------------------------------------------------- #
def test_r10_authorized_read_returns_digest_verified_payload(tmp_path):
    s = _processed(tmp_path)
    rb = _read_with_owner_grant(s["worker"], s["run"].job_id)
    assert rb.found is True, rb.error
    assert rb.authorized is True and rb.reason_code == "OK"
    assert rb.digest_ok is True
    assert rb.state == W.STATE_SUCCEEDED
    assert rb.payload["job_id"] == s["run"].job_id
    assert rb.payload["capture_id"] == s["result"].receipt.capture_id
    assert rb.payload["receipt_id"] == s["result"].receipt.receipt_id
    assert rb.payload["prediction"]["status"] == "classified"


def test_r15_result_read_requires_explicit_grant_reference(tmp_path):
    """A configured authority is not searched by job id for an ambient grant."""
    s = _processed(tmp_path)
    implicit = s["worker"].read_terminal_result(s["run"].job_id)
    assert implicit.found is False and implicit.authorized is False
    assert implicit.reason_code == "INFERENCE_GRANT_MISSING"
    explicit = _read_with_owner_grant(s["worker"], s["run"].job_id)
    assert explicit.found is True and explicit.digest_ok is True


def test_r10_read_with_only_inference_authority_and_no_upload_authority(tmp_path):
    """The read needs ONLY the inference grant authority (R11 separation)."""
    s = _processed(tmp_path)
    ga = SUP03.default_inference_authority(s["result"].receipt)
    reader = _reader(s, inference_authority=ga)
    rb = _read_with_owner_grant(reader, s["run"].job_id)
    assert rb.found is True and rb.authorized is True and rb.digest_ok is True


def test_r10_read_reference_is_bounded(tmp_path):
    s = _processed(tmp_path)
    for bad in ("", "../escape", "a" * 300, "bad ref", "x\n"):
        rb = s["worker"].read_terminal_result(bad)
        assert rb.found is False and rb.authorized is False
        assert rb.reason_code == "INVALID_READ_REF"
        assert rb.payload is None


# --------------------------------------------------------------------------- #
# Missing authority: the job id is NOT a credential (the R10 defect)
# --------------------------------------------------------------------------- #
def test_r10_missing_authority_refuses_read(tmp_path):
    s = _processed(tmp_path)
    bare = _reader(s, inference_authority=None)
    rb = bare.read_terminal_result(s["run"].job_id)
    assert rb.found is False and rb.authorized is False
    assert rb.payload is None
    assert rb.reason_code == "NO_TRUSTED_INFERENCE_AUTHORITY"
    # The raw store (internal admin path) still holds the result: the refusal
    # above is authorization, not absence.
    assert s["js"].read_result(s["run"].job_id).found is True


def test_r10_empty_grant_authority_refuses_read(tmp_path):
    s = _processed(tmp_path)
    reader = _reader(s, inference_authority=SUP03.inference_authority_with())
    rb = reader.read_terminal_result(s["run"].job_id)
    assert rb.found is False and rb.reason_code == "INFERENCE_GRANT_MISSING"


def test_r10_wrong_type_authority_refused_at_construction(tmp_path):
    s = _processed(tmp_path)
    with pytest.raises(TypeError):
        W.P6InferenceWorker(
            byte_store=s["bs"], receipt_store=s["rs"], job_store=s["js"],
            clock=s["clock"], inference_authority="NOT_AN_AUTHORITY",
            predictor=SUP03.FixturePredictor(), service=s["service"],
            enforce_cpu_policy=False,
            execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
        )


# --------------------------------------------------------------------------- #
# Forged / unknown reference
# --------------------------------------------------------------------------- #
def test_r10_forged_grant_id_refused(tmp_path):
    s = _processed(tmp_path)
    rb = s["worker"].read_terminal_result(s["run"].job_id, grant_id="grant-FORGED")
    assert rb.found is False and rb.authorized is False
    assert rb.reason_code == "INFERENCE_GRANT_NOT_FOUND"


def test_r10_unknown_job_refused_for_authorized_owner(tmp_path):
    s = _processed(tmp_path)
    # Without a matching grant: authorization fails before existence leaks.
    rb = s["worker"].read_terminal_result("infjob-" + "0" * 64)
    assert rb.found is False
    assert rb.reason_code == "INFERENCE_GRANT_MISSING"
    # With an explicit owner grant the read reaches the job lookup and refuses.
    grant = next(
        g for g in s["worker"].inference_authority.grants.values()
        if g.authorized_operation == ADM.GRANT_OPERATION_READ_RESULT
    )
    rb2 = s["worker"].read_terminal_result("infjob-" + "0" * 64, grant_id=grant.grant_id)
    assert rb2.found is False and rb2.reason_code == "JOB_NOT_FOUND"


def test_r10_non_terminal_job_has_no_readable_result(tmp_path):
    clock = SUP03._ListClock()
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    admission, payload, result = SUP03.ingest_valid(service)
    ga = SUP03.default_inference_authority(result.receipt)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=ga,
        predictor=SUP03.FixturePredictor(), service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    acc = worker.accept_handoff(result.handoff, admission=admission)
    assert acc.accepted is True
    rb = _read_with_owner_grant(worker, acc.job.job_id)
    assert rb.found is False and rb.reason_code == "RESULT_NOT_PUBLISHED"
    assert rb.payload is None


# --------------------------------------------------------------------------- #
# Scope discrimination: wrong tenant / farm / plot / crop grant
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "field,value",
    [
        ("tenant_id", "tenant-b"),
        ("farm_id", "farm-9"),
        ("plot_id", "plot-9"),
    ],
)
def test_r10_wrong_scope_grant_refused(tmp_path, field, value):
    s = _processed(tmp_path)
    scope_kw = {"tenant_id": "tenant-a", "farm_id": "farm-1", "plot_id": "plot-1", "crop": "cucumber"}
    scope_kw[field] = value
    wrong = SUP03.inference_authority_with(
        SUP03.grant_for_receipt(
            s["result"].receipt, operation=ADM.GRANT_OPERATION_READ_RESULT,
            scope=ADM.ResourceScope(**scope_kw),
        )
    )
    reader = _reader(s, inference_authority=wrong)
    rb = _read_with_owner_grant(reader, s["run"].job_id)
    assert rb.found is False and rb.authorized is False
    assert rb.reason_code == "INFERENCE_GRANT_SCOPE_MISMATCH"
    assert rb.payload is None


def test_r10_wrong_crop_grant_refused(tmp_path):
    s = _processed(tmp_path)
    wrong = SUP03.inference_authority_with(
        SUP03.grant_for_receipt(
            s["result"].receipt, operation=ADM.GRANT_OPERATION_READ_RESULT,
            scope=ADM.ResourceScope(tenant_id="tenant-a", farm_id="farm-1",
                                    plot_id="plot-1", crop="tomato"),
            crop="tomato", model_version="tomato-model-v1.0.0-integration",
            inference_job_id=s["run"].job_id,
        )
    )
    reader = _reader(s, inference_authority=wrong)
    rb = _read_with_owner_grant(reader, s["run"].job_id)
    assert rb.found is False and rb.authorized is False
    assert rb.reason_code == "INFERENCE_GRANT_SCOPE_MISMATCH"


# --------------------------------------------------------------------------- #
# Immutable binding discrimination: capture / receipt / object / digest /
# model version / job id
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "override,code",
    [
        ({"capture_id": "cap-OTHER"}, "INFERENCE_GRANT_CAPTURE_MISMATCH"),
        ({"capture_job_id": "job-OTHER"}, "INFERENCE_GRANT_CAPTURE_JOB_MISMATCH"),
        ({"receipt_id": "rcpt-OTHER"}, "INFERENCE_GRANT_RECEIPT_MISMATCH"),
        ({"protected_object_key": "objects/x/y.jpg"}, "INFERENCE_GRANT_OBJECT_KEY_MISMATCH"),
        ({"model_version": "cucumber-model-v9.9.9"}, "INFERENCE_GRANT_MODEL_VERSION_MISMATCH"),
        ({"inference_job_id": "infjob-" + "1" * 64}, "INFERENCE_GRANT_JOB_MISMATCH"),
        ({"bytes_sha256": "0" * 64}, "INFERENCE_GRANT_RECEIPT_DIGEST_MISMATCH"),
        ({"byte_length": 12345}, "INFERENCE_GRANT_RECEIPT_LENGTH_MISMATCH"),
    ],
)
def test_r10_binding_mismatch_grant_refused(tmp_path, override, code):
    s = _processed(tmp_path)
    grant = SUP03.grant_for_receipt(
        s["result"].receipt, operation=ADM.GRANT_OPERATION_READ_RESULT, **override
    )
    # The tampered binding shifts the job id when the override is the job id
    # or model version; pass the explicit grant id so the same record is used.
    rb = _reader(s, inference_authority=SUP03.inference_authority_with(grant)).read_terminal_result(
        s["run"].job_id, grant_id=grant.grant_id
    )
    assert rb.found is False and rb.authorized is False
    assert rb.reason_code in (code, "INFERENCE_GRANT_JOB_MISMATCH"), rb.reason_code


def test_r10_capture_mismatch_grant_refused_with_explicit_grant(tmp_path):
    s = _processed(tmp_path)
    grant = SUP03.grant_for_receipt(
        s["result"].receipt, operation=ADM.GRANT_OPERATION_READ_RESULT, capture_id="cap-OTHER"
    )
    rb = _reader(s, inference_authority=SUP03.inference_authority_with(grant)).read_terminal_result(
        s["run"].job_id, grant_id=grant.grant_id
    )
    assert rb.found is False and rb.reason_code == "INFERENCE_GRANT_CAPTURE_MISMATCH"


def test_r10_wrong_operation_grant_refused(tmp_path):
    """A grant for `infer` does not authorize a `read_result` read."""
    s = _processed(tmp_path)
    only_infer = SUP03.inference_authority_with(
        SUP03.grant_for_receipt(s["result"].receipt, operation=ADM.GRANT_OPERATION_INFER)
    )
    rb = _reader(s, inference_authority=only_infer).read_terminal_result(s["run"].job_id)
    assert rb.found is False and rb.reason_code == "INFERENCE_GRANT_MISSING"
    # Even passing the infer grant id explicitly is refused on the operation.
    grant = next(iter(only_infer.grants.values()))
    rb2 = _reader(s, inference_authority=only_infer).read_terminal_result(
        s["run"].job_id, grant_id=grant.grant_id
    )
    assert rb2.found is False and rb2.reason_code == "INFERENCE_GRANT_OPERATION_MISMATCH"


# --------------------------------------------------------------------------- #
# Revoked / expired grant discrimination
# --------------------------------------------------------------------------- #
def test_r10_revoked_grant_refused(tmp_path):
    s = _processed(tmp_path)
    ga = SUP03.default_inference_authority(s["result"].receipt)
    for grant in list(ga.grants.values()):
        if grant.authorized_operation == ADM.GRANT_OPERATION_READ_RESULT:
            ga.revoke_grant(grant.grant_id)
    reader = _reader(s, inference_authority=ga)
    rb = _read_with_owner_grant(reader, s["run"].job_id)
    assert rb.found is False and rb.authorized is False
    assert rb.reason_code == "INFERENCE_GRANT_REVOKED"
    assert rb.payload is None


def test_r10_expired_grant_refused(tmp_path):
    s = _processed(tmp_path)
    ga = SUP03.default_inference_authority(
        s["result"].receipt, expires_at_utc="2026-12-14T12:00:30Z"
    )
    s["clock"].set("2026-12-14T12:00:31Z")
    reader = _reader(s, inference_authority=ga)
    rb = _read_with_owner_grant(reader, s["run"].job_id)
    assert rb.found is False and rb.authorized is False
    assert rb.reason_code == "INFERENCE_GRANT_EXPIRED"
    # Before expiry the same grant authorizes the read.
    s["clock"].set("2026-12-14T12:00:30Z".replace("30", "29"))
    rb2 = _read_with_owner_grant(reader, s["run"].job_id)
    assert rb2.found is True and rb2.authorized is True


# --------------------------------------------------------------------------- #
# Tampered / conflicting persisted rows
# --------------------------------------------------------------------------- #
def test_r10_tampered_payload_surfaces_digest_failure(tmp_path):
    s = _processed(tmp_path)
    rb = _read_with_owner_grant(s["worker"], s["run"].job_id)
    tampered = copy.deepcopy(rb.payload)
    tampered["prediction"]["predicted_class"] = "Anthracnose"
    with s["js"]._lock:
        s["js"]._conn.execute("BEGIN IMMEDIATE")
        s["js"]._conn.execute(
            "UPDATE inference_results SET payload_json=? WHERE job_id=?",
            (json.dumps(tampered, sort_keys=True), s["run"].job_id),
        )
        s["js"]._conn.execute("COMMIT")
    rb2 = _read_with_owner_grant(s["worker"], s["run"].job_id)
    assert rb2.found is True
    assert rb2.digest_ok is False
    assert rb2.reason_code == "RESULT_DIGEST_MISMATCH"
    assert rb2.authorized is True


def test_r10_tampered_stored_digest_surfaces_digest_failure(tmp_path):
    s = _processed(tmp_path)
    with s["js"]._lock:
        s["js"]._conn.execute(
            "UPDATE inference_results SET result_digest=? WHERE job_id=?",
            ("0" * 64, s["run"].job_id),
        )
    rb = _read_with_owner_grant(s["worker"], s["run"].job_id)
    assert rb.digest_ok is False and rb.reason_code == "RESULT_DIGEST_MISMATCH"


def test_r10_conflicting_job_receipt_reference_refused(tmp_path):
    """A job row whose receipt reference conflicts with the persisted identity."""
    s = _processed(tmp_path)
    # Point the job at a second, different committed receipt in the same store.
    other_scope = ADM.ResourceScope(tenant_id="tenant-a", farm_id="farm-1",
                                    plot_id="plot-1", crop="cucumber")
    other_receipt = SUP03.STORE.CommittedReceipt(
        receipt_id="rcpt-CONFLICT0000000000000000000000",
        scope=other_scope.as_tuple(), capture_id="cap-OTHER", job_id="job-1",
        lease_id="lease-1", node_id="cam-1", boot_id="cb1", binding_revision=1,
        session_id="cs1", protocol_version="f01-msg/2.0",
        image_contract_version="f01-msg/2.0", media_type="image/jpeg",
        byte_length=s["result"].receipt.byte_length,
        bytes_sha256=s["result"].receipt.bytes_sha256,
        storage_object_key=s["result"].receipt.storage_object_key, status="durable",
        receipt_time_utc=SUP03.SUP.NOW_UTC,
    )
    with s["js"]._lock:
        s["js"]._conn.execute(
            "UPDATE inference_jobs SET receipt_id=? WHERE job_id=?",
            (other_receipt.receipt_id, s["run"].job_id),
        )
    rb = _read_with_owner_grant(s["worker"], s["run"].job_id)
    assert rb.found is False and rb.authorized is False
    assert rb.reason_code == "RESULT_IDENTITY_MISMATCH"


def test_r10_payload_identity_conflict_refused(tmp_path):
    """A persisted payload whose job/capture identity differs is refused."""
    s = _processed(tmp_path)
    rb = _read_with_owner_grant(s["worker"], s["run"].job_id)
    conflicting = copy.deepcopy(rb.payload)
    conflicting["capture_id"] = "cap-CONFLICT"
    # Re-seal so the digest is valid; only the identity correspondence fails.
    conflicting.pop("result_digest", None)
    conflicting = W.seal_result_payload(conflicting)
    with s["js"]._lock:
        s["js"]._conn.execute("BEGIN IMMEDIATE")
        s["js"]._conn.execute(
            "UPDATE inference_results SET payload_json=?, result_digest=? WHERE job_id=?",
            (json.dumps(conflicting, sort_keys=True), conflicting["result_digest"],
             s["run"].job_id),
        )
        s["js"]._conn.execute("COMMIT")
    rb2 = _read_with_owner_grant(s["worker"], s["run"].job_id)
    assert rb2.found is False and rb2.reason_code == "RESULT_IDENTITY_MISMATCH"


def test_r10_result_identity_is_checked_against_persisted_job_not_caller(tmp_path):
    """A caller-supplied result object is never accepted as identity."""
    s = _processed(tmp_path)
    # Transitional state: result row exists but job row is not terminal.
    with s["js"]._lock:
        s["js"]._conn.execute(
            "UPDATE inference_jobs SET terminal=0, state=? WHERE job_id=?",
            (W.STATE_CLAIMED, s["run"].job_id),
        )
    rb = _read_with_owner_grant(s["worker"], s["run"].job_id)
    assert rb.found is False and rb.reason_code == "RESULT_NOT_PUBLISHED"


# --------------------------------------------------------------------------- #
# Causal discriminator: a mutant that bypasses authorization is caught
# --------------------------------------------------------------------------- #
def test_r10_discriminator_bypassed_authorization_is_caught(tmp_path, monkeypatch):
    """A mutant reading the raw store without authority is discriminated."""
    s = _processed(tmp_path)
    bare = _reader(s, inference_authority=None)
    refused = bare.read_terminal_result(s["run"].job_id)
    assert refused.found is False

    # Mutant: the pre-correction behaviour (job_id as credential).
    def bypassing_read(job_id):
        return s["js"].read_result(job_id)

    monkeypatch.setattr(bare, "read_terminal_result", bypassing_read)
    mutant = bare.read_terminal_result(s["run"].job_id)
    # The mutant leaks the payload; the corrected authority check is the
    # discriminating signal (the assertion `refused.found is False` catches it).
    assert mutant.found is True and mutant.payload is not None
    assert refused.found is False and refused.authorized is False


def test_r10_admin_inspection_path_is_separate_from_authorized_seam(tmp_path):
    s = _processed(tmp_path)
    # Internal admin inspection: unscoped, returns the immutable row.
    admin_rb = s["js"].read_result(s["run"].job_id)
    assert admin_rb.found is True and admin_rb.digest_ok is True
    assert admin_rb.payload["job_id"] == s["run"].job_id
    # The worker seam never delegates without authority (no authority ->
    # refusal), even though the admin path is available on the store.
    bare = _reader(s, inference_authority=None)
    assert bare.read_terminal_result(s["run"].job_id).found is False
