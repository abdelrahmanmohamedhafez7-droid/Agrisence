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
from services.g02.handoff import HANDOFF_VERSION as G02_HANDOFF_VERSION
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
    if opener is None:
        # R1.4: there is no uninstrumented operational producer read. A caller that cannot supply
        # the accepted managed opener does not get an untracked authoritative open instead.
        raise G04Refused(C.EVIDENCE_NOT_DURABLE,
                         "reading G02's durable handoffs requires the accepted managed opener; "
                         "G04 will not open a producer store outside A6 instrumentation")
    stack = contextlib.ExitStack()
    try:
        connection = stack.enter_context(opener.managed_connection(
            path, operation_id=C.OP_G02_HANDOFF_READ, isolation_level=None,
            commit_on_success=False))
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


def handoff_version_supported(event: dict) -> bool:
    """Is this durable handoff written in a version G04 knows how to read? (CP01-B)

    G02's own reader (`services/g02/handoff.py:readback`) refuses an unknown version by
    name; G04 read the audit table directly and had no such guard, so a version it did not
    understand reached the pinned P7 envelope and came back as a vocabulary error. The
    producer is the authority on its own version, so the constant is imported, not copied.
    """
    return event.get("handoff_version") == G02_HANDOFF_VERSION


def _version_skips(events, *, in_selection=None) -> list[dict]:
    """Events that are durable but not readable by this G04, reported by name.

    CP02-P0 (B): an event outside the caller's requested selection is not reported at all —
    not its id, not its version, not even a count. A version skip names the row it belongs
    to, so leaving foreign rows in the report would disclose another farm's handoff
    identities through the very mechanism CP01-B added.
    """
    skips = []
    for event in events or []:
        if handoff_version_supported(event):
            continue
        if in_selection is not None and not in_selection(event):
            continue
        skips.append({"event_id": event.get("event_id"),
                      "reason": "HANDOFF_VERSION_UNSUPPORTED",
                      "handoff_version": event.get("handoff_version")})
    return skips


def g02_facts(allocation_root: str, *, opener=None,
              moment: datetime | None = None) -> list[ProducerFact]:
    """Normalise G02's events into facts. Unknown kinds are skipped *by name*, not guessed."""
    facts, _skips = g02_facts_and_skips(allocation_root, opener=opener, moment=moment)
    return facts


def g02_facts_and_skips(allocation_root: str, *, opener=None, moment: datetime | None = None,
                        in_selection=None) -> tuple[list[ProducerFact], list[dict]]:
    """One durable read of the producer: the facts it supports, and what it cannot read.

    CP01-B reads the handoff table once and derives both answers from it. A second read
    would double G04's opens of a producer store it only borrows, and the campaign's
    population pin exists to notice exactly that kind of drift.
    """
    moment = moment or utc_now()
    result = g02_handoff_events(allocation_root, opener=opener)
    skips = _version_skips(result.get("events") if result.get("available") else [],
                           in_selection=in_selection)
    facts: list[ProducerFact] = []
    for event in result.get("events") or []:
        if not handoff_version_supported(event):
            continue
        if in_selection is not None and not in_selection(event):
            continue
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
                        "p7_target": (event.get("provenance") or {}).get("p7_target"),
                        "evidence": {"event_id": event.get("event_id"),
                                     "job_id": source.get("job_id"),
                                     "handoff_version": event.get("handoff_version")}}))
    return facts, skips


# --------------------------------------------------------------------------- #
# Durable recovery evidence -- R1.1
# --------------------------------------------------------------------------- #
def _source_job(event: dict) -> dict:
    """The producer's own source fields, in the shape G02's identity function expects."""
    source = event.get("source") or {}
    return {"job_id": source.get("job_id"), "attempt_count": source.get("attempt"),
            "fence": source.get("fence"), "outcome_code": source.get("outcome_code"),
            "effect_state": source.get("effect_state"), "state": source.get("state")}


def recomputed_event_id(event: dict) -> str | None:
    """Recompute the producer's event identity with the producer's own function."""
    from services.g02 import handoff as g02_handoff

    job = _source_job(event)
    if not job.get("job_id"):
        return None
    try:
        return g02_handoff.event_id(job, str(event.get("kind")))
    except Exception:                                 # noqa: BLE001 - unverifiable is a refusal
        return None


