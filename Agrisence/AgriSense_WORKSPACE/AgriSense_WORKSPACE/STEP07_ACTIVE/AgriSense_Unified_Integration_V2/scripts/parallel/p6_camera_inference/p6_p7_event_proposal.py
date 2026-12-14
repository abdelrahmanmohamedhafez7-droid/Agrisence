"""P6 CP02 — P7 durable-receipt event PROPOSAL (no delivery, no physical actuation).

Defines the *shape* of a future durable-receipt event so the P7 owner can adopt
it. CP02 publishes no event, claims no delivery, and drives no LED/GPIO.
"""

from __future__ import annotations

from dataclasses import dataclass


EVENT_PROPOSAL_VERSION = "p6-p7-receipt-event-proposal/1.0"
EVENT_STATUS = "PROPOSED_NOT_EMITTED_NOT_DELIVERED"
EVENT_NAME_PROPOSED = "G03.IMAGE_UPLOAD.DURABLE_RECEIPT"


@dataclass(frozen=True)
class DurableReceiptEventProposal:
    """Proposed event payload derived ONLY from a committed durable receipt."""

    event_version: str
    status: str
    event_name: str
    receipt_id: str
    capture_id: str
    tenant_id: str
    farm_id: str
    plot_id: str
    crop: str
    bytes_sha256: str
    byte_length: int
    media_type: str
    receipt_time_utc: str
    durable: bool
    inference_state: str = "NOT_STARTED"
    delivery_claimed: bool = False
    physical_actuation_claimed: bool = False
    yellow_led_claimed: bool = False


def build_durable_receipt_event_proposal(receipt) -> DurableReceiptEventProposal:
    """Build a proposal payload from a committed durable receipt.

    The proposal carries no delivery or actuation claim. P7 may adopt it to
    indicate a durable upload receipt (never inference completion).
    """
    if getattr(receipt, "status", None) != "durable":
        raise ValueError("event proposal requires a durable committed receipt")
    return DurableReceiptEventProposal(
        event_version=EVENT_PROPOSAL_VERSION,
        status=EVENT_STATUS,
        event_name=EVENT_NAME_PROPOSED,
        receipt_id=receipt.receipt_id,
        capture_id=receipt.capture_id,
        tenant_id=receipt.scope[0],
        farm_id=receipt.scope[1],
        plot_id=receipt.scope[2],
        crop=receipt.scope[3],
        bytes_sha256=receipt.bytes_sha256,
        byte_length=receipt.byte_length,
        media_type=receipt.media_type,
        receipt_time_utc=receipt.receipt_time_utc,
        durable=True,
    )
