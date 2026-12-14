"""P6 CP02-CORRECTIVE — P6-R08 authoritative scope/read authorization.

The read scope and receipt authority come from the OWNER authority fixture,
never from a caller-supplied scope or a caller-built `CommittedReceipt`. A
forged receipt object cannot even be passed (no such parameter). A bounded
untrusted reference (`receipt_id`/`capture_id`) is looked up in the trusted
`ReceiptStore`, verified for durable + immutable correspondence, and the bytes
are digest/length-verified before being returned. The final admission
revalidation runs at the receipt commit boundary, so authority that expired or
was revoked/changed between admission and commit refuses the receipt.

Evidence tier: ACTUAL_ISOLATED_IMPLEMENTATION.
"""

from __future__ import annotations

import hashlib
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
V2 = F01.PROTOCOL_VERSION_V2


@pytest.fixture(scope="module")
def valid_jpeg() -> bytes:
    return SUP.generate_valid_jpeg()


def _env(admission, raw):
    return SUP.make_upload_envelope(
        raw, version=admission.protocol_version,
        capture_id=admission.capture_id, node_id=admission.context.node_id,
        boot_id=admission.context.boot_id, session_id=admission.context.session_id,
        binding_revision=admission.context.binding_revision,
    )


def _ingested(tmp_path, valid_jpeg, **admission_kwargs):
    service, bs, rs, root = SUP.make_service(tmp_path)
    admission = SUP.make_admission(**admission_kwargs)
    result = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is True, (result.reason_code, result.detail)
    return service, bs, rs, root, admission, result


# --------------------------------------------------------------------------- #
# Authoritative read basics + forged receipt impossible
# --------------------------------------------------------------------------- #
def test_r08_read_requires_receipt_or_capture_ref(tmp_path, valid_jpeg):
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission)
    assert exc.value.code == "INVALID_READ_REF"


def test_r08_forged_receipt_cannot_authorize_a_read(tmp_path, valid_jpeg):
    """The D03 pre-fix reproducer passed a forged CommittedReceipt; now impossible."""
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    digest = hashlib.sha256(valid_jpeg).hexdigest()
    forged = STORE.CommittedReceipt(
        receipt_id="rcpt-FORGED", scope=("tenant-a", "farm-1", "plot-1", "cucumber"),
        capture_id="cap-1", job_id="job-1", lease_id="lease-1", node_id="cam-1",
        boot_id="cb1", binding_revision=1, session_id="cs1", protocol_version=V2,
        image_contract_version=V2, media_type="image/jpeg", byte_length=len(valid_jpeg),
        bytes_sha256=digest, storage_object_key=bs.object_key_for(admission.scope, digest),
        status="durable", receipt_time_utc=SUP.NOW_UTC,
    )
    # There is no receipt/scope parameter that accepts a caller-built object.
    with pytest.raises(TypeError):
        service.read_scoped_bytes(admission.scope, forged)  # type: ignore[misc]
    with pytest.raises(TypeError):
        service.read_scoped_bytes(admission=admission, receipt=forged)  # type: ignore[call-arg]
    # Using the forged id as a bounded ref finds NO durable receipt.
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission, receipt_id="rcpt-FORGED")
    assert exc.value.code == "RECEIPT_NOT_FOUND"


def test_r08_read_scope_derived_from_authority_not_caller(tmp_path, valid_jpeg):
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    data = service.read_scoped_bytes(
        admission=admission, receipt_id=result.receipt.receipt_id
    )
    assert data == valid_jpeg
    # A caller that tries to point at another capture gets READ_REF_MISMATCH.
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission, capture_id="cap-OTHER")
    assert exc.value.code == "READ_REF_MISMATCH"


def test_r08_unbounded_or_malformed_refs_rejected(tmp_path, valid_jpeg):
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    for bad in ("", "../escape", "a" * 300, "bad ref", "../../etc/passwd", "x\n"):
        with pytest.raises(STORE.StorageError) as exc:
            service.read_scoped_bytes(admission=admission, receipt_id=bad)
        assert exc.value.code == "INVALID_READ_REF", bad
        with pytest.raises(STORE.StorageError) as exc2:
            service.read_scoped_bytes(admission=admission, capture_id=bad)
        assert exc2.value.code == "INVALID_READ_REF", bad