def durable_recovery_evidence(*, allocation_root: str, opener, source_job_id: str,
                              farm: str, plot: str, occurred_after_utc: str,
                              now: datetime | None = None) -> dict:
    """Read G02's own durable audit and return the recovery that actually recovers this job.

    R1.1. A caller-constructed `ProducerFact` is not evidence, and neither is a producer label
    typed into a provenance field. This function is the only way G04 obtains recovery evidence:

    * the row must exist in G02's durable audit as a ``handoff.event`` -- read, not asserted;
    * the handoff version must be the accepted contract;
    * the event identity must equal the identity the producer's own function recomputes from the
      source fields, so a hand-edited or foreign row fails;
    * the source job must be *this* incident's source job -- a recovery for an unrelated job in the
      same plot recovers nothing here;
    * the authority scope must equal the alert's, exactly;
    * the causal order must hold: recorded after the fault, not in the future beyond tolerance, and
      not older than the recovery freshness bound.
    """
    now = now or utc_now()
    if not source_job_id:
        raise G04Refused(C.RECOVERY_UNRELATED_SOURCE,
                         "the alert does not name the producer job a recovery would have to "
                         "recover, so no recovery can be attributed to it")
    result = g02_handoff_events(allocation_root, opener=opener)
    if not result.get("available"):
        raise G04Refused(C.EVIDENCE_NOT_DURABLE,
                         f"G02's durable state is unavailable ({result.get('reason')}); a "
                         f"resolution without durable readback is refused")
    fault_at = parse_utc(occurred_after_utc)
    checked, rejected = [], []
    for event in result.get("events") or []:
        if event.get("kind") != "recovery":
            continue
        version = event.get("handoff_version")
        source = _source_job(event)
        recorded = parse_utc(event.get("recorded_at_utc"))
        occurred = parse_utc(event.get("occurred_at_utc")) or recorded
        scope = event.get("authority_scope") or {}
        detail = {"event_id": event.get("event_id"), "job_id": source.get("job_id")}
        if version != C.RECOVERY_EVIDENCE_VERSION:
            rejected.append({**detail, "reason": C.RECOVERY_EVENT_UNVERIFIED,
                             "detail": f"handoff version {version!r}"})
            continue
        expected_identity = recomputed_event_id(event)
        if not expected_identity or expected_identity != event.get("event_id"):
            rejected.append({**detail, "reason": C.RECOVERY_EVENT_UNVERIFIED,
                             "detail": "event identity does not match the producer's own "
                                       "recomputation"})
            continue
        if str(source.get("job_id") or "") != str(source_job_id):
            rejected.append({**detail, "reason": C.RECOVERY_UNRELATED_SOURCE,
                             "detail": f"recovery is for job {source.get('job_id')!r}, the alert "
                                       f"is for {source_job_id!r}"})
            continue
        if str(scope.get("farm") or "") != str(farm) or str(scope.get("plot") or "") != str(plot):
            rejected.append({**detail, "reason": C.RECOVERY_SCOPE_MISMATCH,
                             "detail": f"recovery scope {scope.get('farm')!r}/{scope.get('plot')!r}"
                                       f" does not match {farm!r}/{plot!r}"})
            continue
        if recorded is None:
            rejected.append({**detail, "reason": C.RECOVERY_NOT_CAUSAL,
                             "detail": "no readable recording time"})
            continue
        if fault_at is not None and recorded < fault_at:
            rejected.append({**detail, "reason": C.RECOVERY_NOT_CAUSAL,
                             "detail": f"recovery recorded {iso(recorded)} before the fault "
                                       f"{iso(fault_at)}"})
            continue
        if occurred is not None and (occurred - now).total_seconds() > C.CLOCK_SKEW_TOLERANCE_S:
            rejected.append({**detail, "reason": C.RECOVERY_NOT_CAUSAL,
                             "detail": f"recovery occurs in the future ({iso(occurred)})"})
            continue
        if (now - recorded).total_seconds() > C.RECOVERY_MAX_AGE_S:
            rejected.append({**detail, "reason": C.RECOVERY_STALE,
                             "detail": f"recovery is {(now - recorded).total_seconds():.0f}s old; "
                                       f"the bound is {C.RECOVERY_MAX_AGE_S}s"})
            continue
        checked.append({"event_id": event.get("event_id"), "job_id": source.get("job_id"),
                        "recorded_at_utc": event.get("recorded_at_utc"),
                        "occurred_at_utc": event.get("occurred_at_utc"),
                        "producer": (event.get("provenance") or {}).get("producer"),
                        "source": source, "authority_scope": scope})
    if not checked:
        reasons = sorted({item["reason"] for item in rejected}) or ["NO_RECOVERY_EVENT"]
        raise G04Refused(reasons[0],
                         f"no durable recovery event for job {source_job_id!r} satisfies the "
                         f"contract; rejected: {rejected[:4]}")
    checked.sort(key=lambda item: item["recorded_at_utc"])
    return {"authority": "g02-durable-audit", "version": C.RECOVERY_EVIDENCE_VERSION,
            "recovery": checked[-1], "candidates": len(checked), "rejected": rejected,
            "durable_read": True}


