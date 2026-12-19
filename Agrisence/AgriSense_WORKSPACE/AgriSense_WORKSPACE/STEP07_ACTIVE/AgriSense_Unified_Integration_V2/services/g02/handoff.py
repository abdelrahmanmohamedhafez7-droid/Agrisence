"""The P7 producer-side handoff: durable, scoped, deduplicated, versioned.

Central's S02 finding: G02's terminal and uncertain outcomes (a terminal failure, a blocked
dependency, an unprovable effect, a recovery) were durable in the scheduler store but were
never *offered* to a consumer, so the producer half of the P7 lane did not exist.

This module is that producer half and nothing more:

* **No merge, no adapter-in-production.** The P7 lane (``P7_PIN``) is not merged and its
  synthetic adapter is never run as a service here. This module only writes an event into
  this allocation's own durable audit state.
* **No invented notification.** There is no severity, no recipient, no channel, no delivery,
  no retry-to-someone-else. Those are G04's to invent, under G04's authority, and G04 is not
  started.
* **Reuses durable state.** The event is stored in ``g02_audit`` under a deterministic audit
  id, so emission is idempotent across restarts and duplicates are impossible by primary key
  rather than by hoping.
* **Exact crosswalk, stable identity.** Every event names the source outcome it came from
  (job id, family, attempt, fence, outcome code, effect state), the authoritative scope, the
  provenance (worker, environment, policy/revision) and the instant. The event identity is a
  digest of those fields, so re-emitting the same outcome yields the same event.
"""
from __future__ import annotations

import hashlib
import json
import os

#: The P7 lane this handoff is destined for. A pin, so the crosswalk target cannot drift.
P7_PIN = "dbad70eb21ea8e12644b78b600b69e34ee35cf97"
P7_REF = "parallel/p7-g04-alerts-notifications"

HANDOFF_VERSION = "g02-p7-handoff/1"

#: The source outcomes that are *terminal or uncertain enough* to be worth a consumer's
#: attention. A completed effect is not an alert; a pending retry is not an alert yet.
KIND_TERMINAL_FAILURE = "terminal_failure"
KIND_BLOCKED_DEPENDENCY = "blocked_dependency"
KIND_OUTCOME_UNCERTAIN = "outcome_uncertain"
KIND_RECOVERY = "recovery"

KINDS = (KIND_TERMINAL_FAILURE, KIND_BLOCKED_DEPENDENCY, KIND_OUTCOME_UNCERTAIN,
         KIND_RECOVERY)

#: The exact crosswalk from a durable scheduler state to a handoff kind. Anything not listed
#: produces no event: silence is a decision, and it is made explicitly here.
_STATE_CROSSWALK = {
    "blocked": KIND_BLOCKED_DEPENDENCY,
    "failed": KIND_TERMINAL_FAILURE,
}


class HandoffRefused(RuntimeError):
    """The event is not admissible. Never written partially."""


def kind_for(job: dict) -> str | None:
    """The one required handoff kind for a durable job, or ``None`` when none is due.

    This is the crosswalk, and it is the single implementation of it: the store uses it to
    write the event atomically with the terminal disposition, and reconciliation uses it to
    decide what a restart owes. Silence is still a decision, and it is made here.
    """
    if job.get("effect_state") == "EFFECT_OUTCOME_UNCERTAIN":
        return KIND_OUTCOME_UNCERTAIN
    # A job a reconciler finished after proving the effect is a *recovery* whoever proved
    # it: the durable receipt (``EFFECT_RECONCILED``) and the domain probe
    # (``EFFECT_COMMITTED``) are two readings of the same fact, not two kinds of outcome.
    if job.get("effect_state") in ("EFFECT_RECONCILED", "EFFECT_COMMITTED"):
        return KIND_RECOVERY
    if job.get("outcome_code") == "RECONCILED_AFTER_EFFECT":
        return KIND_RECOVERY
    return _STATE_CROSSWALK.get(job.get("state"))


def event_id(job: dict, kind: str) -> str:
    """A stable identity over the fields that define the event. Not a random token."""
    material = "|".join(str(part) for part in (
        HANDOFF_VERSION, kind, job.get("job_id"), job.get("attempt_count"),
        job.get("fence"), job.get("outcome_code"), job.get("effect_state")))
    return "g02-handoff-" + hashlib.sha256(material.encode("utf-8")).hexdigest()[:24]