# --------------------------------------------------------------------------- #
# Authority verification / negative controls
# --------------------------------------------------------------------------- #
def test_r08_read_requires_owner_authority_and_verified_admission(tmp_path, valid_jpeg):
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    # No authority attached and none supplied -> fail closed.
    service.authority = None
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission, receipt_id=result.receipt.receipt_id)
    assert exc.value.code == "READ_NOT_AUTHORIZED"
    assert "NO_TRUSTED_AUTHORITY" in exc.value.detail
    # Missing admission context -> refused.
    with pytest.raises(STORE.StorageError) as exc2:
        service.read_scoped_bytes(
            admission=None, receipt_id=result.receipt.receipt_id,
            authority=SUP.default_authority(),
        )
    assert exc2.value.code == "READ_NOT_AUTHORIZED"


def test_r08_expired_authority_refuses_read(tmp_path, valid_jpeg):
    clock = SUP.make_manual_clock("2026-12-14T12:00:00Z")
    service, bs, rs, root = SUP.make_service(tmp_path, clock=clock)
    admission = SUP.make_admission()
    result = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is True
    assert service.read_scoped_bytes(
        admission=admission, receipt_id=result.receipt.receipt_id
    ) == valid_jpeg
    # Advance the trusted clock past capture+lease+authorization expiry.
    clock.advance(3 * 3600)
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission, receipt_id=result.receipt.receipt_id)
    assert exc.value.code == "READ_NOT_AUTHORIZED"


def test_r08_revoked_authority_refuses_read(tmp_path, valid_jpeg):
    authority = SUP.default_authority()
    service, bs, rs, root = SUP.make_service(
        tmp_path, authority=authority
    )
    admission = SUP.make_admission()
    result = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is True
    authority.revoke_lease("lease-1")
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission, receipt_id=result.receipt.receipt_id)
    assert exc.value.code == "READ_NOT_AUTHORIZED"
    assert "AUTHORIZATION_REVOKED" in exc.value.detail


def test_r08_wrong_binding_or_scope_admission_refuses_read(tmp_path, valid_jpeg):
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    # Admission whose scope differs from the authority's capture scope.
    bad_scope = SUP.make_admission(tenant_id="tenant-b")
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=bad_scope, receipt_id=result.receipt.receipt_id)
    assert exc.value.code == "READ_NOT_AUTHORIZED"
    assert exc.value.detail.startswith("SCOPE_NOT_AUTHORIZED")
    # Admission with a mismatched independent binding.
    bad_binding = SUP.make_admission(binding_job_id="other-job")
    with pytest.raises(STORE.StorageError) as exc2:
        service.read_scoped_bytes(admission=bad_binding, receipt_id=result.receipt.receipt_id)
    assert exc2.value.code == "READ_NOT_AUTHORIZED"
    assert "BINDING_JOB_MISMATCH" in exc2.value.detail


def test_r08_receipt_row_must_correspond_to_authority_and_object_key(tmp_path, valid_jpeg):
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    rid = result.receipt.receipt_id
    # Tamper the receipt row's object key -> object-key correspondence fails.
    rs._conn.execute(
        "UPDATE receipts SET storage_object_key=? WHERE receipt_id=?",
        ("objects/tenant-a/farm-1/plot-1/cucumber/00/000.jpg", rid),
    )
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission, receipt_id=rid)
    assert exc.value.code == "RECEIPT_OBJECT_KEY_MISMATCH"

    # Restore key, tamper the job binding -> authority correspondence fails.
    rs._conn.execute(
        "UPDATE receipts SET storage_object_key=?, job_id=? WHERE receipt_id=?",
        (result.receipt.storage_object_key, "job-EVIL", rid),
    )
    with pytest.raises(STORE.StorageError) as exc2:
        service.read_scoped_bytes(admission=admission, receipt_id=rid)
    assert exc2.value.code == "RECEIPT_AUTHORITY_MISMATCH"
    assert "job" in exc2.value.detail


