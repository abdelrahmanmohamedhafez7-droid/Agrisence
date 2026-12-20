"""G04's A6 accounting: one shared accepted ledger, declared population, and a real verdict.

G03's CP02 defect is the reason this module exists in this shape: a `ManagedSqliteOpener`
constructed per store and thrown away proves nothing about what the accepted instrumentation saw.
So G04 builds **one** ledger, hands that *same instance* to the G04 store, to G02's read path and
to G03's projection, declares the expected population before the run, executes the operational
sequence, and asks the accepted reconciler (`qualify_campaign`) for the verdict.

Three classes, declared rather than merged:

* **reconciled** -- this component's own database (`g04-state-*`);
* **delegated** -- producer databases G04 reads but does not own (`g04-g02-handoff-read`, G03's
  own read operations). Visible in the population, believed by whoever owns the store;
* **excluded by exclusion** -- nothing. G04 has no byte store and no object path, so it declares
  no excluded class at all rather than inventing one to look complete.
"""
from __future__ import annotations

import os

from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener, qualify_campaign
from services.g04 import constants as C
from services.g04.facts import (AllocationScope, ProducerFact, g03_capture_evidence,
                                iso, parse_utc, utc_now, yellow_eligible)
from services.g04.lifecycle import AlertLifecycle
from services.g04.store import G04Store

G04_STORE_PLAN = {
    C.OP_G04_STATE_WRITE: "the G04 state database, written through BEGIN IMMEDIATE",
    C.OP_G04_STATE_READ: "the G04 state database, read on a query_only connection",
}

#: Producer stores G04 reads. Declared so they are visible; reconciled by their owners.
G04_DELEGATED_PLAN = {
    C.OP_G02_HANDOFF_READ: "G02",
    C.OP_G03_STATE_READ: "G03",
}

G04_CLASSES = ("g04_store_reconciled", "producer_store_delegated")

G04_CAMPAIGN = "g04-alerts-a6"

#: Measured on a scratch allocation from the scripted sequence below, then pinned. The campaign
#: asserts the count, so a drift in control flow fails the verdict instead of quietly changing what
#: was reconciled. (53 = 33 G04 state opens + 20 delegated: 14 G02 handoff reads, 6 G03 durable
#: reads. S01 pinned 48; R1 raised it because resolution now re-reads G02's durable audit itself
#: and the indicator re-reads G03's receipt rather than trusting a caller-supplied projection --
#: the reconciliation reports the increase instead of hiding it. GC-G06-S01 CP02 raised it again
#: (53 -> 55) because admission now re-derives each fact's origin instead of believing its
#: producer label: one extra G02 handoff read, one extra G03 durable capture read. It is 56, not
#: 55, because the absolute claim-expiry settlement opens the state database once per worker pass
#: before anything is claimed -- a late notification is settled, never delivered late.
#: GC-G06-S01 R1 raised it 56 -> 59: the campaign now declares the node's authoritative assignment
#: (one write plus the readback that confirms it) and the indicator reads that assignment instead of
#: trusting a caller-supplied scope.
#: UX-CP04-A raised it 59 -> 61: capture evidence now reads the capture's own crop binding (one
#: extra G03 durable read) and the alert lifecycle resolves the scope's crop from G01's crop
#: sessions instead of assuming tomato (one extra delegated read). The crop is *read*, not
#: invented, so the reconciliation grew by exactly those two reads.)
G04_CAMPAIGN_OPENS = 61


def g04_population_sources() -> dict:
    return {
        "reconciled": dict(G04_STORE_PLAN),
        "delegated": dict(G04_DELEGATED_PLAN),
        "excluded": {},
        "declared_operation_ids": sorted(set(G04_STORE_PLAN) | set(G04_DELEGATED_PLAN)),
    }


