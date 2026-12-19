"""GC-G02-S03-R2 — the four boundary corrections, each with the control that decides it.

Central's R2 finding was narrow and concrete: the *common protected-effect boundary* was
still wrong in four places. Nothing else is corrected here, and nothing is reopened.

1. **Actual monitoring scope.** ``project_once_on_lease()`` evaluates every simulation node
   in its environment, so a monitoring occurrence's *effect* is allocation-wide even when
   the row names a farm. Authority now has an authoritative ``scope`` field, and
   allocation-wide authority means the permission held through the explicit ``*`` membership
   -- not a farm-only membership whose role happens to be Owner. A farm-scoped principal is
   refused, and the refusal leaves no projection effect behind (no cycle row in the real F02
   store, no receipt). A globally authorized control runs the same occurrence and does.

2. **Originating claim correspondence.** The queued request carries the claim it was
   enqueued under (seal, attempt, owner, fence, occurrence, scope, payload identity), and the
   owner thread compares it to durable scheduler state after dequeue. A request with the
   current cycle identity and a wrong originating seal is refused; the lease token never
   reaches a report.

3. **No unguarded operational entry.** The standalone CLI composes ``guard_required=True``,
   so a monitoring occurrence is refused by name instead of calling ``evaluate_once`` outside
   the guarded owner. The route is exercised as the actual CLI, and the CLI accepts no seam
   injection.

4. **Camera pending-request mutation.** The pending request is a protected mutation: it is
   created inside the validated window (G01 writer exclusion held, claim seal/fence
   revalidated) and committed there. A revocation from another process is ordered either
   before it (refusing it) or after the request is durable. The pending-consumer semantics
   are unchanged: no capture receipt, image, inference or delivery.
"""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import textwrap
import threading
from datetime import datetime, timezone

import pytest

from services.g02 import camera, handlers
from services.g02.effects import EffectBoundary, EffectOrderingRefused
from services.g02.gateway_composition import claim_bundle
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerStore
from tests.g02 import _support

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENVIRONMENT = "broker"


def _now():
    return datetime.now(timezone.utc)


def _run_child(code: str, *args, timeout=90):
    return subprocess.run(
        [sys.executable, "-B", "-c", textwrap.dedent(code), *args],
        capture_output=True, text=True, timeout=timeout,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "PYTHONPATH": os.pathsep.join((ROOT, os.path.join(ROOT, "tests")))})


# --------------------------------------------------------------------------- #
# the controlled environment: real authority, real F02 sandbox, real owner thread
# --------------------------------------------------------------------------- #
@pytest.fixture()
def world(tmp_path):
    allocation = tmp_path / "allocation"
    allocation.mkdir(mode=0o700)
    os.chmod(str(allocation), 0o700)
    store = SchedulerStore(str(allocation), environment=ENVIRONMENT)
    store.install(now=_now())
    auth = _support.provision_authority(str(allocation))
    store.grant = auth["grant"]
    # two independently provisioned farms inside one allocation authority
    farms = {}
    for farm in ("farm-a", "farm-b"):
        farms[farm] = _support.add_operator(auth, farm=farm,
                                            username=f"r2-farm-{farm}")
    # a second ALLOCATION-WIDE principal: the real 'global' control (the camera family needs
    # device:manage, which is Owner-only, so this is an Owner holding the explicit '*' farm)
    second = _support.add_principal(auth, farm="*", username="r2-global", role="OWNER")
    return {"store": store, "allocation": str(allocation), "auth": auth, "farms": farms,
            "global": second, "root": allocation}


