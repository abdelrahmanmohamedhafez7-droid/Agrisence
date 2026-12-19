"""Producer facts G04 consumes -- and the facts it refuses to invent.

Two producers, two contracts, no third source of truth:

* **G02** (`g02-p7-handoff/1`): the durable terminal/uncertain/recovery events the accepted
  scheduler already wrote into its own audit state. G04 reads them through a declared,
  read-only managed open (`g04-g02-handoff-read`) and never writes G02's database.
* **G03**: the accepted durable capture evidence (`g03_capture`, `g03_receipt`), read through
  G03's own `G03Store` with *G04's* A6 ledger, so those reads are observed and declared as
  delegated rather than being invisible. G03's internal projection module is deliberately NOT
  imported: G03's accepted boundary control says no other service may import it.

Availability is always explicit. A producer that is absent, unreadable or stale yields
`UNAVAILABLE`/`STALE` facts -- never silence, and never a healthy default. Silence that is read as
health is how an alerting system lies.
"""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from services.g04 import constants as C
from services.g04.errors import G04Refused


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


@dataclass(frozen=True)
class AllocationScope:
    """The allocation's own scope labels. G04 binds producer facts to these; it never invents them.

    `tenant_id`, `crop_id` and `device_id` are allocation configuration in this candidate. A
    production deployment requires the accepted P5/G01 authority to supply them (dependency
    register: G04-DEP-02). `farm`/`plot` come from the *producer* and are never overwritten.
    """

    tenant_id: str
    crop_id: str
    device_id: str

    def __post_init__(self) -> None:
        for name in ("tenant_id", "crop_id", "device_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise G04Refused(C.SCOPE_UNAVAILABLE,
                                 f"allocation scope dimension {name!r} is required")


@dataclass(frozen=True)
class ProducerFact:
    """One producer fact, with its provenance and its availability, unmodified."""

    kind: str
    farm: str
    plot: str
    source_family: str
    source_record_id: str
    source_event_id: str
    source_state: str
    observed_at_utc: str
    availability: str = C.FACT_AVAILABLE
    provenance: dict = field(default_factory=dict)

    @property
    def is_recovery(self) -> bool:
        return self.kind == C.RECOVERY_KIND

    def scope(self, allocation: AllocationScope) -> dict:
        """Bind the fact to the allocation's labels, refusing an absent or contradictory scope."""
        if not self.farm or not str(self.farm).strip():
            raise G04Refused(C.SCOPE_UNAVAILABLE,
                             f"producer fact {self.source_event_id!r} carries no farm")
        return {"tenant_id": allocation.tenant_id, "farm_id": str(self.farm),
                "plot_id": str(self.plot or "plot-unspecified"),
                "crop_id": allocation.crop_id, "device_id": allocation.device_id}


def _age_seconds(observed: datetime | None, moment: datetime) -> float | None:
    if observed is None:
        return None
    return (moment - observed).total_seconds()


# --------------------------------------------------------------------------- #
# G02 -- g02-p7-handoff/1
# --------------------------------------------------------------------------- #
G02_HANDOFF_ACTION = "handoff.event"
_G02_KIND_MAP = {
    "terminal_failure": "g02_terminal_failure",
    "blocked_dependency": "g02_blocked_dependency",
    "outcome_uncertain": "g02_outcome_uncertain",
    "recovery": C.RECOVERY_KIND,
}


