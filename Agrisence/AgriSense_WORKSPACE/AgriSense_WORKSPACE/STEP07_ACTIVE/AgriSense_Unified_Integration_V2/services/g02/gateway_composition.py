"""Operational composition: the durable G02 scheduler bound to the gateway's F02 owner.

S02 proved the typed owner-thread projection, but only from a test-owned worker: the
production entry never supplied the submitter, so the *composition* was unproven. This
module is that composition and nothing else.

Rules it keeps:

* **One owner.** The projection is submitted to the ``SimulationExecutor`` the supervised
  gateway already holds; nothing here opens an F02 lease, and there is no second executor
  or second scheduler in the process.
* **One allocation.** The scheduler allocation must be an admitted, private, installed
  allocation whose G01 authority is the accepted one; an allocation without authority, or
  without an installed store, is refused at startup rather than degraded into a worker
  that refuses every job with a configuration error at run time.
* **No HTTP.** Nothing here imports the API; scheduling works with the interface absent,
  stopped or never started.
* **Truthful stop.** ``stop()`` joins the loop thread and reports what it observed; a
  projection in flight is allowed to finish, and a job that cannot finish stays leased and
  is reconciled by the next cycle (evidence first, never a blind retry).
"""
from __future__ import annotations

import os
import threading

from services.g02 import store as g02store
from services.g02.runtime import Worker, WorkerConfig
from services.g02.store import SchedulerError, SchedulerStore


class CompositionRefused(RuntimeError):
    """The operational composition is not admissible; it never degrades into a weaker one."""


def _private_directory(path) -> str:
    import stat

    root = os.path.abspath(str(path))
    try:
        info = os.lstat(root)
    except OSError as exc:
        raise CompositionRefused(f"scheduler allocation is not readable: {exc}") from exc
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077:
        raise CompositionRefused("scheduler allocation must be a private directory (0700)")
    if os.path.islink(root):
        raise CompositionRefused("scheduler allocation must not be a symlink")
    return root


def validate_config(config: dict) -> dict:
    """Validate the trusted deployment configuration for the scheduler composition."""
    if not isinstance(config, dict) or not config:
        raise CompositionRefused("scheduler composition requires an explicit configuration")
    allowed = {"allocation", "worker_id", "families", "interval_s", "lease_s",
               "max_jobs_per_cycle", "f02_root", "environment", "startup_jobs"}
    unknown = set(config) - allowed
    if unknown:
        # A misspelled key would silently disable a guarantee; refuse instead.
        raise CompositionRefused(f"unknown scheduler configuration keys: {sorted(unknown)}")
    allocation = _private_directory(config.get("allocation"))
    environment = config.get("environment", "broker")
    if environment != "broker":
        raise CompositionRefused("the supervised gateway runs a 'broker' allocation only")
    worker_id = config.get("worker_id")
    if not isinstance(worker_id, str) or not worker_id:
        raise CompositionRefused("scheduler composition requires a worker identity")
    families = tuple(config.get("families") or ())
    if any(not isinstance(family, str) or not family for family in families):
        raise CompositionRefused("scheduler families must be nonempty strings")
    interval_s = float(config.get("interval_s", 1.0))
    lease_s = float(config.get("lease_s", 30.0))
    if not 0.05 <= interval_s <= 3600:
        raise CompositionRefused("scheduler interval is out of range")
    if not 1 <= lease_s <= 900:
        raise CompositionRefused("scheduler lease is out of range")
    max_jobs = int(config.get("max_jobs_per_cycle", 4))
    if not 1 <= max_jobs <= 64:
        raise CompositionRefused("max_jobs_per_cycle is out of range")
    f02_root = config.get("f02_root")
    if f02_root is not None:
        f02_root = _private_directory(f02_root)
    startup_jobs = tuple(config.get("startup_jobs") or ())
    for job in startup_jobs:
        if not isinstance(job, dict) or set(job) - {"job_family", "idempotency_key",
                                                    "payload", "farm", "plot", "mode"}:
            raise CompositionRefused("startup jobs must be plain job declarations")
    return {"allocation": allocation, "environment": environment, "worker_id": worker_id,
            "families": families, "interval_s": interval_s, "lease_s": lease_s,
            "max_jobs_per_cycle": max_jobs, "f02_root": f02_root,
            "startup_jobs": startup_jobs}


def claim_bundle(claim: dict, cycle_id: str) -> dict:
    """The originating claim, as a bounded immutable bundle for a queued request.

    One implementation, so the composition and the controls cannot build different
    identities. ``lease_token`` travels because the durable claim is sealed over it; it is
    never rendered in a request report or an evidence artifact.
    """
    import hashlib
    import json

    payload = json.dumps(claim.get("payload") or {}, sort_keys=True,
                         separators=(",", ":"))
    return {"job_id": claim["job_id"], "attempt_no": claim["attempt_no"],
            "fence": claim["fence"], "lease_owner": claim["lease_owner"],
            "seal": claim["seal"], "occurrence_key": cycle_id,
            "payload_digest": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
            "scope": {"farm": claim.get("farm"), "plot": claim.get("plot"),
                      "resource": claim.get("resource")},
            "lease_token": claim.get("lease_token")}


