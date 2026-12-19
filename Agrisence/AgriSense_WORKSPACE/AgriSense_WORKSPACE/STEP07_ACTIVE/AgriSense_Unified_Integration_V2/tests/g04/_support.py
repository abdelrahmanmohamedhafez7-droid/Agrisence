"""G04 test support: real producers, real stores, one explicit clock, one declared authority.

GC-G04-S01-R1. Nothing here stubs the things under test. G02's durable handoff events are written
by G02's own accepted `handoff.build/emit` into G02's own installed scheduler store; G03's durable
receipts are produced by G03's own accepted lifecycle; G04's store is a real SQLite database opened
through the accepted `ManagedSqliteOpener`.

The one thing that *is* synthetic is the authority fixture -- and it says so out loud. `FixtureAuthority`
is wrapped in `G04Authority(synthetic=True)`, so every audit row it produces carries
``authority_mode="synthetic-fixture"``. The operational path additionally has a *real* G01 authority
(`real_authority`), used by the A6 campaign and by the controls that prove the real boundary works.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from services.g02 import handoff as g02_handoff
from services.g02.store import SchedulerStore
from services.g04 import constants as C
from services.g04.authority import G04Authority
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


class FixtureAuthority:
    """A synthetic authority: grants a configured set, can be revoked, and is labelled synthetic."""

    synthetic = True

    def __init__(self, *, permissions=None, revoked=()) -> None:
        # GC-G06-S01 CP02: the alert-specific permission family, not the borrowed
        # inventory/device permissions this fixture used to grant.
        self.permissions = set(permissions or (C.PERMISSION_READ, C.PERMISSION_ACT,
                                               C.PERMISSION_NOTIFY, C.PERMISSION_DEVICE))
        self.revoked = set(revoked)

    def require(self, actor, permission: str, *, farm=None, plot=None) -> None:
        if actor is None or not str(actor).strip():
            raise PermissionError("a synthetic authority still needs an actor")
        if str(actor) in self.revoked:
            raise PermissionError(f"session revoked for {actor}")
        if permission not in self.permissions:
            raise PermissionError(f"{permission} not granted to {actor}")


def fixture_authority(*, permissions=None, revoked=()) -> G04Authority:
    return G04Authority(FixtureAuthority(permissions=permissions, revoked=revoked),
                        synthetic=True, label="test-fixture-authority")


def real_authority(root) -> tuple[G04Authority, dict]:
    """The accepted G01 authority, provisioned the way G02's own suite provisions it."""
    from tests.g02 import _support as g02_support

    os.makedirs(str(root), mode=0o700, exist_ok=True)
    grant = g02_support.provision_authority(str(root))
    from services.g01.identity import G01Authority

    return G04Authority(G01Authority(os.path.join(str(root), "authority.sqlite3")),
                        synthetic=False, label="g01-accepted-authority"), grant


def add_operator(grant: dict, *, farm: str, plot: str | None = None, username: str = "operator-1"):
    from tests.g02 import _support as g02_support

    return g02_support.add_principal(grant, farm=farm, plot=plot, username=username,
                                     role="OPERATOR")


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


def health_facts(*, now: datetime, farm: str = "farm-a", plot: str = "plot-1",
                 kinds=None, availability: str = "AVAILABLE", producer="f01-sensor-gateway",
                 observed: datetime | None = None) -> list[ProducerFact]:
    """The complete applicable health set, so a test can withhold exactly one kind."""
    out = []
    for kind in (kinds or C.REQUIRED_HEALTH_KINDS):
        out.append(ProducerFact(
            kind=kind, farm=farm, plot=plot, source_family="f01.sensor-gateway",
            source_record_id=f"rec-{kind}", source_event_id=f"evt-{kind}",
            source_state="HEALTHY", observed_at_utc=iso(observed or now),
            availability=availability, provenance={"producer": producer} if producer else {}))
    return out


def g02_job(*, job_id: str = "job-1", state: str = "FAILED", effect_state: str = "",
            outcome_code: str = "TRANSPORT_ERROR", farm: str = "farm-a",
            plot: str = "plot-1", moment: datetime | None = None) -> dict:
    stamp = iso(moment or FakeClock()())
    return {"job_id": job_id, "job_family": "irrigation.schedule", "schedule_id": "sched-1",
            "occurrence_key": "occ-1", "attempt_count": 1, "fence": "fence-1", "state": state,
            "outcome_code": outcome_code, "outcome_detail": "synthetic transport failure",
            "effect_state": effect_state, "farm": farm, "plot": plot, "resource": "valve-1",
            "subject": "operator-1", "mode": "monitor", "updated_at_utc": stamp}