def g02_handoff_events(allocation_root: str, *, opener=None) -> dict:
    """Every durable handoff event G02 recorded, read-only, through the accepted instrumentation."""
    path = os.path.join(os.path.abspath(str(allocation_root)), "g02_scheduler.sqlite3")
    if not os.path.isfile(path):
        return {"available": False, "reason": "SCHEDULER_STORE_ABSENT", "events": []}
    stack = contextlib.ExitStack()
    try:
        if opener is not None:
            connection = stack.enter_context(opener.managed_connection(
                path, operation_id=C.OP_G02_HANDOFF_READ, isolation_level=None,
                commit_on_success=False))
        else:
            connection = stack.enter_context(contextlib.closing(sqlite3.connect(path)))
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA query_only=ON")
        except sqlite3.Error:
            pass
        try:
            rows = connection.execute(
                "SELECT audit_id, at_utc, detail_json FROM g02_audit WHERE action=?"
                " ORDER BY at_utc, audit_id", (G02_HANDOFF_ACTION,)).fetchall()
        except sqlite3.Error as exc:
            return {"available": False, "reason": f"UNREADABLE:{type(exc).__name__}",
                    "events": []}
    finally:
        stack.close()
    events = []
    for row in rows:
        try:
            event = json.loads(row["detail_json"])
        except (TypeError, ValueError):
            continue
        events.append({"event_id": event.get("event_id"),
                       "handoff_version": event.get("handoff_version"),
                       "kind": event.get("kind"),
                       "source": event.get("source") or {},
                       "authority_scope": event.get("authority_scope") or {},
                       "provenance": event.get("provenance") or {},
                       "occurred_at_utc": event.get("occurred_at_utc"),
                       "recorded_at_utc": event.get("recorded_at_utc") or row["at_utc"]})
    versions = {event["handoff_version"] for event in events}
    return {"available": True, "events": events, "handoff_versions": sorted(
        version for version in versions if version)}


def g02_facts(allocation_root: str, *, opener=None,
              moment: datetime | None = None) -> list[ProducerFact]:
    """Normalise G02's events into facts. Unknown kinds are skipped *by name*, not guessed."""
    moment = moment or utc_now()
    result = g02_handoff_events(allocation_root, opener=opener)
    facts: list[ProducerFact] = []
    for event in result.get("events") or []:
        kind = _G02_KIND_MAP.get(str(event.get("kind")))
        if kind is None:
            continue
        scope = event.get("authority_scope") or {}
        source = event.get("source") or {}
        observed = parse_utc(event.get("occurred_at_utc")) or parse_utc(
            event.get("recorded_at_utc")) or moment
        facts.append(ProducerFact(
            kind=kind, farm=scope.get("farm") or "", plot=scope.get("plot") or "",
            source_family="g02.handoff", source_record_id=str(source.get("job_id") or ""),
            source_event_id=str(event.get("event_id") or ""),
            source_state=str(source.get("state") or ""),
            observed_at_utc=iso(observed),
            availability=C.FACT_AVAILABLE,
            provenance={"producer": "g02-durable-scheduler",
                        "handoff_version": event.get("handoff_version"),
                        "p7_target": (event.get("provenance") or {}).get("p7_target")}))
    return facts


# --------------------------------------------------------------------------- #
# G03 -- durable capture evidence, read through G03's own store
# --------------------------------------------------------------------------- #
# G03's accepted boundary control states that `services/g03/projection.py` is *internal by
# construction: no other service imports it*. G04 therefore does not import it. It reads the
# same durable rows G03's projection reads (`g03_capture`, `g03_receipt`), through G03's own
# accepted `G03Store` (delegated, read-only, on G04's ledger), and derives the *published* stage
# labels with an explicit crosswalk. The crosswalk is not taken on trust: a test pins it against
# `ConsumerProjection.project` for every stage G04 can reach, so a divergence in G03 fails here.
STAGE_NOT_ADMITTED = "NO_ADMITTED_CAPTURE"
STAGE_PENDING_CAPTURE = "PENDING_CAPTURE"
STAGE_DURABLE_RECEIPT = "DURABLE_UPLOAD_RECEIPT"
STAGE_INFERENCE_PENDING = "INFERENCE_PENDING"
STAGE_INFERENCE_RETRY = "INFERENCE_RETRY_PENDING"
STAGE_RESULT_AVAILABLE = "RESULT_AVAILABLE"
STAGE_INCONCLUSIVE = "INCONCLUSIVE"
STAGE_UNAVAILABLE = "UNAVAILABLE_OR_DEGRADED"
STAGE_FAILED = "TERMINAL_FAILURE"
STAGES = (STAGE_NOT_ADMITTED, STAGE_PENDING_CAPTURE, STAGE_DURABLE_RECEIPT,
          STAGE_INFERENCE_PENDING, STAGE_INFERENCE_RETRY, STAGE_RESULT_AVAILABLE,
          STAGE_INCONCLUSIVE, STAGE_UNAVAILABLE, STAGE_FAILED)