def test_r08_corrupt_or_missing_bytes_refuse_read(tmp_path, valid_jpeg):
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    rid = result.receipt.receipt_id
    digest = result.receipt.bytes_sha256
    leaf = root / bs.object_key_for(admission.scope, digest)
    original = leaf.read_bytes()
    # Corrupt in place (keeping 0600 so the digest check is what fires).
    leaf.write_bytes(original[::-1])
    import os as _os2
    _os2.chmod(leaf, 0o600)
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission, receipt_id=rid)
    assert exc.value.code == "CORRUPT_STORED_BYTES"
    # Missing -> explicit failure.
    leaf.unlink()
    with pytest.raises(STORE.StorageError) as exc2:
        service.read_scoped_bytes(admission=admission, receipt_id=rid)
    assert exc2.value.code == "MISSING_OBJECT"
    # Restore (with the required 0600 mode) -> works again.
    leaf.write_bytes(original)
    import os as _os
    import stat as _stat
    assert _stat.S_IMODE(leaf.stat().st_mode) != 0o600  # rewrite reset the mode
    _os.chmod(leaf, 0o600)
    assert service.read_scoped_bytes(admission=admission, receipt_id=rid) == valid_jpeg


def test_r08_receipt_length_mismatch_refused(tmp_path, valid_jpeg):
    service, bs, rs, root, admission, result = _ingested(tmp_path, valid_jpeg)
    rid = result.receipt.receipt_id
    rs._conn.execute(
        "UPDATE receipts SET byte_length=? WHERE receipt_id=?",
        (len(valid_jpeg) + 5, rid),
    )
    with pytest.raises(STORE.StorageError) as exc:
        service.read_scoped_bytes(admission=admission, receipt_id=rid)
    assert exc.value.code == "RECEIPT_LENGTH_MISMATCH"


# --------------------------------------------------------------------------- #
# Final admission revalidation at the commit boundary
# --------------------------------------------------------------------------- #
def test_r08_expiry_between_admission_and_commit_refuses_receipt(tmp_path, valid_jpeg):
    """ManualClock advances AFTER admission, BEFORE the commit-boundary check."""
    clock = SUP.make_manual_clock("2026-12-14T12:00:00Z")
    authority = SUP.default_authority()
    service, bs, rs, root = SUP.make_service(tmp_path, clock=clock, authority=authority)
    admission = SUP.make_admission()

    def advance_before_commit():
        clock.advance(3600)  # past capture expiry 12:10, lease 12:30, auth 13:00

    service._before_byte_store = advance_before_commit
    result = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "CAPTURE_EXPIRED"
    assert result.receipt is None
    # No durable receipt was written despite the earlier admission success.
    assert rs.lookup(admission.scope, admission.capture_id) is None


def test_r08_revocation_between_admission_and_commit_refuses_receipt(tmp_path, valid_jpeg):
    authority = SUP.default_authority()
    service, bs, rs, root = SUP.make_service(tmp_path, authority=authority)
    admission = SUP.make_admission()
    service._before_byte_store = lambda: authority.revoke_lease("lease-1")
    result = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is False
    assert result.reason_code == "AUTHORIZATION_REVOKED"
    assert result.receipt is None
    assert rs.lookup(admission.scope, admission.capture_id) is None


def test_r08_commit_boundary_runs_inside_transaction_before_insert(tmp_path, valid_jpeg):
    """The precommit check is invoked on the new-commit path only."""
    service, bs, rs, root = SUP.make_service(tmp_path)
    calls = []
    real_boundary = ADM.validate_admission_at_commit_boundary

    def spy(admission, *, clock, authority):
        calls.append("boundary")
        return real_boundary(admission, clock=clock, authority=authority)

    ADM.validate_admission_at_commit_boundary = spy
    try:
        admission = SUP.make_admission()
        first = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
        assert first.accepted is True
        assert calls == ["boundary"]
        # An IDEMPOTENT retry returns the existing row without a new INSERT,
        # so the commit-boundary revalidation is not repeated.
        second = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
        assert second.accepted is True and second.idempotent is True
        assert calls == ["boundary"]
    finally:
        ADM.validate_admission_at_commit_boundary = real_boundary


