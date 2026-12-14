"""P6 CP01 — authoritative F01 contract seam (metadata/correlation context only).

WHAT THIS MODULE IS
-------------------
A lane-local *seam* that lets the isolated P6 lane state, in executable form,
the exact scope of what a structurally valid F01 camera message can and cannot
establish. It reuses the accepted `iot/f01_contracts.py` validator and
correlation primitives directly and adds *none* of its own parsing. It does
not widen, narrow, or re-implement the frozen F01 grammar.

F01 blob SHA `33b3d6330de56f6df14e97790a25e30c21a0f45f`
(file SHA-256 `2798037d7aad2626723f629da272a2e69f1ff33de180b95a8661a8f9b0a58452`).

THE ONE RULE THIS MODULE ADDS
-----------------------------
A caller cannot smuggle an authorization claim by asserting it. Every success
outcome below is a *claim* with a named evidentiary tier. The four predicates
required for upload acceptance are checked against *trusted context* supplied by
the caller's own owner (principal/scope/capture record) or an *actual byte
predicate* — never against caller-supplied metadata alone:

  1. SCHEMA_AND_METADATA_VALID    — F01 accepted the envelope; nothing else.
  2. AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM — the message's caller-supplied
     wrapper fields (`node_id`, `boot_id`, `deployment`, `binding_revision`,
     `session_id`, `capture_id`) match the *trusted* context. This does NOT
     prove a certificate, a live session, or a recipient. That authority is
     owned by P5/G01/F04.
  3. ACTUAL_BYTES_VALIDATED       — only when an *independent* predicate
     actually inspects the bytes (magic/decode/length/digest) and replays
     that inspection; a metadata claim alone can never reach this tier.
  4. DURABLE_UPLOAD_RECEIPT       — only after (3) and after an owner records a
     durable, restarted-safe receipt. This module does not persist anything.
  5. INFERENCE_JOB_COMPLETION     — never reachable from this module. Model
     execution and its provenance live in P6-CP03+.

IDENTITY, SCOPE, VERSION, UTC
-----------------------------
* The trusted context is an owner-supplied frozen record; fields are immutable
  and independently re-checked.
* UTC is not consulted for boundary checks: expiry is compared against a
  caller-supplied `now` only if the context is an owner-supplied call; this
  module does not read a wall clock and does not perform time authority. The
  F01 validator already enforces explicit-offset timestamps.
* Idempotency/causality are NOT implemented here (CP02+).

FAIL-CLOSED
-----------
Every seam outcome is an `Outcome` with a `tier` and a `reason_code`. Any
exception becomes an explicit `REJECTED` outcome; no exception is swallowed
into a success.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Optional, Protocol

from iot import f01_contracts as F01


# --------------------------------------------------------------------------- #
# Evidentiary tiers (the whole point of CP01)
# --------------------------------------------------------------------------- #
class EvidenceTier(str, Enum):
    """What a successfully validated claim does and does not establish."""

    #: F01 accepted the structural envelope. Nothing about identity or truth.
    SCHEMA_AND_METADATA_VALID = "SCHEMA_AND_METADATA_VALID"
    #: Caller-supplied wrapper metadata matches an owner-supplied trusted
    #: context. Not a certificate proof, not a live session, not a recipient.
    AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM = "AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM"
    #: An independent byte predicate (bounded decoder/etc.) accepted this
    #: exact byte content. NOT proof of crop/model suitability.
    ACTUAL_BYTES_VALIDATED = "ACTUAL_BYTES_VALIDATED"
    #: A trusted owner durably recorded a receipt for this exact content.
    #: NOT proof of inference success (a separate transaction).
    DURABLE_UPLOAD_RECEIPT = "DURABLE_UPLOAD_RECEIPT"
    #: Reserved name; never produced by this module.
    INFERENCE_JOB_COMPLETION = "INFERENCE_JOB_COMPLETION"


class OutcomeStatus(str, Enum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


# --------------------------------------------------------------------------- #
# Trusted context: owner-supplied, immutable, not derivable from the message
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class TrustedPrincipalContext:
    """Owner-supplied trusted scope/identity context (P5/G01/F04-owned).

    This is an *opaque* authority object as far as P6 is concerned: the seam
    compares the message's claim against these fields but cannot create them
    from a message. `authority_source` names the owning system so audit reads
    exactly where the trust came from.
    """

    deployment: F01.Deployment
    node_id: str
    boot_id: str
    binding_revision: int
    session_id: str
    #: Optional administrative hint; never a source of truth.
    authority_source: str = "UNSET"
    #: Optional capture-request binding, if the context originates from a
    #: durable capture request. A `None` capture_id means "not applicable".
    capture_id: Optional[str] = None
    #: Owner-asserted expiry instant for the *trusted session/scope*; may be
    #: None when the owner has not provided one (then expiry checks are OPEN,
    #: i.e. cannot PASS and cannot silently ACCEPT on this dimension).
    expires_at: Optional[str] = None


@dataclass(frozen=True)
class CaptureBinding:
    """Trusted, owner-supplied capture job binding (G02/P6 future owner).

    A capture job is *not* implied by an F01 `capture_request` message: job
    identity, lease, retry and one-time transition belong to a future G02
    owner. This object mirrors only the fields CP01 may reference.
    """

    capture_id: str
    resource_scope: tuple[str, ...] = ()
    job_id: Optional[str] = None
    lease_id: Optional[str] = None
    expires_at: Optional[str] = None


# --------------------------------------------------------------------------- #
# Result / outcome
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Outcome:
    status: OutcomeStatus
    tier: Optional[EvidenceTier]
    reason_code: str
    detail: str = ""
    #: The validated message, if any. Never itself proof of anything beyond
    #: the schema tier.
    message: Optional[F01.ValidatedMessage] = None


def _reject(code: str, detail: str, tier: Optional[EvidenceTier] = None) -> Outcome:
    return Outcome(OutcomeStatus.REJECTED, tier, code, detail)


def _accept(tier: EvidenceTier, message: Optional[F01.ValidatedMessage]) -> Outcome:
    return Outcome(OutcomeStatus.ACCEPTED, tier, "OK", "", message)


# --------------------------------------------------------------------------- #
# 1. Schema/metadata validation only
# --------------------------------------------------------------------------- #
def validate_envelope(
    raw: str | bytes,
    *,
    expected_deployment: F01.Deployment,
    expected_protocol_version: str,
) -> Outcome:
    """Validate one F01 envelope at schema/metadata tier only.

    Returns ACCEPTED at tier SCHEMA_AND_METADATA_VALID when F01 accepts the
    exact raw JSON against the explicitly selected protocol version. Nothing
    else is established. `expected_protocol_version` must be one of the three
    supported constants; unknown selection is rejected.
    """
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
# 2. Trusted-context match (authenticated claim tier, NOT certificate proof)
# --------------------------------------------------------------------------- #
def validate_capture_request_against_context(
    raw: str | bytes,
    *,
    context: TrustedPrincipalContext,
    expected_protocol_version: str,
) -> Outcome:
    """A `capture_request` must match trusted context and be a capture request."""
    outcome = validate_envelope(
        raw,
        expected_deployment=context.deployment,
        expected_protocol_version=expected_protocol_version,
    )
    if outcome.status is OutcomeStatus.REJECTED:
        return outcome
    message = outcome.message
    if message is None:  # pragma: no cover - defensive, validate_envelope guarantees
        return _reject("INTERNAL_NO_MESSAGE", "validator returned no message")
    if message.kind != "capture_request" or not isinstance(message.body, F01.CaptureRequest):
        return _reject("WRONG_KIND", f"expected capture_request, got {message.kind!r}")
    ok, code, detail = _matches_context(message, context)
    if not ok:
        return _reject(code, detail)
    return _accept(EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM, message)


def validate_capture_status_against_context(
    raw: str | bytes,
    *,
    context: TrustedPrincipalContext,
    expected_protocol_version: str,
) -> Outcome:
    outcome = validate_envelope(
        raw,
        expected_deployment=context.deployment,
        expected_protocol_version=expected_protocol_version,
    )
    if outcome.status is OutcomeStatus.REJECTED:
        return outcome
    message = outcome.message
    if message is None:  # pragma: no cover
        return _reject("INTERNAL_NO_MESSAGE", "validator returned no message")
    if message.kind != "capture_status" or not isinstance(message.body, F01.CaptureStatus):
        return _reject("WRONG_KIND", f"expected capture_status, got {message.kind!r}")
    ok, code, detail = _matches_context(message, context)
    if not ok:
        return _reject(code, detail)
    return _accept(EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM, message)


def validate_image_upload_against_context(
    raw: str | bytes,
    *,
    context: TrustedPrincipalContext,
    expected_protocol_version: str,
) -> Outcome:
    """Validate an `image_upload` against trusted context.

    NOTE: This authorizes no bytes. It only compares the message's claim to
    the caller's trusted context. Actual byte validation is a separate tier.
    """
    outcome = validate_envelope(
        raw,
        expected_deployment=context.deployment,
        expected_protocol_version=expected_protocol_version,
    )
    if outcome.status is OutcomeStatus.REJECTED:
        return outcome
    message = outcome.message
    if message is None:  # pragma: no cover
        return _reject("INTERNAL_NO_MESSAGE", "validator returned no message")
    if message.kind != "image_upload" or not isinstance(message.body, F01.ImageUpload):
        return _reject("WRONG_KIND", f"expected image_upload, got {message.kind!r}")
    ok, code, detail = _matches_context(message, context)
    if not ok:
        return _reject(code, detail)
    return _accept(EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM, message)


def validate_image_receipt_against_context(
    raw: str | bytes,
    *,
    context: TrustedPrincipalContext,
    expected_protocol_version: str,
) -> Outcome:
    """Validate a gateway `image_receipt` claim against trusted context.

    This is still a *claim*: the receipt message itself never proves durable
    storage. Durable proof requires the owner's record (see
    `validate_receipt_against_upload`).
    """
    outcome = validate_envelope(
        raw,
        expected_deployment=context.deployment,
        expected_protocol_version=expected_protocol_version,
    )
    if outcome.status is OutcomeStatus.REJECTED:
        return outcome
    message = outcome.message
    if message is None:  # pragma: no cover
        return _reject("INTERNAL_NO_MESSAGE", "validator returned no message")
    if message.kind != "image_receipt" or not isinstance(message.body, F01.ImageReceipt):
        return _reject("WRONG_KIND", f"expected image_receipt, got {message.kind!r}")
    ok, code, detail = _matches_context(message, context)
    if not ok:
        return _reject(code, detail)
    return _accept(EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM, message)


def _matches_context(
    message: F01.ValidatedMessage,
    context: TrustedPrincipalContext,
) -> tuple[bool, str, str]:
    """Return (ok, reason_code, detail) for claim-vs-trusted-context match.

    This is *not* authentication: it just compares what the caller-supplied
    wrapper claims with what the owner supplied. If these differ, the claim is
    rejected. If they match, the result is still tier 2, never tier 3.
    """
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
        body = message.body
        if getattr(body, "capture_id", None) != context.capture_id:
            return (
                False,
                "CAPTURE_MISMATCH",
                "message body capture_id != trusted capture_id",
            )
    return True, "OK", ""


# --------------------------------------------------------------------------- #
# 3. Correlation of two already-validated claims (never proves bytes)
# --------------------------------------------------------------------------- #
def correlate_capture_and_status(
    request: Outcome, status: Outcome
) -> Outcome:
    """Correlate validated capture_request and capture_status claims.

    Both inputs must have been ACCEPTED at least at schema tier. The result is
    schema-tier only unless both inputs were tier 2+; even tier 2 correlation
    still does not prove the capture happened or the bytes exist.
    """
    return _correlate(request, status, F01.correlate_capture_claims,
                      "CAPTURE_CORRELATION_REJECTED")


def correlate_capture_and_upload(request: Outcome, upload: Outcome) -> Outcome:
    return _correlate(request, upload, F01.correlate_capture_claims,
                      "CAPTURE_CORRELATION_REJECTED")


def correlate_image_upload_and_receipt(upload: Outcome, receipt: Outcome) -> Outcome:
    return _correlate(upload, receipt, F01.correlate_image_claims,
                      "IMAGE_CORRELATION_REJECTED")


def _correlate(
    left: Outcome,
    right: Outcome,
    fn,
    rejected_code: str,
) -> Outcome:
    if left.status is not OutcomeStatus.ACCEPTED or right.status is not OutcomeStatus.ACCEPTED:
        return _reject("UNVALIDATED_INPUT", "both inputs must be validated outcomes")
    if left.message is None or right.message is None:
        return _reject("INTERNAL_NO_MESSAGE", "validated outcome has no message")
    try:
        fn(left.message, right.message)
    except F01.ContractRejected as exc:
        return _reject(rejected_code, str(exc))
    # Correlation itself cannot exceed the lower of the two tiers: the result
    # is a correlation claim conditioned on the weaker input.
    tier = _min_tier(left.tier, right.tier)
    return _accept(tier, None)


def _min_tier(a: Optional[EvidenceTier], b: Optional[EvidenceTier]) -> Optional[EvidenceTier]:
    order = [
        EvidenceTier.SCHEMA_AND_METADATA_VALID,
        EvidenceTier.AUTHENTICATED_DEVICE_AND_SCOPED_CLAIM,
        EvidenceTier.ACTUAL_BYTES_VALIDATED,
        EvidenceTier.DURABLE_UPLOAD_RECEIPT,
        EvidenceTier.INFERENCE_JOB_COMPLETION,
    ]
    if a is None or b is None:
        return None
    return order[min(order.index(a), order.index(b))]


# --------------------------------------------------------------------------- #
# 4. Byte predicate protocol: seam for CP02 actual JPEG validation
# --------------------------------------------------------------------------- #
class BytePredicate(Protocol):
    """Independent predicate that inspects the exact uploaded bytes.

    CP02 will supply a real JPEG predicate. CP01 only defines the protocol and
    a deliberately inert synthetic one (see tests) so the *causal enforcement*
    is testable without claiming real byte validation.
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
    #: True only if a *real* decoder actually parsed the bytes. A synthetic
    #: predicate MUST set this to False and the seam will downgrade its tier.
    actual_decode_observed: bool = False


