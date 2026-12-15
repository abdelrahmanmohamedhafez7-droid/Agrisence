"""P6 CP02-CORRECTIVE — operational upload ingestion service (isolated candidate).

TRUSTED-CODE BOUNDARY
---------------------
Operational acceptance is computed ONLY here. The service never consumes a
caller-supplied `Outcome`, predicate result, in-memory receipt record or any
client-supplied authorization claim. It executes, in order:

1. F01 strict envelope validation with an explicitly selected protocol version
   (frozen `iot/f01_contracts.py`, unchanged; `image_upload`, direction `up`).
2. Trusted capture admission (`p6_capture_admission.check_admission`) against an
   OWNER authority fixture (`OwnerCaptureAuthorityFixture`): scope, device
   enrollment, capture record, lease chain, expiry, versions, trusted UTC
   clock, independent capture binding. No authority -> fail closed.
3. Independent operational raw-byte cap of 15,728,640 bytes, applied even when
   the F01 metadata came from protocol v1 (which has no metadata cap).
4. Real JPEG validation via the repository-approved decoder
   (`p6_jpeg_validator`, Pillow==13.0.0): approved-decoder gate, magic/format,
   dimensions, pixel and minimum-side limits, full strict decode with no
   warnings, strict native warning probe; declared length and SHA-256 must
   equal actual bytes.
5. Protected scoped byte storage of the exact original bytes
   (`p6_protected_storage.ProtectedByteStore`).
6. Durable receipt commit (`ReceiptStore.commit_or_get`) with ONE identity
   policy (`RECEIPT_IDENTITY_FIELDS`), a pre-publication conflict pre-check
   using that same policy, and a final admission revalidation INSIDE the
   `BEGIN IMMEDIATE` transaction (`precommit_check`, P6-R08) so authority that
   expired/revoked/changed between admission and commit refuses the receipt.
7. Post-commit consistency: stored bytes exist and match the committed receipt.
8. CP03 inference handoff record ONLY — no model runs, no label/confidence is
   produced, inference state is `NOT_STARTED`.

The service returns a `UploadResult`; it never returns a fabricated
`ACTUAL_BYTES_VALIDATED` from metadata, and never returns
`INFERENCE_JOB_COMPLETION`.

AUTHORIZATION BOUNDARY (P6-R08 correction)
-------------------------------------------
An authenticated metadata claim is not authorization to access another scope's
bytes, and a caller-supplied `CommittedReceipt` / scope / scope tuple is NOT
authorization either. `read_scoped_bytes()` takes a bounded untrusted reference
(`receipt_id` or `capture_id`) plus the owner admission context; the scope is
derived from the owner authority's capture record (never from the caller), the
receipt is loaded from the trusted `ReceiptStore`, its durable status, scope,
job, object key and length are verified against the authority-derived scope and
the stored bytes are digest-verified before any bytes are returned. A forged
receipt object cannot be supplied (there is no receipt parameter) and a forged
or tampered store row fails correspondence/digest checks.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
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

#: Bounded untrusted reference grammar (capture ids and receipt ids).
_READ_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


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
    conflict_field: str = ""
    handoff: Optional[Dict[str, object]] = None


class P6UploadIngestionService:
    """Operational ingestion: real checks owned by trusted code (this class)."""

    def __init__(
        self,
        *,
        byte_store: STORE.ProtectedByteStore,
        receipt_store: STORE.ReceiptStore,
        clock,
        authority: Optional[ADM.OwnerCaptureAuthorityFixture] = None,
        inference_authority: Optional[ADM.OwnerInferenceGrantAuthorityFixture] = None,
        before_receipt_commit: Optional[Callable[[], None]] = None,
        after_receipt_insert: Optional[Callable[[], None]] = None,
        before_byte_store: Optional[Callable[[], None]] = None,
        before_response: Optional[Callable[[], None]] = None,
    ):
        self.byte_store = byte_store
        self.receipt_store = receipt_store
        # Any trusted clock exposing `.now() -> datetime` (TrustedClock,
        # ManualClock, SystemUTCClock). No wall clock is read in this module.
        self.clock = clock
        # Owner authority fixture (lane-local; fixture, not deployed authority).
        self.authority = authority
        # P6-R15 (Directive 06): optional owner inference-grant authority bound
        # to this service. When configured, `read_bytes_for_inference` uses
        # ONLY this authority; a caller-supplied different authority is refused
        # (`INFERENCE_AUTHORITY_OVERRIDE_REFUSED`). When unconfigured, the
        # explicit `grant_authority` argument remains this internal seam's
        # owner trust anchor; an explicit `grant_id` is still mandatory and
        # worker-facing APIs always bind the configured authority.
        self.inference_authority = inference_authority
        # Test-only failpoints for crash-consistency demonstrations. None in production.
        self._before_receipt_commit = before_receipt_commit
        self._after_receipt_insert = after_receipt_insert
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
        authority: Optional[ADM.OwnerCaptureAuthorityFixture] = None,
    ) -> UploadResult:
        eff_authority = authority if authority is not None else self.authority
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

        # 2. Trusted capture admission (owner context + authority + lease + expiry).
        ok, code, detail = ADM.check_admission(
            admission, clock=self.clock, message=message, authority=eff_authority
        )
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

        # 4. Real JPEG validation via the approved decoder (strict, P6-R07).
        jpeg = JPEG.inspect_jpeg_bytes(
            bytes(raw_bytes),
            expected_length=body.byte_length,
            expected_sha256=body.bytes_sha256,
        )
        if not jpeg.accepted:
            return UploadResult(False, jpeg.reason_code, jpeg.detail, jpeg=jpeg)

        # 5-pre. Conflict pre-check using THE SAME identity policy as the
        # transaction (P6-R05): do not publish bytes for a capture already
        # committed with a different identity (race is still handled at commit).
        request_identity = STORE.request_identity(
            scope=admission.scope,
            capture_id=admission.capture_id,
            job_id=admission.expected_job_id,
            node_id=admission.context.node_id,
            boot_id=admission.context.boot_id,
            binding_revision=admission.context.binding_revision,
            protocol_version=admission.protocol_version,
            image_contract_version=admission.image_contract_version,
            media_type=body.media_type,
            byte_length=body.byte_length,
            bytes_sha256=body.bytes_sha256,
            storage_object_key=STORE.ProtectedByteStore.object_key_for(
                admission.scope, body.bytes_sha256
            ),
        )
        now_pre = self.clock.now().isoformat().replace("+00:00", "Z")
        existing = self.receipt_store.lookup(admission.scope, admission.capture_id)
        if existing is not None:
            same, mismatch_field = STORE.identities_match(
                STORE.receipt_identity_of(existing), request_identity
            )
            if not same:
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
                    mismatch_field=mismatch_field,
                )
                return UploadResult(
                    False, "CAPTURE_CONFLICT",
                    "same capture with conflicting receipt identity rejected; "
                    f"mismatched field {mismatch_field!r}; scoped audit recorded",
                    jpeg=jpeg, conflict_recorded=True, conflict_field=mismatch_field,
                )

        # 5. Protected byte storage (exact original bytes).
        if self._before_byte_store is not None:
            self._before_byte_store()
        try:
            stored = self.byte_store.put_bytes(admission.scope, raw_bytes)
        except STORE.StorageError as exc:
            return UploadResult(False, exc.code, exc.detail, jpeg=jpeg)

        # 6. Durable receipt commit with final admission revalidation INSIDE
        # the transaction (P6-R08).
        def precommit_check():
            ok_c, code_c, detail_c = ADM.validate_admission_at_commit_boundary(
                admission, clock=self.clock, authority=eff_authority
            )
            if not ok_c:
                return (code_c, detail_c)
            return None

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
                after_insert=self._after_receipt_insert,
                precommit_check=precommit_check,
            )
        except STORE.ReceiptPrecommitRefused as exc:
            return UploadResult(
                False, exc.code, f"commit-boundary admission revalidation refused: {exc.detail}",
                jpeg=jpeg, stored=stored,
            )
        except STORE.StorageError as exc:
            return UploadResult(False, exc.code, exc.detail, jpeg=jpeg, stored=stored)

        if status == "CONFLICT":
            # The transaction recorded a scoped audit row naming the first
            # mismatched identity field under the shared policy (P6-R05).
            conflict_rows = self.receipt_store.list_conflicts(
                admission.scope, admission.capture_id
            )
            conflict_field = conflict_rows[-1]["mismatch_field"] if conflict_rows else ""
            return UploadResult(
                False,
                "CAPTURE_CONFLICT",
                "same capture with conflicting receipt identity rejected at commit; "
                f"mismatched field {conflict_field!r}; scoped audit recorded",
                jpeg=jpeg,
                stored=stored,
                conflict_recorded=True,
                conflict_field=str(conflict_field),
            )

        assert receipt is not None
        # 6b. Retry-result verification: an IDEMPOTENT result is only returned
        # if the stored receipt's identity equals THIS request under the shared
        # policy (P6-R05); any divergence is fail-closed.
        same_retry, retry_field = STORE.identities_match(
            STORE.receipt_identity_of(receipt), request_identity
        )
        if not same_retry:
            return UploadResult(
                False, "RECEIPT_IDENTITY_MISMATCH",
                f"stored receipt identity differs from request at field {retry_field!r}",
                receipt=receipt, jpeg=jpeg, stored=stored,
            )

        # 7. Post-commit consistency: stored bytes must match committed receipt.
        try:
            committed_bytes = self.byte_store.get_bytes(admission.scope, receipt.bytes_sha256)
        except STORE.StorageError as exc:
            return UploadResult(False, "COMMITTED_RECEIPT_STORED_BYTES_UNREADABLE", exc.detail,
                                receipt=receipt, jpeg=jpeg, stored=stored)
        if hashlib.sha256(committed_bytes).hexdigest() != receipt.bytes_sha256:
            return UploadResult(False, "COMMITTED_RECEIPT_STORED_BYTES_INCONSISTENT", "",
                                receipt=receipt, jpeg=jpeg, stored=stored)
        if len(committed_bytes) != receipt.byte_length:
            return UploadResult(False, "COMMITTED_RECEIPT_STORED_BYTES_INCONSISTENT",
                                "stored byte length differs from receipt", receipt=receipt,
                                jpeg=jpeg, stored=stored)
        if receipt.status != "durable":
            return UploadResult(False, "COMMITTED_RECEIPT_NOT_DURABLE", "",
                                receipt=receipt, jpeg=jpeg, stored=stored)

        if self._before_response is not None:
            self._before_response()  # can simulate lost response AFTER durable commit

        handoff = self._cp03_handoff(receipt, eff_authority)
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
    # Authorized scoped read (P6-R08: authority-derived scope ONLY)
    # ------------------------------------------------------------------ #
    def read_scoped_bytes(
        self,
        *,
        admission: Optional[ADM.TrustedCaptureAdmission],
        receipt_id: Optional[str] = None,
        capture_id: Optional[str] = None,
        authority: Optional[ADM.OwnerCaptureAuthorityFixture] = None,
    ) -> bytes:
        """Serve stored bytes for the authority-derived scope of an authorized read.

        The caller supplies ONLY untrusted bounded references (`receipt_id` or
        `capture_id`) and the owner admission context; it never supplies a scope
        or a receipt object. Steps:
        1. validate refs are bounded identifiers;
        2. authorize against owner authority records (scope comes from the
           authority's capture record, never from the caller);
        3. load the receipt from the trusted ReceiptStore by ref;
        4. verify durable status, scope/job/capture correspondence with the
           authority-derived values, object key == key(scope, sha), and the
           stored bytes digest/length;
        5. return bytes only after all of the above.
        """
        eff_authority = authority if authority is not None else self.authority
        if receipt_id is None and capture_id is None:
            raise STORE.StorageError(
                "INVALID_READ_REF", "a bounded receipt_id or capture_id reference is required"
            )
        if receipt_id is not None and (
            not isinstance(receipt_id, str) or not _READ_REF.fullmatch(receipt_id)
        ):
            raise STORE.StorageError("INVALID_READ_REF", "receipt_id must be a bounded identifier")
        if capture_id is not None and (
            not isinstance(capture_id, str) or not _READ_REF.fullmatch(capture_id)
        ):
            raise STORE.StorageError("INVALID_READ_REF", "capture_id must be a bounded identifier")

        ok, code, detail, authorized = ADM.check_read_authorization(
            admission, clock=self.clock, authority=eff_authority
        )
        if not ok or authorized is None:
            raise STORE.StorageError("READ_NOT_AUTHORIZED", f"{code}: {detail}")
        if capture_id is not None and capture_id != authorized.capture_id:
            raise STORE.StorageError(
                "READ_REF_MISMATCH",
                "requested capture_id is not the capture authorized for this admission",
            )

        if receipt_id is not None:
            receipt = self.receipt_store.lookup_by_receipt_id(receipt_id)
        else:
            receipt = self.receipt_store.lookup(authorized.scope, authorized.capture_id)
        if receipt is None:
            raise STORE.StorageError("RECEIPT_NOT_FOUND", "no durable receipt for the reference")

        # Immutable correspondence with the owner-authorized identity.
        if receipt.status != "durable":
            raise STORE.StorageError("RECEIPT_NOT_DURABLE", "receipt is not durable")
        if receipt.capture_id != authorized.capture_id:
            raise STORE.StorageError(
                "RECEIPT_AUTHORITY_MISMATCH", "receipt capture differs from authorized capture"
            )
        if tuple(receipt.scope) != authorized.scope.as_tuple():
            raise STORE.StorageError(
                "RECEIPT_AUTHORITY_MISMATCH", "receipt scope differs from authorized scope"
            )
        if receipt.job_id != authorized.job_id:
            raise STORE.StorageError(
                "RECEIPT_AUTHORITY_MISMATCH", "receipt job differs from authorized job"
            )
        expected_key = STORE.ProtectedByteStore.object_key_for(
            authorized.scope, receipt.bytes_sha256
        )
        if receipt.storage_object_key != expected_key:
            raise STORE.StorageError(
                "RECEIPT_OBJECT_KEY_MISMATCH",
                "receipt object key does not correspond to its scope+digest",
            )
        data = self.byte_store.get_bytes(authorized.scope, receipt.bytes_sha256)
        if len(data) != receipt.byte_length:
            raise STORE.StorageError(
                "RECEIPT_LENGTH_MISMATCH",
                f"stored bytes length {len(data)} != receipt byte_length {receipt.byte_length}",
            )
        return data

    # ------------------------------------------------------------------ #
    # CP03 worker-specific byte seam (P6-R11, Directive 05)
    # ------------------------------------------------------------------ #
    def read_bytes_for_inference(
        self,
        *,
        grant_authority: Optional[ADM.OwnerInferenceGrantAuthorityFixture] = None,
        grant_id: Optional[str] = None,
        receipt_id: str,
        inference_job_id: str,
        authorized_operation: str = ADM.GRANT_OPERATION_INFER,
        model_version: Optional[str] = None,
    ) -> bytes:
        """Serve stored bytes under an INDEPENDENT INFERENCE GRANT (P6-R11).

        Deliberately separate from `read_scoped_bytes()` (upload authority):

        * authorization comes ONLY from the owner-controlled inference grant
          authority (`OwnerInferenceGrantAuthorityFixture`, lane-local G02
          proposal) and the trusted clock; the upload lease / capture
          authorization lifetime is NOT consulted, so a committed durable
          receipt stays inferable after the upload operation ended;
        * the caller supplies bounded untrusted references only (`receipt_id`,
          deterministic `inference_job_id`, explicit `grant_id`); the scope
          comes from the OWNER's grant record, never from the caller and never
          from a handoff. A job id never triggers ambient grant discovery;
        * the receipt row is loaded from the trusted `ReceiptStore` and every
          immutable binding field (scope, capture id, capture job id, receipt
          id, canonical object key, crop, model version, job id) must equal the
          owner grant record;
        * the stored bytes are read for the owner-authorized scope and verified
          against the receipt digest/length before any byte is returned.

        Raises `STORE.StorageError` with a specific code; never returns bytes
        on any failure.
        """
        if not isinstance(receipt_id, str) or not _READ_REF.fullmatch(receipt_id):
            raise STORE.StorageError("INVALID_READ_REF", "receipt_id must be a bounded identifier")
        if not isinstance(inference_job_id, str) or not inference_job_id:
            raise STORE.StorageError("INVALID_READ_REF", "inference_job_id required")
        configured_authority = self.inference_authority
        if configured_authority is not None:
            if grant_authority is not None and not isinstance(
                grant_authority, ADM.OwnerInferenceGrantAuthorityFixture
            ):
                raise STORE.StorageError(
                    "NO_TRUSTED_INFERENCE_AUTHORITY",
                    "owner inference grant authority fixture required",
                )
            if grant_authority is not None and grant_authority is not configured_authority:
                raise STORE.StorageError(
                    "INFERENCE_AUTHORITY_OVERRIDE_REFUSED",
                    "a caller-supplied inference authority cannot override the service's "
                    "configured owner authority",
                )
            grant_authority = configured_authority
        if grant_authority is None or not isinstance(
            grant_authority, ADM.OwnerInferenceGrantAuthorityFixture
        ):
            raise STORE.StorageError(
                "NO_TRUSTED_INFERENCE_AUTHORITY",
                "owner inference grant authority fixture required",
            )
        # A job id is not a permission to discover an ambient grant. The
        # owner/caller must pass the exact grant reference explicitly. An
        # unconfigured service may still accept an explicit owner authority
        # object as this internal seam's trust anchor (R11); the grant id is
        # independently mandatory.
        if not isinstance(grant_id, str) or not grant_id:
            raise STORE.StorageError(
                "INFERENCE_GRANT_MISSING",
                "an explicit owner inference grant_id is required",
            )
        effective_grant_id = grant_id
        receipt = self.receipt_store.lookup_by_receipt_id(receipt_id)
        if receipt is None:
            raise STORE.StorageError("RECEIPT_NOT_FOUND", "no durable receipt for the reference")
        if receipt.status != "durable":
            raise STORE.StorageError("RECEIPT_NOT_DURABLE", "receipt is not durable")
        ok, code, detail, scope = ADM.check_read_authorization_inference(
            grant_authority,
            grant_id=effective_grant_id,
            inference_job_id=inference_job_id,
            receipt=receipt,
            clock=self.clock,
            authorized_operation=authorized_operation,
            model_version=model_version,
        )
        if not ok or scope is None:
            raise STORE.StorageError(code, detail)
        expected_key = STORE.ProtectedByteStore.object_key_for(scope, receipt.bytes_sha256)
        if receipt.storage_object_key != expected_key:
            raise STORE.StorageError(
                "RECEIPT_OBJECT_KEY_MISMATCH",
                "receipt object key does not correspond to its scope+digest",
            )
        data = self.byte_store.get_bytes(scope, receipt.bytes_sha256)
        if len(data) != receipt.byte_length:
            raise STORE.StorageError(
                "RECEIPT_LENGTH_MISMATCH",
                f"stored bytes length {len(data)} != receipt byte_length {receipt.byte_length}",
            )
        return data

    # ------------------------------------------------------------------ #
    # CP03 handoff seam (no inference is run here)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _cp03_handoff(
        receipt: STORE.CommittedReceipt,
        authority: Optional[ADM.OwnerCaptureAuthorityFixture] = None,
    ) -> Dict[str, object]:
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
            "node_id": receipt.node_id,
            "boot_id": receipt.boot_id,
            "binding_revision": receipt.binding_revision,
            "protocol_version": receipt.protocol_version,
            "image_contract_version": receipt.image_contract_version,
            "receipt_identity_policy": STORE.RECEIPT_IDENTITY_POLICY_VERSION,
            "receipt_identity_fields": list(STORE.RECEIPT_IDENTITY_FIELDS),
            "receipt_status": receipt.status,
            "authority_id": getattr(authority, "authority_id", None),
            "inference_state": "NOT_STARTED",
            "requires_worker_revalidation": [
                "persisted capture identity",
                "durable receipt identity",
                "protected object provenance and digest",
                "owner authority scope correspondence",
                "approved model/runtime qualification (CP03)",
            ],
        }
