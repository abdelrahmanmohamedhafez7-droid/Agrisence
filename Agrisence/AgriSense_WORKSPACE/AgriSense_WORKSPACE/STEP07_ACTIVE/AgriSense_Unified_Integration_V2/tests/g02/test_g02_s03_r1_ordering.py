"""GC-G02-S03-R1 / §2 — the G01 authority-ordering boundary, causally.

Central's finding: ``EffectBoundary`` held a scheduler-store ``BEGIN IMMEDIATE``, which
protects scheduler mutations and nothing else. ``OperationalAuthority.authorize()`` reads a
*separate* G01 database, so a revocation could commit between the last authority read and the
protected effect and be silently ignored — the same cross-store distinction G01 resolved.

What these controls establish, and each one fails if the property regresses:

* the G01 writer exclusion is **held** from the final authority read until the protected
  mutation commits: a revocation attempted from another **process** while the boundary is
  open cannot commit, and commits only afterwards (``…cannot_commit_while_the_boundary…``);
* a revocation that committed **before** the boundary **refuses** the effect, which is what
  makes the ordering meaningful in both directions;
* the claim identity is the **sealed** one: a durable row whose identity was re-labelled is
  refused rather than re-authorized on its new credentials;
* an expired or superseded claim cannot write the effect;
* scope correspondence: an allocation-wide occurrence is not authorized by a farm-scoped
  decision, nor the reverse;
* an operational scheduled projection cannot commit without its guard;
* two processes ordering over the same stores do not deadlock.

Every wait is a test-owned barrier; nothing asserts that something "usually" happens.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
import threading
from datetime import datetime, timedelta, timezone

import pytest

from services.g02 import authz, handlers
from services.g02.effects import EffectBoundary, EffectOrderingRefused
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore, StaleWorkerRefused
from tests.g02 import _support

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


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
    store.auth = auth
    operator = _support.add_operator(auth, farm="farm-a", plot="plot-1",
                                     username="r1-operator")
    return {"store": store, "allocation": str(allocation), "auth": auth,
            "operator": operator}


def _enqueue(world, *, family="monitoring.projection", key="r1", farm="farm-a",
             plot="plot-1", payload=None, mode="monitor", principal="owner"):
    store = world["store"]
    # GC-G02-S03-R2: a monitoring occurrence's EFFECT is allocation-wide (the projection
    # evaluates every node), so it may only run under allocation-wide authority -- the
    # owner's ``*`` membership. Controls that need a farm-scoped principal ask for the
    # operator explicitly, and those controls use a farm-scoped family.
    source = world["operator"] if principal == "operator" else world["auth"]
    grant = {name: value for name, value in source["grant"].items() if name != "mode"}
    created = store.enqueue(job_family=family, payload=payload or {}, idempotency_key=key,
                            **grant, farm=farm, plot=plot, mode=mode, now=_now())
    return store.job(created["job"]["job_id"])


def _boundary(world, claim, **kwargs):
    return EffectBoundary(world["store"], cycle_id=f"g02:{claim['job_id']}:{claim['attempt_no']}",
                          environment="broker",
                          authority=_support.operational_authority(world["allocation"]),
                          clock=_now, **kwargs)


def _run_child(code: str, *args, timeout=60):
    return subprocess.run(
        [sys.executable, "-B", "-c", textwrap.dedent(code), *args],
        capture_output=True, text=True, timeout=timeout,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "PYTHONPATH": os.pathsep.join((ROOT, os.path.join(ROOT, "tests")))})


# --------------------------------------------------------------------------- #
# 1-2. The revocation attempt, from another process, on both sides of the window
# --------------------------------------------------------------------------- #
REVOKE_CHILD = """
    import json, os, sys
    allocation, actor_session, actor_user, target = sys.argv[1:5]
    from services.g01.identity import G01Authority, VerifiedActor

    authority = G01Authority(os.path.join(allocation, "authority.sqlite3"))
    actor = VerifiedActor(user_id=actor_user, session_id=actor_session, domain="human")
    try:
        authority.revoke_session(actor, target, reason="r1 ordering control")
    except Exception as exc:                                  # noqa: BLE001 - measured
        print(json.dumps({"committed": False,
                          "error": type(exc).__name__,
                          "detail": str(exc)[:200]}))
        raise SystemExit(0)
    print(json.dumps({"committed": True}))