def _f02_world(world, tmp_path):
    """A real F02 sandbox and the accepted owner-thread executor over it."""
    import f04_lifecycle_support as L
    from iot.f02_b23_executor import SimulationExecutor
    from iot.f02_managed_database import ManagedSimulation

    f02_root = L.provision(tmp_path, name="f02")
    with ManagedSimulation(f02_root, environment=ENVIRONMENT) as lease:
        lease.install_f02c_extension()
    store = world["store"]
    store.effect_root = str(f02_root)
    authority = _support.operational_authority(world["allocation"])
    from services.g02.effects import ProjectionGuard

    guard = ProjectionGuard(store, environment=ENVIRONMENT, authority=authority,
                            require_claim=True)
    executor = SimulationExecutor(str(f02_root), environment=ENVIRONMENT, capacity=8,
                                  projection_guard=guard)
    executor.__enter__()
    world["executor"] = executor
    world["guard"] = guard
    world["f02_root"] = f02_root
    world["authority"] = authority

    def submit(cycle_id, *, claim=None):
        from iot.f02_b23_executor import _SealedProjectionRequest

        return executor.submit_projection(
            _SealedProjectionRequest(environment=ENVIRONMENT, cycle_id=cycle_id,
                                     claim=claim_bundle(claim, cycle_id))).result(timeout=120)

    world["submit"] = submit
    yield world
    executor.__exit__(None, None, None)


def _cycles(f02_root) -> list[tuple]:
    from iot.f02_database import DB_NAME

    path = os.path.join(str(f02_root), DB_NAME)
    if not os.path.isfile(path):
        return []
    connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return connection.execute(
            "SELECT cycle_id, outcome FROM f02c_evaluation_cycle ORDER BY rowid").fetchall()
    finally:
        connection.close()


def _enqueue(world, *, family="monitoring.projection", key="r2", farm="farm-a",
             plot="plot-1", payload=None, mode="monitor", principal="owner"):
    store = world["store"]
    source = world["global"] if principal == "global" else (
        world["farms"]["farm-a"] if principal == "farm-a" else (
            world["farms"]["farm-b"] if principal == "farm-b" else world["auth"]))
    grant = {name: value for name, value in source["grant"].items() if name != "mode"}
    created = store.enqueue(job_family=family, payload=payload or {}, idempotency_key=key,
                            **grant, farm=farm, plot=plot, mode=mode, now=_now())
    return store.job(created["job"]["job_id"])


# --------------------------------------------------------------------------- #
# 1. actual monitoring scope
# --------------------------------------------------------------------------- #
def test_a_farm_only_principal_cannot_authorize_the_allocation_wide_projection(world, tmp_path):
    """Two real farms, a real farm-scoped principal, and a real projection store."""
    store = world["store"]
    for farm in ("farm-a", "farm-b"):
        job = _enqueue(world, key=f"r2-scope-{farm}", farm=farm, principal=farm)
        assert job["farm"] == farm

    worker = Worker(WorkerConfig(root=store.root, environment=ENVIRONMENT,
                                 worker_id="r2-scope", families=("monitoring.projection",)),
                    store=store, clock=_now,
                    authority=_support.operational_authority(world["allocation"]),
                    guard_required=True)
    summary = worker.run_once()
    assert summary["completed"] == 0 and summary["blocked"] == 2, summary
    codes = {job["outcome_code"] for job in store.jobs()}
    assert codes <= {"ALLOCATION_SCOPE_NOT_HELD", "SCOPE_CLASS_MISMATCH"}, codes
    # no unauthorized projection effect: no receipt, and nothing was projected at all
    assert all(store.receipt_for(job["idempotency_key"]) is None for job in store.jobs())
    assert not os.path.isfile(os.path.join(world["allocation"], "f02.sqlite3"))


def test_a_farm_scoped_decision_is_refused_at_the_boundary_even_with_a_farm_named(
        world, tmp_path):
    """The effect class decides, not the row: a farm-named monitoring occurrence is wide."""
    store = world["store"]
    _enqueue(world, key="r2-scope-farm-named", farm="farm-a", principal="farm-a")
    claim = store.claim("r2-boundary", lease_s=60.0, now=_now())
    boundary = EffectBoundary(store, cycle_id=f"g02:{claim['job_id']}:{claim['attempt_no']}",
                              environment=ENVIRONMENT, clock=_now,
                              authority=_support.operational_authority(world["allocation"]))
    with pytest.raises(EffectOrderingRefused) as refused:
        boundary.__enter__()
    message = str(refused.value)
    assert "SCOPE_CLASS_MISMATCH" in message or "ALLOCATION_SCOPE_NOT_HELD" in message, message
    assert "allocation-wide" in message or "allocation scope" in message, message
    assert store.receipt_for("r2-scope-farm-named") is None


