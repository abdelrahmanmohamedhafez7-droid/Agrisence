"""GC-G02-S03-R1 / §3 — the P7 producer handoff is recoverable, not best-effort.

Central verified that the worker persists a terminal disposition and *then* called
``_emit_handoff()``: two steps, so a process that dies between them loses a required event.
The contract stays ``g02-p7-handoff/1``; what changes is the boundary:

* the terminal disposition and its handoff are **one durable fact** — written in the same
  transaction, so a crash inside that transaction leaves neither;
* a store written *before* that guarantee (or any disposition emitted outside it) is repaired
  by ``store.reconcile_handoffs()``, which is deterministic and therefore cannot duplicate;
* recovery and uncertain dispositions are represented truthfully, with the kind the durable
  state actually requires;
* scope stays authoritative, and no G04 consumer or delivery is implemented.

Both interruptions are real: a separate OS process exits at the named statement.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from services.g02 import handoff
from services.g02.store import SchedulerStore
from tests.g02 import _support

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CHILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_s03_r1_handoff_child.py")


def _now():
    return datetime.now(timezone.utc)


@pytest.fixture()
def world(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    os.chmod(str(allocation), 0o700)
    store = SchedulerStore(str(allocation), environment="broker")
    store.install(now=_now())
    auth = _support.provision_authority(str(allocation))
    store.grant = auth["grant"]
    return {"store": store, "allocation": str(allocation), "auth": auth}


def _camera_job(world, key="r1-handoff"):
    store = world["store"]
    created = store.enqueue(job_family="camera.capture.request", payload={},
                            idempotency_key=key, **store.grant, farm="farm-a",
                            plot="plot-1", now=_now())
    return created["job"]["job_id"]


def _child(allocation: str, job_id: str, mode: str):
    return subprocess.run(
        [sys.executable, "-B", CHILD, str(allocation), job_id, mode],
        capture_output=True, text=True, timeout=180,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "PYTHONPATH": os.pathsep.join((ROOT, os.path.join(ROOT, "tests")))})


def test_a_lost_handoff_is_reconciled_from_durable_state_after_a_restart(world):
    """The historical hole: disposition committed, process dead, event missing."""
    store = world["store"]
    job_id = _camera_job(world, key="r1-lost")
    completed = _child(world["allocation"], job_id, "lost")
    assert completed.returncode == 7, (completed.returncode, completed.stderr[-1500:])

    reopened = SchedulerStore(world["allocation"], environment="broker")
    reopened.install(now=_now())
    assert reopened.job(job_id)["state"] == "blocked"      # the fact survived
    assert reopened.handoff_events() == []                 # the event did not

    first = reopened.reconcile_handoffs(now=_now())
    assert first["emitted"] == 1
    events = reopened.handoff_events()
    assert len(events) == 1
    assert events[0]["kind"] == handoff.KIND_BLOCKED_DEPENDENCY
    assert events[0]["source"]["job_id"] == job_id
    assert events[0]["authority_scope"]["farm"] == "farm-a"
    # deterministic: any number of further passes, in any process, emit nothing new
    assert reopened.reconcile_handoffs(now=_now())["emitted"] == 0
    again = SchedulerStore(world["allocation"], environment="broker")
    assert again.reconcile_handoffs(now=_now())["emitted"] == 0
    assert len(again.handoff_events()) == 1


def test_a_crash_inside_the_shared_transaction_writes_neither_fact(world):
    """One durable fact: a death in the transaction leaves no disposition and no event."""
    store = world["store"]
    job_id = _camera_job(world, key="r1-atomic")
    completed = _child(world["allocation"], job_id, "atomic")
    assert completed.returncode == 8, (completed.returncode, completed.stderr[-1500:])

    reopened = SchedulerStore(world["allocation"], environment="broker")
    reopened.install(now=_now())
    job = reopened.job(job_id)
    assert job["state"] == "leased", job["state"]    # nothing was half-written
    assert job["outcome_code"] is None
    assert reopened.handoff_events() == []
    # and the interrupted attempt is still recoverable the ordinary way
    later = _now() + timedelta(seconds=120)
    report = reopened.reconcile_expired(now=later,
                                        probes={"camera.capture.request":
                                                lambda store_, job: "NO_EFFECT"})
    assert report["count"] == 1


def test_recovery_and_uncertainty_are_represented_truthfully(world):
    store = world["store"]
    committed = _camera_job(world, key="r1-recovered")
    uncertain = _camera_job(world, key="r1-uncertain")
    assert store.claim("r1-worker", lease_s=1.0, now=_now()) is not None
    assert store.claim("r1-worker", lease_s=1.0, now=_now()) is not None

    def probe(store_, job_id):
        return "EFFECT_COMMITTED" if job_id == committed else "EFFECT_OUTCOME_UNCERTAIN"

    later = _now() + timedelta(seconds=120)
    report = store.reconcile_expired(now=later,
                                     probes={"camera.capture.request": probe})
    assert report["count"] == 2, report
    kinds = {event["source"]["job_id"]: event["kind"] for event in store.handoff_events()}
    assert kinds[committed] == handoff.KIND_RECOVERY
    assert kinds[uncertain] == handoff.KIND_OUTCOME_UNCERTAIN
    # a retryable deferral is NOT a handoff: silence is a decision, not an omission
    assert len(store.handoff_events()) == 2


def test_the_handoff_scope_stays_authoritative(world):
    store = world["store"]
    job_id = _camera_job(world, key="r1-scope")
    claim = store.claim("r1-worker", lease_s=60.0, now=_now())
    assert claim["job_id"] == job_id
    store.block(claim, code="CAMERA_CONSUMER_UNAVAILABLE", detail="absent", now=_now())
    event = store.handoff_events()[0]
    assert event["authority_scope"] == {"farm": "farm-a", "plot": "plot-1",
                                        "resource": None, "subject": store.grant["subject"],
                                        "mode": "advisory"}
    assert len(store.handoff_events(farm="farm-a")) == 1
    assert store.handoff_events(farm="farm-z") == []


def test_no_consumer_and_no_delivery_is_implemented(world):
    status = handoff.status()
    assert status["G04_CONSUMER_ADOPTION"] == "PENDING_G04"
    assert status["LIVE_NOTIFICATION_DELIVERY"] == "NOT_AUTHORIZED"
    assert status["merged"] is False
    source = open(os.path.join(ROOT, "services", "g02", "handoff.py"), encoding="utf-8").read()
    for forbidden in ("import requests", "import httpx", "smtplib", "mqtt", "urllib"):
        assert forbidden not in source, forbidden