"""


def test_a_revocation_cannot_commit_while_the_boundary_holds_the_authority(world):
    job = _enqueue(world, family="soil.irrigation.advisory", key="r1-lock", mode="advisory",
                   principal="operator")
    claim = world["store"].claim("r1-worker", lease_s=60.0, now=_now())
    assert claim["job_id"] == job["job_id"]

    released = threading.Event()
    attempted = threading.Event()
    results: dict = {}

    def pause(boundary):
        """The named statement: the final authority read has happened, the lock is held."""
        attempted.set()
        released.wait(timeout=60)

    boundary = _boundary(world, claim, pause=pause)
    errors: list[BaseException] = []

    def enter():
        """Enter, mutate and commit in ONE thread: a boundary is single-threaded state."""
        try:
            boundary.__enter__()
            world["store"].complete(claim, outcome_code="R1_EFFECT", effect_kind="r1_probe",
                                    now=_now(), connection=boundary.connection())
        except BaseException as exc:                          # noqa: BLE001 - captured
            errors.append(exc)
        finally:
            boundary.close()

    thread = threading.Thread(target=enter, name="r1-boundary", daemon=True)
    thread.start()
    assert attempted.wait(timeout=30), "the boundary never reached its final read"

    child = _run_child(REVOKE_CHILD, world["allocation"],
                       world["auth"]["actor"].session_id, world["auth"]["actor"].user_id,
                       world["operator"]["session"])
    assert child.returncode == 0, child.stderr[-2000:]
    results = json.loads(child.stdout.strip().splitlines()[-1])

    # the other process could NOT commit the revocation while the boundary held the store
    assert results["committed"] is False, results
    assert results["error"] == "OperationalError" or "locked" in results["detail"].lower(), \
        results

    released.set()
    thread.join(timeout=60)
    assert not errors, errors
    # the effect committed inside the boundary; only now is the revocation possible

    retry = _run_child(REVOKE_CHILD, world["allocation"],
                       world["auth"]["actor"].session_id, world["auth"]["actor"].user_id,
                       world["operator"]["session"])
    assert retry.returncode == 0, retry.stderr[-2000:]
    assert json.loads(retry.stdout.strip().splitlines()[-1])["committed"] is True
    assert world["store"].receipt_for("r1-lock")["effect_kind"] == "r1_probe"


def test_a_revocation_committed_before_the_boundary_refuses_the_effect(world):
    job = _enqueue(world, family="soil.irrigation.advisory", key="r1-revoked",
                   mode="advisory", principal="operator")
    claim = world["store"].claim("r1-worker", lease_s=60.0, now=_now())
    assert claim["job_id"] == job["job_id"]
    child = _run_child(REVOKE_CHILD, world["allocation"],
                       world["auth"]["actor"].session_id, world["auth"]["actor"].user_id,
                       world["operator"]["session"], timeout=60)
    assert child.returncode == 0, child.stderr[-2000:]
    assert json.loads(child.stdout.strip().splitlines()[-1])["committed"] is True

    with pytest.raises(EffectOrderingRefused) as refused:
        _boundary(world, claim).__enter__()
    assert "REVOKED" in str(refused.value) or "SESSION" in str(refused.value), refused.value
    # and neither the receipt nor the domain outcome exists
    assert world["store"].receipt_for("r1-revoked") is None


# --------------------------------------------------------------------------- #
# 3-4. The sealed claim identity, and supersession
# --------------------------------------------------------------------------- #
def test_the_sealed_claim_identity_is_validated_not_reconstructed(world):
    """A row re-labelled after the lease was granted is refused, not re-authorized."""
    import sqlite3

    job = _enqueue(world, key="r1-seal")
    claim = world["store"].claim("r1-worker", lease_s=60.0, now=_now())
    assert claim["job_id"] == job["job_id"]
    # a later writer changes the identity the job claims to run as
    with sqlite3.connect(os.path.join(world["allocation"], "g02_scheduler.sqlite3")) as conn:
        conn.execute("UPDATE g02_job SET subject='somebody-else' WHERE job_id=?",
                     (job["job_id"],))
        conn.commit()
    with pytest.raises(EffectOrderingRefused) as refused:
        _boundary(world, claim).__enter__()
    assert "CLAIM_SEAL_MISMATCH" in str(refused.value), refused.value


def test_a_superseded_claim_cannot_write_the_effect(world):
    job = _enqueue(world, key="r1-stale")
    first = world["store"].claim("r1-worker", lease_s=1.0, now=_now())
    assert first["job_id"] == job["job_id"]
    later = _now() + timedelta(seconds=5)
    world["store"].reconcile_expired(now=later, probes=dict(handlers.EFFECT_PROBES))
    second = world["store"].claim("r1-replacement", lease_s=60.0, now=later)
    assert second is not None and second["fence"] > first["fence"]
    with pytest.raises((StaleWorkerRefused, EffectOrderingRefused)):
        _boundary(world, first).__enter__()
    # the replacement claim still works, and it is a different sealed identity
    boundary = _boundary(world, second)
    boundary.__enter__()
    assert boundary.claim["seal"] != first["seal"]
    boundary.close()


# --------------------------------------------------------------------------- #
# 5. Scope correspondence
# --------------------------------------------------------------------------- #
def test_an_allocation_wide_occurrence_is_not_authorized_by_a_farm_scoped_decision(world):
    store = world["store"]
    store.enqueue(job_family="monitoring.projection", payload={}, idempotency_key="r1-wide",
                  **store.grant, farm=None, plot=None, now=_now())
    store.enqueue(job_family="monitoring.projection", payload={}, idempotency_key="r1-odd",
                  **store.grant, farm=None, plot="plot-1", now=_now())
    wide = store.claim("r1-worker", lease_s=60.0, now=_now())
    boundary = _boundary(world, wide)
    boundary.__enter__()
    assert boundary.exclusion["scope_class"] == "allocation_wide"
    boundary.close()

    odd = store.claim("r1-worker", lease_s=60.0, now=_now())
    with pytest.raises(EffectOrderingRefused) as refused:
        _boundary(world, odd).__enter__()
    assert "SCOPE_CLASS_MISMATCH" in str(refused.value), refused.value


def test_a_farm_scoped_occurrence_is_authorized_only_for_its_own_farm(world):
    store = world["store"]
    _enqueue(world, family="soil.irrigation.advisory", key="r1-farm", farm="farm-a",
             plot="plot-1", mode="advisory", principal="operator")
    claim = store.claim("r1-worker", lease_s=60.0, now=_now())
    boundary = _boundary(world, claim)
    boundary.__enter__()
    assert boundary.exclusion["scope_class"] == "farm_scoped"
    boundary.close()
    # the same job moved to a farm the decision does not cover is refused
    import sqlite3

    with sqlite3.connect(os.path.join(world["allocation"], "g02_scheduler.sqlite3")) as conn:
        conn.execute("UPDATE g02_job SET scope_farm='farm-z' WHERE job_id=?",
                     (claim["job_id"],))
        conn.commit()
    with pytest.raises((EffectOrderingRefused, StaleWorkerRefused)) as refused:
        _boundary(world, claim).__enter__()
    assert "SCOPE" in str(refused.value) or "SEAL" in str(refused.value), refused.value


# --------------------------------------------------------------------------- #
# 6. No bypass through an optional projection guard
# --------------------------------------------------------------------------- #
def test_an_operational_scheduled_projection_cannot_run_without_its_guard(world, tmp_path):
    f02_root = tmp_path / "f02"
    f02_root.mkdir(mode=0o700)
    store = world["store"]
    store.enqueue(job_family="monitoring.projection", payload={}, idempotency_key="r1-guard",
                  **store.grant, farm="farm-a", plot="plot-1", now=_now())
    worker = Worker(WorkerConfig(root=store.root, environment="broker", worker_id="r1-guard",
                                 families=("monitoring.projection",)),
                    store=store, clock=_now, guard_required=True,
                    authority=_support.operational_authority(world["allocation"]))
    summary = worker.run_once()
    assert summary["blocked"] == 1 and summary["completed"] == 0
    job = store.jobs()[0]
    assert job["outcome_code"] == "PROJECTION_GUARD_ABSENT"
    assert store.receipt_for("r1-guard") is None
    from iot.f02_database import DB_NAME

    assert not os.path.isfile(os.path.join(str(f02_root), DB_NAME))


# --------------------------------------------------------------------------- #
# 7. No cross-store deadlock: two processes ordering over the same stores
# --------------------------------------------------------------------------- #
def test_two_processes_ordering_over_the_same_stores_do_not_deadlock(world):
    """Scheduler → G01 → (domain) versus the accepted G01 ordering path, concurrently.

    Both processes take the *same* accepted ordering guard over the *same* authority store.
    If the lock order were inconsistent, one of them would wait forever; instead each
    either completes or is refused by name, and the pair always terminates.
    """
    job = _enqueue(world, key="r1-deadlock")
    claim = world["store"].claim("r1-worker", lease_s=60.0, now=_now())
    assert claim["job_id"] == job["job_id"]

    child_code = """
        import os, sys, time
        allocation = sys.argv[1]
        from services.g01.device_authority import binding_ordering_guard

        started = time.monotonic()
        try:
            with binding_ordering_guard(db_path=os.path.join(allocation, "authority.sqlite3"),
                                        timeout_s=10.0) as connection:
                connection.execute("SELECT 1").fetchone()
                time.sleep(0.2)
            print(f"ordered:{time.monotonic() - started:.2f}")
        except Exception as exc:                              # noqa: BLE001 - measured
            print(f"refused:{type(exc).__name__}:{time.monotonic() - started:.2f}")
    """
    children = []
    for _ in range(3):
        children.append(subprocess.Popen([sys.executable, "-B", "-c", textwrap.dedent(child_code),
                                         world["allocation"]],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        text=True, env={**os.environ,
                                                        "PYTHONDONTWRITEBYTECODE": "1",
                                                        "PYTHONPATH": ROOT}))
    boundary = _boundary(world, claim)
    boundary.__enter__()
    boundary.close()
    for child in children:
        out, err = child.communicate(timeout=60)
        assert child.returncode == 0, err[-1000:]
        assert out.startswith(("ordered:", "refused:")), out
    # and the store is still consistent and writable after the concurrent window
    assert world["store"].validate() == 3
