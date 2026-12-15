"""P6 CP04 (Directive 05 Part B) — Group A: capture->upload lifecycle + states.

Proves the orchestration seam distinguishes, never collapses:
* capture_request validated against trusted context (claim tier only);
* capture_status correlated + classified (capturing/captured/failed/unknown);
* ``captured != stored`` (captured claim is NOT a durable receipt);
* upload through CP02 -> DURABLE_RECEIPT_COMMITTED;
* timeout/absent/malformed/expired claims fabricate NOTHING (explicit code).

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION, GENERATED_DETERMINISTIC_TEST_INPUT
JPEGs, SYNTHETIC_FIXTURE_CONTROL predictors.
"""

from __future__ import annotations

import hashlib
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
SEAM = CS.SUP03.SUP.ADM if hasattr(CS.SUP03.SUP, "ADM") else None


def _seam():
    from scripts.parallel.p6_camera_inference import p6_contract_seam as SEAM_
    return SEAM_


# --------------------------------------------------------------------------- #
# A1 — capture request builder is valid F01 v2 and tamper-evident
# --------------------------------------------------------------------------- #
def test_cp04_a1_capture_request_validates_against_context_and_digest():
    SEAM = _seam()
    rec = CS.make_job_record()
    raw = LC.build_capture_request(
        protocol_version=CS.V2, deployment=CS.SUP.DEPLOYMENT,
        node_id=rec.node_id, boot_id=rec.boot_id,
        binding_revision=rec.binding_revision, session_id=rec.session_id,
        capture_id=rec.capture_id, expires_at=rec.capture_expires_at,
        sequence=1, sent_at=CS.NOW_UTC,
    )
    admission = LC.build_admission_for(rec)
    out = SEAM.validate_capture_request_against_context(
        raw, context=admission.context, expected_protocol_version=CS.V2,
    )
    assert out.status is SEAM.OutcomeStatus.ACCEPTED
    assert out.tier is SEAM.EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM
    # tamper -> rejected
    bad = raw.replace('"capture_id": "cap-1"', '"capture_id": "cap-9"')
    out2 = SEAM.validate_capture_request_against_context(
        bad, context=admission.context, expected_protocol_version=CS.V2,
    )
    assert out2.status is SEAM.OutcomeStatus.REJECTED


def test_cp04_a1b_capture_request_wrong_context_rejected():
    SEAM = _seam()
    rec = CS.make_job_record()
    raw = LC.build_capture_request(
        protocol_version=CS.V2, deployment=CS.SUP.DEPLOYMENT,
        node_id=rec.node_id, boot_id=rec.boot_id,
        binding_revision=rec.binding_revision, session_id=rec.session_id,
        capture_id=rec.capture_id, expires_at=rec.capture_expires_at,
        sequence=1, sent_at=CS.NOW_UTC,
    )
    other = CS.make_job_record(node_id="cam-other")
    adm = LC.build_admission_for(other)
    out = SEAM.validate_capture_request_against_context(
        raw, context=adm.context, expected_protocol_version=CS.V2,
    )
    assert out.status is SEAM.OutcomeStatus.REJECTED
    assert out.reason_code == "NODE_MISMATCH"


# --------------------------------------------------------------------------- #
# A2 — captured claim is NOT stored; durable receipt is separate
# --------------------------------------------------------------------------- #
def test_cp04_a2_captured_claim_is_not_a_durable_receipt(tmp_path):
    env = CS.make_lifecycle(tmp_path, status=lambda c: None)
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    # Without a capture_status provider, status is absent -> timeout/absent,
    # and NOTHING is fabricated.
    assert rec.status == LC.ST_CAPTURE_TIMEOUT
    assert rec.durable_receipt is False
    assert rec.captured_claimed is False
    assert rec.reason_code in ("CAPTURE_STATUS_ABSENT", "CAPTURE_STATUS_TIMEOUT")
    assert env["service"].receipt_store.lookup(env["record"].scope, "cap-1") is None