class SchedulerComposition:
    """The scheduler loop, running beside the gateway in the gateway's own process."""

    #: A projection submission may legitimately take a few seconds (one durable cycle).
    SUBMIT_TIMEOUT_S = 120.0

    def __init__(self, config: dict, *, clock=None, report=None):
        self.config = validate_config(config)
        self._executor = None
        self._clock = clock
        self._report = report or (lambda event: None)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._error: BaseException | None = None
        self.started_at: str | None = None
        self.stopped_at: str | None = None
        self.cycles = 0
        self.summaries: list[dict] = []

        authority_db = os.path.join(self.config["allocation"], "authority.sqlite3")
        if not os.path.isfile(authority_db):
            raise CompositionRefused(
                "scheduler allocation carries no accepted G01 authority; protected "
                "scheduled work would be refused at run time, so composition is refused "
                "now")
        self.store = SchedulerStore(self.config["allocation"], environment="broker",
                                    effect_root=self.config["f02_root"])
        if not self.store.installed():
            raise CompositionRefused(
                "scheduler allocation has no installed store; installation is an explicit "
                "operator action, never a side effect of starting a gateway")
        from services.g02.authz import OperationalAuthority
        self.authority = OperationalAuthority.from_allocation(self.config["allocation"])
        # The projection guard is the same object the executor holds: one store, one
        # authority store, one ordering boundary.
        from services.g02.effects import ProjectionGuard
        self.guard = ProjectionGuard(self.store, environment="broker",
                                     authority=self.authority, clock=clock,
                                     # GC-G02-S03-R2: an operational guard only opens over
                                     # a request carrying the originating claim.
                                     require_claim=True)
        self.worker = Worker(
            WorkerConfig(root=self.config["allocation"], environment="broker",
                         worker_id=self.config["worker_id"],
                         families=self.config["families"],
                         lease_s=self.config["lease_s"],
                         interval_s=self.config["interval_s"],
                         max_jobs_per_cycle=self.config["max_jobs_per_cycle"]),
            store=self.store, clock=clock, authority=self.authority,
            projection_submitter=self.submit_projection, guard_required=True)

    # -- the typed owner-thread submission ---------------------------------- #
    def submit_projection(self, cycle_id: str, *, claim: dict | None = None) -> dict:
        """Submit ONE projection to the gateway's owner thread and wait for its result.

        This is the only channel between the scheduler and F02. There is no callable
        parameter, no SQL and no second lease: the executor decides that it runs.

        GC-G02-S03-R2: the request carries the ORIGINATING claim (seal, attempt, owner,
        fence, occurrence, scope, payload identity). The owner thread revalidates that
        claim against durable scheduler state after dequeue, so a request with the current
        cycle identity and a different originating claim is refused instead of running.
        The lease token is sealed into the claim and never reported.
        """
        from iot.f02_b23_executor import _SealedProjectionRequest

        if claim is None:
            # no claim, no request: the guard would refuse it anyway, and refusing here
            # names the cause at the submitter instead of on the owner thread
            raise CompositionRefused(
                "a scheduled projection must be submitted under the claim that enqueued it")
        handle = self._executor.submit_projection(
            _SealedProjectionRequest(environment=self.config["environment"],
                                     cycle_id=cycle_id,
                                     claim=claim_bundle(claim, cycle_id)))
        return handle.result(timeout=self.SUBMIT_TIMEOUT_S)

    # -- lifecycle --------------------------------------------------------- #
    def run_forever(self) -> None:
        """One loop: register, reconcile, materialize, claim, execute, record."""
        while not self._stop.is_set():
            try:
                summary = self.worker.run_once()
            except BaseException as exc:                        # noqa: BLE001 - recorded
                # A cycle that raises is a durable failure of this worker, not a reason to
                # take the gateway down: the next cycle reconciles from durable state.
                self._error = exc
                self._report(f"SCHEDULER_CYCLE_ERROR:{type(exc).__name__}")
            else:
                self.cycles += 1
                self.summaries.append(summary)
                if len(self.summaries) > 256:
                    del self.summaries[:128]
            self._stop.wait(self.config["interval_s"])

    def start(self, executor=None) -> "SchedulerComposition":
        """Start the loop. ``executor`` is the gateway's own F02 owner, passed at start
        because the guard must exist before the executor is constructed."""
        if executor is not None:
            self._executor = executor
        if self._executor is None:
            raise CompositionRefused("scheduler composition requires the F02 owner")
        if self._thread is not None:
            raise CompositionRefused("scheduler composition is already started")
        self._thread = threading.Thread(target=self.run_forever, name="g02-scheduler",
                                        daemon=True)
        self._thread.start()
        return self

    def stop(self, timeout: float | None = None) -> dict:
        """Stop the loop and report what it observed. Idempotent."""
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout if timeout is not None else
                        self.config["interval_s"] + self.SUBMIT_TIMEOUT_S)
        self._thread = None
        return self.status()

    def status(self) -> dict:
        last = self.summaries[-1] if self.summaries else None
        return {"worker_id": self.config["worker_id"], "cycles": self.cycles,
                "alive": bool(self._thread and self._thread.is_alive()),
                "last_cycle": ({"cycle_id": last.get("cycle_id"),
                                "claimed": last.get("claimed"),
                                "completed": last.get("completed"),
                                "deferred": last.get("deferred"),
                                "blocked": last.get("blocked")} if last else None),
                "error": (f"{type(self._error).__name__}: {self._error}"
                          if self._error is not None else None)}


def scheduler_runs(*, store: SchedulerStore) -> dict:
    """Read-only summary used by operators and controls (never a write)."""
    jobs = store.jobs()
    return {"jobs": len(jobs),
            "states": sorted({job["state"] for job in jobs}),
            "families": sorted({job["job_family"] for job in jobs})}


__all__ = ["CompositionRefused", "SchedulerComposition", "claim_bundle", "validate_config",
           "scheduler_runs", "SchedulerError", "g02store"]
