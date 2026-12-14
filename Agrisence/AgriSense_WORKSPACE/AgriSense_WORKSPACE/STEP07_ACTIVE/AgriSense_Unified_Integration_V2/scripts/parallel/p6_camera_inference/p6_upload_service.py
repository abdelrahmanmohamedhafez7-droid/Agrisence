"""P6 CP02 — operational upload ingestion service (isolated reusable candidate).

TRUSTED-CODE BOUNDARY
---------------------
Operational acceptance is computed ONLY here. The service never consumes a
caller-supplied `Outcome`, predicate result, in-memory receipt record or any
client-supplied authorization claim. It executes, in order:

1. F01 strict envelope validation with an explicitly selected protocol version
   (frozen `iot/f01_contracts.py`, unchanged; `image_upload`, direction `up`).
2. Trusted capture admission (`p6_capture_admission.check_admission`): scope,
   device, capture, job, lease, expiry, versions, trusted UTC clock.
3. Independent operational raw-byte cap of 15,728,640 bytes, applied even when
   the F01 metadata came from protocol v1 (which has no metadata cap).
4. Real JPEG validation via the repository-approved decoder
   (`p6_jpeg_validator`, Pillow==13.0.0): magic/format, dimensions, pixel and
   minimum-side limits, full decode; declared length and SHA-256 must equal
   actual bytes.
5. Protected scoped byte storage of the exact original bytes
   (`p6_protected_storage.ProtectedByteStore`).
6. Durable receipt commit (`ReceiptStore.commit_or_get`) with idempotent and
   conflict semantics, then a post-commit consistency check that the stored
   bytes exist and match the committed receipt.
7. CP03 inference handoff record ONLY — no model runs, no label/confidence is
   produced, inference state is `NOT_STARTED`.

The service returns a `UploadResult`; it never returns a fabricated
`ACTUAL_BYTES_VALIDATED` from metadata, and never returns
`INFERENCE_JOB_COMPLETION`.

AUTHORIZATION BOUNDARY
----------------------
An authenticated metadata claim is not authorization to access another scope's
bytes. Scoped reads go through `read_scoped_bytes(scope, receipt)` which
re-verifies the receipt's stored scope tuple equals the requested scope and that
the stored bytes match the committed digest.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

from iot import f01_contracts as F01

from scripts.parallel.p6_camera_inference import p6_capture_admission as ADM
from scripts.parallel.p6_camera_inference import p6_jpeg_validator as JPEG
from scripts.parallel.p6_camera_inference import p6_protected_storage as STORE
from scripts.parallel.p6_camera_inference.p6_contract_seam import (
    EvidenceTier,
    OutcomeStatus,
    TrustedPrincipalContext,
)


@dataclass(frozen=True)
class UploadResult:
    accepted: bool
    reason_code: str
    detail: str = ""
    receipt: Optional[STORE.CommittedReceipt] = None
    stored: Optional[STORE.StoredObject] = None
    jpeg: Optional[JPEG.JpegInspection] = None
    inference_state: str = "NOT_STARTED"
    receipt_tier: Optional[str] = None
    idempotent: bool = False
    conflict_recorded: bool = False
    handoff: Optional[Dict[str, object]] = None


class P6UploadIngestionService:
    """Operational ingestion: real checks owned by trusted code (this class)."""

    def __init__(
        self,
        *,
        byte_store: STORE.ProtectedByteStore,
        receipt_store: STORE.ReceiptStore,
        clock: ADM.TrustedClock,
        before_receipt_commit: Optional[Callable[[], None]] = None,
        before_byte_store: Optional[Callable[[], None]] = None,
        before_response: Optional[Callable[[], None]] = None,
    ):
        self.byte_store = byte_store
        self.receipt_store = receipt_store
        self.clock = clock
        # Test-only failpoints for crash-consistency demonstrations. None in production.
        self._before_receipt_commit = before_receipt_commit
        self._before_byte_store = before_byte_store
        self._before_response = before_response

    # ------------------------------------------------------------------ #
    # Operational ingest
    # ------------------------------------------------------------------ #
    def ingest(
        self,
        raw_envelope: str | bytes,
        raw_bytes: bytes,
        *,
        admission: Optional[ADM.TrustedCaptureAdmission],
    ) -> UploadResult:
        # 1. F01 strict envelope, explicitly selected protocol version.
        if admission is None or not isinstance(admission, ADM.TrustedCaptureAdmission):
            return UploadResult(False, "NO_TRUSTED_ADMISSION_CONTEXT",
                                "owner capture admission context is required")
        selected = admission.protocol_version
        if selected not in ADM.SUPPORTED_PROTOCOLS:
            return UploadResult(False, "UNSUPPORTED_SELECTED_PROTOCOL",
                                f"selected protocol version {selected!r} unsupported")
        try:
            message = F01.validate_message(
                raw_envelope,
                expected_deployment=admission.context.deployment,
                expected_protocol_version=selected,
            )
        except F01.ContractRejected as exc:
            return UploadResult(False, "CONTRACT_REJECTED", str(exc))
        if message.kind != "image_upload" or not isinstance(message.body, F01.ImageUpload):
            return UploadResult(False, "WRONG_KIND", f"expected image_upload, got {message.kind!r}")
        body = message.body
        if body.media_type != JPEG.ALLOWED_MEDIA_TYPE:
            return UploadResult(False, "UNSUPPORTED_MEDIA",
                                f"media_type must be {JPEG.ALLOWED_MEDIA_TYPE!r}")

        # 2. Trusted capture admission (owner context + binding + lease + expiry).
        ok, code, detail = ADM.check_admission(admission, clock=self.clock, message=message)
        if not ok:
            return UploadResult(False, code, detail)

        # 3. Independent operational raw-byte cap (even when F01 selected v1).
        if not isinstance(raw_bytes, (bytes, bytearray)):
            return UploadResult(False, "NOT_BYTES", "raw payload must be bytes")
        if len(raw_bytes) > JPEG.OPERATIONAL_MAX_RAW_BYTES:
            return UploadResult(
                False, "RAW_BYTES_OVER_LIMIT",
                f"payload {len(raw_bytes)} bytes exceeds operational cap "
                f"{JPEG.OPERATIONAL_MAX_RAW_BYTES}",
            )

        # 4. Real JPEG validation via the approved decoder.
        jpeg = JPEG.inspect_jpeg_bytes(
            bytes(raw_bytes),
            expected_length=body.byte_length,
            expected_sha256=body.bytes_sha256,
        )
        if not jpeg.accepted:
            return UploadResult(False, jpeg.reason_code, jpeg.detail, jpeg=jpeg)

        # 5-pre. Scoped conflict pre-check: do not publish bytes for a capture
        # already committed with different content (race is still handled at commit).
        now_pre = self.clock.now().isoformat().replace("+00:00", "Z")
        existing = self.receipt_store.lookup(admission.scope, admission.capture_id)
        if existing is not None and (
            existing.bytes_sha256 != body.bytes_sha256
            or existing.byte_length != body.byte_length
            or existing.media_type != body.media_type
            or existing.job_id != admission.expected_job_id
        ):
            self.receipt_store.record_conflict(
                scope=admission.scope,
                capture_id=admission.capture_id,
                existing_sha256=existing.bytes_sha256,
                conflicting_sha256=body.bytes_sha256,
                conflicting_media_type=body.media_type,
                conflicting_byte_length=body.byte_length,
                conflicting_job_id=admission.expected_job_id,
                node_id=admission.context.node_id,
                recorded_time_utc=now_pre,
            )
            return UploadResult(
                False, "CAPTURE_CONFLICT",
                "same capture with conflicting content rejected; scoped audit recorded",
                jpeg=jpeg, conflict_recorded=True,
            )

        # 5. Protected byte storage (exact original bytes).
        if self._before_byte_store is not None:
            self._before_byte_store()
        try:
            stored = self.byte_store.put_bytes(admission.scope, raw_bytes)
        except STORE.StorageError as exc:
            return UploadResult(False, exc.code, exc.detail, jpeg=jpeg)

        # 6. Durable receipt commit (idempotent / conflict).
        now_iso = self.clock.now().isoformat().replace("+00:00", "Z")
        try:
            status, receipt = self.receipt_store.commit_or_get(
                scope=admission.scope,
                capture_id=admission.capture_id,
                job_id=admission.expected_job_id,
                lease_id=admission.lease.lease_id,
                node_id=admission.context.node_id,
                boot_id=admission.context.boot_id,
                binding_revision=admission.context.binding_revision,
                session_id=admission.context.session_id,
                protocol_version=admission.protocol_version,
                image_contract_version=admission.image_contract_version,
                media_type=body.media_type,
                byte_length=body.byte_length,
                bytes_sha256=body.bytes_sha256,
                storage_object_key=stored.object_key,
                receipt_time_utc=now_iso,
                before_commit=self._before_receipt_commit,
            )
        except STORE.StorageError as exc:
            return UploadResult(False, exc.code, exc.detail, jpeg=jpeg, stored=stored)

        if status == "CONFLICT":
            return UploadResult(
                False,
                "CAPTURE_CONFLICT",
                "same capture with conflicting content rejected; scoped audit recorded",
                jpeg=jpeg,
                stored=stored,
                conflict_recorded=True,
            )

        assert receipt is not None
        # 7. Post-commit consistency: stored bytes must match committed receipt.
        try:
            committed_bytes = self.byte_store.get_bytes(admission.scope, receipt.bytes_sha256)
        except STORE.StorageError as exc:
            return UploadResult(False, "COMMITTED_RECEIPT_STORED_BYTES_UNREADABLE", exc.detail,
                                receipt=receipt, jpeg=jpeg, stored=stored)
        import hashlib as _hashlib
        if _hashlib.sha256(committed_bytes).hexdigest() != receipt.bytes_sha256:
            return UploadResult(False, "COMMITTED_RECEIPT_STORED_BYTES_INCONSISTENT", "",
                                receipt=receipt, jpeg=jpeg, stored=stored)
        if receipt.status != "durable":
            return UploadResult(False, "COMMITTED_RECEIPT_NOT_DURABLE", "",
                                receipt=receipt, jpeg=jpeg, stored=stored)

        if self._before_response is not None:
            self._before_response()  # can simulate lost response AFTER durable commit

        handoff = self._cp03_handoff(receipt)
        return UploadResult(
            True,
            "OK",
            "durable upload receipt established",
            receipt=receipt,
            stored=stored,
            jpeg=jpeg,
            inference_state="NOT_STARTED",
            receipt_tier=EvidenceTier.DURABLE_UPLOAD_RECEIPT.value,
            idempotent=(status == "IDEMPOTENT"),
            handoff=handoff,
        )

    # ------------------------------------------------------------------ #
    # Scoped read (authorization: requested scope must equal stored scope)
    # ------------------------------------------------------------------ #
    def read_scoped_bytes(self, requested_scope, receipt: STORE.CommittedReceipt) -> bytes:
        """Authorized scoped read. Cross-scope requests are refused."""
        tenant, farm, plot, crop = STORE._scope_components(requested_scope)
        if receipt.scope != (tenant, farm, plot, crop):
            raise STORE.StorageError(
                "CROSS_SCOPE_READ_REFUSED",
                "requested scope does not own this receipt's stored bytes",
            )
        return self.byte_store.get_bytes(requested_scope, receipt.bytes_sha256)

    # ------------------------------------------------------------------ #
    # CP03 handoff seam (no inference is run here)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _cp03_handoff(receipt: STORE.CommittedReceipt) -> Dict[str, object]:
        return {
            "handoff_version": "p6-cp03-handoff/1.0",
            "classification": "PROPOSED_NOT_EXECUTED",
            "capture_id": receipt.capture_id,
            "receipt_id": receipt.receipt_id,
            "protected_object_key": receipt.storage_object_key,
            "bytes_sha256": receipt.bytes_sha256,
            "byte_length": receipt.byte_length,
            "media_type": receipt.media_type,
            "scope": {
                "tenant_id": receipt.scope[0],
                "farm_id": receipt.scope[1],
                "plot_id": receipt.scope[2],
                "crop": receipt.scope[3],
            },
            "expected_model_version": ADM.REGISTRY_ACTIVE_VERSIONS.get(receipt.scope[3]),
            "job_id": receipt.job_id,
            "lease_id": receipt.lease_id,
            "image_contract_version": receipt.image_contract_version,
            "protocol_version": receipt.protocol_version,
            "inference_state": "NOT_STARTED",
            "requires_worker_revalidation": [
                "persisted capture identity",
                "durable receipt identity",
                "protected object provenance and digest",
                "approved model/runtime qualification (CP03)",
            ],
        }
