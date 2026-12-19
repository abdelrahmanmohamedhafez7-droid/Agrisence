"""The G04 lifecycle: admission, dedup, suppression, ack, evidence-gated resolution, outbox fan-out.

The correspondence that makes this component an alerting system rather than a table of rows:

* **the dedup key comes from P7's pinned candidate identity** (source identity, state excluded),
  so the same producer event cannot become two alerts by replaying it with a different state;
* **an acknowledgement is not a resolution** -- `acknowledge` records who saw what and leaves the
  incident open; only `resolve`, with recovery evidence that came from a producer, closes it;
* **a resolution needs evidence that G04 did not author**: a `g02_recovery` fact read out of G02's
  durable audit, whose scope matches the alert's. There is no API to resolve an alert by saying so;
* **suppression never hides**: a suppressed admission increments a counter and writes audit, and
  the alert stays in its state. Mute silences the buzzer, not the alert;
* **mute is independent of resolution** and vice versa: muting an open alert leaves it open,
  resolving it clears the mute.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from services.g04 import constants as C
from services.g04 import p7_adoption
from services.g04.errors import G04Refused
from services.g04.facts import (AllocationScope, ProducerFact, green_conditions, iso, parse_utc,
                                receipt_window_expired, utc_now, yellow_eligible)

INCIDENT_PREFIX = "inc-"
ALERT_PREFIX = "alr-"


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

    def __init__(self, store, *, allocation: AllocationScope, authority=None, clock=None) -> None:
        self.store = store
        self.allocation = allocation
        self.authority = authority
        self._clock = clock or store.clock

    # -- authority --------------------------------------------------------- #
    def _require(self, actor, permission: str, scope: dict) -> None:
        if self.authority is None:
            return
        try:
            self.authority.require(actor, permission, farm=scope.get("farm_id"),
                                   plot=scope.get("plot_id"))
        except Exception as exc:                       # noqa: BLE001 - translated, not masked
            code = (C.AUTHORITY_NOT_HELD if "revok" not in str(exc).lower()
                    else "AUTHORITY_REVOKED")
            raise G04Refused(code, f"{permission} at {scope.get('farm_id')}/"
                                   f"{scope.get('plot_id')}: {exc}") from exc

    # -- admission ---------------------------------------------------------- #
    def admit(self, fact: ProducerFact, *, actor: str = "g04-producer") -> Admission:
        """Admit one producer fact. Refuses rather than guesses where evidence is missing."""
        if fact.kind not in C.FACT_SEVERITY:
            raise G04Refused(C.UNKNOWN_FACT_KIND,
                             f"{fact.kind!r} is not a fact G04 accepts as an alert cause")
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
        if fact.availability == C.FACT_STALE:
            raise G04Refused(C.FACT_STALE_REFUSED, "a stale producer fact is not a live cause")

        scope = fact.scope(self.allocation)
        self._require(actor, C.PERMISSION_ACT, scope)
        try:
            candidate = p7_adoption.build_candidate(
                scope, source_family=fact.source_family, record_id=fact.source_record_id,
                event_id=fact.source_event_id, state=fact.source_state)
        except Exception as exc:                       # noqa: BLE001 - P7's own vocabulary
            raise G04Refused(                          # refusal, translated at the boundary
                C.FACT_VOCABULARY_MISMATCH,
                f"the pinned P7 adapter rejected this fact for {fact.source_family!r}: {exc}"
            ) from exc
        # P7's deterministic candidate identity: scope + producer-owned source identity, state
        # deliberately excluded, so a conflicting replay cannot masquerade as a new event
        dedup_key = candidate.candidate_id
        severity = C.FACT_SEVERITY[fact.kind]
        fingerprint = _evidence_digest({"severity": severity, "state": fact.source_state,
                                        "kind": fact.kind,
                                        "evidence_sha256": candidate.evidence_sha256})

        existing = self.store.alert_by_dedup(dedup_key)
        if existing is not None:
            suppressed = existing["state"] not in C.OPEN_STATES
            updated = self.store.record_repeat(
                alert_id=existing["alert_id"], at_utc=iso(moment),
                occurrences=int(existing["occurrences"]) + 1, severity=severity,
                fingerprint=fingerprint, actor=actor, suppressed=suppressed)
            return Admission(alert=updated, duplicate=True, suppressed=suppressed,
                             notifications=[])

        window_start = moment - timedelta(seconds=C.DEDUP_WINDOW_S)
        stormed = self.store.admissions_since(scope, iso(window_start)) >= C.STORM_LIMIT
        if stormed:
            # storm policy: the admission still becomes an alert (so the fact is not lost) but it
            # is marked suppressed and owes no notifications -- amplification is what a storm
            # policy must prevent, and silence would lose the first cause of the storm
            pass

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
        return Admission(alert=stored, duplicate=False, suppressed=stormed,
                         notifications=[n["notification_id"] for n in notifications])

    def _notification_row(self, alert_id: str, recipient: dict, moment: datetime) -> dict:
        return {"notification_id": f"ntf-{uuid.uuid4().hex[:20]}", "recipient_id":
                recipient["recipient_id"], "channel": recipient.get("channel") or "fcm",
                "next_attempt_utc": iso(moment), "created_utc": iso(moment),
                "dedup_key": f"{alert_id}:{recipient['recipient_id']}"}

    def eligible_recipients(self, scope: dict) -> list[dict]:
        """Active, registered, permission-holding recipients in exactly this scope."""
        eligible = []
        for recipient in self.store.recipients_for(scope):
            if self.authority is not None:
                try:
                    self.authority.require(recipient["principal_id"], recipient["permission"],
                                           farm=scope["farm_id"], plot=scope["plot_id"])
                except Exception:                      # noqa: BLE001 - a revoked authority is
                    continue                           # a refusal to notify, not an error
            eligible.append(recipient)
        return eligible

    # -- producer integration ---------------------------------------------- #
    def admit_g02(self, allocation_root: str, *, opener=None, actor: str = "g02-scheduler"):
        """Admit every alert-worthy G02 handoff that is not yet an alert. Recovery stays recovery."""
        from services.g04.facts import g02_handoff_events, g02_facts

        read = g02_handoff_events(allocation_root, opener=opener)
        if not read.get("available"):
            return {"available": False, "reason": read.get("reason"),
                    "availability": C.FACT_UNAVAILABLE, "admitted": [], "skipped": []}
        admitted, skipped = [], []
        for fact in g02_facts(allocation_root, opener=opener, moment=self._clock()):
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
        from services.g04.facts import g03_facts

        admitted, skipped = [], []
        for fact in g03_facts(evidence, allocation=self.allocation, moment=self._clock()):
            try:
                admitted.append(self.admit(fact, actor=actor).as_json())
            except G04Refused as exc:
                skipped.append({"capture_id": capture_id, "reason": exc.code})
        return {"admitted": admitted, "skipped": skipped}

    # -- operator actions --------------------------------------------------- #
    def acknowledge(self, alert_id: str, *, actor: str) -> dict:
        alert = self.store.alert(alert_id)
        if alert is None:
            raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
        if alert["state"] != C.STATE_ACTIVE:
            raise G04Refused(C.ALERT_NOT_OPEN, f"alert {alert_id!r} is {alert['state']}")
        self._require(actor, C.PERMISSION_ACT, alert)
        return self.store.acknowledge(alert_id=alert_id, actor=actor, at_utc=iso(self._clock()))

    def resolve(self, alert_id: str, *, actor: str, evidence: list[ProducerFact]) -> dict:
        """Close an incident, but only on recovery evidence a producer actually emitted."""
        alert = self.store.alert(alert_id)
        if alert is None:
            raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
        if alert["state"] == C.STATE_RESOLVED:
            raise G04Refused(C.ALERT_NOT_OPEN, f"alert {alert_id!r} is already resolved")
        self._require(actor, C.PERMISSION_ACT, alert)
        matches = [fact for fact in evidence or []
                   if fact.is_recovery and fact.availability == C.FACT_AVAILABLE
                   and fact.farm == alert["farm_id"] and (fact.plot or "plot-unspecified")
                   == alert["plot_id"]
                   and (fact.provenance or {}).get("producer")]
        if not matches:
            raise G04Refused(
                C.RESOLUTION_EVIDENCE_REQUIRED,
                "resolution requires a producer-emitted recovery fact for this scope; an operator "
                "statement or an acknowledgement is not recovery evidence")
        fact = matches[0]
        payload = {"alert_id": alert_id, "incident_id": alert["incident_id"],
                   "recovery_event_id": fact.source_event_id,
                   "recovery_producer": fact.provenance.get("producer"),
                   "observed_at_utc": fact.observed_at_utc, "actor": actor}
        evidence_row = {"evidence_id": f"ev-{_evidence_digest(payload)[:20]}",
                        "evidence_sha256": _evidence_digest(payload),
                        "recovery_event_id": fact.source_event_id,
                        "recovery_producer": fact.provenance.get("producer")}
        return self.store.resolve(alert_id=alert_id, incident_id=alert["incident_id"],
                                  actor=actor, at_utc=iso(self._clock()), evidence=evidence_row)

    def mute(self, alert_id: str, *, actor: str, seconds: int) -> dict:
        """Silence the buzzer for one alert without touching its state or its resolution."""
        alert = self.store.alert(alert_id)
        if alert is None:
            raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
        self._require(actor, C.PERMISSION_ACT, alert)
        moment = self._clock()
        return self.store.mute(alert_id=alert_id, actor=actor,
                               until_utc=iso(moment + timedelta(seconds=int(seconds))),
                               at_utc=iso(moment))

    # -- recipients --------------------------------------------------------- #
    def register_recipient(self, *, recipient_id: str, principal_id: str, farm_id: str,
                           plot_id: str, actor: str,
                           channel: str = "fcm") -> dict:
        scope = {"farm_id": farm_id, "plot_id": plot_id}
        self._require(actor, C.PERMISSION_ACT, scope)
        return self.store.register_recipient(recipient={
            "recipient_id": recipient_id, "principal_id": principal_id,
            "tenant_id": self.allocation.tenant_id, "farm_id": farm_id, "plot_id": plot_id,
            "permission": C.PERMISSION_READ, "registered_utc": iso(self._clock()),
            "channel": channel})

    def revoke_recipient(self, *, recipient_id: str, actor: str) -> dict:
        recipient = self.store.recipient(recipient_id)
        if recipient is None:
            raise G04Refused(C.RECIPIENT_NOT_REGISTERED, f"no recipient {recipient_id!r}")
        self._require(actor, C.PERMISSION_ACT, recipient)
        return self.store.revoke_recipient(recipient_id=recipient_id, actor=actor,
                                           at_utc=iso(self._clock()))

    # -- outbox worker ------------------------------------------------------ #
    def worker_pass(self, *, worker_id: str, dispatcher=None, limit: int = 16) -> dict:
        """Claim due notifications and report honest per-item status; never fabricate delivery."""
        moment = self._clock()
        recovered = self.store.expire_leases(moment=moment)
        claimed = self.store.claim_due(moment=moment, worker_id=worker_id,
                                       lease_s=C.DELIVERY_LEASE_S, limit=limit)
        results = []
        for notification in claimed:
            if dispatcher is None:
                # no provider configured is a *provider-unavailable* outcome, and it is recorded
                # as one: it is neither a delivery nor a silently abandoned lease
                results.append(self.store.record_attempt(
                    notification_id=notification["notification_id"], worker_id=worker_id,
                    outcome=C.PROVIDER_UNAVAILABLE, moment=moment,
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
                provider_ref=outcome.get("provider_ref"),
                detail=outcome.get("detail") or {}))
        return {"worker_id": worker_id, "recovered_leases": recovered,
                "claimed": len(claimed), "results": results}

    # -- indicator intent --------------------------------------------------- #
    def indicator_intent(self, *, node_id: str, facts: list[ProducerFact],
                         projection: dict | None = None, moment: datetime | None = None,
                         farm_id: str | None = None, plot_id: str | None = None) -> dict:
        """Decide what the node *would* be told. Software intent only: no GPIO, no firmware.

        red    -- an open S1 alert in this allocation;
        yellow -- a verified durable upload receipt whose inference has not completed, for the
                  two-second window that starts at the receipt;
        green  -- required conditions healthy and fresh, with at least one producer fact standing
                  behind that claim;
        unknown-- otherwise. Absence of evidence is never green, and an inference completion is
                  never the trigger for yellow.
        """
        if not isinstance(node_id, str) or not node_id.strip():
            raise G04Refused(C.SCOPE_UNAVAILABLE,
                             "an indicator intent must name the node it is intended for")
        moment = moment or self._clock()
        # the node's own scope, when the caller names one: an alert on another plot must not
        # turn this node red, and a node with no stated scope is only ever bound by its tenant
        open_alerts = [alert for alert in self.store.alerts(states=C.OPEN_STATES)
                       if alert["tenant_id"] == self.allocation.tenant_id
                       and (farm_id is None or alert["farm_id"] == farm_id)
                       and (plot_id is None or alert["plot_id"] == plot_id)]
        critical = [alert for alert in open_alerts if alert["severity"] == C.SEVERITY_S1]
        muted = any(alert.get("muted_until_utc")
                    and (parse_utc(alert["muted_until_utc"]) or moment) > moment
                    for alert in critical)
        health = green_conditions(facts, allocation=self.allocation, moment=moment)
        receipt = (projection or {}).get("receipt") or {}
        receipt_at = receipt.get("receipt_at_utc")
        yellow = (yellow_eligible(projection) and bool(receipt)
                  and not receipt_window_expired(receipt_at, moment))
        if critical:
            colour, reason, alert_id = C.COLOUR_RED, "OPEN_S1_ALERT", critical[0]["alert_id"]
        elif yellow:
            colour, reason, alert_id = (C.COLOUR_YELLOW, "DURABLE_RECEIPT_AWAITING_INFERENCE",
                                        None)
        elif health["healthy"] and not open_alerts:
            colour, reason, alert_id = C.COLOUR_GREEN, "CONDITIONS_HEALTHY_AND_FRESH", None
        elif open_alerts:
            colour, reason, alert_id = C.COLOUR_RED, "OPEN_ALERT", open_alerts[0]["alert_id"]
        else:
            colour, reason, alert_id = (C.COLOUR_UNKNOWN, "INSUFFICIENT_EVIDENCE", None)
        buzzer = C.BUZZER_SILENT
        if critical and not muted:
            buzzer = C.BUZZER_CRITICAL
        intent = {"intent_id": f"ind-{uuid.uuid4().hex[:20]}", "node_id": node_id,
                  "colour": colour, "buzzer": buzzer, "reason": reason, "alert_id": alert_id,
                  "created_utc": iso(moment),
                  "expires_utc": (iso(moment + timedelta(seconds=C.YELLOW_DURATION_SECONDS))
                                  if colour == C.COLOUR_YELLOW else None),
                  "muted_until_utc": (critical[0].get("muted_until_utc") if critical else None),
                  "detail": {"health": health,
                             "receipt_verified": bool(receipt),
                             "receipt_at_utc": receipt_at,
                             "inference_started": not yellow_eligible(projection),
                             "mute_is_a_resolution": False,
                             "physical_actuation_performed": False}}
        return self.store.record_indicator(intent=intent)

    # -- reporting ---------------------------------------------------------- #
    def summary(self) -> dict:
        reconciliation = self.store.reconcile(moment=self._clock())
        return {"allocation": self.allocation.tenant_id, **reconciliation,
                "open_by_severity": self._counts(self.store.alerts(states=C.OPEN_STATES),
                                                "severity"),
                "delivery_states": self._counts(self.store.notifications(), "state")}

    @staticmethod
    def _counts(rows: list[dict], key: str) -> dict:
        counts: dict[str, int] = {}
        for row in rows:
            counts[row[key]] = counts.get(row[key], 0) + 1
        return dict(sorted(counts.items()))


__all__ = ["AlertLifecycle", "Admission", "utc_now"]
