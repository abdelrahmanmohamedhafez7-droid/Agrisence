"""The G04 lifecycle: admission, dedup, suppression, ack, evidence-gated resolution, outbox fan-out.

GC-G04-S01-R1 tightened four things Central reproduced as product defects, and the rules below are
the corrections rather than restatements of the old intent:

* **resolution evidence is read, not accepted** (R1.1). `resolve()` takes no caller evidence at
  all. It reads G02's durable audit through the accepted managed opener and requires a recovery
  event whose identity the producer's own function recomputes, whose source job is *this* incident's
  job, whose scope is the alert's, and whose timing is causally after the fault. An unrelated
  recovery in the same plot resolves nothing; a provenance label typed by a caller is not evidence.
* **the indicator tells the truth about its scope** (R1.2). Green needs the complete applicable set
  of fresh, attributed, in-scope health facts. Yellow needs a verified durable G03 receipt read
  back by G04 itself, in the node's scope, inside an absolute two-second window that starts at the
  receipt and never extends. Muting one critical incident does not silence another.
* **authority is required for operational actions and revalidated at dispatch** (R1.3). A missing
  authority is a refusal; a synthetic fixture authority must declare itself; a queued or leased
  intent is re-checked against recipient registration and current authority immediately before it
  is dispatched.
* **duplicate admission and state transitions are transactional** (R1.3). The UNIQUE dedup key is
  the arbiter of a duplicate race, occurrence accounting increments in SQL, and every transition is
  guarded by the state version the caller observed.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from services.g04 import constants as C
from services.g04 import p7_adoption
from services.g04.authority import G04Authority, ProducerContract, as_actor
from services.g04.errors import G04Refused
from services.g04.facts import (AllocationScope, ProducerFact, durable_recovery_evidence,
                                fact_key, g03_capture_evidence, g03_facts, health_evidence, iso,
                                parse_utc, utc_now, verified_receipt, verify_receipt_claim,
                                yellow_eligible)

INCIDENT_PREFIX = "inc-"
ALERT_PREFIX = "alr-"


def actor_label(actor) -> str:
    """The durable label for an actor: a verified actor is its user id, never its session."""
    if actor is None:
        return ""
    user = getattr(actor, "user_id", None)
    return str(user) if user else str(actor)


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _evidence_digest(payload: dict) -> str:
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


@dataclass
class Admission:
    alert: dict
    duplicate: bool
    suppressed: bool
    notifications: list

    def as_json(self) -> dict:
        return {"alert_id": self.alert.get("alert_id"), "state": self.alert.get("state"),
                "severity": self.alert.get("severity"), "duplicate": self.duplicate,
                "suppressed": self.suppressed, "notifications": self.notifications,
                "occurrences": self.alert.get("occurrences"),
                "incident_id": self.alert.get("incident_id")}


class AlertLifecycle:
    """One allocation's alert lifecycle. Holds no cached state: the store is the state."""

    def __init__(self, store, *, allocation: AllocationScope, authority=None, clock=None,
                 g02_root: str | None = None, g03_root: str | None = None,
                 producers=None, opener=None, strict_provenance: bool = True,
                 node_scopes: dict | None = None) -> None:
        self.store = store
        self.allocation = allocation
        self._clock = clock or store.clock
        self.g02_root = g02_root
        self.g03_root = g03_root
        # R1.4: every producer read goes through the accepted managed instrumentation. If the
        # caller supplies one, it is used; otherwise the store's own (already accepted) opener is
        # shared, so G04 never opens a producer store outside A6 accounting.
        self.opener = opener if opener is not None else getattr(store, "opener", None)
        self.producers = producers if isinstance(producers, ProducerContract) else \
            ProducerContract(producers or C.DEFAULT_PRODUCERS)
        # GC-G06-S01 CP02: origin is proven, not asserted. The default is strict; a fixture harness
        # that wants label-only mechanics must say so explicitly and is then visibly non-operational.
        self.strict_provenance = bool(strict_provenance)
        #: Fixture-only node -> (farm, plot) map. It exists so a *synthetic* harness can state a
        #: correspondence without a database, and it is refused in the operational mode: the real
        #: correspondence is the durable assignment in the store, recorded by an authorized act.
        self.node_scopes = dict(node_scopes or {})
        if authority is None or isinstance(authority, G04Authority):
            self.authority = authority
        else:
            # a raw authority handed in without a mode declaration is treated as operational:
            # only an explicitly synthetic wrapper may claim fixture status
            self.authority = G04Authority(authority)

    # -- authority --------------------------------------------------------- #
    @property
    def authority_mode(self) -> str:
        return self.authority.mode if self.authority is not None else "absent"

    def _operational(self, actor, permission: str, scope: dict) -> None:
        """Operational authority is required. There is no unguarded path through this method."""
        if self.authority is None:
            raise G04Refused(C.AUTHORITY_UNAVAILABLE,
                             "this operation requires an authority; G04 does not perform "
                             "operational actions without one")
        # the mode travels with the audit row of the action itself, so a synthetic fixture
        # authority cannot leave an operational-looking trail
        self.authority.require(actor, permission, farm=scope.get("farm_id"),
                               plot=scope.get("plot_id"))

    # -- admission ---------------------------------------------------------- #
    def admit(self, fact: ProducerFact, *, actor: str = "producer") -> Admission:
        """Admit one producer fact. Refuses rather than guesses where evidence is missing."""
        if fact.kind not in C.FACT_SEVERITY:
            raise G04Refused(C.UNKNOWN_FACT_KIND,
                             f"{fact.kind!r} is not a fact G04 accepts as an alert cause")
        producer = self.producers.require(
            fact, evidence=(fact.provenance or {}).get("evidence"),
            verifier=self._verify_producer_evidence, strict=self.strict_provenance)
        if fact.availability == C.FACT_UNAVAILABLE:
            raise G04Refused(C.FACT_UNAVAILABLE_REFUSED,
                             "an unavailable producer fact is not an event; it is not an alert")
        moment = self._clock()
        observed = parse_utc(fact.observed_at_utc)
        if observed is None:
            raise G04Refused(C.FACT_STALE_REFUSED, "the fact carries no readable observation time")
        age = (moment - observed).total_seconds()
        if age > C.FACT_FRESHNESS_S:
            raise G04Refused(C.FACT_STALE_REFUSED,
                             f"the fact is {age:.0f}s old; the freshness bound is "
                             f"{C.FACT_FRESHNESS_S}s")
        if -age > C.CLOCK_SKEW_TOLERANCE_S:
            raise G04Refused(C.FACT_FUTURE_REFUSED,
                             f"the fact is observed {-age:.0f}s in the future; a future fact is "
                             f"not a live cause")
        if fact.availability == C.FACT_STALE:
            raise G04Refused(C.FACT_STALE_REFUSED, "a stale producer fact is not a live cause")

        scope = fact.scope(self.allocation)
        try:
            candidate = p7_adoption.build_candidate(
                scope, source_family=fact.source_family, record_id=fact.source_record_id,
                event_id=fact.source_event_id, state=fact.source_state)
        except G04Refused:
            # CP01-B: a refusal raised *by* the reuse boundary (for instance
            # P7_REUSE_UNAVAILABLE because the pinned commit is absent from the clone) is
            # already the correct answer. Masking it as a vocabulary error told the operator
            # their facts were wrong when their clone was incomplete.
            raise
        except Exception as exc:                       # noqa: BLE001 - classified below
            code = _candidate_failure_code(exc)
            raise G04Refused(
                code, f"the pinned P7 adapter rejected this fact for "
                      f"{fact.source_family!r}: {type(exc).__name__}: {exc}"
            ) from exc
        dedup_key = candidate.candidate_id
        severity = C.FACT_SEVERITY[fact.kind]
        fingerprint = _evidence_digest({"severity": severity, "state": fact.source_state,
                                        "kind": fact.kind,
                                        "evidence_sha256": candidate.evidence_sha256})

        existing = self.store.alert_by_dedup(dedup_key)
        if existing is not None:
            return self._join(existing, moment=moment, severity=severity,
                              fingerprint=fingerprint, actor=actor)

        window_start = moment - timedelta(seconds=C.DEDUP_WINDOW_S)
        stormed = self.store.admissions_since(scope, iso(window_start)) >= C.STORM_LIMIT
        alert_id = f"{ALERT_PREFIX}{uuid.uuid4().hex[:20]}"
        incident_id = f"{INCIDENT_PREFIX}{uuid.uuid4().hex[:20]}"
        recipients = [] if stormed else self.eligible_recipients(scope)
        notifications = [self._notification_row(alert_id, recipient, moment)
                         for recipient in recipients]
        alert = {
            "alert_id": alert_id, "incident_id": incident_id, "dedup_key": dedup_key,
            "fingerprint": fingerprint, "source_family": fact.source_family,
            "source_record_id": fact.source_record_id, "source_event_id": fact.source_event_id,
            "source_state": fact.source_state, "fact_kind": fact.kind, "severity": severity,
            "state": C.STATE_ACTIVE, "tenant_id": scope["tenant_id"],
            "farm_id": scope["farm_id"], "plot_id": scope["plot_id"],
            "crop_id": scope["crop_id"], "device_id": scope["device_id"],
            "occurrences": 1, "first_seen_utc": iso(moment), "last_seen_utc": iso(moment),
            "suppressed_admissions": 1 if stormed else 0,
        }
        incident = {"incident_id": incident_id, "alert_id": alert_id,
                    "dedup_key": dedup_key, "opened_utc": iso(moment)}
        stored = self.store.admit_alert(alert=alert, incident=incident,
                                        notifications=notifications, actor=actor)
        if stored is None:
            # R1.3: a concurrent admission won the dedup key. Join it inside a fresh transaction
            # rather than surfacing a uniqueness error or minting a second notification intent.
            winner = self.store.alert_by_dedup(dedup_key)
            if winner is None:
                raise G04Refused(C.STATE_CONFLICT,
                                 "the dedup key was taken and released without an alert; refusing "
                                 "to guess which admission holds it")
            return self._join(winner, moment=moment, severity=severity,
                              fingerprint=fingerprint, actor=actor)
        return Admission(alert=stored, duplicate=False, suppressed=stormed,
                         notifications=[n["notification_id"] for n in notifications])

    def _join(self, existing: dict, *, moment: datetime, severity: str, fingerprint: str,
              actor: str) -> Admission:
        suppressed = existing["state"] not in C.OPEN_STATES
        updated = self.store.record_repeat(alert_id=existing["alert_id"], at_utc=iso(moment),
                                           severity=severity, fingerprint=fingerprint,
                                           actor=actor, suppressed=suppressed)
        return Admission(alert=updated, duplicate=True, suppressed=suppressed, notifications=[])

    def _notification_row(self, alert_id: str, recipient: dict, moment: datetime) -> dict:
        return {"notification_id": f"ntf-{uuid.uuid4().hex[:20]}", "recipient_id":
                recipient["recipient_id"], "channel": recipient.get("channel") or "fcm",
                "next_attempt_utc": iso(moment), "created_utc": iso(moment),
                "dedup_key": f"{alert_id}:{recipient['recipient_id']}"}

    def eligible_recipients(self, scope: dict) -> list[dict]:
        """Active, registered, permission-holding recipients in exactly this scope."""
        eligible = []
        for recipient in self.store.recipients_for(scope):
            if self.authority is None:
                continue
            try:
                self.authority.require(
                    as_actor(recipient["principal_id"], recipient.get("session_id"),
                             synthetic=self.authority.synthetic),
                    recipient["permission"], farm=scope["farm_id"], plot=scope["plot_id"])
            except Exception:                      # noqa: BLE001 - a revoked authority is
                continue                           # a refusal to notify, not an error
            eligible.append(recipient)
        return eligible

    # -- producer integration ---------------------------------------------- #
    def admit_g02(self, allocation_root: str | None = None, *, opener=None,
                  actor: str = "g02-scheduler", scope=None):
        """Admit every alert-worthy G02 handoff that is not yet an alert. Recovery stays recovery."""
        from services.g04.facts import g02_facts_and_skips, g02_handoff_events

        root = allocation_root or self.g02_root
        if not root:
            raise G04Refused(C.EVIDENCE_NOT_DURABLE,
                             "no G02 allocation root is configured; G04 does not invent handoffs")
        read = g02_handoff_events(root, opener=opener or self.opener)
        if not read.get("available"):
            return {"available": False, "reason": read.get("reason"),
                    "availability": C.FACT_UNAVAILABLE, "admitted": [], "skipped": []}
        # CP01-B: an event this G04 cannot read is skipped *by name*, exactly as an unknown
        # kind already was, instead of being pushed into the P7 envelope to fail there.
        selection = (lambda event: _event_in_scope(event, scope)) if scope is not None else None
        facts, version_skips = g02_facts_and_skips(root, opener=opener or self.opener,
                                                   moment=self._clock(),
                                                   in_selection=selection)
        admitted, skipped = [], list(version_skips)
        for fact in facts:
            if scope is not None and not _in_scope(fact, scope):
                # CP01-A (F-05d) + CP02-P0 (B): a caller that named a scope admits only
                # that scope's facts, and the refusal is *silent*. Naming the skipped event
                # (or counting it) would tell a caller in farm-b that farm-a has handoffs,
                # which is the disclosure this whole boundary exists to prevent.
                continue
            if fact.is_recovery:
                skipped.append({"event_id": fact.source_event_id, "reason": "recovery_evidence"})
                continue
            try:
                result = self.admit(fact, actor=actor)
            except G04Refused as exc:
                skipped.append({"event_id": fact.source_event_id, "reason": exc.code})
                continue
            admitted.append(result.as_json())
        return {"available": True, "admitted": admitted, "skipped": skipped}

    def admit_g03(self, evidence: dict | None, *, capture_id: str | None = None,
                  actor: str = "g03-camera-lifecycle"):
        """Admit G03-derived facts from durable capture evidence supplied by the read boundary."""
        admitted, skipped = [], []
        for fact in g03_facts(evidence, allocation=self.allocation, moment=self._clock()):
            try:
                admitted.append(self.admit(fact, actor=actor).as_json())
            except G04Refused as exc:
                skipped.append({"capture_id": capture_id, "reason": exc.code})
        return {"admitted": admitted, "skipped": skipped}

    def _verify_producer_evidence(self, producer: str, fact: ProducerFact, proof: dict) -> None:
        """Re-derive the fact's origin from the producer's own durable record.

        The proof travels with the derived fact (:func:`services.g04.facts.g03_facts` /
        ``g02_facts`` attach it); this method does not trust it, it re-reads. A label plus a
        plausible-looking dictionary is exactly the fabrication this control exists to refuse.
        """
        if producer == "g03-camera-lifecycle":
            capture_id = str((proof or {}).get("capture_id") or "")
            if not capture_id:
                raise G04Refused(C.PRODUCER_UNVERIFIED,
                                 "a G03 fact must carry the capture it was derived from")
            evidence = self.capture_evidence(capture_id)
            if not evidence:
                raise G04Refused(C.PRODUCER_UNVERIFIED,
                                 f"G03 has no durable capture {capture_id!r}")
            receipt = verified_receipt(evidence)
            if str((proof or {}).get("receipt_sha256") or "") != receipt["bytes_sha256"]:
                raise G04Refused(C.PRODUCER_UNVERIFIED,
                                 "the fact's receipt digest does not match G03's durable receipt")
            scope = receipt.get("scope") or {}
            if str(scope.get("farm") or "") != str(fact.farm) or \
                    str(scope.get("plot") or "") != str(fact.plot):
                raise G04Refused(C.PRODUCER_UNVERIFIED,
                                 "the fact's scope does not correspond to the durable receipt's")
            return
        if producer == "g02-durable-scheduler":
            event_id = str((proof or {}).get("event_id") or "")
            if not event_id:
                raise G04Refused(C.PRODUCER_UNVERIFIED,
                                 "a G02 fact must carry the durable handoff event it came from")
            if not self.g02_root:
                raise G04Refused(C.EVIDENCE_NOT_DURABLE,
                                 "no G02 allocation root is configured; a G02 fact cannot be "
                                 "re-derived, so it is refused rather than believed")
            from services.g04.facts import g02_handoff_events

            events = (g02_handoff_events(self.g02_root, opener=self.opener) or {}).get("events") or []
            if not any(str(event.get("event_id") or "") == event_id for event in events):
                raise G04Refused(C.PRODUCER_UNVERIFIED,
                                 f"G02 has no durable handoff event {event_id!r}")
            return
        raise G04Refused(C.PRODUCER_UNVERIFIED,
                         f"no verifier exists for producer {producer!r}")

    def capture_evidence(self, capture_id: str, *, opener=None) -> dict | None:
        """Read G03's durable capture evidence through G03's own store, on ours/the caller's ledger."""
        if not self.g03_root:
            raise G04Refused(C.EVIDENCE_NOT_DURABLE,
                             "no G03 state root is configured; G04 does not accept a caller-shaped "
                             "projection in its place")
        return g03_capture_evidence(self.g03_root, capture_id, opener=opener or self.opener)

    # -- operator actions --------------------------------------------------- #
    def acknowledge(self, alert_id: str, *, actor: str,
                    expected_version: int | None = None) -> dict:
        alert = self.store.alert(alert_id)
        if alert is None:
            raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
        self._operational(actor, C.PERMISSION_ACT, alert)
        return self.store.acknowledge(alert_id=alert_id, actor=actor_label(actor),
                                      at_utc=iso(self._clock()),
                                      expected_version=expected_version,
                                      authority_mode=self.authority_mode)

    def resolve(self, alert_id: str, *, actor: str, expected_version: int | None = None,
                opener=None) -> dict:
        """Close an incident on durable producer evidence -- which the caller cannot supply.

        R1.1: there is no `evidence=` parameter. G04 reads G02's own audit, verifies the recovery's
        identity with the producer's own function, requires the recovery's source job to be this
        incident's source job, requires the alert's exact scope, and requires the recording to be
        causally after the fault and still current. If G02's contract cannot prove that, resolution
        is refused and the dependency stays open.
        """
        alert = self.store.alert(alert_id)
        if alert is None:
            raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
        if alert["state"] == C.STATE_RESOLVED:
            raise G04Refused(C.ALERT_NOT_OPEN, f"alert {alert_id!r} is already resolved")
        self._operational(actor, C.PERMISSION_ACT, alert)
        if not self.g02_root:
            raise G04Refused(C.EVIDENCE_NOT_DURABLE,
                             "resolution requires durable G02 readback and no G02 allocation root "
                             "is configured; the dependency is G04-DEP-12")
        proof = durable_recovery_evidence(
            allocation_root=self.g02_root, opener=opener or self.opener,
            source_job_id=str(alert["source_record_id"] or ""),
            farm=str(alert["farm_id"]), plot=str(alert["plot_id"]),
            occurred_after_utc=str(alert["first_seen_utc"]), now=self._clock())
        recovery = proof["recovery"]
        payload = {"alert_id": alert_id, "incident_id": alert["incident_id"],
                   "recovery_event_id": recovery["event_id"],
                   "recovery_job_id": recovery["job_id"],
                   "recovery_recorded_at_utc": recovery["recorded_at_utc"],
                   "evidence_authority": proof["authority"],
                   "evidence_version": proof["version"],
                   "actor": actor_label(actor), "authority_mode": self.authority_mode}
        evidence_row = {"evidence_id": f"ev-{_evidence_digest(payload)[:20]}",
                        "evidence_sha256": _evidence_digest(payload),
                        "recovery_event_id": recovery["event_id"],
                        "recovery_job_id": recovery["job_id"],
                        "evidence_authority": proof["authority"],
                        "evidence_version": proof["version"],
                        "durable_read": True,
                        "authority_mode": self.authority_mode}
        return self.store.resolve(alert_id=alert_id, incident_id=alert["incident_id"],
                                  actor=actor_label(actor), at_utc=iso(self._clock()),
                                  evidence=evidence_row,
                                  expected_version=expected_version,
                                  authority_mode=self.authority_mode)

    def mute(self, alert_id: str, *, actor: str, seconds: int,
             expected_version: int | None = None) -> dict:
        """Silence the buzzer for one alert without touching its state or its resolution."""
        alert = self.store.alert(alert_id)
        if alert is None:
            raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
        self._operational(actor, C.PERMISSION_ACT, alert)
        moment = self._clock()
        return self.store.mute(alert_id=alert_id, actor=actor_label(actor),
                               until_utc=iso(moment + timedelta(seconds=int(seconds))),
                               at_utc=iso(moment), expected_version=expected_version,
                               authority_mode=self.authority_mode)

    # -- recipients --------------------------------------------------------- #
    def assign_node(self, *, node_id: str, farm_id: str, plot_id: str, actor: str,
                    device_id: str | None = None) -> dict:
        """Declare a node's operational scope. Device administration, not an alert action."""
        if not isinstance(node_id, str) or not node_id.strip():
            raise G04Refused(C.SCOPE_UNAVAILABLE, "an assignment must name the node it binds")
        if not (farm_id or "").strip() or not (plot_id or "").strip():
            raise G04Refused(C.SCOPE_UNAVAILABLE,
                             "an assignment must declare both the farm and the plot")
        scope = {"farm_id": farm_id, "plot_id": plot_id}
        self._operational(actor, C.PERMISSION_DEVICE, scope)
        # the audit records a principal identity, never a session snapshot
        principal = getattr(actor, "user_id", None) or str(actor)
        return self.store.assign_node(assignment={
            "node_id": node_id, "tenant_id": self.allocation.tenant_id,
            "farm_id": farm_id, "plot_id": plot_id,
            "device_id": device_id or self.allocation.device_id, "state": "ACTIVE"},
            actor=principal)

    def revoke_node(self, *, node_id: str, actor: str) -> dict:
        assignment = self.store.node_assignment(node_id, active_only=False)
        if assignment is None:
            raise G04Refused(C.NODE_NOT_ASSIGNED, f"no assignment for node {node_id!r}")
        self._operational(actor, C.PERMISSION_DEVICE,
                          {"farm_id": assignment["farm_id"], "plot_id": assignment["plot_id"]})
        return self.store.revoke_node(node_id=node_id,
                                      actor=getattr(actor, "user_id", None) or str(actor))

    def node_scope(self, node_id: str) -> dict | None:
        """The authoritative scope of a node, or None. Never derived from a request."""
        assignment = self.store.node_assignment(node_id)
        if assignment is None:
            return None
        return {"farm": assignment["farm_id"], "plot": assignment["plot_id"],
                "device_id": assignment["device_id"], "assigned_by": assignment["assigned_by"],
                "assigned_utc": assignment["assigned_utc"]}

    # -- authoritative readback of health facts ---------------------------------- #
    def verify_health_facts(self, facts: list[ProducerFact], *,
                            moment: datetime | None = None) -> dict[str, dict]:
        """Re-derive each fact from its producer's durable record.

        GC-G06-S01 R1: ``health_evidence`` used to accept a fact because its ``producer`` label was
        in an allowlist, so a complete fabricated health set carrying ``g03-camera-lifecycle`` was
        healthy. A label is a claim; this method is the readback that turns a claim into evidence,
        and it compares the *complete* fact -- kind, scope, source identity, state, availability,
        observation -- with what the producer's own store says.
        """
        moment = moment or self._clock()
        verified: dict[str, dict] = {}
        for fact in facts:
            producer = ((fact.provenance or {}).get("producer") or "").strip()
            proof = (fact.provenance or {}).get("evidence") or {}
            try:
                if producer == "g03-camera-lifecycle":
                    verified[fact_key(fact)] = self._readback_g03(fact, proof, moment)
                elif producer == "g02-durable-scheduler":
                    verified[fact_key(fact)] = self._readback_g02(fact, proof, moment)
                else:
                    continue      # unverifiable producer: never health, and that is the answer
            except G04Refused:
                continue
        return verified

    def _readback_g03(self, fact: ProducerFact, proof: dict, moment: datetime) -> dict:
        """A G03 fact counts only if G03's durable capture re-derives the same fact."""
        capture_id = str((proof or {}).get("capture_id") or "")
        if not capture_id:
            raise G04Refused(C.PRODUCER_EVIDENCE_MISMATCH, "the fact names no durable capture")
        evidence = self.capture_evidence(capture_id)
        if not evidence:
            raise G04Refused(C.PRODUCER_EVIDENCE_MISMATCH, f"no capture {capture_id!r}")
        if fact.source_record_id and fact.source_record_id != capture_id:
            # the fact's stated origin must be the record it points at
            raise G04Refused(C.PRODUCER_EVIDENCE_MISMATCH,
                             "the fact's source record is not the capture its evidence names")
        derived = g03_facts(evidence, allocation=self.allocation, moment=moment)
        for candidate in derived:
            if fact_key(candidate) == fact_key(fact):
                receipt = verified_receipt(evidence)
                return {"producer": "g03-camera-lifecycle", "capture_id": capture_id,
                        "receipt_sha256": receipt["bytes_sha256"],
                        "stage": evidence.get("stage"), "kind": fact.kind}
        raise G04Refused(
            C.PRODUCER_EVIDENCE_MISMATCH,
            "the durable capture does not derive this fact (a receipt for one condition cannot "
            "establish another)")

    def _readback_g02(self, fact: ProducerFact, proof: dict, moment: datetime) -> dict:
        """A G02 fact counts only if G02's durable ledger contains the same handoff."""
        from services.g04.facts import g02_facts, g02_handoff_events

        event_id = str((proof or {}).get("event_id") or "")
        if not event_id:
            raise G04Refused(C.PRODUCER_EVIDENCE_MISMATCH, "the fact names no durable handoff")
        if not self.g02_root:
            raise G04Refused(C.EVIDENCE_NOT_DURABLE,
                             "no G02 allocation root is configured; the fact cannot be re-derived")
        # the read happens on *our* ledger when the caller supplied none, so the census stays honest
        if fact.source_event_id != event_id:
            # the fact must point at the handoff it claims: an event id that names a different
            # record is a claim about evidence the fact does not have
            raise G04Refused(C.PRODUCER_EVIDENCE_MISMATCH,
                             "the fact's source event is not the handoff its evidence names")
        derived = g02_facts(self.g02_root, opener=self.opener or self.store.opener, moment=moment)
        for candidate in derived:
            if fact_key(candidate) == fact_key(fact):
                return {"producer": "g02-durable-scheduler", "event_id": event_id,
                        "kind": fact.kind, "job_id": candidate.source_record_id}
        raise G04Refused(
            C.PRODUCER_EVIDENCE_MISMATCH,
            "the durable G02 ledger does not contain this handoff with this scope, kind, source "
            "identity and state")

    def register_recipient(self, *, recipient_id: str, principal_id: str, farm_id: str,
                           plot_id: str, actor, channel: str = "fcm",
                           principal_session: str | None = None) -> dict:
        scope = {"farm_id": farm_id, "plot_id": plot_id}
        # administrative act: registering who may be notified is OWNER-only, not an operational act
        self._operational(actor, C.PERMISSION_NOTIFY, scope)
        synthetic = bool(self.authority and self.authority.synthetic)
        self.authority.require(as_actor(principal_id, principal_session, synthetic=synthetic),
                               C.PERMISSION_READ, farm=farm_id, plot=plot_id)
        return self.store.register_recipient(recipient={
            "recipient_id": recipient_id, "principal_id": principal_id,
            "tenant_id": self.allocation.tenant_id, "farm_id": farm_id, "plot_id": plot_id,
            "permission": C.PERMISSION_READ, "registered_utc": iso(self._clock()),
            "channel": channel, "authority_mode": self.authority_mode,
            "session_id": principal_session})

    def revoke_recipient(self, *, recipient_id: str, actor: str) -> dict:
        recipient = self.store.recipient(recipient_id)
        if recipient is None:
            raise G04Refused(C.RECIPIENT_NOT_REGISTERED, f"no recipient {recipient_id!r}")
        self._operational(actor, C.PERMISSION_NOTIFY, recipient)
        return self.store.revoke_recipient(recipient_id=recipient_id, actor=actor_label(actor),
                                           at_utc=iso(self._clock()),
                                           authority_mode=self.authority_mode)

    # -- outbox worker ------------------------------------------------------ #
    def _dispatch_permitted(self, notification: dict) -> tuple[bool, str]:
        """Revalidate registration *and* current authority for this very intent (R1.3)."""
        recipient = self.store.recipient(notification["recipient_id"])
        if recipient is None:
            return False, C.RECIPIENT_NOT_REGISTERED
        if recipient["state"] != "ACTIVE":
            return False, C.RECIPIENT_REVOKED
        if owner_scope_mismatch(recipient, notification):
            return False, C.SCOPE_MISMATCH
        if self.authority is None:
            return False, C.AUTHORITY_UNAVAILABLE
        try:
            self.authority.require(
                as_actor(recipient["principal_id"], recipient.get("session_id"),
                         synthetic=self.authority.synthetic),
                recipient["permission"], farm=notification["farm_id"],
                plot=notification["plot_id"])
        except G04Refused as exc:
            return False, exc.code
        return True, ""

    def worker_pass(self, *, worker_id: str, dispatcher=None, limit: int = 16) -> dict:
        """Claim due notifications, revalidate each, and report honest per-item status."""
        moment = self._clock()
        recovered = self.store.expire_leases(moment=moment)
        # CP02: an absolute bound on the claim. Settled before anything is claimed, so an expired
        # notification can never be picked up and delivered late.
        expired = self.store.settle_stale_claims(moment=moment, ttl_s=C.NOTIFICATION_CLAIM_TTL_S)
        claimed = self.store.claim_due(moment=moment, worker_id=worker_id,
                                       lease_s=C.DELIVERY_LEASE_S, limit=limit)
        results, refused = [], []
        for notification in claimed:
            permitted, reason = self._dispatch_permitted(notification)
            if not permitted:
                settled = self.store.record_attempt(
                    notification_id=notification["notification_id"], worker_id=worker_id,
                    outcome=C.PROVIDER_ERROR, moment=moment,
                    lease_token=notification.get("lease_token"),
                    lease_epoch=notification.get("lease_epoch"),
                    detail={"error": reason, "dispatch_refused": True,
                            "attempts_not_counted_against_provider": True})
                refused.append({"notification_id": notification["notification_id"],
                                "reason": reason})
                results.append(settled)
                continue
            if dispatcher is None:
                results.append(self.store.record_attempt(
                    notification_id=notification["notification_id"], worker_id=worker_id,
                    outcome=C.PROVIDER_UNAVAILABLE, moment=moment,
                    lease_token=notification.get("lease_token"),
                    lease_epoch=notification.get("lease_epoch"),
                    detail={"error": "no dispatcher configured for this allocation"}))
                continue
            try:
                outcome = dispatcher.send(notification)
            except Exception as exc:                   # noqa: BLE001 - a provider that raises is
                outcome = {"outcome": C.PROVIDER_ERROR,       # a provider that failed
                           "detail": {"error": f"{type(exc).__name__}: {exc}"}}
            outcome = outcome or {"outcome": C.PROVIDER_UNAVAILABLE}
            results.append(self.store.record_attempt(
                notification_id=notification["notification_id"], worker_id=worker_id,
                outcome=outcome.get("outcome", C.PROVIDER_UNAVAILABLE), moment=moment,
                lease_token=notification.get("lease_token"),
                lease_epoch=notification.get("lease_epoch"),
                provider_ref=outcome.get("provider_ref"),
                detail=outcome.get("detail") or {}))
        return {"worker_id": worker_id, "recovered_leases": recovered,
                "claimed": len(claimed), "results": results, "refused": refused,
                "expired": expired}

    # -- indicator intent --------------------------------------------------- #
    def indicator_intent(self, *, node_id: str, facts: list[ProducerFact],
                         capture_id: str | None = None, moment: datetime | None = None,
                         farm_id: str | None = None, plot_id: str | None = None) -> dict:
        """Decide what the node *would* be told. Software intent only: no GPIO, no firmware.

        red    -- an open S1 alert in the node's scope whose mute has expired;
        yellow -- a **durable G03 receipt** in the node's scope, inside the absolute two-second
                  window that starts at the receipt, with inference not completed;
        green  -- the complete applicable set of fresh, attributed, in-scope health facts and no
                  open alert in scope;
        unknown-- otherwise. Absence of evidence is never green, and a caller-shaped projection is
                  never a receipt.
        """
        if not isinstance(node_id, str) or not node_id.strip():
            raise G04Refused(C.SCOPE_UNAVAILABLE,
                             "an indicator intent must name the node it is intended for")
        moment = moment or self._clock()
        # -- authoritative node scope ---------------------------------------- #
        # The node's operational scope is an assignment made by an authorized act, not the caller's
        # request and not a scope read off the evidence. In the operational mode an unassigned node
        # has no scope to report on, and a caller cannot supply one by asking for it.
        assignment = self.node_scope(node_id)
        if self.strict_provenance:
            if self.node_scopes:
                raise G04Refused(
                    C.NODE_SCOPE_UNDECLARED,
                    "a fixture node map is not an authoritative assignment; the operational mode "
                    "reads the durable assignment instead")
            if assignment is None:
                raise G04Refused(
                    C.NODE_NOT_ASSIGNED,
                    f"node {node_id!r} has no authoritative (farm, plot) assignment; G04 will not "
                    f"report on a scope nobody declared")
            if (farm_id is not None and farm_id != assignment["farm"]) or \
                    (plot_id is not None and plot_id != assignment["plot"]):
                raise G04Refused(
                    C.SCOPE_MISMATCH,
                    f"node {node_id!r} is assigned to {assignment['farm']}/{assignment['plot']}, "
                    f"not {farm_id}/{plot_id}")
            farm_id, plot_id = assignment["farm"], assignment["plot"]
        elif self.node_scopes:
            declared = self.node_scopes.get(node_id)
            if declared is None:
                raise G04Refused(C.NODE_SCOPE_UNDECLARED,
                                 f"node {node_id!r} has no declared (farm, plot) correspondence")
            declared_farm, declared_plot = declared
            if farm_id is None and plot_id is None:
                farm_id, plot_id = declared_farm, declared_plot
            elif (farm_id, plot_id) != (declared_farm, declared_plot):
                raise G04Refused(C.SCOPE_MISMATCH,
                                 f"node {node_id!r} belongs to {declared_farm}/{declared_plot}, "
                                 f"not {farm_id}/{plot_id}")
        elif farm_id is None and plot_id is None:
            # Relaxed (synthetic) mode only: the evidence may declare the scope itself, and only
            # unanimously. An operational caller never reaches this branch.
            declared = {(fact.farm, fact.plot) for fact in facts
                        if fact.availability != C.FACT_UNAVAILABLE}
            if len(declared) > 1:
                raise G04Refused(C.SCOPE_MISMATCH,
                                 f"the evidence declares {sorted(declared)}; an indicator intent "
                                 f"must correspond to exactly one (farm, plot)")
            if declared:
                farm_id, plot_id = next(iter(declared))
            elif facts:
                raise G04Refused(C.SCOPE_UNAVAILABLE,
                                 "none of the evidence declares a (farm, plot); G04 does not "
                                 "invent the scope an indicator reports on")
        open_alerts = [alert for alert in self.store.alerts(states=C.OPEN_STATES)
                       if alert["tenant_id"] == self.allocation.tenant_id
                       and (farm_id is None or alert["farm_id"] == farm_id)
                       and (plot_id is None or alert["plot_id"] == plot_id)]
        critical = [alert for alert in open_alerts if alert["severity"] == C.SEVERITY_S1]
        unmuted_critical = [alert for alert in critical if not _muted(alert, moment)]
        # GC-G06-S01 R1: the operational boundary re-derives every health fact from its producer's
        # durable record. Allowlist membership is not evidence: a complete fabricated set carrying a
        # verified producer's label used to be healthy.
        readback = self.verify_health_facts(facts, moment=moment) if self.strict_provenance else {}
        health = health_evidence(facts, allocation=self.allocation, farm_id=farm_id,
                                 plot_id=plot_id, now=moment,
                                 verified_producers_only=self.strict_provenance,
                                 verified_facts=set(readback))
        health["producer_readback"] = {"verified": sorted(readback.values(), key=lambda item: (
            item.get("kind") or "", item.get("capture_id") or item.get("event_id") or "")),
            "sensor_producer": (None if readback else C.SENSOR_PRODUCER_UNAVAILABLE),
            "unverifiable_producers": list(C.UNVERIFIED_PRODUCERS)}

        receipt, receipt_detail = self._verified_receipt(capture_id, farm_id=farm_id,
                                                         plot_id=plot_id, moment=moment)
        yellow = bool(receipt) and yellow_eligible(receipt) and _inside_window(receipt, moment)

        if critical:
            colour, reason, alert_id = C.COLOUR_RED, "OPEN_S1_ALERT", critical[0]["alert_id"]
        elif yellow:
            colour, reason, alert_id = (C.COLOUR_YELLOW,
                                        "DURABLE_RECEIPT_AWAITING_INFERENCE", None)
        elif open_alerts:
            colour, reason, alert_id = C.COLOUR_RED, "OPEN_ALERT", open_alerts[0]["alert_id"]
        elif health["healthy"]:
            # green requires re-derived evidence in the operational mode; in the synthetic mode the
            # relaxed readback simply has nothing to add
            colour, reason, alert_id = C.COLOUR_GREEN, "CONDITIONS_HEALTHY_AND_FRESH", None
        else:
            colour, reason, alert_id = C.COLOUR_UNKNOWN, "INSUFFICIENT_EVIDENCE", None

        buzzer = C.BUZZER_CRITICAL if unmuted_critical else C.BUZZER_SILENT
        intent = {"intent_id": f"ind-{uuid.uuid4().hex[:20]}", "node_id": node_id,
                  "colour": colour, "buzzer": buzzer, "reason": reason, "alert_id": alert_id,
                  "created_utc": iso(moment),
                  "expires_utc": (_receipt_window_end(receipt) if colour == C.COLOUR_YELLOW
                                  else None),
                  "muted_until_utc": (critical[0].get("muted_until_utc") if critical else None),
                  "detail": {"health": health,
                             "receipt": receipt_detail,
                             "receipt_verified": bool(receipt),
                             "receipt_at_utc": (receipt or {}).get("receipt_at_utc"),
                             "inference_started": not yellow_eligible(receipt),
                             "buzzer_source": ("unmuted-criticals:" +
                                               ",".join(sorted(alert["alert_id"]
                                                               for alert in unmuted_critical))
                                               if unmuted_critical else "none"),
                             "mute_is_a_resolution": False,
                             "node_scope": {"farm": farm_id, "plot": plot_id},
                             "physical_actuation_performed": False}}
        return self.store.record_indicator(intent=intent)

    def _verified_receipt(self, capture_id: str | None, *, farm_id: str | None,
                          plot_id: str | None, moment: datetime) -> tuple[dict, dict]:
        """Read the durable receipt ourselves and check it belongs to this node (R1.2)."""
        detail = {"capture_id": capture_id, "source": None, "verified": False, "reason": None}
        if not capture_id:
            detail["reason"] = "NO_CAPTURE_REFERENCED"
            return {}, detail
        try:
            evidence = self.capture_evidence(capture_id)
        except G04Refused as exc:
            detail["reason"] = exc.code
            return {}, detail
        if not evidence:
            detail["reason"] = "NO_DURABLE_EVIDENCE"
            return {}, detail
        try:
            receipt = verified_receipt(evidence)
            verify_receipt_claim(evidence, {"capture_id": capture_id})
        except G04Refused as exc:
            detail["reason"] = exc.code
            return {}, detail
        scope = receipt.get("scope") or {}
        if farm_id is not None and str(scope.get("farm") or "") != str(farm_id):
            detail["reason"] = C.RECEIPT_SCOPE_MISMATCH
            return {}, detail
        if plot_id is not None and str(scope.get("plot") or "") != str(plot_id):
            detail["reason"] = C.RECEIPT_SCOPE_MISMATCH
            return {}, detail
        if receipt.get("receipt_at_utc") is None:
            detail["reason"] = "RECEIPT_TIMESTAMP_UNKNOWN"
            return {}, detail
        detail.update({"source": receipt.get("authority"), "verified": True,
                       "scope": scope, "receipt_id": receipt.get("receipt_id"),
                       "bytes_sha256": receipt.get("bytes_sha256"),
                       "stage": receipt.get("stage")})
        receipt = {**receipt, "stage": evidence.get("stage"),
                   "job_state": evidence.get("job_state")}
        return receipt, detail

    # -- reporting ---------------------------------------------------------- #
    def summary(self) -> dict:
        reconciliation = self.store.reconcile(moment=self._clock())
        return {"allocation": self.allocation.tenant_id, **reconciliation,
                "authority_mode": self.authority_mode,
                "open_by_severity": self._counts(self.store.alerts(states=C.OPEN_STATES),
                                                "severity"),
                "delivery_states": self._counts(self.store.notifications(), "state")}

    @staticmethod
    def _counts(rows: list[dict], key: str) -> dict:
        counts: dict[str, int] = {}
        for row in rows:
            counts[row[key]] = counts.get(row[key], 0) + 1
        return dict(sorted(counts.items()))