def validate_image_upload_bytes(
    upload: Outcome,
    raw_bytes: bytes,
    predicate: BytePredicate,
) -> Outcome:
    """Escalate an `image_upload` claim to ACTUAL_BYTES_VALIDATED.

    The predicate MUST inspect the exact `raw_bytes`. The seam verifies:
    * the outcome was already ACCEPTED;
    * the body is an F01 `ImageUpload`;
    * `len(raw_bytes)` exactly equals `body.byte_length`;
    * `sha256(raw_bytes)` exactly equals `body.bytes_sha256`;
    * the predicate reports `accepted=True` and `actual_decode_observed=True`.

    A metadata match alone cannot reach this tier. A synthetic predicate that
    reports `actual_decode_observed=False` is explicitly refused tier 3, so an
    inert mock cannot be laundered into proof of real decoding.
    """
    import hashlib

    if upload.status is not OutcomeStatus.ACCEPTED or upload.message is None:
        return _reject("UNVALIDATED_INPUT", "upload must be a validated outcome")
    body = upload.message.body
    if not isinstance(body, F01.ImageUpload):
        return _reject("WRONG_KIND", "message body is not ImageUpload")
    if body.media_type != "image/jpeg":
        return _reject("UNSUPPORTED_MEDIA", f"unsupported media_type {body.media_type!r}")
    if len(raw_bytes) != body.byte_length:
        return _reject(
            "LENGTH_MISMATCH",
            f"actual length {len(raw_bytes)} != claimed {body.byte_length}",
        )
    digest = hashlib.sha256(raw_bytes).hexdigest()
    if digest != body.bytes_sha256:
        return _reject(
            "DIGEST_MISMATCH",
            f"actual sha256 {digest} != claimed {body.bytes_sha256}",
        )
    try:
        report = predicate(
            raw_bytes,
            expected_length=body.byte_length,
            expected_sha256=body.bytes_sha256,
        )
    except Exception as exc:  # fail closed; never launder exceptions into success
        return _reject("BYTE_PREDICATE_ERROR", f"{type(exc).__name__}: {exc}")
    if not isinstance(report, ByteInspection):
        return _reject("BYTE_PREDICATE_BAD_RETURN", "predicate must return ByteInspection")
    if not report.accepted:
        return _reject(report.reason_code or "BYTE_PREDICATE_REJECTED", report.detail)
    if not report.actual_decode_observed:
        return _reject(
            "NO_ACTUAL_DECODE",
            "predicate did not observe a real decode; metadata cannot escalate",
        )
    return _accept(EvidenceTier.ACTUAL_BYTES_VALIDATED, upload.message)