def test_the_globally_authorized_control_runs_the_same_occurrence(world, tmp_path):
    """The pair to the refusal: allocation-wide authority produces a real projection."""
    gen = _f02_world(world, tmp_path)
    world = next(gen)
    store = world["store"]
    job = _enqueue(world, key="r2-scope-global", farm="farm-a", principal="global")
    worker = Worker(WorkerConfig(root=store.root, environment=ENVIRONMENT,
                                 worker_id="r2-global", families=("monitoring.projection",)),
                    store=store, clock=_now, authority=world["authority"],
                    projection_submitter=world["submit"], guard_required=True)
    summary = worker.run_once()
    assert summary["completed"] == 1, summary
    row = store.job(job["job_id"])
    assert row["state"] == "completed" and row["effect_state"] == "EFFECT_COMMITTED"
    expected = handlers.projection_cycle_id({**row, "attempt_no": row["attempt_count"]})
    rows = [cycle for cycle in _cycles(world["f02_root"]) if cycle[0] == expected]
    assert rows and rows[0][1] == "completed", (rows, _cycles(world["f02_root"]))
    assert store.receipt_for("r2-scope-global")["effect_kind"] == "f02c_projection"
    try:
        next(gen)
    except StopIteration:
        pass


def test_the_decision_carries_an_authoritative_scope(world):
    """``Authorization`` now states the scope class the decision was taken for."""
    operator = world["farms"]["farm-a"]
    authority = _support.operational_authority(world["allocation"])
    decision = authority.authorize(
        {"job_family": "soil.irrigation.advisory", "mode": "advisory",
         "subject": operator["subject"], "authz_session": operator["session"],
         "farm": "farm-a", "plot": "plot-1", "payload": {}})
    assert decision.allowed and decision.scope["class"] == "farm_scoped", decision
    assert decision.scope["farm"] == "farm-a"

    wide = authority.authorize(
        {"job_family": "monitoring.projection", "mode": "monitor",
         "subject": world["global"]["subject"], "authz_session": world["global"]["session"],
         "farm": None, "plot": None, "payload": {}})
    assert wide.allowed and wide.scope["class"] == "allocation_wide", wide

    # the farm-named occurrence: the membership covers farm-a, so the refusal is exactly the
    # allocation-scope one -- the effect is wide even though the row is not
    denied = authority.authorize(
        {"job_family": "monitoring.projection", "mode": "monitor",
         "subject": operator["subject"], "authz_session": operator["session"],
         "farm": "farm-a", "plot": "plot-1", "payload": {}})
    assert denied.allowed is False and denied.code == "ALLOCATION_SCOPE_NOT_HELD", denied

    # the same principal asked for the allocation itself: G01 refuses the membership first,
    # which is the other truthful refusal of the same act
    no_membership = authority.authorize(
        {"job_family": "monitoring.projection", "mode": "monitor",
         "subject": operator["subject"], "authz_session": operator["session"],
         "farm": None, "plot": None, "payload": {}})
    assert no_membership.allowed is False
    assert no_membership.code == "MEMBERSHIP_NOT_HELD", no_membership


# --------------------------------------------------------------------------- #
# 2. originating claim correspondence
# --------------------------------------------------------------------------- #
def _submitted(world, job, *, tamper=None):
    """Enqueue/claim and submit one queued projection, optionally tampering the claim."""
    store = world["store"]
    claim = store.claim("r2-submit", lease_s=120.0, now=_now())
    assert claim is not None and claim["job_id"] == job["job_id"]
    cycle_id = f"g02:{claim['job_id']}:{claim['attempt_no']}"
    bundle = claim_bundle(claim, cycle_id)
    if tamper:
        bundle.update(tamper)
    from iot.f02_b23_executor import _SealedProjectionRequest

    return world["executor"].submit_projection(
        _SealedProjectionRequest(environment=ENVIRONMENT, cycle_id=cycle_id,
                                 claim=bundle))


