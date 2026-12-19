"""GC-G02 S02 / CP04 — monitoring while the F02 owner thread holds the sandbox.

The F02 sandbox has exactly one owner. S01's monitoring handler tried to *become* the
owner while the supervised gateway held it, so monitoring degraded to ``OWNER_BUSY``
whenever the gateway ran. Central's correction is not a second owner and not a generic
callable: it is a **typed projection submission** executed on the owner thread that
already holds the lease.

These controls drive the real ``SimulationExecutor`` and the real projection path
(``iot.f02c_worker.project_once_on_lease``, the single implementation ``evaluate_once``
also uses):

* the projection is produced on the executor's owner thread, inside the executor's own
  lease and transaction — never on the submitter's thread;
* a second owner (``evaluate_once``) is refused while the executor holds the sandbox,
  which is the concrete reason the owner-thread path exists;
* the scheduler records ``EFFECT_COMMITTED`` for that occurrence through its declared
  probe, so the effect is attributable rather than assumed;
* with no owner there is no projection: the occurrence waits (``OWNER_UNAVAILABLE``),
  writes nothing and claims no effect, and the same cycle id completes once an owner is
  back. A deferral is never counted as a cycle.
"""
from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone

import pytest

from iot.f02_b23_executor import (ProvisioningError, SimulationExecutor,
                                _SealedProjectionRequest)
from services.g02 import handlers
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests import f04_test_support as S
from tests.g02 import _support

NOW = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)


def _projection_world(tmp_path):
    """A provisioned F02 sandbox with the accepted F02-C projection extension installed.

    The accepted F02-C provisioner is reused verbatim: the sandbox must be created in one
    clean lease (a second lease would leave WAL sidecars and the executor refuses a
    non-quiescent sandbox — correctly).
    """
    from tests.test_f02c_projection import provision as provision_projection

    return provision_projection(tmp_path)


def _cycle_row(root, cycle_id):
    """Read one durable cycle row from a *quiescent* sandbox.

    ``with sqlite3.connect(...)`` commits but does not close, and a leaked handle keeps the
    WAL sidecars alive -- which the sandbox then (correctly) refuses to publish. So the
    handle is always closed explicitly, and callers only read after the owner has stopped.
    """
    from iot.f02_database import DB_NAME
    conn = sqlite3.connect(os.path.join(str(root), DB_NAME))
    try:
        return conn.execute("SELECT outcome, environment FROM f02c_evaluation_cycle"
                            " WHERE cycle_id=?", (cycle_id,)).fetchone()
    finally:
        conn.close()


def test_the_projection_runs_on_the_owners_thread_inside_the_owners_lease(tmp_path):  # noqa: C901
    root = _projection_world(tmp_path)
    with SimulationExecutor(root, environment=S.ENVIRONMENT) as executor:
        submitted_on = threading.current_thread().name
        summary = executor.submit_projection(
            _SealedProjectionRequest(environment=S.ENVIRONMENT,
                                     cycle_id="sched-cp04-1")).result(timeout=120)
        assert summary["cycle_id"] == "sched-cp04-1"
        assert summary["outcome"] == "completed"
        assert summary["executor_thread_owned"] is True
        assert submitted_on != "f02-simulation-owner"

        # (the "no second owner" control lives in the unavailability test, where it can be
        # proved without disturbing this owner's clean-publication checkpoint)

        # the owner thread keeps serving; recurring projection needs no restart
        again = executor.submit_projection(
            _SealedProjectionRequest(environment=S.ENVIRONMENT,
                                     cycle_id="sched-cp04-3")).result(timeout=120)
        assert again["outcome"] == "completed"

        # the submission surface is typed: nothing generic gets through
        for bad in (object(), (), None, "projection"):
            with pytest.raises(ProvisioningError):
                executor.submit_projection(bad)
        with pytest.raises(ProvisioningError):
            _SealedProjectionRequest(environment=S.ENVIRONMENT, cycle_id="x",
                                     policy_id="synthetic_test_policy")
        with pytest.raises(ProvisioningError):
            executor.submit_projection(_SealedProjectionRequest(
                environment="another-environment", cycle_id="y"))

    # the owner published cleanly, and the durable cycle rows survive it
    first = _cycle_row(root, "sched-cp04-1")
    again_row = _cycle_row(root, "sched-cp04-3")
    assert first is not None and first[0] == "completed"
    assert again_row is not None and again_row[0] == "completed"


