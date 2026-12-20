"""GC-G03-S03-R1: the G03 A6 campaign -- ONE ledger across every authoritative open.

Central's finding was specific and it was right. CP02 declared, exercised and reconciled G03's
*local observer names*: ``G03Store`` and ``G02RequestSource`` each fired the observer callback
they were given, the report counted those callbacks, and the verdict was assembled from that
count. A local callback is a log line. It is not an observation, it is not attested, and it
cannot prove that the accepted A6 mechanism ever saw the open -- the ``ManagedSqliteOpener``
that CP02's code path accepted was constructed per store and thrown away, so nothing reconciled
what was opened against what was declared.

This module closes that correspondence additively:

* **one** ``ManagedSqliteOpener`` -- the accepted G01 instrumentation, unmodified -- is
  constructed for the campaign and injected into the lifecycle, so the G02 request reads, the
  G03 state reads/writes and the delegated G01 ordering guard all emit their observation into
  the *same* population;
* the population is **declared before execution** (operation ids and root count), sealed with
  the instrumentation's own MAC, so it is an expectation rather than a post-hoc count;
* the verdict comes from ``qualify_campaign`` -- the accepted reconciler -- over the ledger's
  real observations, attestations, failure records and stage failures;
* the delegated class is reconciled *separately* by declaration: the guard's open is the G01
  authority store, opened by ``binding_ordering_guard`` under its own operation id, so it is
  named here as delegated rather than being folded into G03's own store population;
* the protected byte store is **not** a SQLite open. Its three operations are visible to the
  local observer and are recorded in this report, but they are deliberately absent from the
  reconciled population: a byte-store read is not a database open, and counting it as one would
  inflate the population A6 is supposed to conserve.
"""
from __future__ import annotations

import os

from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener, qualify_campaign
from services.g03.constants import (OP_G02_REQUEST_READ, OP_G03_OBJECT_READ, OP_G03_OBJECT_SCAN,
                                    OP_G03_OBJECT_WRITE, OP_G03_STATE_READ, OP_G03_STATE_WRITE)

#: The G03 store's own SQLite operations -- the *reconciled* class (this component's database).
G03_STORE_PLAN: dict[str, str] = {
    OP_G03_STATE_WRITE: "the G03 state database, written through BEGIN IMMEDIATE",
    OP_G03_STATE_READ: "the G03 state database, read on a query_only connection",
}

#: Operations this campaign exercises that open a store G03 does not own. Declared, therefore
#: visible; not reconciled by G03, because whoever owns the store reconciles its opens.
G03_DELEGATED_PLAN: dict[str, str] = {
    OP_G02_REQUEST_READ: "G02",
    "g01-admission-ordering": "G01",
}

#: Byte-store operations. Named so the report can show they happened *and* that they are not
#: part of the reconciled SQLite population. This is the "do not count byte-store scans as
#: SQLite opens" distinction, made checkable instead of promised.
G03_BYTE_STORE_OPERATIONS = (OP_G03_OBJECT_WRITE, OP_G03_OBJECT_READ, OP_G03_OBJECT_SCAN)

G03_CLASSES = ("g03_store_reconciled", "owner_store_delegated")

G03_CAMPAIGN = "g03-camera-a6"

#: The campaign's scripted sequence opens the state database a fixed number of times. Declared
#: *before* the run, so the reconciled root count is an expectation the run must meet.
#:
#: F-02 added two: the ingest path reads the capture's crop identity (once, inside the receipt
#: transaction's own connection it is the same open — and once for the job's crop), and the
#: inference path re-reads that identity before it scores. They are counted rather than
#: exempted: a read that the census does not name is a read nobody is watching.
G03_CAMPAIGN_OPENS = 38

#: The repository this campaign reads its registry pin from.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _campaign_crop_binding(scope: dict | None = None, *, root: str | None = None) -> dict:
    """The cucumber identity this campaign exercises, stated rather than defaulted (F-02).

    UX-CP05: the scope is the capture's own and the pin is the registry's, because the receipt
    boundary refuses a binding resolved for other ground and inference refuses a pin it cannot
    verify against the artifacts it is about to run.
    """
    from services.g03.crop_binding import for_control

    scope = scope or {}
    return for_control(crop="cucumber", farm=scope.get("farm") or "farm-a",
                       plot=scope.get("plot") or "plot-1", session="campaign:g03-a6",
                       root=root or _REPO_ROOT)


def g03_population_sources() -> dict:
    """The declared population, by class, for a report or a census comparison."""
    return {
        "reconciled": dict(G03_STORE_PLAN),
        "delegated": dict(G03_DELEGATED_PLAN),
        "byte_store_not_an_open": list(G03_BYTE_STORE_OPERATIONS),
        "declared_operation_ids": sorted(set(G03_STORE_PLAN) | set(G03_DELEGATED_PLAN)),
    }