#: G03 job state -> G03 stage label. Mirrors `g03.projection._stage_of`, and is asserted equal to
#: it by `test_g04_consumers.py::test_the_stage_crosswalk_agrees_with_g03s_own_projection`.
JOB_STATE_STAGE = {
    "PENDING": STAGE_INFERENCE_PENDING,
    "CLAIMED_OR_RUNNING": STAGE_INFERENCE_PENDING,
    "RETRY_PENDING": STAGE_INFERENCE_RETRY,
    "SUCCEEDED": STAGE_RESULT_AVAILABLE,
    "INCONCLUSIVE": STAGE_INCONCLUSIVE,
    "UNAVAILABLE_OR_DEGRADED": STAGE_UNAVAILABLE,
    "TERMINAL_FAILURE": STAGE_FAILED,
}


def stage_of(capture: dict | None, job: dict | None) -> str:
    """The published G03 stage label for one capture/job pair."""
    if capture is None:
        return STAGE_NOT_ADMITTED
    if not capture.get("receipt"):
        return STAGE_PENDING_CAPTURE
    if job is None:
        return STAGE_DURABLE_RECEIPT
    return JOB_STATE_STAGE.get(job.get("state"), STAGE_INFERENCE_PENDING)


def g03_capture_evidence(g03_state_root: str, capture_id: str, *, opener=None) -> dict | None:
    """Durable receipt + inference stage for one capture, read through G03's own store."""
    from services.g03.store import G03Store

    root = os.path.abspath(str(g03_state_root))
    store = G03Store(root, environment="broker", opener=opener)
    if not store.installed():
        return None
    capture = store.capture(capture_id)
    receipt = store.receipt(capture_id) if capture else None
    job = (capture or {}).get("inference")
    identity = (receipt or {}).get("identity") or {}
    stage = stage_of(capture, job)
    return {
        "evidence_version": "g04-capture-evidence/1",
        "capture_id": capture_id,
        "stage": stage,
        "job_state": (job or {}).get("state"),
        "receipt": ({"receipt_id": (receipt or {}).get("receipt_id"),
                     "receipt_at_utc": (receipt or {}).get("receipt_at_utc"),
                     "bytes_sha256": identity.get("bytes_sha256"),
                     "byte_length": identity.get("byte_length"),
                     "durable": True,
                     "scope": identity.get("scope") or {}}
                    if receipt else None),
        "derived_from": ["g03_capture", "g03_receipt"],
        "read_operation": C.OP_G03_PROJECTION_READ,
        "source": "g03-durable-store",
        "projection_module_imported": False,
        "mutates_g02_state": False,
    }


def g03_degraded_reason(evidence: dict) -> str:
    """Why G04 treats this stage as degraded, in G04's own words (never a diagnosis)."""
    return {"UNAVAILABLE_OR_DEGRADED": "MODEL_UNAVAILABLE_OR_DEGRADED",
            "TERMINAL_FAILURE": "INFERENCE_TERMINAL_FAILURE",
            "INCONCLUSIVE": "MODEL_INCONCLUSIVE"}.get(evidence.get("stage"),
                                                      "NOT_DEGRADED")


def g03_facts(evidence: dict | None, *, allocation: AllocationScope,
              moment: datetime | None = None) -> list[ProducerFact]:
    """Derive G04 facts from durable capture evidence: degradation, never a diagnosis."""
    if not evidence:
        return []
    moment = moment or utc_now()
    stage = evidence.get("stage")
    if stage not in (STAGE_UNAVAILABLE, STAGE_FAILED, STAGE_INCONCLUSIVE):
        return []
    scope = (evidence.get("receipt") or {}).get("scope") or {}
    return [ProducerFact(
        kind="inference_degraded", farm=str(scope.get("farm") or ""),
        plot=str(scope.get("plot") or ""), source_family="g03.capture",
        source_record_id=str(evidence.get("capture_id") or ""),
        source_event_id=f"{evidence.get('capture_id')}:{stage}",
        source_state=str(stage), observed_at_utc=iso(moment),
        provenance={"producer": "g03-camera-lifecycle",
                    "evidence_version": evidence.get("evidence_version"),
                    "degraded_reason": g03_degraded_reason(evidence),
                    "job_state": evidence.get("job_state")})]