def test_a_request_with_the_current_cycle_identity_and_a_wrong_seal_is_refused(world,
                                                                              tmp_path):
    gen = _f02_world(world, tmp_path)
    world = next(gen)
    store = world["store"]
    job = _enqueue(world, key="r2-seal", farm=None, plot=None, principal="global")
    handle = _submitted(world, job, tamper={"seal": "0" * 64})
    with pytest.raises(EffectOrderingRefused) as refused:
        handle.result(timeout=120)
    assert "ORIGINATING_CLAIM_MISMATCH" in str(refused.value), refused.value
    # the cycle identity was valid and yet nothing was projected
    assert _cycles(world["f02_root"]) == []
    assert store.job(job["job_id"])["state"] == "leased"
    try:
        next(gen)
    except StopIteration:
        pass


def test_the_unmodified_originating_claim_projects_once(world, tmp_path):
    gen = _f02_world(world, tmp_path)
    world = next(gen)
    store = world["store"]
    job = _enqueue(world, key="r2-seal-ok", farm=None, plot=None, principal="global")
    summary = _submitted(world, job).result(timeout=120)
    assert summary["outcome"] == "completed" and summary["executor_thread_owned"] is True
    cycles = _cycles(world["f02_root"])
    assert len(cycles) == 1 and cycles[0][0] == f"g02:{job['job_id']}:1", cycles
    try:
        next(gen)
    except StopIteration:
        pass


def test_a_request_that_carries_no_originating_claim_is_refused_by_the_guard(world,
                                                                           tmp_path):
    gen = _f02_world(world, tmp_path)
    world = next(gen)
    store = world["store"]
    job = _enqueue(world, key="r2-seal-absent", farm=None, plot=None, principal="global")
    claim = store.claim("r2-submit", lease_s=120.0, now=_now())
    cycle_id = f"g02:{claim['job_id']}:{claim['attempt_no']}"
    from iot.f02_b23_executor import _SealedProjectionRequest

    handle = world["executor"].submit_projection(
        _SealedProjectionRequest(environment=ENVIRONMENT, cycle_id=cycle_id))
    with pytest.raises(EffectOrderingRefused) as refused:
        handle.result(timeout=120)
    assert "ORIGINATING_CLAIM_ABSENT" in str(refused.value), refused.value
    assert _cycles(world["f02_root"]) == []
    assert store.job(job["job_id"])["state"] == "leased"
    try:
        next(gen)
    except StopIteration:
        pass


def test_the_lease_credential_never_reaches_a_report(world, tmp_path):
    gen = _f02_world(world, tmp_path)
    world = next(gen)
    store = world["store"]
    job = _enqueue(world, key="r2-seal-report", farm=None, plot=None, principal="global")
    claim = store.claim("r2-submit", lease_s=120.0, now=_now())
    token = claim["lease_token"]
    cycle_id = f"g02:{claim['job_id']}:{claim['attempt_no']}"
    from iot.f02_b23_executor import _SealedProjectionRequest

    request = _SealedProjectionRequest(environment=ENVIRONMENT, cycle_id=cycle_id,
                                       claim=claim_bundle(claim, cycle_id))
    assert token not in repr(request)
    assert token not in json.dumps(request.claim)
    world["executor"].submit_projection(request).result(timeout=120)
    boundary = dict(world["guard"].last_boundary)
    assert token not in json.dumps(boundary, default=str)
    assert boundary["seal"] == claim["seal"]
    assert job["job_id"] in json.dumps(boundary)
    try:
        next(gen)
    except StopIteration:
        pass


# --------------------------------------------------------------------------- #
# 3. no unguarded operational entry
# --------------------------------------------------------------------------- #
def _cli(allocation: str, *extra: str):
    return subprocess.run(
        [sys.executable, "-B", "-m", "services.g02", "--root", str(allocation),
         "--environment", ENVIRONMENT, *extra],
        capture_output=True, text=True, timeout=180, cwd=ROOT,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1",
             "PYTHONPATH": os.pathsep.join((ROOT, os.path.join(ROOT, "tests")))})