def provision_g02(root, *, moment: datetime | None = None, recovery: bool = True,
                  recovery_job: str = "job-terminal", second_fault: bool = False) -> dict:
    """Install a real G02 store and emit real handoff events through G02's accepted builder."""
    root = allocate(root)
    moment = moment or FakeClock()()
    store = SchedulerStore(root, environment="broker")
    store.install(now=moment)
    terminal = g02_handoff.emit(store, g02_job(job_id="job-terminal", state="FAILED",
                                              outcome_code="TRANSPORT_ERROR", moment=moment),
                                kind=g02_handoff.KIND_TERMINAL_FAILURE,
                                now=moment, worker_id="g02-worker-1")
    uncertain = g02_handoff.emit(store, g02_job(job_id="job-uncertain", state="FAILED",
                                               effect_state="EFFECT_OUTCOME_UNCERTAIN",
                                               moment=moment),
                                 kind=g02_handoff.KIND_OUTCOME_UNCERTAIN,
                                 now=moment, worker_id="g02-worker-1")
    other = None
    if second_fault:
        other = g02_handoff.emit(store, g02_job(job_id="job-other", state="FAILED",
                                               outcome_code="TRANSPORT_ERROR", moment=moment),
                                 kind=g02_handoff.KIND_TERMINAL_FAILURE,
                                 now=moment, worker_id="g02-worker-1")
    recovered = None
    if recovery:
        recovered = g02_handoff.emit(
            store, g02_job(job_id=recovery_job, state="DONE", effect_state="EFFECT_COMMITTED",
                           outcome_code="RECONCILED_AFTER_EFFECT", moment=moment),
            kind=g02_handoff.KIND_RECOVERY, now=moment, worker_id="g02-worker-1")
    return {"root": root, "store": store, "terminal": terminal, "uncertain": uncertain,
            "other": other, "recovery": recovered}


def provision_g03(tmp_path, *, name: str = "g03", ingest: bool = True, predictor=None) -> dict:
    """A real G03 allocation, capture and durable upload receipt, built by G03's own lifecycle."""
    from tests.g03 import _support as g03_support

    os.makedirs(str(tmp_path), mode=0o700, exist_ok=True)
    world = g03_support.provision(tmp_path, name="allocation")
    lifecycle = g03_support.lifecycle(world, tmp_path, require_actual=False,
                                      predictor=predictor, name=name)
    captured = lifecycle.ingest(binding=world["binding"],
                                raw_bytes=g03_support.jpeg_bytes()) if ingest else None
    # G03's own layout: <g03_root>/state holds the state database, <g03_root>/protected the bytes
    return {"world": world, "lifecycle": lifecycle,
            "root": os.path.join(str(tmp_path), name, "state"),
            "g03_root": os.path.join(str(tmp_path), name),
            "capture_id": (captured or {}).get("capture_id"),
            "receipt_id": (captured or {}).get("receipt_id"), "ingested": captured}


def strict_lifecycle(store, *, clock, node_id: str = "node-1", farm: str = "farm-a",
                     plot: str = "plot-1", assign: bool = True, **kwargs):
    """An *operational* lifecycle, with the node assignment the boundary now requires.

    GC-G06-S01 R1: the operational path reports on a node's scope only when the node has an
    authoritative assignment, so a test that exercises that path declares one -- through the same
    authorized act a deployment uses, not by handing the lifecycle a scope.
    """
    from services.g04.lifecycle import AlertLifecycle

    lifecycle = AlertLifecycle(
        store, allocation=kwargs.pop("allocation", None) or allocation_scope(), clock=clock,
        authority=kwargs.pop("authority", None) or fixture_authority(),
        strict_provenance=kwargs.pop("strict_provenance", True), **kwargs)
    if assign:
        lifecycle.assign_node(node_id=node_id, farm_id=farm, plot_id=plot, actor="owner-a")
    return lifecycle


def allocation_scope(**overrides) -> AllocationScope:
    values = {"tenant_id": "tenant-a", "crop_id": "crop-tomato", "device_id": "device-node-1"}
    values.update(overrides)
    return AllocationScope(**values)


def lifecycle(store, *, clock, authority=None, g02_root=None, g03_root=None, opener=None,
              allocation=None, strict_provenance=False):
    """Build a lifecycle the way a test should: with an explicit, declared authority.

    GC-G06-S01 CP02: ``strict_provenance`` is on by default in the accepted lifecycle, because a
    label is not proof of origin. This fixture harness builds label-only facts on purpose, so it
    declares the relaxed mode here -- explicitly, in one place, in a synthetic fixture authority --
    rather than the operational default being relaxed for everyone.
    """
    from services.g04.lifecycle import AlertLifecycle

    return AlertLifecycle(
        store, allocation=allocation or allocation_scope(), clock=clock,
        authority=authority if authority is not None else fixture_authority(),
        g02_root=g02_root, g03_root=g03_root, opener=opener,
        strict_provenance=strict_provenance)