# --------------------------------------------------------------------------- #
# Health evidence -- R1.2
# --------------------------------------------------------------------------- #
def fact_key(fact: ProducerFact) -> str:
    """A canonical digest of the *complete* fact.

    Two facts are the same claim about the world only if every field agrees. This is the identity a
    durable readback must reproduce: comparing a digest, a label, or an event id alone would let a
    different fact ride on someone else's evidence.
    """
    import hashlib

    payload = json.dumps({"kind": fact.kind, "farm": fact.farm, "plot": fact.plot,
                          "source_family": fact.source_family,
                          "source_record_id": fact.source_record_id,
                          "source_event_id": fact.source_event_id,
                          "source_state": fact.source_state,
                          "observed_at_utc": fact.observed_at_utc,
                          "availability": fact.availability,
                          "producer": (fact.provenance or {}).get("producer")},
                         sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def health_evidence(facts: list[ProducerFact], *, allocation: AllocationScope | None,
                    farm_id: str | None, plot_id: str | None,
                    now: datetime | None = None,
                    verified_producers_only: bool = False,
                    verified_facts: set[str] | None = None) -> dict:
    """Complete, fresh, authoritative, scope-corresponding health evidence -- or a refusal.

    R1.2. `green` is a claim about a node, so it needs every applicable condition to be present,
    available, recent enough, attributable to a configured producer, and in the node's own scope.
    A single available fact -- or one observed two days ago -- is not that claim.
    """
    now = now or utc_now()
    required = list(C.REQUIRED_HEALTH_KINDS)
    present: dict[str, dict] = {}
    missing, stale, future, foreign, unavailable, unattributed = [], [], [], [], [], []
    unverified: list[dict] = []
    for fact in facts or []:
        observed = parse_utc(fact.observed_at_utc)
        label = {"kind": fact.kind, "observed_at_utc": fact.observed_at_utc,
                 "producer": (fact.provenance or {}).get("producer")}
        if fact.kind not in required:
            continue
        producer = (fact.provenance or {}).get("producer")
        if not producer:
            unattributed.append(label)
            continue
        if verified_producers_only and (verified_facts is None
                                        or fact_key(fact) not in verified_facts):
            # GC-G06-S01 R1: membership of the label in an allowlist proved nothing -- a fabricated
            # fact carrying a verified producer's name was accepted as health. Now the *fact* must
            # have been re-derived from that producer's durable record by the caller's readback, and
            # an absent readback is fail-closed rather than permissive.
            unverified.append({**label,
                               "reason": (C.PRODUCER_UNVERIFIED if producer not in
                                          C.VERIFIED_PRODUCERS
                                          else C.PRODUCER_EVIDENCE_MISMATCH)})
            continue
        if farm_id is not None and (fact.farm != farm_id or
                                    (plot_id is not None and fact.plot != plot_id)):
            foreign.append(label)
            continue
        if fact.availability == C.FACT_UNAVAILABLE:
            unavailable.append(label)
            continue
        if observed is None:
            stale.append({**label, "reason": "UNKNOWN_TIMESTAMP"})
            continue
        age = (now - observed).total_seconds()
        if age > C.FACT_FRESHNESS_S:
            stale.append({**label, "age_s": round(age, 3)})
            continue
        if -age > C.CLOCK_SKEW_TOLERANCE_S:
            future.append({**label, "skew_s": round(-age, 3)})
            continue
        if fact.availability != C.FACT_AVAILABLE:
            unavailable.append(label)
            continue
        present[fact.kind] = label
    missing = [kind for kind in required if kind not in present]
    healthy = not (missing or stale or future or foreign or unavailable or unattributed
                   or unverified or not facts)
    return {"healthy": healthy, "required": required, "present": sorted(present),
            "missing": missing, "stale": stale, "future": future, "foreign": foreign,
            "unavailable": unavailable, "unattributed": unattributed,
            "unverified": unverified,
            "verified_producers_only": bool(verified_producers_only),
            "verified_fact_count": len(verified_facts or ()),
            "evidence_count": len(present), "evaluated_at_utc": iso(now),
            "standard": "complete+fresh+attributed+in-scope"}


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
    # F-02: the crop and model this capture was actually bound to at receipt time. G04 reads
    # the capture's own record; it never infers the crop from what the farm grows today, and a
    # legacy capture that recorded none stays explicitly unbound.
    binding = store.crop_binding(capture_id)
    model = (binding or {}).get("model") or {}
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
        "crop_binding": ({"state": binding.get("state"), "crop": binding.get("crop"),
                          "crop_session_id": binding.get("crop_session_id"),
                          "binding_digest": binding.get("binding_digest"),
                          "model": {"version": model.get("version"),
                                    "adapter_type": model.get("adapter_type"),
                                    "confidence_unit": model.get("confidence_unit"),
                                    "weights_sha256": model.get("weights_sha256"),
                                    "release_status": model.get("release_status")}}
                         if binding else {"state": "UNBOUND", "crop": None,
                                          "model": None}),
        "derived_from": ["g03_capture", "g03_receipt", "g03_capture_crop"],
        "read_operation": C.OP_G03_STATE_READ,        # the id G03's own opener emits
        "read_attribution": "G03 (delegated)",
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
    binding = evidence.get("crop_binding") or {"state": "UNBOUND", "crop": None, "model": None}
    bound_crop = binding.get("crop") if binding.get("state") == "BOUND" else None
    model = binding.get("model") or {}
    return [ProducerFact(
        kind="inference_degraded", farm=str(scope.get("farm") or ""),
        plot=str(scope.get("plot") or ""), source_family="g03.capture",
        source_record_id=str(evidence.get("capture_id") or ""),
        source_event_id=f"{evidence.get('capture_id')}:{stage}",
        source_state=str(stage), observed_at_utc=iso(moment),
        provenance={"producer": "g03-camera-lifecycle",
                    "evidence_version": evidence.get("evidence_version"),
                    "degraded_reason": g03_degraded_reason(evidence),
                    "job_state": evidence.get("job_state"),
                    # The capture's own crop, or an explicit absence. `allocation_crop` is
                    # what the scope grows now, recorded beside it so a mismatch is visible
                    # instead of silently rewriting the capture's identity.
                    "crop": bound_crop,
                    "crop_binding_state": binding.get("state"),
                    "crop_provenance_absent": bound_crop is None,
                    "allocation_crop": allocation.crop_id,
                    "crop_conflict": bool(bound_crop and allocation.crop_id
                                          and bound_crop != allocation.crop_id),
                    "model": {"version": model.get("version"),
                              "adapter_type": model.get("adapter_type"),
                              "confidence_unit": model.get("confidence_unit")}
                    if model else None,
                    "evidence": {"capture_id": evidence.get("capture_id"),
                                 "receipt_sha256": (evidence.get("receipt") or {}).get(
                                     "bytes_sha256"),
                                 "stage": stage, "scope": scope}})]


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
           "durable_recovery_evidence", "recomputed_event_id", "health_evidence",
           "g03_capture_evidence", "g03_facts", "g03_degraded_reason", "stage_of",
           "JOB_STATE_STAGE", "STAGES", "verified_receipt", "verify_receipt_claim",
           "yellow_eligible", "green_conditions", "receipt_window_expired", "iso", "parse_utc",
           "utc_now"]
