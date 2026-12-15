"""P6 CP03 Directive 05 — R11: separate owner-controlled inference grant.

THE DEFECT UNDER TEST
---------------------
Entry-code CP03 coupled inference to the upload authority: the worker read
bytes through `read_scoped_bytes(admission=TrustedCaptureAdmission, ...)`,
which consults the upload lease/capture authorization. Once the capture
expiry or upload lease passed, a legitimately committed durable receipt could
never be processed by an independent inference worker, and the upload lease
implicitly authorized inference.

THE CORRECTION
--------------
A versioned, lane-local owner-controlled G02 INFERENCE-GRANT proposal
(`p6-inference-grant-proposal/1.0`, `OwnerInferenceGrantAuthorityFixture`,
`InferenceGrant`) that is SEPARATE from the upload lease and binds:

* resource scope (tenant/farm/plot/crop);
* capture_id + original capture-job identity;
* receipt_id + canonical protected object identity (key, digest, length);
* approved crop + model version;
* the DETERMINISTIC inference job id;
* the authorized operation (`infer` / `read_result` / `read_image`);
* status + UTC expiry + revocation + owner id.

The worker retrieves bytes through the worker-specific seam
`P6UploadIngestionService.read_bytes_for_inference(...)`, which consults ONLY
the owner inference grant authority and the trusted clock — never the upload
lease. The upload path (`ingest`, `read_scoped_bytes`) is unchanged and still
follows the upload authority.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION with SYNTHETIC_FIXTURE_CONTROL
prediction doubles. The grant fixture is NOT deployed G02 authority.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp03_support as SUP03  # noqa: E402

W = SUP03.W
ADM = SUP03.ADM
STORE = SUP03.STORE


def _setup(tmp_path, *, clock=None):
    clock = clock if clock is not None else SUP03._ListClock()
    service, bs, rs, js, root = SUP03.make_store(tmp_path, clock=clock)
    admission, payload, result = SUP03.ingest_valid(service)
    assert result.accepted is True, (result.reason_code, result.detail)
    grant_authority = SUP03.default_inference_authority(result.receipt)
    worker = W.P6InferenceWorker(
        byte_store=bs, receipt_store=rs, job_store=js, clock=clock,
        authority=SUP03.default_authority(), inference_authority=grant_authority,
        predictor=SUP03.FixturePredictor(), service=service, enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    return {
        "clock": clock, "service": service, "bs": bs, "rs": rs, "js": js,
        "root": root, "admission": admission, "payload": payload, "result": result,
        "worker": worker, "grant_authority": grant_authority,
    }


def _worker_with_authority(s, inference_authority):
    """Bind the authority under test at worker construction, never per-call."""
    return W.P6InferenceWorker(
        byte_store=s["bs"], receipt_store=s["rs"], job_store=s["js"], clock=s["clock"],
        authority=SUP03.default_authority(), inference_authority=inference_authority,
        predictor=SUP03.FixturePredictor(), service=s["service"], enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )


def _job_id(s):
    return W.deterministic_job_id(s["result"].receipt, "cucumber-model-v1.0.0")[0]


# --------------------------------------------------------------------------- #
# Proposal surface: versioned; distinct from upload lease/authority
# --------------------------------------------------------------------------- #
def test_r11_proposal_version_and_separation_constants():
    assert ADM.INFERENCE_GRANT_PROPOSAL_VERSION == "p6-inference-grant-proposal/1.0"
    assert ADM.FIXTURE_INFERENCE_AUTHORITY_SOURCE == (
        "P6_FIXTURE_INFERENCE_GRANT_AUTHORITY_NOT_DEPLOYED_G02"
    )
    assert ADM.GRANT_OPERATIONS == ("infer", "read_result", "read_image")
    # Distinct from the upload capture authority fixture id.
    assert ADM.FIXTURE_INFERENCE_AUTHORITY_SOURCE != ADM.FIXTURE_CAPTURE_AUTHORITY_SOURCE
    assert ADM.OwnerInferenceGrantAuthorityFixture is not ADM.OwnerCaptureAuthorityFixture
    assert ADM.InferenceGrant is not ADM.LeaseState


def test_r11_grant_binds_every_required_field():
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        s = _setup(Path(td))
        receipt = s["result"].receipt
        grant = SUP03.grant_for_receipt(receipt, operation=ADM.GRANT_OPERATION_INFER)
        assert grant.grant_id
        assert grant.scope.as_tuple() == tuple(receipt.scope)
        assert grant.capture_id == receipt.capture_id
        assert grant.capture_job_id == receipt.job_id
        assert grant.receipt_id == receipt.receipt_id
        assert grant.protected_object_key == receipt.storage_object_key
        assert grant.crop == receipt.scope[3]
        assert grant.model_version == ADM.REGISTRY_ACTIVE_VERSIONS[grant.crop]
        assert grant.inference_job_id == _job_id(s)
        assert grant.authorized_operation == ADM.GRANT_OPERATION_INFER
        assert grant.status == "active" and grant.revoked is False
        assert grant.byte_length == receipt.byte_length
        assert grant.bytes_sha256 == receipt.bytes_sha256
        assert grant.proposal_version == ADM.INFERENCE_GRANT_PROPOSAL_VERSION


# --------------------------------------------------------------------------- #
# Control 1-2: expired upload lease + valid independent grant -> worker completes
# --------------------------------------------------------------------------- #
def test_r11_expired_upload_lease_with_valid_grant_worker_completes(tmp_path):
    clock = SUP03.SUP.make_manual_clock(SUP03.SUP.NOW_UTC)
    s = _setup(tmp_path, clock=clock)
    # Advance past the upload lease (12:30), capture (12:10) and auth (13:00)
    # expiries: the upload operation is over. The independent inference grant
    # has no expiry and remains valid.
    clock.advance(2 * 60 * 60 + 61)
    assert clock.now().isoformat() > "2026-12-14T14:01:00+00:00"
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    assert run.outcome == W.STATE_SUCCEEDED, (run.reason_code, run.detail)
    assert run.published is True and run.result["state"] == W.STATE_SUCCEEDED
    assert run.result["inference_grant"]["upload_authority_consulted"] is False
    assert s["js"].result_count() == 1


def test_r11_expired_upload_admission_does_not_block_grant_but_upload_is_closed(tmp_path):
    """After expiry the UPLOAD path refuses; the INFERENCE grant still serves."""
    clock = SUP03.SUP.make_manual_clock(SUP03.SUP.NOW_UTC)
    s = _setup(tmp_path, clock=clock)
    clock.advance(2 * 60 * 60)
    # Upload read_scoped_bytes (upload authority) is refused after expiry.
    with pytest.raises(STORE.StorageError) as exc:
        s["service"].read_scoped_bytes(
            admission=s["admission"], receipt_id=s["result"].receipt.receipt_id,
            authority=SUP03.default_authority(),
        )
    assert exc.value.code == "READ_NOT_AUTHORIZED"
    assert "CAPTURE_EXPIRED" in exc.value.detail or "AUTHORIZATION_EXPIRED" in exc.value.detail
    # The worker-specific inference seam still authorizes via the grant.
    data = s["service"].read_bytes_for_inference(
        grant_authority=s["grant_authority"],
        grant_id=SUP03.explicit_grant_id(
            s["grant_authority"], _job_id(s), operation=ADM.GRANT_OPERATION_INFER,
        ),
        receipt_id=s["result"].receipt.receipt_id,
        inference_job_id=_job_id(s), authorized_operation=ADM.GRANT_OPERATION_INFER,
        model_version="cucumber-model-v1.0.0",
    )
    assert data == s["payload"]


# --------------------------------------------------------------------------- #
# Control 3: upload retry still follows the upload authority (unchanged)
# --------------------------------------------------------------------------- #
def test_r11_upload_path_still_requires_upload_authority(tmp_path):
    s = _setup(tmp_path)
    # Re-ingest the same upload without the owner admission -> refused.
    envelope = SUP03.make_upload_envelope(
        s["payload"], version=s["admission"].protocol_version,
        capture_id=s["admission"].capture_id,
    )
    refused = s["service"].ingest(envelope, s["payload"], admission=None)
    assert refused.accepted is False
    assert refused.reason_code in ("NO_TRUSTED_ADMISSION_CONTEXT", "NO_TRUSTED_AUTHORITY")
    # Revoked upload lease blocks the upload path but NOT the inference grant.
    authority = SUP03.default_authority()
    authority.revoke_lease("lease-1")
    with pytest.raises(STORE.StorageError) as exc:
        s["service"].read_scoped_bytes(
            admission=s["admission"], receipt_id=s["result"].receipt.receipt_id,
            authority=authority,
        )
    assert exc.value.code == "READ_NOT_AUTHORIZED"
    assert "AUTHORIZATION_REVOKED" in exc.value.detail
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    assert run.outcome == W.STATE_SUCCEEDED and run.published is True


# --------------------------------------------------------------------------- #
# Control 4-7: missing / wrong / revoked / expired grant rejected
# --------------------------------------------------------------------------- #
def test_r11_missing_grant_rejected(tmp_path):
    s = _setup(tmp_path)
    empty = SUP03.inference_authority_with()
    worker = _worker_with_authority(s, empty)
    acc = worker.accept_handoff(s["result"].handoff)
    assert acc.accepted is False
    assert acc.reason_code == "INFERENCE_GRANT_MISSING"
    assert s["js"].job_count() == 0


def test_r11_missing_inference_authority_rejected(tmp_path):
    s = _setup(tmp_path)
    bare = W.P6InferenceWorker(
        byte_store=s["bs"], receipt_store=s["rs"], job_store=s["js"], clock=s["clock"],
        authority=None, inference_authority=None, predictor=SUP03.FixturePredictor(),
        service=s["service"], enforce_cpu_policy=False,
        execution_mode=W.EXECUTION_MODE_SYNTHETIC, permit_synthetic_fixture=True,
    )
    acc = bare.accept_handoff(s["result"].handoff, admission=s["admission"])
    assert acc.accepted is False
    assert acc.reason_code == "NO_TRUSTED_INFERENCE_AUTHORITY"
    assert s["js"].job_count() == 0


@pytest.mark.parametrize(
    "override,code",
    [
        ({"scope": ADM.ResourceScope("tenant-b", "farm-1", "plot-1", "cucumber")},
         "INFERENCE_GRANT_SCOPE_MISMATCH"),
        ({"capture_id": "cap-OTHER"}, "INFERENCE_GRANT_CAPTURE_MISMATCH"),
        ({"capture_job_id": "job-OTHER"}, "INFERENCE_GRANT_CAPTURE_JOB_MISMATCH"),
        ({"receipt_id": "rcpt-OTHER"}, "INFERENCE_GRANT_RECEIPT_MISMATCH"),
        ({"protected_object_key": "objects/a/b.jpg"}, "INFERENCE_GRANT_OBJECT_KEY_MISMATCH"),
        ({"model_version": "cucumber-model-v9.9.9"}, "INFERENCE_GRANT_MODEL_VERSION_MISMATCH"),
        ({"inference_job_id": "infjob-" + "2" * 64}, "INFERENCE_GRANT_JOB_MISMATCH"),
        ({"bytes_sha256": "f" * 64}, "INFERENCE_GRANT_RECEIPT_DIGEST_MISMATCH"),
        ({"byte_length": 7}, "INFERENCE_GRANT_RECEIPT_LENGTH_MISMATCH"),
    ],
)
def test_r11_wrong_grant_rejected(tmp_path, override, code):
    s = _setup(tmp_path)
    grant = SUP03.grant_for_receipt(
        s["result"].receipt, operation=ADM.GRANT_OPERATION_INFER, **override
    )
    wrong = SUP03.inference_authority_with(grant)
    worker = _worker_with_authority(s, wrong)
    acc = worker.accept_handoff(s["result"].handoff, grant_id=grant.grant_id)
    assert acc.accepted is False
    assert acc.reason_code in (code, "INFERENCE_GRANT_JOB_MISMATCH"), acc.reason_code
    assert s["js"].job_count() == 0
    # Explicit grant id isolates binding checks from job-identity matching.
    if code != "INFERENCE_GRANT_JOB_MISMATCH":
        assert acc.reason_code == code


def test_r11_revoked_grant_rejected(tmp_path):
    s = _setup(tmp_path)
    ga = s["grant_authority"]
    for grant in list(ga.grants.values()):
        ga.revoke_grant(grant.grant_id)
    acc = s["worker"].accept_handoff(s["result"].handoff)
    assert acc.accepted is False
    assert acc.reason_code == "INFERENCE_GRANT_REVOKED"
    assert s["js"].job_count() == 0


def test_r11_expired_grant_rejected(tmp_path):
    clock = SUP03.SUP.make_manual_clock(SUP03.SUP.NOW_UTC)
    s = _setup(tmp_path, clock=clock)
    for grant in list(s["grant_authority"].grants.values()):
        s["grant_authority"].expire_grant(grant.grant_id)
    acc = s["worker"].accept_handoff(s["result"].handoff)
    assert acc.accepted is False
    assert acc.reason_code == "INFERENCE_GRANT_EXPIRED"
    # Time-based expiry (status still active) is also refused past the instant.
    clock2 = SUP03.SUP.make_manual_clock(SUP03.SUP.NOW_UTC)
    s2 = _setup(tmp_path / "b", clock=clock2)
    ga2 = SUP03.inference_authority_with(
        SUP03.grant_for_receipt(s2["result"].receipt, operation=ADM.GRANT_OPERATION_INFER,
                                expires_at_utc="2026-12-14T12:00:30Z")
    )
    clock2.advance(31)
    worker2 = _worker_with_authority(s2, ga2)
    acc2 = worker2.accept_handoff(s2["result"].handoff)
    assert acc2.accepted is False
    assert acc2.reason_code == "INFERENCE_GRANT_EXPIRED"


def test_r11_operation_mismatch_rejected(tmp_path):
    s = _setup(tmp_path)
    read_only = SUP03.inference_authority_with(
        SUP03.grant_for_receipt(s["result"].receipt, operation=ADM.GRANT_OPERATION_READ_RESULT)
    )
    worker = _worker_with_authority(s, read_only)
    acc = worker.accept_handoff(s["result"].handoff)
    assert acc.accepted is False
    assert acc.reason_code == "INFERENCE_GRANT_MISSING"


# --------------------------------------------------------------------------- #
# Control 8: renewal / takeover preserves the deterministic job identity
# --------------------------------------------------------------------------- #
def test_r11_grant_renewal_preserves_job_identity(tmp_path):
    s = _setup(tmp_path)
    receipt = s["result"].receipt
    old_grant = SUP03.grant_for_receipt(
        receipt, operation=ADM.GRANT_OPERATION_INFER, grant_id="grant-old"
    )
    new_grant = SUP03.grant_for_receipt(
        receipt, operation=ADM.GRANT_OPERATION_INFER, grant_id="grant-new"
    )
    assert old_grant.inference_job_id == new_grant.inference_job_id == _job_id(s)
    ga = SUP03.inference_authority_with(old_grant)
    worker = _worker_with_authority(s, ga)
    acc1 = worker.accept_handoff(s["result"].handoff)
    assert acc1.accepted is True and acc1.created is True
    # Renewal: revoke the old grant, add a fresh one for the same job identity.
    ga.revoke_grant("grant-old")
    refused = worker.accept_handoff(s["result"].handoff)
    assert refused.accepted is False and refused.reason_code == "INFERENCE_GRANT_REVOKED"
    ga.add_grant(new_grant)
    acc2 = worker.accept_handoff(s["result"].handoff)
    assert acc2.accepted is True
    assert acc2.job.job_id == acc1.job.job_id == _job_id(s)
    assert acc2.created is False
    assert s["js"].job_count() == 1
    # Takeover after lease expiry keeps the same deterministic job identity.
    claim1 = s["js"].claim(acc2.job.job_id, worker_id="worker-1", lease_ttl_seconds=60.0,
                           now_iso="2026-12-14T12:00:00Z")
    assert claim1.ok is True
    claim2 = s["js"].claim(acc2.job.job_id, worker_id="worker-2", lease_ttl_seconds=60.0,
                           now_iso="2026-12-14T12:01:00Z")
    assert claim2.ok is True and claim2.fencing_token == 2
    # Worker-2's claim expired at 12:02:00; at 12:02:01 the worker takes over.
    s["clock"].set("2026-12-14T12:02:01Z")
    run = worker.process(s["result"].handoff, worker_id="worker-3")
    assert run.outcome == W.STATE_SUCCEEDED, (run.reason_code, run.detail)
    assert run.job_id == _job_id(s)
    assert run.attempt == 3


# --------------------------------------------------------------------------- #
# Control 9: no authority from a forged handoff / caller-supplied grant object
# --------------------------------------------------------------------------- #
def test_r11_forged_handoff_cannot_create_authority(tmp_path):
    s = _setup(tmp_path)
    handoff = copy.deepcopy(s["result"].handoff)
    handoff["grant"] = {
        "grant_id": "grant-FORGED", "authorized_operation": "infer",
        "scope": {"tenant_id": "tenant-a", "farm_id": "farm-1",
                  "plot_id": "plot-1", "crop": "cucumber"},
        "authority_id": ADM.FIXTURE_INFERENCE_AUTHORITY_SOURCE,
    }
    handoff["inference_grant_id"] = "grant-FORGED"
    handoff["grant_authority"] = ADM.FIXTURE_INFERENCE_AUTHORITY_SOURCE
    # Handoff keys never authorize: with an EMPTY authority the forged grant
    # fields change nothing — the worker still refuses `INFERENCE_GRANT_MISSING`.
    empty = SUP03.inference_authority_with()
    worker = _worker_with_authority(s, empty)
    acc = worker.accept_handoff(handoff)
    assert acc.accepted is False
    assert acc.reason_code == "INFERENCE_GRANT_MISSING"
    assert s["js"].job_count() == 0


def test_r11_worker_ignores_grant_fields_carried_by_handoff(tmp_path):
    s = _setup(tmp_path)
    # With a valid authority, extra handoff keys are ignored (not trusted,
    # not rejected): the real grant record is used.
    handoff = copy.deepcopy(s["result"].handoff)
    handoff["grant_id"] = "grant-EVIL"
    acc = s["worker"].accept_handoff(handoff)
    assert acc.accepted is True
    assert acc.revalidation["inference_grant"]["grant_id"] != "grant-EVIL"
    assert acc.revalidation["inference_grant"]["grant_id"] in s["grant_authority"].grants


def test_r11_worker_specific_read_seam_never_consults_upload_authority(tmp_path):
    """The byte seam refuses when the grant authority is absent even if the
    upload authority would allow the read."""
    s = _setup(tmp_path)
    with pytest.raises(STORE.StorageError) as exc:
        s["service"].read_bytes_for_inference(
            grant_authority=None, receipt_id=s["result"].receipt.receipt_id,
            inference_job_id=_job_id(s),
        )
    assert exc.value.code == "NO_TRUSTED_INFERENCE_AUTHORITY"


def test_r11_read_bytes_for_inference_rejects_unbounded_refs(tmp_path):
    s = _setup(tmp_path)
    ga = s["grant_authority"]
    with pytest.raises(STORE.StorageError) as exc:
        s["service"].read_bytes_for_inference(
            grant_authority=ga, receipt_id="../../etc/passwd",
            inference_job_id=_job_id(s),
        )
    assert exc.value.code == "INVALID_READ_REF"
    with pytest.raises(STORE.StorageError) as exc2:
        s["service"].read_bytes_for_inference(
            grant_authority=ga, receipt_id=s["result"].receipt.receipt_id,
            inference_job_id="",
        )
    assert exc2.value.code == "INVALID_READ_REF"


# --------------------------------------------------------------------------- #
# Causal discriminator: coupling inference to the upload lease is caught
# --------------------------------------------------------------------------- #
def test_r11_discriminator_upload_coupled_read_is_caught(tmp_path):
    """A mutant that reads bytes through the upload lease is discriminated."""
    clock = SUP03.SUP.make_manual_clock(SUP03.SUP.NOW_UTC)
    s = _setup(tmp_path, clock=clock)
    clock.advance(2 * 60 * 60)  # upload lease expired
    run = s["worker"].process(s["result"].handoff, admission=s["admission"])
    assert run.outcome == W.STATE_SUCCEEDED
    # Mutant: the pre-correction behaviour couples inference to the upload
    # admission and refuses after lease expiry.
    service = s["service"]
    real_read = service.read_bytes_for_inference

    def upload_coupled_read(**kwargs):
        return service.read_scoped_bytes(
            admission=s["admission"], receipt_id=kwargs["receipt_id"],
            authority=SUP03.default_authority(),
        )

    service.read_bytes_for_inference = upload_coupled_read
    try:
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            s2 = _setup(Path(td), clock=SUP03.SUP.make_manual_clock(SUP03.SUP.NOW_UTC))
            clock2 = SUP03.SUP.make_manual_clock(SUP03.SUP.NOW_UTC)
            clock2.advance(2 * 60 * 60)
            s2["worker"].clock = clock2
            s2["service"].clock = clock2
            s2["service"].read_bytes_for_inference = upload_coupled_read
            mutant_run = s2["worker"].process(s2["result"].handoff, admission=s2["admission"])
            assert mutant_run.published is False
            assert mutant_run.reason_code in (
                "READ_NOT_AUTHORIZED", "AUTHORITATIVE_READ_FAILED",
                "LEASE_EXPIRED_FENCED_OUT",
            )
    finally:
        service.read_bytes_for_inference = real_read


# --------------------------------------------------------------------------- #
# Owner-adoption requirements (documented in the module docstring, asserted
# as constants so a future owner contract replaces the fixture explicitly)
# --------------------------------------------------------------------------- #
def test_r11_owner_adoption_requirements_are_versioned_and_local():
    fixture = ADM.OwnerInferenceGrantAuthorityFixture()
    assert fixture.PROPOSAL_VERSION == ADM.INFERENCE_GRANT_PROPOSAL_VERSION
    assert fixture.authority_id == ADM.FIXTURE_INFERENCE_AUTHORITY_SOURCE
    assert "NOT_DEPLOYED_G02" in fixture.authority_id
    assert "FIXTURE" in fixture.authority_id