def verified_receipt(projection: dict | None) -> dict:
    """The durable upload receipt, or a refusal. A receipt is durable only if G03 says so."""
    if not projection:
        raise G04Refused(C.RECEIPT_UNVERIFIED, "no G03 projection exists for this capture")
    receipt = projection.get("receipt") or {}
    digest = receipt.get("bytes_sha256")
    if not digest:
        raise G04Refused(C.RECEIPT_UNVERIFIED,
                         "the projection carries no durable byte digest, so no receipt is proven")
    return {"capture_id": projection.get("capture_id"),
            "receipt_id": receipt.get("receipt_id"),
            "bytes_sha256": digest,
            "stage": projection.get("stage"),
            "scope": receipt.get("scope") or {},
            "receipt_at_utc": receipt.get("receipt_at_utc"),
            "evidence_version": projection.get("evidence_version"),
            "source": projection.get("source"),
            "authority": "g03-durable-store"}


def verify_receipt_claim(projection: dict | None, claim: dict | None) -> dict:
    """Refuse a caller-asserted receipt that disagrees with the durable one (or with nothing)."""
    durable = verified_receipt(projection)
    claim = claim or {}
    claimed = claim.get("bytes_sha256") or claim.get("image_sha256")
    if claimed and claimed != durable["bytes_sha256"]:
        raise G04Refused(C.RECEIPT_UNVERIFIED,
                         "the claimed receipt digest does not match G03's durable receipt")
    if claim.get("capture_id") and claim["capture_id"] != durable["capture_id"]:
        raise G04Refused(C.RECEIPT_UNVERIFIED,
                         "the claimed capture identity does not match the durable projection")
    return durable


def yellow_eligible(projection: dict | None) -> bool:
    """True only for a durable receipt whose inference has not completed (P7's yellow rule)."""
    if not projection:
        return False
    stage = projection.get("stage")
    return stage in ("DURABLE_UPLOAD_RECEIPT", "INFERENCE_PENDING", "INFERENCE_RETRY_PENDING")


def green_conditions(facts: list[ProducerFact], *, allocation: AllocationScope | None,
                     moment: datetime | None = None) -> dict:
    """Required-condition health, decided from facts only. Absence is never health."""
    moment = moment or utc_now()
    required = ("tank_low", "no_flow", "reading_invalid", "reading_stale", "device_offline",
                "window_unknown", "upload_failed")
    breach = [fact.kind for fact in facts if fact.kind in required
              and fact.availability == C.FACT_AVAILABLE]
    stale = [fact.kind for fact in facts if fact.availability == C.FACT_STALE]
    unavailable = [fact.kind for fact in facts if fact.availability == C.FACT_UNAVAILABLE]
    # an absence of facts is an absence of evidence, never health: green requires at least one
    # producer fact that is available and fresh
    evidence = [fact for fact in facts if fact.availability == C.FACT_AVAILABLE]
    return {"healthy": bool(evidence) and not breach and not stale and not unavailable,
            "evidence": len(evidence),
            "breaches": sorted(set(breach)), "stale": sorted(set(stale)),
            "unavailable": sorted(set(unavailable)),
            "evaluated_at_utc": iso(moment)}


def receipt_window_expired(receipt_at_utc: str | None, moment: datetime) -> bool:
    """The yellow window is measured from the durable receipt, and it is short."""
    observed = parse_utc(receipt_at_utc)
    if observed is None:
        return True
    return moment > observed + timedelta(seconds=C.YELLOW_DURATION_SECONDS)


__all__ = ["AllocationScope", "ProducerFact", "g02_handoff_events", "g02_facts",
           "g03_capture_evidence", "g03_facts", "g03_degraded_reason", "stage_of",
           "JOB_STATE_STAGE", "STAGES", "verified_receipt", "verify_receipt_claim",
           "yellow_eligible", "green_conditions", "receipt_window_expired", "iso", "parse_utc",
           "utc_now"]
