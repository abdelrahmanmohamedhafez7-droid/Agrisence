"""P6 CP01-CORRECTIVE — authoritative F01 contract seam (metadata/correlation claim tier only).

WHAT THIS MODULE IS
-------------------
A lane-local *seam* over the frozen F01 contract (`iot/f01_contracts.py`, blob
`33b3d6330de56f6df14e97790a25e30c21a0f45f`). It reuses the accepted validator
and correlation primitives directly and does not widen, narrow or re-implement
the frozen F01 grammar.

CORRECTIVE CHANGES (Directive 02, independent Central findings P6-R02/R03/R04)
-----------------------------------------------------------------------------
* **P6-R02 (false actual-decode evidence):** the CP01 `validate_image_upload_bytes`
  accepted a caller-supplied predicate and emitted `ACTUAL_BYTES_VALIDATED`; a
  caller could fabricate `ByteInspection(accepted=True, actual_decode_observed=True)`
  without any JPEG decoder running. That operational tier is now produced ONLY by
  the operational ingestion service after it runs the repository-approved real
  decoder (`p6_jpeg_validator.py`, Pillow==13.0.0). The unit-control helper here
  is renamed `synthetic_inspect_upload_bytes` and can only ever emit
  `SYNTHETIC_BYTE_INSPECTION_ONLY`, never an operational tier, even if the
  predicate claims a decode occurred.
* **P6-R03 (false durable receipt evidence):** the CP01
  `validate_receipt_against_upload` accepted an in-memory `DurableReceiptRecord`
  as proof of durability and ignored `record.status`. An in-memory record is
  never durable proof; `validate_in_memory_receipt_record` now always refuses
  (with an explicit reason), and only the operational service's committed
  storage transaction can emit `DURABLE_UPLOAD_RECEIPT`. Non-durable record
  status is rejected with its own reason code.
* **P6-R04 (capture authority enforcement):** trusted context / capture binding
  enforcement (scope, device, capture, job, lease, expiry, versions, trusted
  clock) lives in `p6_capture_admission.py` and is required by the operational
  ingestion service. This seam keeps only the claim-vs-trusted-context
  comparison and delegates binding semantics to that module.

TRUSTED-CODE BOUNDARY
---------------------
Python objects are not a cryptographic security boundary. Operational
acceptance is computed only inside `p6_upload_service.P6UploadIngestionService`,
which executes its own envelope validation, admission checks, raw-byte cap,
real decoder, protected storage and durable receipt transaction. No caller
`Outcome`, predicate, in-memory record or metadata claim is accepted as an input
that could bypass those checks.

EVIDENCE TIERS
--------------
1. `SCHEMA_AND_METADATA_VALID`        — F01 accepted the structural envelope only.
2. `AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM` — wrapper fields match owner-supplied
   trusted context. Not a certificate/live-session proof, not authorization.
3. `SYNTHETIC_BYTE_INSPECTION_ONLY`   — unit-control only; never operational.
4. `ACTUAL_BYTES_VALIDATED`           — produced only by the operational service
   after the approved real decoder fully decoded the exact bytes.
5. `DURABLE_UPLOAD_RECEIPT`           — produced only by the operational service
   after a committed, verified storage transaction.
6. `INFERENCE_JOB_COMPLETION`         — never produced in CP01/CP02.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Protocol

from iot import f01_contracts as F01

# Re-export the lane-local binding types (owner: p6_capture_admission.py).
from scripts.parallel.p6_camera_inference.p6_capture_admission import (  # noqa: F401
    CaptureBinding,
    ResourceScope,
    TrustedPrincipalContext,
)


class EvidenceTier(str, Enum):
    """What a successfully validated claim does and does not establish."""

    SCHEMA_AND_METADATA_VALID = "SCHEMA_AND_METADATA_VALID"
    AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM = "AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM"
    #: Unit-control only. Explicitly NOT operational acceptance.
    SYNTHETIC_BYTE_INSPECTION_ONLY = "SYNTHETIC_BYTE_INSPECTION_ONLY"
    #: Operational producer only: p6_upload_service via the approved real decoder.
    ACTUAL_BYTES_VALIDATED = "ACTUAL_BYTES_VALIDATED"
    #: Operational producer only: p6_upload_service committed storage transaction.
    DURABLE_UPLOAD_RECEIPT = "DURABLE_UPLOAD_RECEIPT"
    #: Reserved name; never produced by this lane in CP01/CP02.
    INFERENCE_JOB_COMPLETION = "INFERENCE_JOB_COMPLETION"


class OutcomeStatus(str, Enum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


@dataclass(frozen=True)
class Outcome:
    status: OutcomeStatus
    tier: Optional[EvidenceTier]
    reason_code: str
    detail: str = ""
    message: Optional[F01.ValidatedMessage] = None


def _reject(code: str, detail: str, tier: Optional[EvidenceTier] = None) -> Outcome:
    return Outcome(OutcomeStatus.REJECTED, tier, code, detail)


def _accept(tier: EvidenceTier, message: Optional[F01.ValidatedMessage], reason: str = "OK") -> Outcome:
    return Outcome(OutcomeStatus.ACCEPTED, tier, reason, "", message)


# --------------------------------------------------------------------------- #
# 1. Schema/metadata validation only
# --------------------------------------------------------------------------- #
def validate_envelope(
    raw: str | bytes,
    *,
    expected_deployment: F01.Deployment,
    expected_protocol_version: str,
) -> Outcome:
    """Validate one F01 envelope at schema/metadata tier only."""
    try:
        if expected_protocol_version not in (
            F01.PROTOCOL_VERSION,
            F01.PROTOCOL_VERSION_V2,
            F01.PROTOCOL_VERSION_V3,
        ):
            return _reject(
                "UNSUPPORTED_SELECTED_PROTOCOL",
                f"selected version {expected_protocol_version!r} is not supported",
            )
        validated = F01.validate_message(
            raw,
            expected_deployment=expected_deployment,
            expected_protocol_version=expected_protocol_version,
        )
        return _accept(EvidenceTier.SCHEMA_AND_METADATA_VALID, validated)
    except F01.ContractRejected as exc:
        return _reject("CONTRACT_REJECTED", str(exc))


# --------------------------------------------------------------------------- #
# 2. Trusted-context claim comparison (never proof of authentication)
# --------------------------------------------------------------------------- #
def _validate_kind_against_context(
    raw: str | bytes,
    *,
    context: TrustedPrincipalContext,
    expected_protocol_version: str,
    kind: str,
    body_type: type,
) -> Outcome:
    outcome = validate_envelope(
        raw,
        expected_deployment=context.deployment,
        expected_protocol_version=expected_protocol_version,
    )
    if outcome.status is OutcomeStatus.REJECTED:
        return outcome
    message = outcome.message
    if message is None:  # pragma: no cover - defensive
        return _reject("INTERNAL_NO_MESSAGE", "validator returned no message")
    if message.kind != kind or not isinstance(message.body, body_type):
        return _reject("WRONG_KIND", f"expected {kind}, got {message.kind!r}")
    ok, code, detail = _matches_context(message, context)
    if not ok:
        return _reject(code, detail)
    return _accept(EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM, message)


def validate_capture_request_against_context(
    raw: str | bytes, *, context: TrustedPrincipalContext, expected_protocol_version: str
) -> Outcome:
    return _validate_kind_against_context(
        raw, context=context, expected_protocol_version=expected_protocol_version,
        kind="capture_request", body_type=F01.CaptureRequest,
    )


def validate_capture_status_against_context(
    raw: str | bytes, *, context: TrustedPrincipalContext, expected_protocol_version: str
) -> Outcome:
    return _validate_kind_against_context(
        raw, context=context, expected_protocol_version=expected_protocol_version,
        kind="capture_status", body_type=F01.CaptureStatus,
    )


def validate_image_upload_against_context(
    raw: str | bytes, *, context: TrustedPrincipalContext, expected_protocol_version: str
) -> Outcome:
    """Validate an `image_upload` claim against trusted context. Authorizes no bytes."""
    return _validate_kind_against_context(
        raw, context=context, expected_protocol_version=expected_protocol_version,
        kind="image_upload", body_type=F01.ImageUpload,
    )


def validate_image_receipt_against_context(
    raw: str | bytes, *, context: TrustedPrincipalContext, expected_protocol_version: str
) -> Outcome:
    return _validate_kind_against_context(
        raw, context=context, expected_protocol_version=expected_protocol_version,
        kind="image_receipt", body_type=F01.ImageReceipt,
    )


def _matches_context(
    message: F01.ValidatedMessage,
    context: TrustedPrincipalContext,
) -> tuple[bool, str, str]:
    if message.deployment != context.deployment:
        return False, "DEPLOYMENT_MISMATCH", "message deployment != trusted deployment"
    if message.node_id != context.node_id:
        return False, "NODE_MISMATCH", "message node_id != trusted node_id"
    if message.boot_id != context.boot_id:
        return False, "BOOT_MISMATCH", "message boot_id != trusted boot_id"
    if message.binding_revision != context.binding_revision:
        return False, "BINDING_MISMATCH", "message binding_revision != trusted binding_revision"
    if message.session_id != context.session_id:
        return False, "SESSION_MISMATCH", "message session_id != trusted session_id"
    if context.capture_id is not None:
        if getattr(message.body, "capture_id", None) != context.capture_id:
            return False, "CAPTURE_MISMATCH", "message body capture_id != trusted capture_id"
    return True, "OK", ""


# --------------------------------------------------------------------------- #
# 3. Correlation of two already-validated claims (never proves bytes)
# --------------------------------------------------------------------------- #
def correlate_capture_and_status(request: Outcome, status: Outcome) -> Outcome:
    return _correlate(request, status, F01.correlate_capture_claims, "CAPTURE_CORRELATION_REJECTED")


def correlate_capture_and_upload(request: Outcome, upload: Outcome) -> Outcome:
    return _correlate(request, upload, F01.correlate_capture_claims, "CAPTURE_CORRELATION_REJECTED")


def correlate_image_upload_and_receipt(upload: Outcome, receipt: Outcome) -> Outcome:
    return _correlate(upload, receipt, F01.correlate_image_claims, "IMAGE_CORRELATION_REJECTED")


def _correlate(left: Outcome, right: Outcome, fn, rejected_code: str) -> Outcome:
    if left.status is not OutcomeStatus.ACCEPTED or right.status is not OutcomeStatus.ACCEPTED:
        return _reject("UNVALIDATED_INPUT", "both inputs must be validated outcomes")
    if left.message is None or right.message is None:
        return _reject("INTERNAL_NO_MESSAGE", "validated outcome has no message")
    try:
        fn(left.message, right.message)
    except F01.ContractRejected as exc:
        return _reject(rejected_code, str(exc))
    tier = _min_tier(left.tier, right.tier)
    return _accept(tier, None)


_TIER_ORDER = (
    EvidenceTier.SCHEMA_AND_METADATA_VALID,
    EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM,
    EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY,
    EvidenceTier.ACTUAL_BYTES_VALIDATED,
    EvidenceTier.DURABLE_UPLOAD_RECEIPT,
    EvidenceTier.INFERENCE_JOB_COMPLETION,
)


def _min_tier(a: Optional[EvidenceTier], b: Optional[EvidenceTier]) -> Optional[EvidenceTier]:
    if a is None or b is None:
        return None
    return _TIER_ORDER[min(_TIER_ORDER.index(a), _TIER_ORDER.index(b))]


# --------------------------------------------------------------------------- #
# 4. SYNTHETIC-ONLY byte inspection (unit controls; never operational)
# --------------------------------------------------------------------------- #
class SyntheticBytePredicate(Protocol):
    """Test-only predicate used to exercise unit-control gates.

    Its `actual_decode_observed` flag is INFORMATIONAL ONLY. It can never
    escalate the outcome to an operational tier.
    """

    def __call__(
        self, raw: bytes, *, expected_length: int, expected_sha256: str
    ) -> "ByteInspection":
        ...


@dataclass(frozen=True)
class ByteInspection:
    accepted: bool
    reason_code: str = "OK"
    detail: str = ""
    #: Informational for unit controls only. Never operational evidence.
    actual_decode_observed: bool = False


def synthetic_inspect_upload_bytes(
    upload: Outcome,
    raw_bytes: bytes,
    predicate: SyntheticBytePredicate,
) -> Outcome:
    """SYNTHETIC unit-control gate check. NEVER operational acceptance.

    Mirrors the length/digest gate shapes for unit tests but always returns
    tier `SYNTHETIC_BYTE_INSPECTION_ONLY`, even when the predicate claims
    `actual_decode_observed=True`. The operational ingestion service does not
    consume this function or its outcomes: it runs its own real decoder.
    """
    if upload.status is not OutcomeStatus.ACCEPTED or upload.message is None:
        return _reject("UNVALIDATED_INPUT", "upload must be a validated outcome")
    body = upload.message.body
    if not isinstance(body, F01.ImageUpload):
        return _reject("WRONG_KIND", "message body is not ImageUpload")
    if body.media_type != "image/jpeg":
        return _reject("UNSUPPORTED_MEDIA", f"unsupported media_type {body.media_type!r}")
    if len(raw_bytes) != body.byte_length:
        return _reject(
            "LENGTH_MISMATCH", f"actual length {len(raw_bytes)} != claimed {body.byte_length}"
        )
    digest = hashlib.sha256(raw_bytes).hexdigest()
    if digest != body.bytes_sha256:
        return _reject(
            "DIGEST_MISMATCH", f"actual sha256 {digest} != claimed {body.bytes_sha256}"
        )
    try:
        report = predicate(
            raw_bytes, expected_length=body.byte_length, expected_sha256=body.bytes_sha256
        )
    except Exception as exc:  # fail closed
        return _reject("BYTE_PREDICATE_ERROR", f"{type(exc).__name__}: {exc}")
    if not isinstance(report, ByteInspection):
        return _reject("BYTE_PREDICATE_BAD_RETURN", "predicate must return ByteInspection")
    if not report.accepted:
        return _reject(report.reason_code or "BYTE_PREDICATE_REJECTED", report.detail)
    return _accept(
        EvidenceTier.SYNTHETIC_BYTE_INSPECTION_ONLY,
        upload.message,
        reason="SYNTHETIC_ACCEPTED_NOT_OPERATIONAL",
    )


# --------------------------------------------------------------------------- #
# 5. In-memory receipt record: NEVER durability evidence (P6-R03)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class DurableReceiptRecord:
    """Caller-constructed in-memory record. NOT durable storage proof."""

    receipt_id: str
    capture_id: str
    media_type: str
    byte_length: int
    bytes_sha256: str
    status: str = "durable"
    tenant_id: Optional[str] = None
    farm_id: Optional[str] = None
    plot_id: Optional[str] = None
    crop: Optional[str] = None
    job_id: Optional[str] = None
    storage_object_key: Optional[str] = None


def validate_in_memory_receipt_record(record: Optional[DurableReceiptRecord]) -> Outcome:
    """Always refuse: an in-memory record can never establish durable success.

    Distinct reason codes are kept so negative controls can prove the specific
    defect they target is detected first:
    * missing record -> `NO_RECORD`
    * status other than "durable" -> `RECORD_STATUS_NOT_DURABLE`
    * otherwise -> `IN_MEMORY_RECORD_NOT_DURABLE`
    """
    if record is None:
        return _reject("NO_RECORD", "no receipt record supplied")
    if record.status != "durable":
        return _reject(
            "RECORD_STATUS_NOT_DURABLE",
            f"record status is {record.status!r}; durable status required",
        )
    return _reject(
        "IN_MEMORY_RECORD_NOT_DURABLE",
        "an in-memory record is not proof of persistence; only the operational "
        "ingestion service's committed storage transaction can establish durability",
    )


# --------------------------------------------------------------------------- #
# 6. Explicit refusal to fabricate inference completion
# --------------------------------------------------------------------------- #
def inference_completion_is_not_established() -> Outcome:
    """CP01/CP02 never produce INFERENCE_JOB_COMPLETION."""
    return _reject(
        "NOT_IMPLEMENTED_IN_CP02",
        "inference completion requires approved model execution (CP03+)",
        tier=None,
    )