def test_the_standalone_entry_refuses_monitoring_without_the_guarded_owner(world):
    store = world["store"]
    for family, key, farm, plot in (
            ("monitoring.projection", "cli-monitor", None, None),
            ("camera.capture.request", "cli-camera", "farm-a", "plot-1")):
        store.upsert_schedule(
            schedule_id=key, job_family=family, interval_s=3600.0, mode="monitor",
            due_at_utc=_now(), farm=farm, plot=plot,
            payload={"scope": {"farm": farm, "plot": plot}} if family.startswith("camera")
            else {},
            authz_subject=world["auth"]["subject"],
            authz_session=world["auth"]["session"], now=_now())

    completed = _cli(world["allocation"], "--once", "--worker-id", "cli-worker")
    assert completed.returncode == 0, completed.stderr[-2000:]
    summary = json.loads(completed.stdout.strip().splitlines()[-1])["G02_CYCLE"]
    assert summary["blocked"] == 2 and summary["completed"] == 0, summary
    jobs = {job["job_family"]: job for job in store.jobs()}
    assert jobs["monitoring.projection"]["state"] == "blocked"
    assert jobs["monitoring.projection"]["outcome_code"] == "PROJECTION_GUARD_ABSENT"
    # nothing was projected: there is no F02 store in this allocation at all
    assert _cycles(world["root"]) == []
    # and the protected mutation that the CLI *can* perform still happened, under the gate
    assert jobs["camera.capture.request"]["state"] == "blocked"
    assert jobs["camera.capture.request"]["outcome_code"] == "CAMERA_CONSUMER_UNAVAILABLE"
    requests = store.camera_requests()
    assert len(requests) == 1 and requests[0]["state"] == "pending_consumer"


def test_the_standalone_entry_accepts_no_test_owned_seam(world):
    """A synthetic reader/submitter cannot be injected into the operational entry."""
    for seam in ("--sensor-reader", "--projection-submitter", "--authority", "--policy"):
        completed = _cli(world["allocation"], "--once", seam, "synthetic")
        assert completed.returncode != 0, (seam, completed.stdout[-400:])
        assert "unrecognized arguments" in completed.stderr or completed.returncode == 2
    # the only injection surface that exists is the deployment configuration file-less
    # surface exercised above: a private allocation, an explicit --install and no flags
    status = _cli(world["allocation"], "--status")
    assert status.returncode == 0
    payload = json.loads(status.stdout.strip().splitlines()[-1])["G02_STATUS"]
    assert "authority" in payload and "jobs" in payload


# --------------------------------------------------------------------------- #
# 4. camera pending-request mutation ordering
# --------------------------------------------------------------------------- #
REVOKE_CHILD = """
    import json, os, sys
    allocation, actor_session, actor_user, target = sys.argv[1:5]
    from services.g01.identity import G01Authority, VerifiedActor

    authority = G01Authority(os.path.join(allocation, "authority.sqlite3"))
    actor = VerifiedActor(user_id=actor_user, session_id=actor_session, domain="human")
    try:
        authority.revoke_session(actor, target, reason="r2 camera ordering control")
    except Exception as exc:                                  # noqa: BLE001 - measured
        print(json.dumps({"committed": False, "error": type(exc).__name__,
                          "detail": str(exc)[:200]}))
        raise SystemExit(0)
    print(json.dumps({"committed": True}))
"""


def _camera_job(world, *, key="r2-camera", principal="global", farm="farm-a",
                plot="plot-1"):
    return _enqueue(world, family="camera.capture.request", key=key, farm=farm, plot=plot,
                    payload={"scope": {"farm": farm, "plot": plot}}, mode="advisory",
                    principal=principal)


def _camera_window(world, claim, **kwargs):
    return EffectBoundary(
        world["store"], cycle_id=f"g02:{claim['job_id']}:{claim['attempt_no']}",
        environment=ENVIRONMENT, authority=_support.operational_authority(
            world["allocation"]), clock=_now, **kwargs)


