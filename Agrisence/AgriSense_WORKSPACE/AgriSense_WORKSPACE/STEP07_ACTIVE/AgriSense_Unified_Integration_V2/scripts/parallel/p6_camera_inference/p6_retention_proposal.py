"""P6 CP02 — versioned retention interface PROPOSAL (no production retention).

This module defines a proposal-only retention interface for future owner
adoption. It deletes nothing, schedules nothing, and runs no background work.
Orphan cleanup remains the conservative, narrow, read-only scan in
`ProtectedByteStore.find_orphan_objects`.

Status: PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol, Tuple


RETENTION_PROPOSAL_VERSION = "p6-retention-proposal/1.0"
RETENTION_STATUS = "PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED"


@dataclass(frozen=True)
class RetentionPolicyProposal:
    """Owner-supplied retention policy. Not enforced by this lane."""

    policy_version: str
    tenant_id: str
    farm_id: str
    plot_id: str
    crop: str
    receipt_retention_seconds: int
    byte_retention_seconds: int
    require_absent_active_reference: bool = True
    require_owner_approval: bool = True


@dataclass(frozen=True)
class RetentionEligibility:
    """Result shape for a future owner retention evaluator (no deletion)."""

    eligible: bool
    reason_code: str
    policy_version: Optional[str] = None
    detail: str = ""


class RetentionEvaluator(Protocol):
    """Future owner interface; CP02 provides NO implementation."""

    def evaluate(
        self, *, policy: RetentionPolicyProposal, now_utc: str
    ) -> RetentionEligibility:  # pragma: no cover - protocol only
        ...


def retention_execution_is_not_available() -> RetentionEligibility:
    """CP02 never executes retention; callers get an explicit non-answer."""
    return RetentionEligibility(
        eligible=False,
        reason_code="RETENTION_NOT_IMPLEMENTED_PROPOSAL_ONLY",
        policy_version=RETENTION_PROPOSAL_VERSION,
        detail=(
            "Retention is a proposal only; no production retention, scheduling "
            "or deletion is implemented or authorized in CP02."
        ),
    )


def narrow_orphan_candidates_are_report_only() -> Tuple[str, str]:
    """Return (classification, rule) for the conservative orphan scan."""
    return (
        "READ_ONLY_REPORT",
        "A candidate is a '.'-temp file or an object without a receipt row in the "
        "same exact scope; nothing is ever deleted automatically.",
    )
