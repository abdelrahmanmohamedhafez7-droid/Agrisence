"""The G02 worker runtime: claim, authorize, execute, record — durably.

The loop is deliberately boring, because the interesting guarantees live in
``store.py`` (claims, fences, receipts) and in the handlers (real domain effects).
What this module adds:

* a **worker identity** and a durable heartbeat, so health is observable;
* **execution-time authorization** before any protected effect;
* **truthful translation** of every handler outcome into a durable job state;
* **reconciliation of expired leases** before claiming, so an interrupted worker's job
  is recovered rather than stranded;
* a **clock seam** that refuses to run on a naive or non-UTC instant, and refuses to
  schedule backwards when the clock regresses;
* graceful stop on SIGTERM/SIGINT, finishing the job in hand first.
"""
from __future__ import annotations

import os
import signal
import threading
import uuid
from dataclasses import dataclass, field

from services.g02 import handlers
from services.g02.store import SchedulerError, SchedulerStore, iso, utc_now


@dataclass(frozen=True)
class WorkerConfig:
    root: str
    environment: str
    worker_id: str
    families: tuple = ()
    lease_s: float = 60.0
    interval_s: float = 5.0
    max_cycles: int | None = None
    max_jobs_per_cycle: int = 4
    reconcile: bool = True

    def validate(self) -> None:
        if not self.root or not os.path.isdir(self.root):
            raise SchedulerError(f"allocation root is not a directory: {self.root!r}")
        if not self.environment:
            raise SchedulerError("environment is required")
        if not self.worker_id:
            raise SchedulerError("worker identity is required")
        if not 0 < self.lease_s <= 900:
            raise SchedulerError("lease must be within (0, 900] seconds")
        if not 0 <= self.interval_s <= 3600:
            raise SchedulerError("interval must be within [0, 3600] seconds")
        if self.max_cycles is not None and (type(self.max_cycles) is not int
                                            or self.max_cycles < 1):
            raise SchedulerError("max_cycles must be a positive integer")
        if type(self.max_jobs_per_cycle) is not int or not 1 <= self.max_jobs_per_cycle <= 64:
            raise SchedulerError("max_jobs_per_cycle must be 1..64")


@dataclass
class ExecutionContext:
    """What a handler may use. No handler gets the store's connection directly."""
    root: str
    environment: str
    now: object
    store: SchedulerStore


