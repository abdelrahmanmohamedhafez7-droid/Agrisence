"""G04 test support: real producers, real stores, one explicit clock.

Nothing here stubs the things under test. G02's durable handoff events are written by G02's own
accepted `handoff.build/emit` into G02's own installed scheduler store; G03's projection is
produced by G03's own accepted lifecycle and read back through `ConsumerProjection`; G04's store is
a real SQLite database opened through the accepted `ManagedSqliteOpener`. The only synthetic
element is the G02 *job* the handoff describes -- a job row is not required to emit a handoff, and
the handoff is the fact G04 consumes, so fabricating a scheduler run would add risk without adding
evidence.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from services.g02 import handoff as g02_handoff
from services.g02.store import SchedulerStore
from services.g04.facts import AllocationScope, ProducerFact, iso


class FakeClock:
    """A clock the test moves deliberately. Time-dependent behaviour is only testable with one."""

    def __init__(self, start: datetime | None = None) -> None:
        self.moment = start or datetime(2026, 12, 17, 9, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.moment

    def now(self) -> datetime:
        return self.moment

    def advance(self, seconds: float) -> datetime:
        self.moment = self.moment + timedelta(seconds=float(seconds))
        return self.moment


def allocate(root) -> str:
    os.makedirs(str(root), mode=0o700, exist_ok=True)
    os.chmod(str(root), 0o700)
    return str(root)


def fact(*, kind: str = "tank_low", farm: str = "farm-a", plot: str = "plot-1",
         event_id: str = "evt-1", record_id: str = "rec-1", state: str = "FAULT_PRESENT",
         family: str = "f01.sensor-gateway", observed: datetime | None = None,
         availability: str = "AVAILABLE", producer: str = "f01-sensor-gateway",
         ) -> ProducerFact:
    return ProducerFact(kind=kind, farm=farm, plot=plot, source_family=family,
                        source_record_id=record_id, source_event_id=event_id,
                        source_state=state, observed_at_utc=iso(observed or FakeClock()()),
                        availability=availability, provenance={"producer": producer})


def g02_job(*, job_id: str = "job-1", state: str = "FAILED", effect_state: str = "",
            outcome_code: str = "TRANSPORT_ERROR", farm: str = "farm-a",
            plot: str = "plot-1", moment: datetime | None = None) -> dict:
    stamp = iso(moment or FakeClock()())
    return {"job_id": job_id, "job_family": "irrigation.schedule", "schedule_id": "sched-1",
            "occurrence_key": "occ-1", "attempt_count": 1, "fence": "fence-1", "state": state,
            "outcome_code": outcome_code, "outcome_detail": "synthetic transport failure",
            "effect_state": effect_state, "farm": farm, "plot": plot, "resource": "valve-1",
            "subject": "operator-1", "mode": "monitor", "updated_at_utc": stamp}


def provision_g02(root, *, moment: datetime | None = None, recovery: bool = True) -> dict:
    """Install a real G02 store and emit real handoff events through G02's accepted builder."""
    root = allocate(root)
    store = SchedulerStore(root, environment="broker")
    store.install(now=moment or FakeClock()())
    terminal = g02_handoff.emit(store, g02_job(job_id="job-terminal", state="FAILED",
                                              outcome_code="TRANSPORT_ERROR", moment=moment),
                                kind=g02_handoff.KIND_TERMINAL_FAILURE,
                                now=moment or FakeClock()(), worker_id="g02-worker-1")
    uncertain = g02_handoff.emit(store, g02_job(job_id="job-uncertain", state="FAILED",
                                               effect_state="EFFECT_OUTCOME_UNCERTAIN",
                                               moment=moment),
                                 kind=g02_handoff.KIND_OUTCOME_UNCERTAIN,
                                 now=moment or FakeClock()(), worker_id="g02-worker-1")
    recovered = None
    if recovery:
        recovered = g02_handoff.emit(
            store, g02_job(job_id="job-terminal", state="DONE", effect_state="EFFECT_COMMITTED",
                           outcome_code="RECONCILED_AFTER_EFFECT", moment=moment),
            kind=g02_handoff.KIND_RECOVERY, now=moment or FakeClock()(),
            worker_id="g02-worker-1")
    return {"root": root, "store": store, "terminal": terminal, "uncertain": uncertain,
            "recovery": recovered}


def provision_g03(tmp_path, *, name: str = "g03", ingest: bool = True) -> dict:
    """A real G03 allocation, capture and durable upload receipt, built by G03's own lifecycle."""
    from tests.g03 import _support as g03_support

    os.makedirs(str(tmp_path), mode=0o700, exist_ok=True)
    world = g03_support.provision(tmp_path, name="allocation")
    lifecycle = g03_support.lifecycle(world, tmp_path, require_actual=False, name=name)
    captured = lifecycle.ingest(binding=world["binding"],
                                raw_bytes=g03_support.jpeg_bytes()) if ingest else None
    # G03's own layout: <g03_root>/state holds the state database, <g03_root>/protected the bytes
    return {"world": world, "lifecycle": lifecycle,
            "root": os.path.join(str(tmp_path), name, "state"),
            "g03_root": os.path.join(str(tmp_path), name),
            "capture_id": (captured or {}).get("capture_id"),
            "receipt_id": (captured or {}).get("receipt_id"), "ingested": captured}


def allocation_scope(**overrides) -> AllocationScope:
    values = {"tenant_id": "tenant-a", "crop_id": "crop-tomato", "device_id": "device-node-1"}
    values.update(overrides)
    return AllocationScope(**values)