def run_g03_campaign(*, allocation: str, g03_root: str, binding: dict, raw_bytes: bytes,
                     campaign_id: str | None = None, worker_id: str = "g03-a6-worker",
                     authority=None, clock=None, repo_root: str | None = None) -> dict:
    """Exercise the real lifecycle through one shared ledger, then reconcile it.

    The sequence is the operational one -- open the store, ingest the capture, run the worker
    pass that claims and publishes the inference, project the capture, hold the G01 ordering
    guard -- not a catalogue of calls. Every open in it is observed by the campaign's ledger, and
    nothing else opens these databases during the run.
    """
    from services.g01.identity import G01Authority
    from services.g03.exclusion import authority_exclusion
    from services.g03.lifecycle import CameraLifecycle
    from services.g03.model import SyntheticFixturePredictor
    from services.g03.projection import ConsumerProjection

    allocation = os.path.abspath(str(allocation))
    # the approved pin is product state, not allocation state: without it the worker cannot
    # resolve a model context and the campaign would reconcile an "unavailable" pipeline
    repo_root = repo_root or os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))
    authority_path = os.path.join(allocation, "authority.sqlite3")
    campaign = campaign_id or f"{G03_CAMPAIGN}:{os.getpid()}"
    ledger = ManagedSqliteOpener(campaign_id=campaign)
    expected = ledger.declare_expected(
        operation_ids=set(G03_STORE_PLAN) | set(G03_DELEGATED_PLAN),
        root_count=G03_CAMPAIGN_OPENS, child_count=0)

    byte_store_operations: list[str] = []
    stages: list[str] = []
    lifecycle = CameraLifecycle.open(
        allocation=allocation, g03_root=str(g03_root),
        authority=authority or G01Authority(authority_path),
        clock=clock, predictor=SyntheticFixturePredictor(),
        require_actual_prediction=False, opener=ledger, repo_root=repo_root)
    lifecycle.observe_with(lambda operation_id, path: byte_store_operations.append(operation_id))
    stages.append("install")

    ingested = lifecycle.ingest(
        binding=binding, raw_bytes=raw_bytes,
        crop_binding=_campaign_crop_binding({"farm": binding.get("farm"),
                                             "plot": binding.get("plot")}, root=repo_root))
    stages.append("ingest")
    pass_result = lifecycle.worker_pass(worker_id=worker_id, limit=4)
    stages.append("worker-pass")
    published = ConsumerProjection(lifecycle.store).project(ingested["capture_id"])
    stages.append("project")
    # a protected-object scan: observed by the local observer, and deliberately NOT a SQLite
    # open -- this is the operation the census must not count
    scanned = lifecycle.bytes.scan()
    stages.append("byte-store-scan")
    status = lifecycle.status(ingested["capture_id"])
    stages.append("status")

    guard: dict = {}
    record = None
    try:
        with authority_exclusion(db_path=authority_path, opener=ledger,
                                 caller="g03-a6-campaign") as (record, connection):
            guard = {"held": True, "read_ok": connection.execute("SELECT 1").fetchone()[0] == 1}
    except Exception as exc:  # noqa: BLE001 - a refused guard is reported, and the ledger saw it
        guard = {"held": False, "refused": str(exc), "error_kind": type(exc).__name__}
    # described AFTER the block, so the record reports the release it actually performed
    guard["record"] = record.describe() if record is not None else None
    stages.append("ordering-guard")

    verdict = qualify_campaign(ledger, expected=expected)
    observed: dict[str, int] = {}
    for observation in ledger.observations:
        observed[observation.operation_id] = observed.get(observation.operation_id, 0) + 1
    byte_in_population = sorted(set(observed) & set(G03_BYTE_STORE_OPERATIONS))
    return {
        "campaign_id": campaign,
        "campaign_opens_declared": G03_CAMPAIGN_OPENS,
        "campaign_opens_observed": len(ledger.observations),
        "classes": list(G03_CLASSES),
        "plan": g03_population_sources(),
        "stages": stages,
        "verdict_ok": verdict.ok,
        "verdict_errors": [dict(error) for error in verdict.errors],
        "verdict_facts": dict(verdict.facts),
        "observed_by_operation": dict(sorted(observed.items())),
        "reconciled_class_observed": {op: count for op, count in sorted(observed.items())
                                      if op in G03_STORE_PLAN},
        "delegated_class_observed": {op: count for op, count in sorted(observed.items())
                                     if op in G03_DELEGATED_PLAN},
        "undeclared_observed": sorted(set(observed) - set(G03_STORE_PLAN)
                                      - set(G03_DELEGATED_PLAN)),
        "observations": [
            {"observation_id": o.observation_id, "operation_id": o.operation_id,
             "outcome": o.outcome, "role": o.role, "parent": o.parent_observation_id,
             "sequence": o.sequence, "error_kind": o.error_kind}
            for o in ledger.observations],
        "attestations": len(ledger.attestations),
        "failures": [
            {"observation_id": f.observation_id, "kind": f.kind,
             "claimed_outcome": f.claimed_outcome} for f in ledger.failures],
        "stage_failures": [dict(item) for item in ledger.stage_failures],
        "byte_store_objects_scanned": len(scanned),
        "observer_trace_operations": sorted(set(byte_store_operations)),
        "byte_store_operations_observed": sorted(set(byte_store_operations)
                                                 & set(G03_BYTE_STORE_OPERATIONS)),
        "byte_store_operations_in_population": byte_in_population,
        "byte_store_counted_as_sqlite_open": bool(byte_in_population),
        "guard": guard,
        "capture_id": ingested["capture_id"],
        "receipt_id": ingested["receipt_id"],
        "job_id": ingested["job_id"],
        "published_state": status.get("state"),
        "publication": {"published": pass_result.get("published"),
                        "recovered_jobs": pass_result.get("recovered_jobs"),
                        "recovered_leases": pass_result.get("recovered_leases")},
        "projection_stage": published.get("stage"),
        "anchor_issuer": ledger.anchor().issuer,
        "status": "HOST_TESTED",
    }
