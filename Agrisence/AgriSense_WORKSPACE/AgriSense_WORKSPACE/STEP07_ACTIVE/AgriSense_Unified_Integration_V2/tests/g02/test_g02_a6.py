"""GC-G02 — the scheduler's opens are inside the A6 population.

Two things are proven here, and they are different:

* the declared population (one open per authoritative call site) reconciles exactly when
  the scheduler is exercised; and
* a *real* worker cycle — claims, completions, heartbeats, reconciliation — opens the
  store only through declared operations. A population that only works in a scripted
  campaign would be a demonstration, not a property.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import services.g01.a6_integration as A6
import services.g02.handlers as handlers
from tests.g02 import _support
from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
from services.g02 import store as g02store
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


def test_the_g02_campaign_reconciles_declared_and_observed_opens(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    report = A6.run_g02_campaign(allocation, campaign_id="g02-a6:test")
    assert report["verdict_ok"] is True, report["verdict_errors"]
    facts = report["verdict_facts"]
    assert facts["expected_operations"] == facts["observed_operations"] == 13
    assert facts["observations"] == facts["roots"] == A6.G02_CAMPAIGN_OPENS == 17
    assert facts["children"] == 0
    assert facts["failures"] == 0 and report["refused_opens"] == []
    observed = [o["operation_id"] for o in report["observed"]]
    assert set(observed) == set(A6.G02_PLAN)
    # reconcile is opened twice per pass (read, then apply) — a real sequence, counted
    assert observed.count("g02-scheduler-reconcile") == 2
    assert report["job_state"] == "completed"
    assert report["job_effect_state"] == "EFFECT_COMMITTED"
    assert report["materialized_occurrences"] == 1
    assert report["stages"] == ["install", "schedule", "materialize", "claim", "heartbeat",
                                "reconcile", "reclaim", "complete", "enqueue",
                                "reclaim-camera", "camera", "effect-guard", "handoff",
                                "read"]
    # the effect-ordering boundary is exercised as a declared NEGATIVE control: this
    # allocation composes no authority, so the boundary must refuse before any effect
    assert report["effect_guard_refusal"].startswith("AUTHORITY_CONFIGURATION_MISSING")


def test_the_g02_population_is_additive_and_disjoint():
    accepted = set(A6.PLAN) | set(A6.DEVICE_READ_PLAN) | set(A6.ORDERING_GUARD_PLAN)
    assert not set(A6.G02_PLAN) & accepted
    assert len(A6.PLAN) == 11 and A6.ROOT_COUNT == 9 and A6.CHILD_COUNT == 2
    assert len(A6.DEVICE_READ_PLAN) == 3
    assert set(g02store.OPERATIONS) == set(A6.G02_PLAN)


def test_a_real_worker_cycle_only_opens_through_declared_operations(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    ledger = ManagedSqliteOpener(campaign_id="g02-worker-population")
    store = SchedulerStore(str(allocation), environment="broker", opener=ledger)
    store.install(now=NOW)
    auth = _support.provision_authority(str(allocation))
    grant = auth["grant"]
    store.upsert_schedule(schedule_id="fleet", job_family="soil.irrigation.advisory",
                          interval_s=60.0, mode="advisory", due_at_utc=NOW, now=NOW,
                          authz_subject=grant["subject"],
                          authz_session=grant["authz_session"])
    store.enqueue(job_family="soil.irrigation.advisory", payload={},
                  idempotency_key="worker-a6-1", **grant, now=NOW)
    worker = Worker(WorkerConfig(root=str(allocation), environment="broker",
                                 worker_id="a6-worker"),
                    store=store, clock=lambda: NOW,
                    authority=_support.operational_authority(str(allocation)))
    summary = worker.run_once()
    # the due definition materialized inside the cycle as well as the explicit job
    assert summary["claimed"] == 2
    assert summary["materialized"] == 1
    observed = {o.operation_id for o in ledger.observations}
    assert observed <= set(A6.G02_PLAN), observed - set(A6.G02_PLAN)
    assert {"g02-scheduler-claim", "g02-scheduler-heartbeat", "g02-scheduler-materialize",
            "g02-scheduler-reconcile"} <= observed
    # a blocked job (missing inputs) is still an observed open, and still a declared one
    scheduled = [job for job in store.jobs() if job.get("occurrence_key")]
    assert len(scheduled) == 1
    assert scheduled[0]["state"] == "blocked"
    assert {f.kind for f in ledger.failures} <= {"OperationalError", "ProgrammingError"}


def test_the_s02_seams_open_only_declared_operations(tmp_path):
    """Two-phase reconciliation and the effect probe are call sites, not exceptions.

    S02 added a probe read (``OP_PROBE``) and a two-pass reconcile. Both open the store,
    so both must be declared population members -- and the population must stay the size
    Central reconciled, which is what makes the campaign count meaningful.
    """
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    ledger = ManagedSqliteOpener(campaign_id="g02-s02-seams")
    store = SchedulerStore(str(allocation), environment="broker", opener=ledger)
    store.install(now=NOW)
    auth = _support.provision_authority(str(allocation))
    grant = auth["grant"]
    enqueued = store.enqueue(job_family="soil.irrigation.advisory", payload={},
                             idempotency_key="seam-1", **grant, farm="f", plot="p", now=NOW)
    assert enqueued["state"] == "created"
    job_id = enqueued["job"]["job_id"]
    assert store.claim("seam-worker", lease_s=1, now=NOW)["job_id"] == job_id

    # a lease that expires without a completion, reconciled through the declared probes
    later = NOW + timedelta(seconds=5)
    reconciled = store.reconcile_expired(now=later, probes=handlers.EFFECT_PROBES)
    assert reconciled["count"] == 1, reconciled
    recovered = reconciled["recovered"][0]
    assert recovered["effect_state"] == "NO_EFFECT"
    assert recovered["code"] == "LEASE_EXPIRED_NO_EFFECT"

    # the declared probe read, straight from durable state
    assert handlers.probe_irrigation(store, job_id) == "NO_EFFECT"

    observed = [observation.operation_id for observation in ledger.observations]
    assert observed, "the store was never opened; this control would prove nothing"
    assert set(observed) <= set(A6.G02_PLAN), set(observed) - set(A6.G02_PLAN)
    assert "g02-scheduler-effect-probe" in observed
    assert observed.count("g02-scheduler-reconcile") >= 2

    # S03 adds the effect-ordering boundary; the accepted plans above are untouched
    assert len(A6.G02_PLAN) == 13 and A6.G02_CAMPAIGN_OPENS == 17
    assert set(g02store.OPERATIONS) == set(A6.G02_PLAN)


def test_an_undeclared_operation_is_refused_before_it_can_open_anything(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    ledger = ManagedSqliteOpener(campaign_id="g02-undeclared")
    store = SchedulerStore(str(allocation), environment="broker", opener=ledger)
    store.install(now=NOW)
    before = len(ledger.observations)
    try:
        store._connection("g02-not-a-call-site")
    except g02store.SchedulerError as exc:
        assert "undeclared" in str(exc)
    else:                                                     # pragma: no cover
        raise AssertionError("an undeclared operation was allowed to open the store")
    assert len(ledger.observations) == before