def test_a_concurrent_revocation_cannot_commit_before_the_pending_request_is_durable(world):
    """The request insert is the protected mutation; the exclusion is held through it."""
    store = world["store"]
    job = _camera_job(world, key="r2-camera-lock")
    claim = store.claim("r2-camera", lease_s=120.0, now=_now())
    assert claim["job_id"] == job["job_id"]

    released = threading.Event()
    reached = threading.Event()
    results: dict = {}
    errors: list[BaseException] = []

    def pause(_boundary):
        reached.set()
        released.wait(timeout=120)

    def mutate():
        try:
            boundary = _camera_window(world, claim, pause=pause)
            boundary.__enter__()
            camera.request_capture(
                store=store, job=job, scope={"farm": "farm-a", "plot": "plot-1"},
                consumer_state="UNAVAILABLE", claim=boundary.claim, now=_now(),
                connection=boundary.connection())
            boundary.commit()
            boundary.close()
        except BaseException as exc:                           # noqa: BLE001 - captured
            errors.append(exc)

    thread = threading.Thread(target=mutate, name="r2-camera-window", daemon=True)
    thread.start()
    assert reached.wait(timeout=60), "the camera window never reached its final read"

    child = _run_child(REVOKE_CHILD, world["allocation"],
                       world["auth"]["actor"].session_id, world["auth"]["actor"].user_id,
                       world["global"]["session"])
    assert child.returncode == 0, child.stderr[-2000:]
    results = json.loads(child.stdout.strip().splitlines()[-1])
    assert results["committed"] is False, results
    assert "locked" in results["detail"].lower() or results["error"] == "OperationalError"

    released.set()
    thread.join(timeout=120)
    assert not errors, errors
    requests = store.camera_requests()
    assert len(requests) == 1 and requests[0]["state"] == "pending_consumer"

    retry = _run_child(REVOKE_CHILD, world["allocation"],
                       world["auth"]["actor"].session_id, world["auth"]["actor"].user_id,
                       world["global"]["session"])
    assert retry.returncode == 0, retry.stderr[-2000:]
    assert json.loads(retry.stdout.strip().splitlines()[-1])["committed"] is True


def test_a_revocation_committed_before_the_request_refuses_it(world):
    store = world["store"]
    _camera_job(world, key="r2-camera-revoked")
    claim = store.claim("r2-camera", lease_s=120.0, now=_now())
    child = _run_child(REVOKE_CHILD, world["allocation"],
                       world["auth"]["actor"].session_id, world["auth"]["actor"].user_id,
                       world["global"]["session"])
    assert child.returncode == 0, child.stderr[-2000:]
    assert json.loads(child.stdout.strip().splitlines()[-1])["committed"] is True

    with pytest.raises(EffectOrderingRefused) as refused:
        _camera_window(world, claim).__enter__()
    message = str(refused.value)
    assert "REVOKED" in message or "SESSION" in message, message
    assert store.camera_requests() == []


def test_the_pending_request_preserves_pending_semantics(world):
    """A durable request is not a capture: no receipt, image, inference or delivery."""
    store = world["store"]
    _camera_job(world, key="r2-camera-pending")
    worker = Worker(WorkerConfig(root=store.root, environment=ENVIRONMENT,
                                 worker_id="r2-camera", families=("camera.capture.request",)),
                    store=store, clock=_now,
                    authority=_support.operational_authority(world["allocation"]),
                    guard_required=True)
    summary = worker.run_once()
    assert summary["blocked"] == 1 and summary["completed"] == 0, summary
    request = store.camera_requests()[0]
    assert request["state"] == "pending_consumer"
    assert request["detail"]["image_state"] == "NONE"
    assert request["detail"]["inference_state"] == "NONE"
    assert request["detail"]["delivery"] == "NOT_AUTHORIZED"
    assert request["detail"]["g03_started"] is False
    assert store.receipt_for("r2-camera-pending") is None
    assert camera.reconcile(store=store)["consumed"] == 0
