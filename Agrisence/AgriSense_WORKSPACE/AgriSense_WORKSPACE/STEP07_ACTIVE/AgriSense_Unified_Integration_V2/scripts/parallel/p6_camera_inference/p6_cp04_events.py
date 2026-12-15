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
Every dedup key is SHA-256 over the RFC 8785 canonicalisation of ONLY trusted
identity fields (never a wall-clock instant, never a random value, never a
message the caller supplies). Re-observing the same durable fact yields the
same key, so an adopting consumer can deduplicate exactly.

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

EVENT_PROPOSAL_VERSION = "p6-cp04-lifecycle-event-proposal/1.0"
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
    receipt_id: Optional[str] = None
    receipt_durable: bool = False
    inference_job_id: Optional[str] = None
    inference_state: Optional[str] = None
    result_digest: Optional[str] = None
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
            "receipt_id": self.receipt_id, "receipt_durable": self.receipt_durable,
            "inference_job_id": self.inference_job_id,
            "inference_state": self.inference_state,
            "result_digest": self.result_digest,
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


def propose_durable_upload_receipt(receipt) -> LifecycleEventProposal:
    """DURABLE_UPLOAD_RECEIPT — ONLY from a committed durable receipt."""
    # P6-R16: duck typing is not a committed receipt. The subject must be an
    # actual `CommittedReceipt` row (from the trusted ReceiptStore) whose
    # status is durable.
    if not isinstance(receipt, STORE.CommittedReceipt) or receipt.status != "durable":
        raise ValueError("event proposal requires a committed durable receipt")
    identity = {
        "event_name": EVENT_DURABLE_UPLOAD_RECEIPT,
        "receipt_id": receipt.receipt_id,
        "capture_id": receipt.capture_id,
        "scope": list(receipt.scope),
        "bytes_sha256": receipt.bytes_sha256,
        "byte_length": receipt.byte_length,
    }
    key = _canonical_sha256(identity)
    return LifecycleEventProposal(
        event_version=EVENT_PROPOSAL_VERSION, status=EVENT_STATUS,
        event_name=EVENT_DURABLE_UPLOAD_RECEIPT, dedup_key=key,
        job_id=receipt.job_id, capture_id=receipt.capture_id,
        tenant_id=receipt.scope[0], farm_id=receipt.scope[1],
        plot_id=receipt.scope[2], crop=receipt.scope[3],
        receipt_id=receipt.receipt_id, receipt_durable=True,
        yellow_led_eligible=True,
    )


def propose_inference_status_or_result(
    *, job_id: str, capture_id: str, scope, state: str,
    result_digest: Optional[str] = None,
) -> LifecycleEventProposal:
    """INFERENCE_STATUS_OR_RESULT — from a persisted inference job/result."""
    tenant_id, farm_id, plot_id, crop = (
        (scope["tenant_id"], scope["farm_id"], scope["plot_id"], scope["crop"])
        if isinstance(scope, dict)
        else tuple(scope)
    )
    identity = {
        "event_name": EVENT_INFERENCE_STATUS_OR_RESULT,
        "job_id": job_id, "capture_id": capture_id,
        "scope": [tenant_id, farm_id, plot_id, crop],
        "state": state, "result_digest": result_digest,
    }
    key = _canonical_sha256(identity)
    return LifecycleEventProposal(
        event_version=EVENT_PROPOSAL_VERSION, status=EVENT_STATUS,
        event_name=EVENT_INFERENCE_STATUS_OR_RESULT, dedup_key=key,
        job_id=job_id, capture_id=capture_id,
        tenant_id=tenant_id, farm_id=farm_id, plot_id=plot_id, crop=crop,
        inference_job_id=job_id, inference_state=state,
        result_digest=result_digest,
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
    *, verified_durable_receipt, now_utc: str,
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

    P6-R16 (Directive 06): the commit instant is the TRUSTED receipt's own
    `receipt_time_utc` — there is no caller-supplied instant override — and
    the subject must be an actual `CommittedReceipt` (duck-typed objects are
    not verified durable receipts).
    """
    def _no(reason: str, seconds: Optional[float] = None) -> YellowLedProposal:
        return YellowLedProposal(
            eligible=False, reason_code=reason, receipt_id=None,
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
    if (
        not isinstance(verified_durable_receipt, STORE.CommittedReceipt)
        or verified_durable_receipt.status != "durable"
    ):
        return _no("YELLOW_REQUIRES_VERIFIED_DURABLE_RECEIPT")
    committed = verified_durable_receipt.receipt_time_utc
    if not committed:
        return _no("YELLOW_NO_COMMIT_INSTANT")
    try:
        now = W.parse_utc(now_utc)
        at = W.parse_utc(committed)
    except Exception:
        return _no("YELLOW_INVALID_TRUSTED_TIME")
    elapsed = (now - at).total_seconds()
    if elapsed < 0:
        return YellowLedProposal(
            eligible=False, reason_code="YELLOW_TIME_BEFORE_COMMIT",
            receipt_id=verified_durable_receipt.receipt_id,
            pulse_seconds=YELLOW_POLICY_PULSE_SECONDS,
            seconds_since_receipt=elapsed,
        )
    return YellowLedProposal(
        eligible=True, reason_code="YELLOW_ELIGIBLE_PROPOSAL_ONLY",
        receipt_id=verified_durable_receipt.receipt_id,
        pulse_seconds=YELLOW_POLICY_PULSE_SECONDS,
        seconds_since_receipt=elapsed,
    )