def build(job: dict, *, kind: str, now, worker_id: str | None, environment: str,
          policy: dict | None = None, detail: str | None = None) -> dict:
    """Build one versioned, scoped, attributable event from durable job state."""
    if kind not in KINDS:
        raise HandoffRefused(f"unknown handoff kind {kind!r}")
    if not job.get("job_id"):
        raise HandoffRefused("a handoff event must name its source job")
    identity = event_id(job, kind)
    return {
        "handoff_version": HANDOFF_VERSION,
        "event_id": identity,
        "dedup_identity": identity,
        "kind": kind,
        "source": {
            "job_id": job["job_id"],
            "job_family": job.get("job_family"),
            "schedule_id": job.get("schedule_id"),
            "occurrence_key": job.get("occurrence_key"),
            "attempt": job.get("attempt_count"),
            "fence": job.get("fence"),
            "state": job.get("state"),
            "outcome_code": job.get("outcome_code"),
            "outcome_detail": detail if detail is not None else job.get("outcome_detail"),
            "effect_state": job.get("effect_state"),
        },
        "authority_scope": {
            "farm": job.get("farm"), "plot": job.get("plot"), "resource": job.get("resource"),
            "subject": job.get("subject"), "mode": job.get("mode"),
        },
        "provenance": {
            "producer": "g02-durable-scheduler", "worker_id": worker_id,
            "environment": environment, "policy": policy or {},
            "p7_target": {"ref": P7_REF, "pin": P7_PIN},
        },
        "occurred_at_utc": job.get("updated_at_utc") or job.get("last_attempt_at_utc"),
        "recorded_at_utc": None,           # filled by the store, from the store's clock
        # Deliberately absent, because inventing them is G04's failure mode and not ours:
        "severity": None, "recipients": None, "channel": None, "delivered_at_utc": None,
    }


def emit(store, job: dict, *, kind: str, now, worker_id: str | None = None,
         policy: dict | None = None, detail: str | None = None) -> dict:
    """Write one event into the allocation's durable audit state. Idempotent."""
    event = build(job, kind=kind, now=now, worker_id=worker_id,
                  environment=getattr(store, "environment", "broker"), policy=policy,
                  detail=detail)
    return store.record_handoff(event, now=now)


def from_job_state(store, job: dict, *, now, worker_id: str | None = None,
                   policy: dict | None = None) -> dict | None:
    """Emit only when the durable state says an event is warranted, else nothing."""
    kind = kind_for(job)
    if kind is None:
        return None
    return emit(store, job, kind=kind, now=now, worker_id=worker_id, policy=policy)


def export(store, path: str, *, scope: dict | None = None) -> dict:
    """Write the handoff stream to a file a consumer can read back. No delivery implied."""
    events = store.handoff_events(**scope) if scope else store.handoff_events()
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, mode=0o700, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        for event in events:
            handle.write(json.dumps(event, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(path, 0o600)
    return {"path": path, "events": len(events), "version": HANDOFF_VERSION,
            "consumer": "PENDING_G04"}


def readback(path: str) -> list[dict]:
    """Read an exported stream back, verifying identity and version on the way."""
    events = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            event = json.loads(line)
            if event.get("handoff_version") != HANDOFF_VERSION:
                raise HandoffRefused(
                    f"event {event.get('event_id')!r} is version "
                    f"{event.get('handoff_version')!r}, not {HANDOFF_VERSION}")
            if event.get("event_id") != event.get("dedup_identity"):
                raise HandoffRefused(f"event {event.get('event_id')!r} has an unstable "
                                     f"dedup identity")
            events.append(event)
    return events


def status() -> dict:
    """The exact tokens this lane may report about P7/G04."""
    return {"G02_P7_PRODUCER_HANDOFF": "IMPLEMENTED_DURABLE_SCOPED_VERSIONED",
            "G04_CONSUMER_ADOPTION": "PENDING_G04",
            "LIVE_NOTIFICATION_DELIVERY": "NOT_AUTHORIZED",
            "p7_pin": P7_PIN, "p7_ref": P7_REF, "merged": False}


__all__ = ["P7_PIN", "P7_REF", "HANDOFF_VERSION", "KINDS", "KIND_TERMINAL_FAILURE",
           "KIND_BLOCKED_DEPENDENCY", "KIND_OUTCOME_UNCERTAIN", "KIND_RECOVERY", "kind_for",
           "HandoffRefused", "event_id", "build", "emit", "from_job_state", "export",
           "readback", "status"]