class MemoryDispatcher:
    """A provider double whose outcomes are explicit, so "delivered" is never assumed."""

    def __init__(self, outcome: str = C.PROVIDER_DELIVERED, error: str | None = None) -> None:
        self.outcome = outcome
        self.error = error
        self.calls: list[dict] = []

    def send(self, notification: dict) -> dict:
        self.calls.append({"notification_id": notification["notification_id"],
                           "channel": notification.get("channel")})
        if self.outcome == C.PROVIDER_DELIVERED:
            return {"outcome": C.PROVIDER_DELIVERED,
                    "provider_ref": f"memory:{notification['notification_id']}"}
        if self.outcome == C.PROVIDER_UNAVAILABLE:
            return {"outcome": C.PROVIDER_UNAVAILABLE,
                    "detail": {"error": self.error or "provider not configured"}}
        return {"outcome": C.PROVIDER_ERROR, "detail": {"error": self.error or "synthetic error"}}


def run_g04_campaign(*, g04_root: str, g02_root: str, g03_root: str, capture_id: str,
                     allocation: AllocationScope, authority, actor, recipient: dict,
                     campaign_id: str | None = None, clock=None) -> dict:
    """Execute the operational sequence on one shared ledger, then reconcile it.

    R1: the sequence now runs under a *real* G01 authority with a real actor, resolves an incident
    on durable producer evidence that the caller cannot supply, and derives the indicator intent
    from a durable G03 receipt rather than from a projection handed to it.
    """
    clock = clock or utc_now
    campaign = campaign_id or f"{G04_CAMPAIGN}:{os.getpid()}"
    ledger = ManagedSqliteOpener(campaign_id=campaign)
    expected = ledger.declare_expected(
        operation_ids=set(G04_STORE_PLAN) | set(G04_DELEGATED_PLAN),
        root_count=G04_CAMPAIGN_OPENS, child_count=0)

    stages: list[str] = []
    store = G04Store(g04_root, opener=ledger, clock=clock)
    store.install()
    stages.append("install")
    lifecycle = AlertLifecycle(store, allocation=allocation, clock=clock, authority=authority,
                               g02_root=g02_root, g03_root=g03_root, opener=ledger)

    moment = clock()
    # a producer fact, in the producer's own vocabulary: `f02c.liveness` is validated against
    # F02-C's accepted states by the pinned P7 adapter, so an invented state cannot get in
    fault = ProducerFact(
        kind="device_offline", farm="farm-a", plot="plot-1", source_family="f02c.liveness",
        source_record_id="rec-liveness-1", source_event_id="evt-liveness-1",
        source_state="OFFLINE", observed_at_utc=iso(moment),
        provenance={"producer": "f02c-liveness-monitor"})
    admitted = lifecycle.admit(fault)
    stages.append("admit-local-fault")
    registered = lifecycle.register_recipient(
        recipient_id=recipient["recipient_id"], principal_id=recipient["principal_id"],
        farm_id=recipient["farm"], plot_id=recipient["plot"], actor=actor,
        principal_session=recipient.get("session"))
    stages.append("register-recipient")
    repeated = lifecycle.admit(fault)          # dedup: same identity, no second alert
    stages.append("admit-duplicate")
    g02 = lifecycle.admit_g02(g02_root, opener=ledger)
    stages.append("admit-g02")
    # G03 is read through G03's own store, on this ledger: the delegated class is real, not
    # asserted. The internal projection module stays where G03 put it.
    projection = g03_capture_evidence(g03_root, capture_id, opener=ledger)
    stages.append("project-g03")
    alert = next(item for item in store.alerts()
                 if item["fact_kind"] == "g02_terminal_failure")
    acknowledged = lifecycle.acknowledge(alert["alert_id"], actor=actor)
    stages.append("acknowledge")
    # R1.1: resolution reads G02's durable recovery itself; the caller supplies no evidence
    resolved = lifecycle.resolve(alert["alert_id"], actor=actor, opener=ledger)
    stages.append("resolve-on-durable-recovery")
    muted = lifecycle.mute(alert["alert_id"], actor=actor, seconds=60)
    stages.append("mute")
    # R1: the node's operational scope is an authoritative assignment recorded by an authorized
    # act. The campaign declares it instead of letting the indicator inherit a caller's scope.
    lifecycle.assign_node(node_id="node-1", farm_id="farm-a", plot_id="plot-1", actor=actor)
    stages.append("assign-node")
    intent = lifecycle.indicator_intent(
        node_id="node-1", facts=[], capture_id=capture_id,
        moment=parse_utc(projection["receipt"]["receipt_at_utc"]) if projection else moment)
    stages.append("indicator-intent")
    dispatched = MemoryDispatcher()
    worker = lifecycle.worker_pass(worker_id="g04-worker-1", dispatcher=dispatched)
    stages.append("drain-outbox")
    summary = lifecycle.summary()
    stages.append("summary")

    verdict = qualify_campaign(ledger, expected=expected)
    observed: dict[str, int] = {}
    for observation in ledger.observations:
        observed[observation.operation_id] = observed.get(observation.operation_id, 0) + 1
    return {
        "campaign_id": campaign,
        "campaign_opens_declared": G04_CAMPAIGN_OPENS,
        "campaign_opens_observed": len(ledger.observations),
        "classes": list(G04_CLASSES),
        "plan": g04_population_sources(),
        "stages": stages,
        "verdict_ok": verdict.ok,
        "verdict_errors": [dict(error) for error in verdict.errors],
        "verdict_facts": dict(verdict.facts),
        "observed_by_operation": dict(sorted(observed.items())),
        "reconciled_class_observed": {op: count for op, count in sorted(observed.items())
                                      if op in G04_STORE_PLAN},
        "delegated_class_observed": {op: count for op, count in sorted(observed.items())
                                     if op in G04_DELEGATED_PLAN},
        "undeclared_observed": sorted(set(observed) - set(G04_STORE_PLAN)
                                      - set(G04_DELEGATED_PLAN)),
        "observations": [{"observation_id": o.observation_id, "operation_id": o.operation_id,
                          "outcome": o.outcome, "sequence": o.sequence}
                         for o in ledger.observations],
        "attestations": len(ledger.attestations),
        "failures": [{"kind": f.kind, "claimed_outcome": f.claimed_outcome}
                     for f in ledger.failures],
        "stage_failures": [dict(item) for item in ledger.stage_failures],
        "anchor_issuer": ledger.anchor().issuer,
        "authority_mode": lifecycle.authority_mode,
        "admission": admitted.as_json(),
        "duplicate_admission": repeated.as_json(),
        "g02_consumption": g02,
        "g03_projection_stage": (projection or {}).get("stage"),
        "g03_evidence_version": (projection or {}).get("evidence_version"),
        "g03_yellow_eligible": yellow_eligible(projection),
        "acknowledged_state": acknowledged.get("state"),
        "resolved_state": resolved.get("state"),
        "resolved_evidence_id": resolved.get("resolution_evidence_id"),
        "muted_state": muted.get("state"),
        "indicator": {"colour": intent["colour"], "buzzer": intent["buzzer"],
                      "reason": intent["reason"], "expires_utc": intent.get("expires_utc"),
                      "receipt_verified": intent["detail"].get("receipt_verified"),
                      "receipt_source": (intent["detail"].get("receipt") or {}).get("source")},
        "dispatched": len(dispatched.calls),
        "delivery": {"worker": worker["worker_id"], "claimed": worker["claimed"],
                     "results": [r.get("state") for r in worker["results"]],
                     "refused": worker["refused"]},
        "recipient": registered.get("recipient_id"),
        "summary": {"counts": summary["counts"], "audit_intact": summary["audit"]["intact"],
                    "orphan_notifications": summary["orphan_notifications"],
                    "orphan_incidents": summary["orphan_incidents"],
                    "resolved_without_evidence": summary["resolved_without_evidence"],
                    "delivery_states": summary["delivery_states"],
                    "authority_mode": summary["authority_mode"]},
        "status": "HOST_TESTED",
    }


__all__ = ["G04_STORE_PLAN", "G04_DELEGATED_PLAN", "G04_CAMPAIGN_OPENS", "G04_CAMPAIGN",
           "g04_population_sources", "MemoryDispatcher", "run_g04_campaign"]