def owner_scope_mismatch(recipient: dict, notification: dict) -> bool:
    """A recipient outside the intent's scope may not receive it, whatever the queue says."""
    return (recipient["tenant_id"] != notification["tenant_id"]
            or recipient["farm_id"] != notification["farm_id"]
            or recipient["plot_id"] != notification["plot_id"])


def _muted(alert: dict, moment: datetime) -> bool:
    until = parse_utc(alert.get("muted_until_utc"))
    return bool(until and until > moment)


def _receipt_window_end(receipt: dict) -> str | None:
    at = parse_utc(receipt.get("receipt_at_utc"))
    if at is None:
        return None
    return iso(at + timedelta(seconds=C.YELLOW_DURATION_SECONDS))


def _inside_window(receipt: dict, moment: datetime) -> bool:
    at = parse_utc(receipt.get("receipt_at_utc"))
    if at is None:
        return False
    return at <= moment <= at + timedelta(seconds=C.YELLOW_DURATION_SECONDS)


def _candidate_failure_code(exc: Exception) -> str:
    """Which failure is this, really? (CP01-B)

    The pinned P7 envelope raises two `ValueError` subclasses that mean different things:
    ``ScopeUnavailable`` (the allocation scope it was handed is blank) and ``EvidenceError``
    (a blank source identity, or a state outside the family's bounded vocabulary). Anything
    else is an adapter failure, not a producer-vocabulary failure. Classification is by the
    pinned module's own class names, so no P7 bytes are copied or reinterpreted.
    """
    name = type(exc).__name__
    if name == "ScopeUnavailable":
        return C.SCOPE_UNAVAILABLE
    if name == "EvidenceError":
        text = str(exc)
        if "must be nonempty text" in text:
            return C.FACT_IDENTITY_INCOMPLETE
        return C.FACT_VOCABULARY_MISMATCH
    return C.FACT_ADAPTER_FAILED


def _event_in_scope(event: dict, scope) -> bool:
    """Does one raw G02 handoff event fall inside the caller's explicit selection?"""
    farm, plot = scope
    if farm in (None, "", "*"):
        return True
    authority = event.get("authority_scope") or {}
    if str(authority.get("farm") or "") != str(farm):
        return False
    if plot in (None, ""):
        return True
    return str(authority.get("plot") or "") == str(plot)


def _in_scope(fact, scope) -> bool:
    """Does one producer fact fall inside the caller's explicit (farm, plot) selection?"""
    farm, plot = scope
    if farm in (None, "", "*"):
        return True
    if (fact.farm or "") != farm:
        return False
    if plot in (None, ""):
        return True
    return (fact.plot or "") == plot


__all__ = ["AlertLifecycle", "Admission", "owner_scope_mismatch", "utc_now"]