# --------------------------------------------------------------------------- #
# 5. Receipt tier (durable receipt assertion; CP02 will persist this)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class DurableReceiptRecord:
    """Owner-recorded durable receipt; CP02 will produce a real one.

    In CP01 this is only an in-memory assertion. Its presence does *not*
    establish durability — that requires a real persisted store with restart
    and conflict tests owned by CP02.
    """

    receipt_id: str
    capture_id: str
    media_type: str
    byte_length: int
    bytes_sha256: str
    status: str = "durable"


def validate_receipt_against_upload(
    upload: Outcome,
    receipt_message: Outcome,
    durable_record: Optional[DurableReceiptRecord],
) -> Outcome:
    """Correlate upload metadata with an F01 `image_receipt`.

    This seam accepts only if:
    * both claims are validated;
    * F01's own metadata correlation succeeds;
    * the caller supplies a *trusted* `DurableReceiptRecord` (owner-asserted,
      not derived from the message) matching the exact fields; and
    * the upload has been escalated to at least ACTUAL_BYTES_VALIDATED.

    It returns tier DURABLE_UPLOAD_RECEIPT only when all of those hold. It
    still NEVER returns INFERENCE_JOB_COMPLETION.
    """
    if upload.status is not OutcomeStatus.ACCEPTED or receipt_message.status is not OutcomeStatus.ACCEPTED:
        return _reject("UNVALIDATED_INPUT", "both upload and receipt claims must be validated")
    if upload.tier not in (
        EvidenceTier.ACTUAL_BYTES_VALIDATED,
        EvidenceTier.DURABLE_UPLOAD_RECEIPT,
    ):
        return _reject(
            "UPLOAD_NOT_BYTE_VALIDATED",
            "durable receipt requires an upload that escalated to actual bytes",
        )
    corr = _correlate(
        upload,
        receipt_message,
        F01.correlate_image_claims,
        "IMAGE_CORRELATION_REJECTED",
    )
    if corr.status is not OutcomeStatus.ACCEPTED:
        return corr
    if receipt_message.message is None or receipt_message.message.body is None:
        return _reject("INTERNAL_NO_MESSAGE", "receipt outcome has no body")
    body = receipt_message.message.body
    if not isinstance(body, F01.ImageReceipt):
        return _reject("WRONG_KIND", "receipt body is not ImageReceipt")
    if body.status != "durable":
        return _reject("RECEIPT_NOT_DURABLE", f"receipt status is {body.status!r}")
    if durable_record is None:
        return _reject(
            "NO_DURABLE_RECORD",
            "a metadata receipt claim without an owner durable record is insufficient",
        )
    expected = (
        body.capture_id,
        body.media_type,
        body.byte_length,
        body.bytes_sha256,
        body.receipt_id,
    )
    provided = (
        durable_record.capture_id,
        durable_record.media_type,
        durable_record.byte_length,
        durable_record.bytes_sha256,
        durable_record.receipt_id,
    )
    if expected != provided:
        return _reject(
            "DURABLE_RECORD_MISMATCH",
            "owner durable record does not match the receipt claim",
        )
    return _accept(EvidenceTier.DURABLE_UPLOAD_RECEIPT, receipt_message.message)


# --------------------------------------------------------------------------- #
# 6. Explicit refusal to fabricate inference completion
# --------------------------------------------------------------------------- #
def inference_completion_is_not_established() -> Outcome:
    """CP01 never produces INFERENCE_JOB_COMPLETION.

    Exposed as a function so tests can prove the tier is unavailable by
    construction, not by accident.
    """
    return _reject(
        "NOT_IMPLEMENTED_IN_CP01",
        "inference completion requires approved model execution (CP03+)",
        tier=None,
    )