class Worker:
    def __init__(self, config: WorkerConfig, *, store: SchedulerStore | None = None,
                 clock=None, binding_reader=None, scope_reader=None, dispatcher=None,
                 authorize=None):
        config.validate()
        self.config = config
        self.store = store or SchedulerStore(config.root, environment=config.environment)
        self._clock = clock or utc_now
        self._binding_reader = binding_reader
        self._scope_reader = scope_reader
        self._dispatcher = dispatcher or self._execute
        self._authorize = authorize or self._default_authorize
        self._stop = threading.Event()
        self.summaries: list[dict] = []

    # -- lifecycle --------------------------------------------------------- #
    def request_stop(self) -> None:
        self._stop.set()

    def install_signal_handlers(self) -> None:
        for signum in (signal.SIGTERM, signal.SIGINT):
            try:
                signal.signal(signum, lambda *_: self.request_stop())
            except (ValueError, OSError):
                pass

    def now(self):
        moment = self._clock()
        iso(moment)                    # refuses naive/non-UTC instants
        return moment

    # -- one cycle --------------------------------------------------------- #
    def run_once(self) -> dict:
        moment = self.now()
        cycle_id = f"cyc-{uuid.uuid4().hex[:12]}"
        self.store.register_worker(self.config.worker_id,
                                   families=self.config.families,
                                   environment=self.config.environment, now=moment)
        recovered = {"count": 0}
        if self.config.reconcile:
            recovered = self.store.reconcile_expired(now=moment)
        outcome = {"cycle_id": cycle_id, "worker_id": self.config.worker_id,
                   "recovered": recovered["count"], "claimed": 0, "completed": 0,
                   "deferred": 0, "blocked": 0, "failed": 0, "stopped": self._stop.is_set(),
                   "jobs": []}
        for _ in range(self.config.max_jobs_per_cycle):
            if self._stop.is_set():
                break
            moment = self.now()
            claim = self.store.claim(self.config.worker_id,
                                     families=self.config.families or None,
                                     lease_s=self.config.lease_s, now=moment)
            if claim is None:
                break
            outcome["claimed"] += 1
            result = self._dispatcher(claim)
            outcome[result["result"]] = outcome.get(result["result"], 0) + 1
            outcome["jobs"].append({"job_id": claim["job_id"],
                                    "family": claim["job_family"],
                                    "result": result["result"],
                                    "code": result.get("code")})
            if result["result"] in ("blocked", "failed"):
                self.store.record_result(self.config.worker_id, completed=False,
                                         detail=f"{claim['job_id']}:{result.get('code')}",
                                         now=self.now())
            else:
                self.store.record_result(self.config.worker_id, completed=True,
                                         now=self.now())
        # Health is derived from what happened, not asserted: a cycle that only blocked
        # or only deferred never claims to be healthy on the strength of having run.
        healthy = outcome["completed"] > 0 or (outcome["claimed"] == 0)
        self.store.heartbeat(
            self.config.worker_id,
            state="healthy" if healthy else "degraded",
            degraded_reason=None if healthy else (
                "no successful job in the last cycle (blocked=%d deferred=%d failed=%d)"
                % (outcome["blocked"], outcome["deferred"], outcome["failed"])),
            cycle=True, now=self.now())
        self.summaries.append(outcome)
        return outcome

    def run(self) -> int:
        self.install_signal_handlers()
        cycles = 0
        degraded_exit = 0
        while not self._stop.is_set():
            summary = self.run_once()
            cycles += 1
            if summary["claimed"] and not (summary["completed"] or summary["deferred"]):
                if summary["blocked"] or summary["failed"]:
                    degraded_exit = 4
            if self.config.max_cycles is not None and cycles >= self.config.max_cycles:
                break
            if self._stop.wait(self.config.interval_s):
                break
        self.store.heartbeat(self.config.worker_id, state="stopped", now=self.now())
        return degraded_exit

    # -- execution --------------------------------------------------------- #
    def _default_authorize(self, job: dict):
        from services.g02 import authz
        return authz.authorize(job, binding_reader=self._binding_reader,
                               scope_reader=self._scope_reader)

    def _execute(self, claim: dict) -> dict:
        """Authorize, run the handler, and record exactly one truthful outcome."""
        context = ExecutionContext(root=self.config.root,
                                   environment=self.config.environment,
                                   now=self.now(), store=self.store)
        decision = self._authorize(claim)
        if not getattr(decision, "allowed", False):
            self.store.block(claim, code=getattr(decision, "code", "NOT_AUTHORIZED"),
                             detail=getattr(decision, "detail", ""), now=self.now())
            return {"result": "blocked", "code": getattr(decision, "code", "NOT_AUTHORIZED")}
        handler = handlers.handler_for(claim["job_family"])
        if handler is None:
            code = "HANDLER_NOT_INSTALLED"
            self.store.block(claim, code=code,
                             detail=f"no real handler is installed for "
                                    f"{claim['job_family']!r}", now=self.now())
            return {"result": "blocked", "code": code}
        try:
            outcome = handler(claim, context)
        except Exception as exc:                              # noqa: BLE001 - recorded
            code = f"HANDLER_ERROR:{type(exc).__name__}"
            self.store.fail(claim, error_kind=code, detail=str(exc), retryable=True,
                            now=self.now())
            return {"result": "failed", "code": code}
        if outcome.kind == "effect":
            self.store.complete(claim, outcome_code=outcome.code,
                                effect_kind=outcome.effect_kind or claim["job_family"],
                                detail=outcome.detail_json or {"detail": outcome.detail},
                                now=self.now())
            return {"result": "completed", "code": outcome.code}
        if outcome.kind == "deferred":
            self.store.fail(claim, error_kind=outcome.code, detail=outcome.detail,
                            retryable=True, now=self.now())
            return {"result": "deferred", "code": outcome.code}
        if outcome.kind == "blocked":
            self.store.block(claim, code=outcome.code, detail=outcome.detail, now=self.now())
            return {"result": "blocked", "code": outcome.code}
        self.store.fail(claim, error_kind=outcome.code, detail=outcome.detail,
                        retryable=outcome.retryable, now=self.now())
        return {"result": "failed", "code": outcome.code}

    # -- terminal disposition for a job whose worker dies mid-execution ----- #
    def abandon(self, claim: dict) -> None:
        """Release a claim without recording an outcome (used by fault controls).

        Deliberately does nothing to the job: the lease remains, and reconciliation
        decides what really happened. That is the honest representation of a worker
        that died between claim and effect.
        """
        self.store.heartbeat(self.config.worker_id, state="interrupted", now=self.now())
