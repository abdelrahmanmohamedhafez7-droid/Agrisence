"""P6 CP02 GROUP E + F — idempotence, restart, crash consistency (A–E) and
evidence boundaries (receipt stops at durable upload; no inference claim).

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION (real SQLite + filesystem in
disposable tmp_path). These process-restart/failpoint tests do NOT claim
power-loss qualification.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import p6_cp02_support as SUP  # noqa: E402

F01 = SUP.F01
STORE = SUP.STORE
ADM = SUP.ADM
SVC = SUP.SVC


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


def _env_for(admission, raw, version=None):
    version = version or admission.protocol_version
    return SUP.make_upload_envelope(
        raw, version=version,
        capture_id=admission.capture_id,
        node_id=admission.context.node_id,
        boot_id=admission.context.boot_id,
        session_id=admission.context.session_id,
        binding_revision=admission.context.binding_revision,
    )


# --------------------------------------------------------------------------- #
# GROUP E — idempotence, restart, crash consistency
# --------------------------------------------------------------------------- #
def test_group_e_identical_retry_is_idempotent_with_stable_receipt(tmp_path, valid_jpeg):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    env = _env_for(admission, valid_jpeg)
    first = service.ingest(env, valid_jpeg, admission=admission)
    assert first.accepted is True and first.idempotent is False
    second = service.ingest(env, valid_jpeg, admission=admission)
    assert second.accepted is True and second.idempotent is True
    assert second.receipt.receipt_id == first.receipt.receipt_id
    assert second.receipt.receipt_time_utc == first.receipt.receipt_time_utc
    assert rs.conflict_count(admission.scope, admission.capture_id) == 0


def test_group_e_conflicting_bytes_rejected_with_scoped_audit(tmp_path, valid_jpeg):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    first = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert first.accepted is True
    other = SUP.generate_valid_jpeg(color=(200, 30, 30))
    second = service.ingest(
        _env_for(admission, other), other, admission=admission
    )
    assert second.accepted is False
    assert second.reason_code == "CAPTURE_CONFLICT"
    assert second.conflict_recorded is True
    assert rs.conflict_count(admission.scope, admission.capture_id) == 1
    # audit row is scoped: other scope sees zero conflicts
    other_scope = SUP.make_scope(tenant_id="tenant-z")
    assert rs.conflict_count(other_scope, admission.capture_id) == 0
    # the original receipt and bytes are unchanged
    assert rs.lookup(admission.scope, admission.capture_id).bytes_sha256 == hashlib.sha256(valid_jpeg).hexdigest()
    assert bs.get_bytes(admission.scope, hashlib.sha256(valid_jpeg).hexdigest()) == valid_jpeg


def test_group_e_restart_rediscovers_receipt_and_bytes(tmp_path, valid_jpeg):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    first = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert first.accepted is True
    rs.close()
    # Fresh process-like restart: reopen stores from the same private root.
    bs2 = STORE.ProtectedByteStore(root)
    rs2 = STORE.ReceiptStore(root)
    svc2 = SVC.P6UploadIngestionService(
        byte_store=bs2, receipt_store=rs2, clock=SUP.make_clock(),
        authority=SUP.default_authority(),
    )
    # receipt is discoverable and a re-delivery is idempotent
    found = rs2.lookup(admission.scope, admission.capture_id)
    assert found is not None
    assert found.receipt_id == first.receipt.receipt_id
    retry = svc2.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert retry.accepted is True and retry.idempotent is True
    assert retry.receipt.receipt_id == first.receipt.receipt_id
    assert bs2.get_bytes(admission.scope, found.bytes_sha256) == valid_jpeg
    rs2.close()


def test_group_e_crash_case_a_before_receipt_commit_leaves_recoverable_orphan(tmp_path, valid_jpeg):
    """Crash A: bytes published, receipt not committed -> no durable receipt; retry succeeds."""
    class Boom(RuntimeError):
        pass

    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    bs = STORE.ProtectedByteStore(root)
    rs = STORE.ReceiptStore(root)

    def fail_commit():
        raise Boom("simulated crash before receipt commit")

    svc = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=SUP.make_clock(),
        authority=SUP.default_authority(),
        before_receipt_commit=fail_commit,
    )
    admission = SUP.make_admission()
    env = _env_for(admission, valid_jpeg)
    with pytest.raises(Boom):
        svc.ingest(env, valid_jpeg, admission=admission)
    # No durable receipt committed.
    assert rs.lookup(admission.scope, admission.capture_id) is None
    # Bytes exist as an orphan candidate (conservative scan lists, never deletes).
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    assert bs.get_bytes(admission.scope, digest) == valid_jpeg
    # A healthy retry now commits the receipt.
    svc_ok = SVC.P6UploadIngestionService(byte_store=bs, receipt_store=rs, clock=SUP.make_clock(), authority=SUP.default_authority())
    result = svc_ok.ingest(env, valid_jpeg, admission=admission)
    assert result.accepted is True
    assert rs.lookup(admission.scope, admission.capture_id).receipt_id == result.receipt.receipt_id
    rs.close()


def test_group_e_crash_case_b_before_byte_store_leaves_no_durable_state(tmp_path, valid_jpeg):
    """Crash B: crash before byte publication -> nothing durable; retry succeeds."""
    class Boom(RuntimeError):
        pass

    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    bs = STORE.ProtectedByteStore(root)
    rs = STORE.ReceiptStore(root)

    def fail_store():
        raise Boom("simulated crash before byte publication")

    svc = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=SUP.make_clock(),
        authority=SUP.default_authority(),
        before_byte_store=fail_store,
    )
    admission = SUP.make_admission()
    env = _env_for(admission, valid_jpeg)
    with pytest.raises(Boom):
        svc.ingest(env, valid_jpeg, admission=admission)
    assert rs.lookup(admission.scope, admission.capture_id) is None
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    with pytest.raises(STORE.StorageError):
        bs.get_bytes(admission.scope, digest)
    svc_ok = SVC.P6UploadIngestionService(byte_store=bs, receipt_store=rs, clock=SUP.make_clock(), authority=SUP.default_authority())
    assert svc_ok.ingest(env, valid_jpeg, admission=admission).accepted is True
    rs.close()


def test_group_e_crash_case_c_lost_response_after_commit_is_idempotent_on_retry(tmp_path, valid_jpeg):
    """Crash C: durable commit happened, response lost -> retry returns same receipt."""
    class Boom(RuntimeError):
        pass

    root = tmp_path / "store"
    root.mkdir(mode=0o700)
    bs = STORE.ProtectedByteStore(root)
    rs = STORE.ReceiptStore(root)
    state = {"armed": True}

    def lose_response():
        if state["armed"]:
            state["armed"] = False
            raise Boom("simulated lost response after durable commit")

    svc = SVC.P6UploadIngestionService(
        byte_store=bs, receipt_store=rs, clock=SUP.make_clock(),
        authority=SUP.default_authority(),
        before_response=lose_response,
    )
    admission = SUP.make_admission()
    env = _env_for(admission, valid_jpeg)
    with pytest.raises(Boom):
        svc.ingest(env, valid_jpeg, admission=admission)
    # Receipt IS durable despite the lost response.
    committed = rs.lookup(admission.scope, admission.capture_id)
    assert committed is not None
    retry = svc.ingest(env, valid_jpeg, admission=admission)
    assert retry.accepted is True and retry.idempotent is True
    assert retry.receipt.receipt_id == committed.receipt_id
    rs.close()


def test_group_e_crash_case_d_corrupt_stored_bytes_explicit_failure(tmp_path, valid_jpeg):
    """Crash D: stored bytes corrupted after commit -> post-commit consistency fails explicitly."""
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    first = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert first.accepted is True
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    leaf = root / bs.object_key_for(admission.scope, digest)
    leaf.write_bytes(valid_jpeg[::-1])  # corrupt in place
    # A new delivery must not report success from the receipt row alone: bytes must verify.
    retry_env = _env_for(admission, valid_jpeg)
    result = service.ingest(retry_env, valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code in (
        "CORRUPT_EXISTING_OBJECT",
        "COMMITTED_RECEIPT_STORED_BYTES_UNREADABLE",
        "COMMITTED_RECEIPT_STORED_BYTES_INCONSISTENT",
    )


def test_group_e_crash_case_e_missing_stored_bytes_after_receipt_explicit_failure(tmp_path, valid_jpeg):
    """Crash E: receipt committed but object deleted -> explicit failure, never false success."""
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    first = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert first.accepted is True
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    leaf = root / bs.object_key_for(admission.scope, digest)
    leaf.unlink()
    # Direct read fails explicitly.
    with pytest.raises(STORE.StorageError) as exc:
        bs.get_bytes(admission.scope, digest)
    assert exc.value.code == "MISSING_OBJECT"
    # A retry re-publishes identically (same bytes), receipt stays the same, and
    # the returned result is only accepted after the post-commit consistency check.
    result = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is True
    assert result.receipt.receipt_id == first.receipt.receipt_id
    assert bs.get_bytes(admission.scope, digest) == valid_jpeg


def test_group_e_concurrent_identical_ingest_no_duplicate_receipt(tmp_path, valid_jpeg):
    """Concurrent identical deliveries -> one receipt row, no duplicate."""
    import threading

    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    env = _env_for(admission, valid_jpeg)
    outcomes = []
    errors = []

    def worker():
        try:
            outcomes.append(service.ingest(env, valid_jpeg, admission=admission))
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    accepted = [o for o in outcomes if o.accepted]
    assert len(accepted) >= 1
    receipts = {o.receipt.receipt_id for o in accepted if o.receipt}
    assert len(receipts) == 1
    rows = rs._conn.execute("SELECT COUNT(*) AS c FROM receipts").fetchone()["c"]
    assert rows == 1


def test_group_e_database_row_alone_is_not_durable_without_stored_bytes(tmp_path, valid_jpeg):
    """P6-R03 negative: a receipt row whose stored bytes never existed is explicit failure."""
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    # Forge a committed row pointing at a nonexistent object (bypassing the service).
    rs.commit_or_get(
        scope=admission.scope, capture_id=admission.capture_id, job_id="job-1",
        lease_id="lease-1", node_id="cam-1", boot_id="cb1", binding_revision=1,
        session_id="cs1", protocol_version=F01.PROTOCOL_VERSION_V2,
        image_contract_version=F01.PROTOCOL_VERSION_V2, media_type="image/jpeg",
        byte_length=len(valid_jpeg), bytes_sha256=digest,
        storage_object_key=bs.object_key_for(admission.scope, digest),
        receipt_time_utc=SUP.NOW_UTC,
    )
    # Operational read refuses: bytes are absent.
    with pytest.raises(STORE.StorageError) as exc:
        bs.get_bytes(admission.scope, digest)
    assert exc.value.code == "MISSING_OBJECT"
    # Service retry cannot silently accept from the row alone; it must verify bytes.
    result = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    if result.accepted:
        # Only acceptable if bytes were actually published and verified now.
        assert bs.get_bytes(admission.scope, digest) == valid_jpeg


# --------------------------------------------------------------------------- #
# GROUP F — evidence boundaries: receipt stops at durable upload
# --------------------------------------------------------------------------- #
def test_group_f_receipt_never_implies_inference(tmp_path, valid_jpeg):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    result = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is True
    assert result.receipt_tier == "DURABLE_UPLOAD_RECEIPT"
    assert result.receipt.receipt_id.startswith("rcpt-")
    assert result.receipt.status == "durable"
    # Evidence boundary: inference is NOT started, no fabricated labels/confidence.
    assert result.inference_state == "NOT_STARTED"
    assert result.handoff["inference_state"] == "NOT_STARTED"
    assert result.handoff["classification"] == "PROPOSED_NOT_EXECUTED"
    assert "label" not in result.handoff
    assert "confidence" not in result.handoff
    assert "predictions" not in json.dumps(result.handoff)


def test_group_f_cp03_handoff_seam_fields_and_revalidation_requirements(tmp_path, valid_jpeg):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    result = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    h = result.handoff
    assert h["handoff_version"] == "p6-cp03-handoff/1.0"
    assert h["capture_id"] == admission.capture_id
    assert h["receipt_id"] == result.receipt.receipt_id
    assert h["protected_object_key"] == result.stored.object_key
    assert h["bytes_sha256"] == hashlib.sha256(valid_jpeg).hexdigest()
    assert h["expected_model_version"] == "cucumber-model-v1.0.0"
    assert h["job_id"] == admission.expected_job_id
    assert h["scope"] == {
        "tenant_id": "tenant-a", "farm_id": "farm-1", "plot_id": "plot-1", "crop": "cucumber",
    }
    assert "requires_worker_revalidation" in h
    assert any("provenance" in r for r in h["requires_worker_revalidation"])
    # The handoff is a proposal: no inference was executed and no artifacts written.
    assert result.inference_state == "NOT_STARTED"


def test_group_f_evidence_tier_never_exceeds_durable_upload_receipt(tmp_path, valid_jpeg):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    result = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.receipt_tier == "DURABLE_UPLOAD_RECEIPT"
    assert result.receipt_tier != "INFERENCE_JOB_COMPLETION"


def test_group_f_scoped_read_refuses_cross_scope(tmp_path, valid_jpeg):
    """P6-R08: the read scope comes from owner authority, never from the caller.

    A tenant-b admission that tries to reference tenant-a's receipt/capture is
    refused; a tenant-a admission reads via the bounded receipt_id reference.
    """
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission()
    result = service.ingest(_env_for(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is True
    # Authorized read: caller supplies only the bounded receipt_id reference.
    assert service.read_scoped_bytes(
        admission=admission, receipt_id=result.receipt.receipt_id
    ) == valid_jpeg
    assert service.read_scoped_bytes(
        admission=admission, capture_id=admission.capture_id
    ) == valid_jpeg
    # Cross-scope: tenant-b authority grants no capture and no scope for this ref.
    other_scope = SUP.make_scope(tenant_id="tenant-b")
    other_ctx = SUP.make_trusted_context()
    other_admission = ADM.TrustedCaptureAdmission(
        context=other_ctx, scope=other_scope, capture_id="cap-1",
        expected_job_id="job-1", lease=SUP.make_lease(),
        capture_expires_at=SUP.CAPTURE_EXPIRES,
        authorization_expires_at=SUP.AUTH_EXPIRES,
        protocol_version=SUP.F01.PROTOCOL_VERSION_V2,
        image_contract_version=SUP.F01.PROTOCOL_VERSION_V2,
        binding=SUP.make_binding(scope=other_scope),
    )
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(
            admission=other_admission, receipt_id=result.receipt.receipt_id
        )
    assert exc.value.code in ("READ_NOT_AUTHORIZED", "RECEIPT_AUTHORITY_MISMATCH")
    # A caller-supplied scope argument is not even part of the API surface.
    with pytest.raises(TypeError):
        service.read_scoped_bytes(admission.scope, result.receipt)  # type: ignore[misc]