def test_a_scheduled_occurrence_completes_through_the_owner_thread(tmp_path):
    """The scheduler's monitoring occurrence, executed by the running owner."""
    root = _projection_world(tmp_path)
    # One allocation, one owner: the scheduler allocation *is* the sandbox the worker
    # projects into, which is what makes the occurrence's effect probe-able by path.
    allocation = root
    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=NOW)
    auth = _support.provision_authority(str(allocation))
    grant = auth["grant"]

    with SimulationExecutor(root, environment=S.ENVIRONMENT) as executor:
        def submit(cycle_id, claim=None):
            return executor.submit_projection(
                _SealedProjectionRequest(environment=S.ENVIRONMENT,
                                         cycle_id=cycle_id)).result(timeout=120)

        worker = Worker(WorkerConfig(root=str(allocation), environment="broker",
                                     worker_id="owner-thread-worker"),
                        store=store, clock=lambda: NOW,
                        authority=_support.operational_authority(str(allocation)),
                        projection_submitter=submit)
        store.enqueue(job_family="monitoring.projection", payload={},
                      idempotency_key="mon-owner", **grant, farm=S.FARM, plot=S.PLOT,
                      now=NOW)
        summary = worker.run_once()
        assert summary["claimed"] == 1 and summary["completed"] == 1, summary
        job = store.jobs()[0]
        assert job["state"] == "completed"
        assert job["effect_state"] == "EFFECT_COMMITTED"
        receipt = store.receipt_for("mon-owner")
        assert receipt["effect_kind"] == "f02c_projection"
        # the projection's own identity is the occurrence's, so the effect is attributable
        expected_cycle = handlers.projection_cycle_id({**job, "attempt_no": 1})
        job_id = job["job_id"]
        # the declared probe agrees, from durable scheduler state rather than the handler
        assert handlers.probe_monitoring(store, job_id) == "EFFECT_COMMITTED"

    # once the owner has published cleanly: the cycle it produced is durable and attributable
    row = _cycle_row(root, expected_cycle)
    assert row is not None and row[0] == "completed", row


def test_owner_unavailability_is_reported_truthfully(tmp_path):
    """No owner, no projection: the occurrence is deferred, never counted as a cycle.

    The submitter here is the real executor API pointed at a *stopped* owner -- the
    situation the gateway is in between restarts. It refuses, and the honest outcome for
    the occurrence is ``deferred``/``OWNER_UNAVAILABLE``: no cycle row, no receipt, no
    invented effect. Once an owner exists again the same cycle id does complete, which is
    what distinguishes "unavailable" from "broken".
    """
    root = _projection_world(tmp_path)
    # One allocation, one owner: the scheduler allocation *is* the sandbox the worker
    # projects into, which is what makes the occurrence's effect probe-able by path.
    allocation = root
    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=NOW)
    auth = _support.provision_authority(str(allocation))
    grant = auth["grant"]

    owner = SimulationExecutor(root, environment=S.ENVIRONMENT)
    with owner as running:
        from iot import f02c_worker
        # while the owner exists, an independent projection is refused by the lease...
        assert f02c_worker.evaluate_once(root=root, environment=S.ENVIRONMENT)[
            "outcome"] == "refused"
        assert running is owner

    # ...and the closed owner refuses too: the submitter is real, only the owner is gone.
    def submit(cycle_id, claim=None):
        return owner.submit_projection(
            _SealedProjectionRequest(environment=S.ENVIRONMENT,
                                     cycle_id=cycle_id)).result(timeout=120)

    worker = Worker(WorkerConfig(root=str(allocation), environment="broker",
                                 worker_id="ownerless-worker"),
                    store=store, clock=lambda: NOW,
                    authority=_support.operational_authority(str(allocation)),
                    projection_submitter=submit)
    store.enqueue(job_family="monitoring.projection", payload={},
                  idempotency_key="mon-ownerless", **grant, farm=S.FARM, plot=S.PLOT,
                  now=NOW)
    summary = worker.run_once()
    assert summary["claimed"] == 1 and summary["deferred"] == 1, summary
    assert summary["completed"] == 0 and summary["blocked"] == 0
    job = store.jobs()[0]
    # a deferral is durable as *waiting*, not as done: the occurrence is still owed
    assert job["state"] == "retry_wait"
    assert job["last_error_kind"] == "OWNER_UNAVAILABLE"
    assert job["effect_state"] in (None, "NO_EFFECT")
    # deferred is not success: nothing was written and nothing claims an effect
    assert store.receipt_for("mon-ownerless") is None
    assert _cycle_row(root, handlers.projection_cycle_id({**job, "attempt_no": 1})) is None

    # the same cycle completes as soon as an owner exists again -- no code change, no restart
    with SimulationExecutor(root, environment=S.ENVIRONMENT) as executor:
        completed = executor.submit_projection(
            _SealedProjectionRequest(environment=S.ENVIRONMENT,
                                     cycle_id=handlers.projection_cycle_id(
                                         {**job, "attempt_no": 1}))).result(timeout=120)
        assert completed["outcome"] == "completed"
    assert _cycle_row(root, handlers.projection_cycle_id(
        {**job, "attempt_no": 1}))[0] == "completed"
