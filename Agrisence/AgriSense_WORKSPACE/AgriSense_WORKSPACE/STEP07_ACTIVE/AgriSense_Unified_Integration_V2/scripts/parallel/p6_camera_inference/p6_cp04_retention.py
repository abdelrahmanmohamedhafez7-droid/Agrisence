"""P6 CP04 (Directive 05 Part B) — versioned lifecycle retention PROPOSAL.

PROPOSAL ONLY: deletes nothing, schedules nothing, starts no background work,
runs no timers, invents NO retention durations. Every policy duration is an
owner-supplied value; CP04 supplies none and asserts none.

A dry-run evaluator is provided ONLY to answer "what WOULD a future owner
retention policy consider eligible?" — it returns a report and NEVER mutates,
removes, truncates or compacts anything. The only safe scan remains CP02's
read-only `ProtectedByteStore.find_orphan_objects`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from scripts.parallel.p6_camera_inference import p6_inference_worker as W

CP04_RETENTION_PROPOSAL_VERSION = "p6-cp04-retention-proposal/1.0"
CP04_RETENTION_STATUS = "PROPOSED_NOT_IMPLEMENTED_NOT_AUTHORIZED"
CP04_RETENTION_MODE = "DRY_RUN_REPORT_ONLY"

#: Retention scope classes the lifecycle may one day retain (proposal only).
RETENTION_SUBJECT_CLASSES: Tuple[str, ...] = (
    "lifecycle_observation",
    "inference_result_payload",
    "durable_receipt",
    "protected_byte_object",
    "inference_job_row",
)


@dataclass(frozen=True)
class Cp04LifecycleRetentionPolicyProposal:
    """Owner-supplied retention policy proposal. NOT enforced by CP04.

    ``retention_seconds`` values are OWNER-SUPPLIED. CP04 never invents a
    duration; a missing owner value stays ``None`` and is reported as
    unconfigured, never defaulted.
    """

    policy_version: str
    tenant_id: str
    farm_id: str
    plot_id: str
    crop: str
    subject_class: str
    retention_seconds: Optional[int] = None
    require_absent_active_reference: bool = True
    require_owner_approval: bool = True
    require_verified_durable_receipt: bool = True
    notes: str = ""

    def __post_init__(self) -> None:
        if self.subject_class not in RETENTION_SUBJECT_CLASSES:
            raise ValueError(f"unknown retention subject_class {self.subject_class!r}")
        # P6-R16: bool is an int subclass in Python; True/False is NOT an
        # owner-supplied duration and is refused.
        if self.retention_seconds is not None and (
            isinstance(self.retention_seconds, bool)
            or not isinstance(self.retention_seconds, int)
            or self.retention_seconds <= 0
        ):
            raise ValueError("retention_seconds must be a positive integer or None (owner-supplied)")


@dataclass(frozen=True)
class Cp04RetentionEligibility:
    eligible: bool
    reason_code: str
    subject_class: str
    policy_version: str
    detail: str = ""
    action_taken: str = "NONE"


@dataclass(frozen=True)
class Cp04RetentionDryRunReport:
    proposal_version: str
    status: str
    mode: str
    entries: Tuple[Cp04RetentionEligibility, ...] = field(default_factory=tuple)
    mutated_anything: bool = False
    deletions_performed: int = 0

    def as_dict(self) -> Dict[str, object]:
        return {
            "proposal_version": self.proposal_version,
            "status": self.status,
            "mode": self.mode,
            "mutated_anything": self.mutated_anything,
            "deletions_performed": self.deletions_performed,
            "entries": [e.__dict__ for e in self.entries],
        }


def retention_is_not_implemented() -> Cp04RetentionEligibility:
    """CP04 never executes retention; callers get an explicit non-answer."""
    return Cp04RetentionEligibility(
        eligible=False,
        reason_code="RETENTION_NOT_IMPLEMENTED_PROPOSAL_ONLY",
        subject_class="*",
        policy_version=CP04_RETENTION_PROPOSAL_VERSION,
        detail=(
            "Retention is a proposal only; CP04 schedules nothing, deletes nothing "
            "and invents no retention durations."
        ),
    )


def _subject_scope(subject_key: str) -> Optional[Tuple[str, str, str, str]]:
    """Parse a scope-qualified subject key (`tenant/farm/plot/crop/<id>`).

    Returns None for a plain subject key (receipt id / inference job id) that
    carries no scope prefix — such a subject is evaluated under the policy's
    own scope. P6-R16: a scope-qualified key whose scope differs from the
    policy scope is out of policy scope and never eligible.
    """
    if not isinstance(subject_key, str) or "/" not in subject_key:
        return None
    parts = subject_key.split("/")
    if len(parts) < 5 or any(not p for p in parts[:4]):
        return None
    return (parts[0], parts[1], parts[2], parts[3])


def dry_run_evaluate(
    *,
    policies: Tuple[Cp04LifecycleRetentionPolicyProposal, ...],
    now_utc: str,
    subject_times_utc: Dict[str, Optional[str]],
) -> Cp04RetentionDryRunReport:
    """Report-only eligibility evaluation (NEVER mutates or deletes).

    ``subject_times_utc`` maps a subject key (e.g. receipt id / inference job
    id) to its owner-verified UTC timestamp. A missing timestamp means the
    subject's age cannot be established -> not eligible, no guess.

    P6-R16: a scope-qualified subject key (`tenant/farm/plot/crop/<id>`) is
    evaluated ONLY against a policy of the SAME scope; a cross-scope subject
    is reported `RETENTION_SUBJECT_OUT_OF_POLICY_SCOPE` (not eligible).
    """
    entries: List[Cp04RetentionEligibility] = []
    for policy in policies:
        if policy.retention_seconds is None:
            entries.append(Cp04RetentionEligibility(
                eligible=False, reason_code="RETENTION_DURATION_NOT_CONFIGURED_BY_OWNER",
                subject_class=policy.subject_class,
                policy_version=policy.policy_version,
                detail="owner has not supplied a retention duration; CP04 invents none",
            ))
            continue
        if not subject_times_utc:
            entries.append(Cp04RetentionEligibility(
                eligible=False, reason_code="RETENTION_NO_SUBJECT_TIME",
                subject_class=policy.subject_class,
                policy_version=policy.policy_version,
                detail="no owner-verified subject timestamp supplied",
            ))
            continue
        policy_scope = (
            policy.tenant_id, policy.farm_id, policy.plot_id, policy.crop,
        )
        for subject_key, subject_time in sorted(subject_times_utc.items()):
            subject_scope = _subject_scope(subject_key)
            if subject_scope is not None and subject_scope != policy_scope:
                entries.append(Cp04RetentionEligibility(
                    eligible=False, reason_code="RETENTION_SUBJECT_OUT_OF_POLICY_SCOPE",
                    subject_class=policy.subject_class,
                    policy_version=policy.policy_version,
                    detail=(
                        f"subject {subject_key} scope {subject_scope} differs from policy "
                        f"scope {policy_scope}"
                    ),
                ))
                continue
            if subject_time is None:
                entries.append(Cp04RetentionEligibility(
                    eligible=False, reason_code="RETENTION_SUBJECT_TIME_UNKNOWN",
                    subject_class=policy.subject_class,
                    policy_version=policy.policy_version,
                    detail=f"subject {subject_key} has no owner-verified timestamp",
                ))
                continue
            try:
                now = W.parse_utc(now_utc)
                at = W.parse_utc(subject_time)
            except Exception:
                entries.append(Cp04RetentionEligibility(
                    eligible=False, reason_code="RETENTION_INVALID_TRUSTED_TIME",
                    subject_class=policy.subject_class,
                    policy_version=policy.policy_version,
                ))
                continue
            age = (now - at).total_seconds()
            if age >= policy.retention_seconds:
                entries.append(Cp04RetentionEligibility(
                    eligible=True,
                    reason_code="RETENTION_DRY_RUN_ELIGIBLE_REPORT_ONLY",
                    subject_class=policy.subject_class,
                    policy_version=policy.policy_version,
                    detail=f"subject {subject_key} age {age:.0f}s >= owner retention {policy.retention_seconds}s",
                ))
            else:
                entries.append(Cp04RetentionEligibility(
                    eligible=False, reason_code="RETENTION_NOT_YET_ELIGIBLE",
                    subject_class=policy.subject_class,
                    policy_version=policy.policy_version,
                    detail=f"subject {subject_key} age {age:.0f}s < owner retention {policy.retention_seconds}s",
                ))
    return Cp04RetentionDryRunReport(
        proposal_version=CP04_RETENTION_PROPOSAL_VERSION,
        status=CP04_RETENTION_STATUS,
        mode=CP04_RETENTION_MODE,
        entries=tuple(entries),
        mutated_anything=False,
        deletions_performed=0,
    )


def retention_surface_summary() -> Dict[str, object]:
    return {
        "proposal_version": CP04_RETENTION_PROPOSAL_VERSION,
        "status": CP04_RETENTION_STATUS,
        "mode": CP04_RETENTION_MODE,
        "subject_classes": list(RETENTION_SUBJECT_CLASSES),
        "non_destructive": True,
        "owner_supplied_durations_only": True,
    }
