"""P6 CP04 (Directive 05 Part B) — camera lifecycle event PROPOSALS.

PROPOSAL ONLY: this module emits nothing, delivers nothing, drives no LED and
no GPIO, and claims no actuation. It defines the *shape* and the stable DEDUP
KEY of four lifecycle events so the owning lanes (P7/G03) can adopt them:

    CAPTURE_REQUESTED          — an owner-confirmed capture request record
    DURABLE_UPLOAD_RECEIPT     — a committed durable receipt (CP02 transaction)
    INFERENCE_STATUS_OR_RESULT — a persisted terminal inference state/result
    CAMERA_FAILURE_OR_DEGRADED — a fail-closed capture/upload/inference failure

DEDUP KEY STABILITY
-------------------
Every dedup key is SHA-256 over the RFC 8785 canonicalisation of trusted
persisted identity. Inference proposals additionally bind the persisted result
state/digest and trusted persisted transition UTC (never a caller clock or
random value). Re-observing the same durable fact yields the same key, so an
adopting consumer can deduplicate exactly.

YELLOW LED POLICY (PROPOSAL ONLY; NEVER GPIO)
---------------------------------------------
The approved contract wording is: "yellow nonblocking 2-second pulse after
backend durable upload receipt (not model accuracy)" (AGRISENSE master plan;
F01 communication contract: image_receipt returned only after verified bytes
are durable and committed). The 2 seconds is the PULSE DURATION, NOT a delay:
a verified durable receipt is the trigger, and the proposed indication is a
nonblocking 2-second pulse immediately after that committed receipt. P6
proposes the shape only — it never sleeps, never timers, never drives an LED
or GPIO. A yellow indication is NEVER derived from metadata only, an
uncommitted/provisional receipt, a conflicting capture, or any inference
status/result. CP04 claims no LED/GPIO actuation whatsoever.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Dict, Optional

from scripts.parallel.p6_camera_inference import p6_inference_worker as W

STORE = W.STORE
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

# Version 2.0 makes capture_job_id and inference_job_id distinct and
# redefines generic job_id on the inference event as the upstream capture job.
EVENT_PROPOSAL_VERSION = "p6-cp04-lifecycle-event-proposal/2.0"
EVENT_STATUS = "PROPOSED_NOT_EMITTED_NOT_DELIVERED"

EVENT_CAPTURE_REQUESTED = "G03.CAMERA.CAPTURE_REQUESTED"
EVENT_DURABLE_UPLOAD_RECEIPT = "G03.CAMERA.DURABLE_UPLOAD_RECEIPT"
EVENT_INFERENCE_STATUS_OR_RESULT = "G03.CAMERA.INFERENCE_STATUS_OR_RESULT"
EVENT_CAMERA_FAILURE_OR_DEGRADED = "G03.CAMERA.CAMERA_FAILURE_OR_DEGRADED"

EVENT_NAMES = (
    EVENT_CAPTURE_REQUESTED,
    EVENT_DURABLE_UPLOAD_RECEIPT,
    EVENT_INFERENCE_STATUS_OR_RESULT,
    EVENT_CAMERA_FAILURE_OR_DEGRADED,
)

#: Approved contract pulse DURATION (2 seconds, nonblocking) for the yellow
#: indication AFTER a verified durable upload receipt — a pulse duration, not
#: a delay before eligibility. A POLICY PROPOSAL only; CP04 never sleeps,
#: never timers, and never actuates an LED/GPIO.
YELLOW_POLICY_PULSE_SECONDS = 2.0


def _canonical_sha256(obj) -> str:
    return hashlib.sha256(W.canonical_bytes(obj)).hexdigest()


@dataclass(frozen=True)
class LifecycleEventProposal:
    """A proposed lifecycle event derived ONLY from trusted persisted facts."""

    event_version: str
    status: str
    event_name: str
    dedup_key: str
    job_id: str
    capture_id: str
    tenant_id: str
    farm_id: str
    plot_id: str
    crop: str
    # Inference-status schema v2.0 binds the upstream capture job separately
    # from the worker's deterministic inference job.
    capture_job_id: Optional[str] = None
    receipt_id: Optional[str] = None
    receipt_durable: bool = False
    inference_job_id: Optional[str] = None
    inference_state: Optional[str] = None
    result_digest: Optional[str] = None
    transition_at_utc: Optional[str] = None
    failure_stage: Optional[str] = None
    failure_code: Optional[str] = None
    degraded: bool = False
    delivery_claimed: bool = False
    physical_actuation_claimed: bool = False
    yellow_led_claimed: bool = False
    yellow_led_eligible: bool = False

    def dedup_key_hex(self) -> str:
        return self.dedup_key

    def as_dict(self) -> Dict[str, object]:
        return {
            "event_version": self.event_version, "status": self.status,
            "event_name": self.event_name, "dedup_key": self.dedup_key,
            "job_id": self.job_id, "capture_id": self.capture_id,
            "tenant_id": self.tenant_id, "farm_id": self.farm_id,
            "plot_id": self.plot_id, "crop": self.crop,
            "capture_job_id": self.capture_job_id,
            "receipt_id": self.receipt_id, "receipt_durable": self.receipt_durable,
            "inference_job_id": self.inference_job_id,
            "inference_state": self.inference_state,
            "result_digest": self.result_digest,
            "transition_at_utc": self.transition_at_utc,
            "failure_stage": self.failure_stage, "failure_code": self.failure_code,
            "degraded": self.degraded,
            "delivery_claimed": self.delivery_claimed,
            "physical_actuation_claimed": self.physical_actuation_claimed,
            "yellow_led_claimed": self.yellow_led_claimed,
            "yellow_led_eligible": self.yellow_led_eligible,
        }


def _base(event_name: str, record) -> Dict[str, object]:
    scope = record.scope if hasattr(record, "scope") else record
    if isinstance(scope, dict):
        return {
            "event_name": event_name, "job_id": record.job_id,
            "capture_id": record.capture_id,
            "tenant_id": scope["tenant_id"], "farm_id": scope["farm_id"],
            "plot_id": scope["plot_id"], "crop": scope["crop"],
        }
    return {
        "event_name": event_name, "job_id": record.job_id,
        "capture_id": record.capture_id,
        "tenant_id": scope.tenant_id, "farm_id": scope.farm_id,
        "plot_id": scope.plot_id, "crop": scope.crop,
    }


class _ReceiptVerificationError(ValueError):
    """A proposal subject did not match a trusted persisted receipt row."""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code


def _persisted_durable_receipt(receipt, receipt_store):
    """Resolve a receipt candidate through the trusted store and bind it.

    The caller's object is only a bounded reference plus a consistency check;
    proposal fields always come from the row re-read by receipt_id. Identity
    comparison uses the one CP02 receipt identity policy.
    """
    if not isinstance(receipt, STORE.CommittedReceipt) or receipt.status != "durable":
        raise _ReceiptVerificationError(
            "RECEIPT_NOT_COMMITTED", "a committed durable receipt object is required",
        )
    if not isinstance(receipt_store, STORE.ReceiptStore):
        raise _ReceiptVerificationError(
            "RECEIPT_STORE_REQUIRED", "a trusted ReceiptStore is required",
        )
    persisted = receipt_store.lookup_by_receipt_id(receipt.receipt_id)
    if not isinstance(persisted, STORE.CommittedReceipt) or persisted.status != "durable":
        raise _ReceiptVerificationError(
            "RECEIPT_NOT_PERSISTED", "no committed durable receipt row matches the reference",
        )
    mismatches = STORE.identity_mismatch_fields(
        STORE.receipt_identity_of(receipt), STORE.receipt_identity_of(persisted),
    )
    if (
        receipt.receipt_id != persisted.receipt_id
        or receipt.status != persisted.status
        or receipt.receipt_time_utc != persisted.receipt_time_utc
        or mismatches
    ):
        fields = list(mismatches)
        if receipt.receipt_id != persisted.receipt_id:
            fields.append("receipt_id")
        if receipt.status != persisted.status:
            fields.append("status")
        if receipt.receipt_time_utc != persisted.receipt_time_utc:
            fields.append("receipt_time_utc")
        raise _ReceiptVerificationError(
            "RECEIPT_IDENTITY_MISMATCH",
            "receipt candidate differs from the persisted row at fields: " + ", ".join(fields),
        )
    return persisted


def propose_capture_requested(record, *, request_digest: str) -> LifecycleEventProposal:
    """CAPTURE_REQUESTED — owner-confirmed capture request (never a capture)."""
    # P6-R16: the request digest is a lowercase 64-hex SHA-256, not any 64 chars.
    if not isinstance(request_digest, str) or not _HEX64.fullmatch(request_digest):
        raise ValueError("canonical request digest required (lowercase sha256 hex)")
    b = _base(EVENT_CAPTURE_REQUESTED, record)
    key = _canonical_sha256({**b, "request_digest": request_digest})
    return LifecycleEventProposal(
        event_version=EVENT_PROPOSAL_VERSION, status=EVENT_STATUS,
        event_name=EVENT_CAPTURE_REQUESTED, dedup_key=key,
        job_id=b["job_id"], capture_id=b["capture_id"],
        tenant_id=b["tenant_id"], farm_id=b["farm_id"],
        plot_id=b["plot_id"], crop=b["crop"],
    )


def propose_durable_upload_receipt(
    receipt, *, receipt_store, now_utc: str,
) -> LifecycleEventProposal:
    """DURABLE_UPLOAD_RECEIPT — derived from a verified persisted row."""
    persisted = _persisted_durable_receipt(receipt, receipt_store)
    identity = {
        "event_name": EVENT_DURABLE_UPLOAD_RECEIPT,
        "receipt_id": persisted.receipt_id,
        "capture_id": persisted.capture_id,
        "scope": list(persisted.scope),
        "bytes_sha256": persisted.bytes_sha256,
        "byte_length": persisted.byte_length,
    }
    key = _canonical_sha256(identity)
    yellow = yellow_led_eligibility(
        verified_durable_receipt=persisted,
        receipt_store=receipt_store,
        now_utc=now_utc,
    )
    return LifecycleEventProposal(
        event_version=EVENT_PROPOSAL_VERSION, status=EVENT_STATUS,
        event_name=EVENT_DURABLE_UPLOAD_RECEIPT, dedup_key=key,
        job_id=persisted.job_id, capture_id=persisted.capture_id,
        tenant_id=persisted.scope[0], farm_id=persisted.scope[1],
        plot_id=persisted.scope[2], crop=persisted.scope[3],
        receipt_id=persisted.receipt_id, receipt_durable=True,
        yellow_led_eligible=yellow.eligible,
    )


def propose_inference_status_or_result(
    *, job_id: str, job_store, receipt_store,
) -> LifecycleEventProposal:
    """Propose only from a persisted, identity-consistent job/result pair.

    Terminal proposals bind the persisted terminal state, digest-verified
    result digest and result publication UTC. Non-terminal status proposals
    bind the persisted job state and its trusted ``updated_at_utc`` transition.
    No caller-supplied scope, state, digest or wall-clock value is trusted.
    """
    if not isinstance(job_id, str) or not job_id:
        raise ValueError("a bounded persisted inference job id is required")
    if not isinstance(job_store, W.InferenceJobStore):
        raise ValueError("a trusted InferenceJobStore is required")
    if not isinstance(receipt_store, STORE.ReceiptStore):
        raise ValueError("a trusted ReceiptStore is required")
    job = job_store.get_job(job_id)
    if job is None:
        raise ValueError("inference proposal requires an existing persisted job")
    receipt = receipt_store.lookup_by_receipt_id(job.receipt_id)
    if not isinstance(receipt, STORE.CommittedReceipt) or receipt.status != "durable":
        raise ValueError("inference proposal requires the job's persisted durable receipt")
    if (
        tuple(job.scope) != tuple(receipt.scope)
        or job.capture_id != receipt.capture_id
        or job.bytes_sha256 != receipt.bytes_sha256
        or int(job.byte_length) != int(receipt.byte_length)
        or job.media_type != receipt.media_type
        or job.protected_object_key != receipt.storage_object_key
    ):
        raise ValueError("persisted inference job differs from its durable receipt identity")
    expected_job_id, expected_identity_sha256 = W.deterministic_job_id(
        receipt, job.expected_model_version,
    )
    if job.job_id != expected_job_id or job.job_identity_sha256 != expected_identity_sha256:
        raise ValueError("persisted inference job does not match its deterministic identity")

    result = job_store.get_result(job_id)
    if job.terminal:
        if job.state not in W.TERMINAL_STATES or result is None:
            raise ValueError("terminal inference proposal requires a persisted terminal result")
        readback = job_store.read_result(job_id)
        if not readback.found or not readback.digest_ok or readback.payload is None:
            raise ValueError("persisted inference result is not digest-verified")
        if (
            result.state != job.state
            or readback.state != job.state
            or readback.payload.get("state") != job.state
            or readback.payload.get("result_digest") != result.result_digest
            or not _HEX64.fullmatch(result.result_digest or "")
        ):
            raise ValueError("persisted inference result state/digest differs from the job")
        if result.published_at_utc != job.updated_at_utc:
            raise ValueError("persisted result publication UTC differs from the terminal job transition")
        state = job.state
        result_digest = result.result_digest
        transition_at_utc = result.published_at_utc
    else:
        if job.state in W.TERMINAL_STATES or result is not None:
            raise ValueError("non-terminal inference status conflicts with a persisted result")
        state = job.state
        result_digest = None
        transition_at_utc = job.updated_at_utc
    try:
        W.parse_utc(transition_at_utc)
    except Exception as exc:
        raise ValueError("persisted inference transition UTC is invalid") from exc

    tenant_id, farm_id, plot_id, crop = tuple(job.scope)
    capture_job_id = receipt.job_id
    inference_job_id = job.job_id
    if not isinstance(capture_job_id, str) or not capture_job_id:
        raise ValueError("persisted receipt lacks its upstream capture-job identity")
    identity = {
        "event_name": EVENT_INFERENCE_STATUS_OR_RESULT,
        # Schema v2.0: generic job_id retains the upstream capture-job meaning;
        # the deterministic worker identity is always inference_job_id.
        "job_id": capture_job_id,
        "capture_job_id": capture_job_id,
        "inference_job_id": inference_job_id,
        "capture_id": job.capture_id,
        "receipt_id": receipt.receipt_id,
        "scope": [tenant_id, farm_id, plot_id, crop],
        "state": state,
        "result_digest": result_digest,
        "transition_at_utc": transition_at_utc,
    }
    key = _canonical_sha256(identity)
    return LifecycleEventProposal(
        event_version=EVENT_PROPOSAL_VERSION, status=EVENT_STATUS,
        event_name=EVENT_INFERENCE_STATUS_OR_RESULT, dedup_key=key,
        job_id=capture_job_id, capture_id=job.capture_id,
        tenant_id=tenant_id, farm_id=farm_id, plot_id=plot_id, crop=crop,
        capture_job_id=capture_job_id,
        receipt_id=receipt.receipt_id, receipt_durable=True,
        inference_job_id=inference_job_id, inference_state=state,
        result_digest=result_digest, transition_at_utc=transition_at_utc,
        yellow_led_eligible=False,
    )


def propose_camera_failure_or_degraded(
    record, *, stage: str, reason_code: str, degraded: bool = False,
) -> LifecycleEventProposal:
    """CAMERA_FAILURE_OR_DEGRADED — fail-closed non-success (never healthy)."""
    b = _base(EVENT_CAMERA_FAILURE_OR_DEGRADED, record)
    identity = {**b, "stage": stage, "reason_code": reason_code}
    key = _canonical_sha256(identity)
    return LifecycleEventProposal(
        event_version=EVENT_PROPOSAL_VERSION, status=EVENT_STATUS,
        event_name=EVENT_CAMERA_FAILURE_OR_DEGRADED, dedup_key=key,
        job_id=b["job_id"], capture_id=b["capture_id"],
        tenant_id=b["tenant_id"], farm_id=b["farm_id"],
        plot_id=b["plot_id"], crop=b["crop"],
        failure_stage=stage, failure_code=reason_code, degraded=bool(degraded),
        yellow_led_eligible=False,
    )


@dataclass(frozen=True)
class YellowLedProposal:
    """Proposal-only yellow-indication eligibility (NEVER GPIO/actuation).

    ``pulse_seconds`` is the approved nonblocking pulse DURATION after the
    durable receipt (contract wording), not a delay before eligibility.
    """

    eligible: bool
    reason_code: str
    receipt_id: Optional[str]
    pulse_seconds: float
    nonblocking: bool = True
    seconds_since_receipt: Optional[float] = None
    yellow_led_claimed: bool = False
    physical_actuation_claimed: bool = False


def yellow_led_eligibility(
    *, verified_durable_receipt, receipt_store, now_utc: str,
    metadata_only: bool = False, conflicting: bool = False,
    uncommitted: bool = False, inference_dependent: bool = False,
) -> YellowLedProposal:
    """Decide whether a yellow indication is PROPOSED (never actuated).

    Approved contract (master plan): "yellow nonblocking 2-second pulse after
    backend durable upload receipt (not model accuracy)". The committed
    durable receipt is the trigger, so eligibility holds immediately at/after
    the receipt commit instant; the 2 seconds is the pulse DURATION, not a
    delay. NEVER for metadata-only, uncommitted/provisional, conflicting or
    inference-derived subjects, and CP04 never drives a GPIO/LED. A trusted
    clock earlier than the commit instant fails closed (no proposal).

    P6-R16 (Directive 06): the commit instant is re-read from the trusted
    ReceiptStore by receipt_id and compared with the candidate under the CP02
    identity policy. There is no caller-supplied instant override; duck-typed
    or unpersisted receipts are not verified durable subjects.
    """
    def _no(
        reason: str, seconds: Optional[float] = None, receipt_id: Optional[str] = None,
    ) -> YellowLedProposal:
        return YellowLedProposal(
            eligible=False, reason_code=reason, receipt_id=receipt_id,
            pulse_seconds=YELLOW_POLICY_PULSE_SECONDS,
            seconds_since_receipt=seconds,
        )

    if metadata_only:
        return _no("YELLOW_NOT_METADATA_ONLY")
    if uncommitted:
        return _no("YELLOW_NOT_UNCOMMITTED_RECEIPT")
    if conflicting:
        return _no("YELLOW_NOT_CONFLICTING_CAPTURE")
    if inference_dependent:
        return _no("YELLOW_NOT_INFERENCE_DEPENDENT")
    try:
        persisted = _persisted_durable_receipt(verified_durable_receipt, receipt_store)
    except _ReceiptVerificationError as exc:
        reasons = {
            "RECEIPT_NOT_COMMITTED": "YELLOW_REQUIRES_VERIFIED_DURABLE_RECEIPT",
            "RECEIPT_STORE_REQUIRED": "YELLOW_REQUIRES_PERSISTED_RECEIPT",
            "RECEIPT_NOT_PERSISTED": "YELLOW_RECEIPT_NOT_PERSISTED",
            "RECEIPT_IDENTITY_MISMATCH": "YELLOW_RECEIPT_IDENTITY_MISMATCH",
        }
        return _no(reasons.get(exc.code, "YELLOW_REQUIRES_PERSISTED_RECEIPT"))
    committed = persisted.receipt_time_utc
    if not committed:
        return _no("YELLOW_NO_COMMIT_INSTANT", receipt_id=persisted.receipt_id)
    try:
        now = W.parse_utc(now_utc)
        at = W.parse_utc(committed)
    except Exception:
        return _no("YELLOW_INVALID_TRUSTED_TIME")
    elapsed = (now - at).total_seconds()
    if elapsed < 0:
        return YellowLedProposal(
            eligible=False, reason_code="YELLOW_TIME_BEFORE_COMMIT",
            receipt_id=persisted.receipt_id,
            pulse_seconds=YELLOW_POLICY_PULSE_SECONDS,
            seconds_since_receipt=elapsed,
        )
    return YellowLedProposal(
        eligible=True, reason_code="YELLOW_ELIGIBLE_PROPOSAL_ONLY",
        receipt_id=persisted.receipt_id,
        pulse_seconds=YELLOW_POLICY_PULSE_SECONDS,
        seconds_since_receipt=elapsed,
    )