# --------------------------------------------------------------------------- #
# Owner authority fixture semantics (lease renewal / reconnect / enrollment)
# --------------------------------------------------------------------------- #
def test_r08_authority_lease_renewal_chain_follows_supersede(tmp_path, valid_jpeg):
    authority = SUP.default_authority()
    authority.renew_lease(
        "lease-1",
        ADM.LeaseRecord(
            lease_id="lease-2", job_id="job-1", capture_id="cap-1",
            active=True, revoked=False, expires_at="2026-12-14T12:45:00Z",
        ),
    )
    service, bs, rs, root = SUP.make_service(tmp_path, authority=authority)
    admission = SUP.make_admission()  # still lease-1
    result = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result.accepted is True, (result.reason_code, result.detail)
    # Now revoke the tail of the chain -> refused.
    authority.revoke_lease("lease-2")
    admission2 = SUP.make_admission(capture_id="cap-1")
    result2 = service.ingest(_env(admission2, valid_jpeg), valid_jpeg, admission=admission2)
    assert result2.accepted is False
    assert result2.reason_code == "AUTHORIZATION_REVOKED"


def test_r08_authority_enrollment_revocation_or_wrong_boot_refused(tmp_path, valid_jpeg):
    authority = SUP.default_authority()
    service, bs, rs, root = SUP.make_service(tmp_path, authority=authority)
    # Wrong boot id -> device not enrolled.
    bad_boot = SUP.make_admission(boot_id="cb9")
    result = service.ingest(_env(bad_boot, valid_jpeg), valid_jpeg, admission=bad_boot)
    assert result.accepted is False
    assert result.reason_code == "DEVICE_NOT_ENROLLED"
    # Revoked enrollment.
    authority.set_enrollment(ADM.DeviceEnrollment("cam-1", "cb1", 1, active=True, revoked=True))
    admission = SUP.make_admission()
    result2 = service.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result2.accepted is False
    assert result2.reason_code == "ENROLLMENT_REVOKED"


def test_r08_authority_capture_record_and_binding_checks(tmp_path, valid_jpeg):
    service_authority = SUP.default_authority()
    service, bs, rs, root = SUP.make_service(tmp_path, authority=service_authority)
    # Missing independent binding -> refused before authority verification.
    no_binding = SUP.make_admission(binding=None)
    result = service.ingest(_env(no_binding, valid_jpeg), valid_jpeg, admission=no_binding)
    assert result.accepted is False
    assert result.reason_code == "MISSING_CAPTURE_BINDING"
    # Binding scope mismatch.
    bad_scope_binding = SUP.make_admission(
        binding_scope=SUP.make_scope(tenant_id="tenant-b")
    )
    result2 = service.ingest(
        _env(bad_scope_binding, valid_jpeg), valid_jpeg, admission=bad_scope_binding
    )
    assert result2.accepted is False
    assert result2.reason_code == "BINDING_SCOPE_MISMATCH"
    # Unregistered authority id.
    bad_source = SUP.make_admission(authority_source="SOME-OTHER-AUTHORITY")
    result3 = service.ingest(_env(bad_source, valid_jpeg), valid_jpeg, admission=bad_source)
    assert result3.accepted is False
    assert result3.reason_code == "UNREGISTERED_AUTHORITY"
    # No authority at all.
    service_no_auth, *_ = SUP.make_service(tmp_path / "noauth", authority=None)
    admission = SUP.make_admission()
    result4 = service_no_auth.ingest(_env(admission, valid_jpeg), valid_jpeg, admission=admission)
    assert result4.accepted is False
    assert result4.reason_code == "NO_TRUSTED_AUTHORITY"