def test_cp04_a3_captured_then_uploaded_commits_durable_receipt(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    assert rec.capture_requested is True
    assert rec.captured_claimed is True
    assert rec.capture_status_verified is True
    assert rec.durable_receipt is True
    assert rec.captured_not_stored is False
    assert rec.status == LC.ST_STORED
    assert rec.uploaded_not_inferred is True
    assert rec.inference_registered is False
    assert rec.durable_receipt_id is not None
    ledger = env["service"].receipt_store
    row = ledger.lookup_by_receipt_id(rec.durable_receipt_id)
    assert row is not None and row.status == "durable"
    assert row.bytes_sha256 == rec.upload_bytes_sha256
    assert row.byte_length == rec.upload_byte_length == len(env["payload"])
    assert "DURABLE_RECEIPT_COMMITTED" in rec.ledger
    # captured != stored distinction captured in ledger
    assert "CAPTURE_STATUS:CAPTURED_NOT_STORED:OK" in rec.ledger


# --------------------------------------------------------------------------- #
# A4 — capture status classification matrix
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("claim,expected_state,expected_code", [
    ("capturing", LC.ST_CAPTURING, "OK"),
    ("captured", LC.ST_STORED, "OK"),
    ("failed", LC.ST_CAPTURE_FAILED, "CAPTURE_DEVICE_REPORTED_FAILURE"),
    ("unknown", LC.ST_CAPTURE_DEGRADED, "CAPTURE_STATUS_UNKNOWN"),
])
def test_cp04_a4_capture_status_classification(tmp_path, claim, expected_state, expected_code):
    env = CS.make_lifecycle(tmp_path, status=(lambda c, _claim=claim: _claim))
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    assert rec.status == expected_state
    if claim == "captured":
        assert rec.durable_receipt is True
        assert rec.reason_code == expected_code
    else:
        assert rec.durable_receipt is False
        assert rec.reason_code == expected_code
    if claim == "unknown":
        assert rec.degraded is True
        assert rec.inference_healthy is None


def test_cp04_a4b_invalid_status_claim_is_degraded_never_healthy(tmp_path):
    env = CS.make_lifecycle(tmp_path, status=lambda c: "bogus")
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    assert rec.status == LC.ST_CAPTURE_DEGRADED
    assert rec.degraded is True
    assert rec.degradation_code == "CAPTURE_STATUS_CLAIM_INVALID"
    assert rec.durable_receipt is False


# --------------------------------------------------------------------------- #
# A5 — expiry / timeout fabricates nothing
# --------------------------------------------------------------------------- #
def test_cp04_a5_request_expired_before_capture_fabricates_nothing(tmp_path):
    clock = CS.SUP03._ListClock("2026-12-14T12:11:00Z")  # past CAPTURE_EXPIRES
    env = CS.make_lifecycle(tmp_path, clock=clock)
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    assert rec.status == LC.ST_CAPTURE_EXPIRED
    assert rec.timeout is True
    assert rec.durable_receipt is False
    assert rec.captured_claimed is False
    assert rec.reason_code == "CAPTURE_REQUEST_EXPIRED"
    assert env["service"].receipt_store.lookup(env["record"].scope, "cap-1") is None


def test_cp04_a5b_still_capturing_before_expiry_is_in_progress(tmp_path):
    clock = CS.SUP03._ListClock("2026-12-14T12:05:00Z")
    env = CS.make_lifecycle(tmp_path, clock=clock, status=lambda c: "capturing")
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    assert rec.status == LC.ST_CAPTURING
    assert rec.timeout is False
    assert rec.durable_receipt is False
    assert rec.reason_code == "OK"


def test_cp04_a5d_timeout_classifier_returns_timeout_when_capturing_past_expiry():
    SEAM = _seam()
    rec = CS.make_job_record()
    adm = LC.build_admission_for(rec)
    req_raw = LC.build_capture_request(
        protocol_version=CS.V2, deployment=CS.SUP.DEPLOYMENT,
        node_id=rec.node_id, boot_id=rec.boot_id,
        binding_revision=rec.binding_revision, session_id=rec.session_id,
        capture_id=rec.capture_id, expires_at=rec.capture_expires_at,
        sequence=1, sent_at=CS.NOW_UTC,
    )
    req_out = SEAM.validate_capture_request_against_context(
        req_raw, context=adm.context, expected_protocol_version=CS.V2)
    st_raw = LC.build_capture_status(
        protocol_version=CS.V2, deployment=CS.SUP.DEPLOYMENT,
        node_id=rec.node_id, boot_id=rec.boot_id,
        binding_revision=rec.binding_revision, session_id=rec.session_id,
        capture_id=rec.capture_id, status="capturing", sequence=2, sent_at=CS.NOW_UTC,
    )
    st_out = SEAM.validate_capture_status_against_context(
        st_raw, context=adm.context, expected_protocol_version=CS.V2)
    state, code, detail, terminal = LC.classify_capture_status(
        req_out, st_out, now_utc="2026-12-14T12:11:00Z",
        request_expires_at=rec.capture_expires_at,
        request_capture_id=rec.capture_id,
    )
    assert state == LC.ST_CAPTURE_TIMEOUT
    assert code == "CAPTURE_STATUS_TIMEOUT"
    assert terminal is True


def test_cp04_a5c_absent_status_is_explicit_timeout(tmp_path):
    env = CS.make_lifecycle(tmp_path, status=lambda c: None)
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    assert rec.status == LC.ST_CAPTURE_TIMEOUT
    assert rec.reason_code == "CAPTURE_STATUS_ABSENT"
    assert rec.timeout is True
    assert rec.durable_receipt is False


# --------------------------------------------------------------------------- #
# A6 — upload rejection: invalid bytes rejected, no durable receipt
# --------------------------------------------------------------------------- #
def test_cp04_a6_corrupt_payload_rejected_no_durable_receipt(tmp_path):
    bad = CS.SUP03.SUP.generate_malformed_truncated_with_eoi()
    env = CS.make_lifecycle(tmp_path, payload=bad)
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    assert rec.status == LC.ST_UPLOAD_REJECTED
    assert rec.upload_rejected is True
    assert rec.durable_receipt is False
    assert rec.captured_not_stored is True
    assert env["service"].receipt_store.lookup(env["record"].scope, "cap-1") is None
    assert env["bs"].find_orphan_objects(env["record"].scope) == []


def test_cp04_a6b_receipt_first_replay_reuses_durable_receipt(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    r1 = env["orch"].run_once(env["record"], run_inference=False).record
    assert r1.durable_receipt is True
    # Requirement correction (Directive 06-R2): once a verified durable
    # receipt exists, replay reconciles it before capture/upload instead of
    # repeating an idempotent upload transition. The receipt remains stable.
    r2 = env["orch"].run_once(env["record"], run_inference=False).record
    assert r2.durable_receipt is True
    assert r2.durable_receipt_id == r1.durable_receipt_id
    assert "PERSISTED_RECEIPT_RECONCILED" in r2.ledger
    assert "UPLOAD_IDEMPOTENT_REPLAY" not in r2.ledger
    assert "CAPTURE_REQUEST_VALIDATED" not in r2.ledger
    assert "UPLOAD_CLAIM_VALIDATED" not in r2.ledger
    # Exactly one receipt row for this capture.
    rows = env["service"].receipt_store
    assert rows.lookup(env["record"].scope, "cap-1").receipt_id == r1.durable_receipt_id


# --------------------------------------------------------------------------- #
# A7 — capture payload unavailable: captured-but-not-stored
# --------------------------------------------------------------------------- #
def test_cp04_a7_payload_unavailable_keeps_captured_not_stored(tmp_path):
    env = CS.make_lifecycle(tmp_path)
    # remove payload provider from the orchestrator
    env["orch"]._payload_provider = lambda r: (_ for _ in ()).throw(RuntimeError("camera buffer gone"))
    run = env["orch"].run_once(env["record"], run_inference=False)
    rec = run.record
    assert rec.status == LC.ST_CAPTURED
    assert rec.captured_claimed is True
    assert rec.captured_not_stored is True
    assert rec.durable_receipt is False
    assert rec.reason_code == "CAPTURE_PAYLOAD_UNAVAILABLE"


# --------------------------------------------------------------------------- #
# A8 — upload claim digest binding: mismatched bytes never stored
# --------------------------------------------------------------------------- #
def test_cp04_a8_image_upload_claim_bytes_sha_verified(tmp_path):
    SEAM = _seam()
    rec = CS.make_job_record()
    payload = CS.SUP03.generate_valid_jpeg()
    raw = LC.build_image_upload(
        protocol_version=CS.V2, deployment=CS.SUP.DEPLOYMENT,
        node_id=rec.node_id, boot_id=rec.boot_id,
        binding_revision=rec.binding_revision, session_id=rec.session_id,
        capture_id=rec.capture_id, payload=payload, sequence=3, sent_at=CS.NOW_UTC,
    )
    adm = LC.build_admission_for(rec)
    out = SEAM.validate_image_upload_against_context(
        raw, context=adm.context, expected_protocol_version=CS.V2,
    )
    assert out.status is SEAM.OutcomeStatus.ACCEPTED
    # claim tier never authorizes bytes; synthetic gate needs real bytes+predicate
    from scripts.parallel.p6_camera_inference import p6_jpeg_validator as JPEG
    def _pred(data, expected_length=None, expected_sha256=None):
        insp = JPEG.inspect_jpeg_bytes(data, expected_length=expected_length,
                                       expected_sha256=expected_sha256)
        return SEAM.ByteInspection(bool(insp.accepted), insp.reason_code, insp.detail)
    syn = SEAM.synthetic_inspect_upload_bytes(out, payload, _pred)
    assert syn.status is SEAM.OutcomeStatus.ACCEPTED
    assert syn.tier is SEAM.EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY
    # claim tier itself still carries no byte acceptance
    assert out.tier is SEAM.EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM
