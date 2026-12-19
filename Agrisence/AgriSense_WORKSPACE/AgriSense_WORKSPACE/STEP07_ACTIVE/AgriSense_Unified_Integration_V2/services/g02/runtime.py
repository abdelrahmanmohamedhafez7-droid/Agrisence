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

import contextlib
import os
import signal
import threading
import uuid
from dataclasses import dataclass, field

from services.g02 import authz, handlers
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
    materialize: bool = True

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
    #: Re-derives authority at the protected-effect boundary. ``None`` only in the
    #: least-privilege test harness, never in the operational path.
    effect_gate: object = None
    authorization: object = None
    #: Authoritative-reading seam. The operational default reads the accepted F02-C
    #: projection; a control may substitute a reader, but nothing in production may
    #: pass a reading in through the job payload.
    sensor_reader: object = None
    vent_projection: object = None
    #: Typed projection submission to a running F02 owner thread, when one exists.
    projection_submitter: object = None
    #: True when the operational composition built this worker: a monitoring occurrence
    #: must then commit through the guarded owner-thread submission, never unguarded.
    guard_required: bool = False
    #: A factory for ONE protected-effect boundary over a claim. A handler whose durable
    #: mutation *is* the protected effect (camera request creation) opens its own window
    #: through this, so its commit is ordered against authority exactly like completion.
    effect_boundary: object = None


class Worker:
    def __init__(self, config: WorkerConfig, *, store: SchedulerStore | None = None,
                 clock=None, binding_reader=None, scope_reader=None, dispatcher=None,
                 authorize=None, authority=None, sensor_reader=None,
                 vent_projection=None, projection_submitter=None,
                 guard_required=False):
        config.validate()
        self.config = config
        self.store = store or SchedulerStore(config.root, environment=config.environment)
        self._clock = clock or utc_now
        self._binding_reader = binding_reader
        self._scope_reader = scope_reader
        self._dispatcher = dispatcher or self._execute
        # S02/CP03: the operational composition is the default. A worker that is handed
        # no authority composes the allocation's accepted G01 authority, and refuses
        # protected work when that authority is absent — it never falls back to "allow".
        self.authority = authority or authz.OperationalAuthority.from_allocation(
            config.root, binding_reader=binding_reader, scope_reader=scope_reader)
        self._authorize = authorize or self._default_authorize
        self._sensor_reader = sensor_reader
        #: True when this worker is composed by the operational gateway: a monitoring
        #: occurrence must then commit through the guarded owner-thread submission.
        self.guard_required = bool(guard_required)
        self._vent_projection = vent_projection
        self._projection_submitter = projection_submitter
        self._stop = threading.Event()
        self.summaries: list[dict] = []
        #: What the last handler's renewal loop observed (renewals and refusals).
        self.last_renewal: dict | None = None

    def effect_probes(self) -> dict:
        """The per-family probes reconciliation uses. Absent family => uncertain."""
        return dict(handlers.EFFECT_PROBES)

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
            recovered = self.store.reconcile_expired(now=moment,
                                                     probes=self.effect_probes())
        # GC-G02-S03-R1: the terminal write and its handoff are atomic, so this is normally
        # a no-op. It runs every cycle anyway: a store written before that guarantee, or a
        # disposition whose event was emitted outside that transaction, is repaired here
        # deterministically (identity is derived, so repetition cannot duplicate).
        handoffs_repaired = 0
        try:
            handoffs_repaired = self.store.reconcile_handoffs(now=moment)["emitted"]
        except Exception as exc:                              # noqa: BLE001 - recorded
            self.handoff_errors = list(getattr(self, "handoff_errors", [])) + [
                f"reconcile:{type(exc).__name__}: {exc}"]
        # GC-G02 S02: a schedule that is never materialized is a definition, not work.
        # Every cycle first turns due definitions into durable jobs (transactionally,
        # once per occurrence), then claims them.
        materialized = {"materialized": [], "duplicates": [], "clock_regressed": False}
        if self.config.materialize:
            materialized = self.store.materialize_due(now=moment)
        outcome = {"cycle_id": cycle_id, "worker_id": self.config.worker_id,
                   "recovered": recovered["count"], "handoffs_repaired": handoffs_repaired,
                   "claimed": 0, "completed": 0,
                   "deferred": 0, "blocked": 0, "failed": 0,
                   "materialized": len(materialized["materialized"]),
                   "occurrence_duplicates": len(materialized["duplicates"]),
                   "clock_regressed": materialized.get("clock_regressed", False),
                   "stopped": self._stop.is_set(), "jobs": []}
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
            if result["result"] == "completed":
                self.store.record_result(self.config.worker_id, completed=True,
                                         now=self.now())
            elif result["result"] == "deferred":
                # A deferred job is not a domain result. It must never move the worker
                # into "healthy".
                self.store.record_deferred(
                    self.config.worker_id,
                    detail=f"{claim['job_family']}: {result.get('code')}", now=self.now())
            else:
                self.store.record_result(self.config.worker_id, completed=False,
                                         detail=f"{claim['job_id']}:{result.get('code')}",
                                         now=self.now())
        # Health states what happened. An idle cycle preserves an unresolved
        # degradation instead of clearing it, so a persistent dependency failure stays
        # visible until something actually succeeds.
        any_success = outcome["completed"] > 0
        any_attempt = outcome["claimed"] > 0
        self.store.heartbeat(
            self.config.worker_id,
            state="healthy" if any_success else ("degraded" if any_attempt else None),
            degraded_reason=None if any_success else (
                "no successful domain result (blocked=%d deferred=%d failed=%d)"
                % (outcome["blocked"], outcome["deferred"], outcome["failed"])
                if any_attempt else None),
            cycle=True, preserve_degraded=not any_attempt and not any_success,
            now=self.now())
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
        return self.authority.authorize(job)

    def vent_projection(self, job: dict, window):
        """The accepted vent state projection, read-only, for one lane."""
        if self._vent_projection is not None:
            return self._vent_projection(job, window)
        path = os.environ.get("AGRISENSE_DB_PATH") or os.path.join(
            self.config.root, "agrisense_state.sqlite3")
        if not os.path.isfile(path):
            # Absent state is not "closed": the controller receives no reported state
            # and reports its own refusal, rather than the scheduler inventing one.
            return None
        from services.persistence import GreenhouseStore
        from services.vent_simulation import VentSimulation
        return VentSimulation(GreenhouseStore(path)).controller_input_projection(
            job.get("farm"), job.get("plot"), window=window, now=self.now())

    def authority_status(self) -> dict:
        describe = getattr(self.authority, "describe", None)
        if describe is None:
            return {"configured": True, "composed": type(self.authority).__name__}
        return dict(describe())

    def _execute(self, claim: dict) -> dict:
        """Authorize, run the handler, and record exactly one truthful outcome."""
        decision = self._authorize(claim)
        if not getattr(decision, "allowed", False):
            code = getattr(decision, "code", "NOT_AUTHORIZED")
            self.store.block(claim, code=code,
                             detail=getattr(decision, "detail", ""), now=self.now())
            self._emit_handoff(claim["job_id"])
            return {"result": "blocked", "code": code}
        gate = (self.authority.effect_gate(claim)
                if hasattr(self.authority, "effect_gate") else None)
        context = ExecutionContext(root=self.config.root,
                                   environment=self.config.environment,
                                   now=self.now(), store=self.store,
                                   effect_gate=gate, authorization=decision,
                                   sensor_reader=self._sensor_reader,
                                   vent_projection=lambda window: self.vent_projection(
                                       claim, window),
                                   projection_submitter=self._projection_submitter,
                                   guard_required=self.guard_required,
                                   effect_boundary=self._effect_boundary)
        handler = handlers.handler_for(claim["job_family"])
        if handler is None:
            code = "HANDLER_NOT_INSTALLED"
            self.store.block(claim, code=code,
                             detail=f"no real handler is installed for "
                                    f"{claim['job_family']!r}", now=self.now())
            self._emit_handoff(claim["job_id"])
            return {"result": "blocked", "code": code}
        # GC-G02 S03 / CP02: a handler that legitimately outlives one lease keeps it by
        # renewing, fenced, while it runs. Renewal is not resurrection: the store refuses
        # to extend a lease whose deadline has already passed, so a worker that stalled
        # past its deadline still fails its own write instead of resurrecting authority.
        renewal = self._start_renewal(claim)
        try:
            outcome = handler(claim, context)
        except authz.EffectRefused as exc:
            # The boundary refused *before* the effect: the job is blocked, not failed,
            # and nothing protected was produced.
            self.store.block(claim, code=exc.code, detail=exc.detail, now=self.now())
            self._emit_handoff(claim["job_id"])
            return {"result": "blocked", "code": exc.code}
        except Exception as exc:                              # noqa: BLE001 - recorded
            code = f"HANDLER_ERROR:{type(exc).__name__}"
            self.store.fail(claim, error_kind=code, detail=str(exc), retryable=True,
                            now=self.now())
            self._emit_handoff(claim["job_id"])
            return {"result": "failed", "code": code}
        finally:
            self._stop_renewal(renewal)
        if outcome.kind == "effect":
            # GC-G02-S03-R1: for a receipt-only effect the protected mutation IS the
            # durable receipt, so the receipt is written under the same boundary the
            # domain commit uses (authority revalidated under held exclusion, claim sealed).
            with self._receipt_boundary(claim) as boundary:
                self.store.complete(claim, outcome_code=outcome.code,
                                    effect_kind=outcome.effect_kind or claim["job_family"],
                                    detail=self._effect_detail(decision, outcome),
                                    now=self.now(),
                                    connection=boundary.connection())
            return {"result": "completed", "code": outcome.code}
        if outcome.kind == "deferred":
            self.store.fail(claim, error_kind=outcome.code, detail=outcome.detail,
                            retryable=True, now=self.now())
            return {"result": "deferred", "code": outcome.code}
        if outcome.kind == "blocked":
            self.store.block(claim, code=outcome.code, detail=outcome.detail, now=self.now())
            self._emit_handoff(claim["job_id"])
            return {"result": "blocked", "code": outcome.code}
        self.store.fail(claim, error_kind=outcome.code, detail=outcome.detail,
                        retryable=outcome.retryable, now=self.now())
        self._emit_handoff(claim["job_id"])
        return {"result": "failed", "code": outcome.code}

    def _boundary(self, claim: dict):
        """One validated boundary over this claim's occurrence identity."""
        from services.g02.effects import EffectBoundary

        return EffectBoundary(
            self.store, cycle_id=f"g02:{claim['job_id']}:"
                                 f"{claim.get('attempt_no') or claim.get('attempt_count') or 1}",
            environment=self.config.environment, authority=self.authority,
            clock=self._clock, require_exclusion=self.guard_required)

    @contextlib.contextmanager
    def _effect_boundary(self, claim: dict):
        """The context manager a handler uses for its own durable mutation.

        Entering costs one validated window: the claim seal, the scope class and the G01
        writer exclusion are all established here, and the handler's insert lands on
        ``boundary.connection()`` so it commits inside that window.
        """
        boundary = self._boundary(claim)
        boundary.__enter__()
        try:
            yield boundary
        finally:
            boundary.close()

    @contextlib.contextmanager
    def _receipt_boundary(self, claim: dict):
        """The protected window around a receipt-only effect's durable mutation."""
        boundary = self._boundary(claim)
        boundary.__enter__()
        try:
            yield boundary
        finally:
            boundary.close()

    def _emit_handoff(self, job_id: str) -> None:
        """Offer one terminal outcome to the P7 consumer boundary. Never fatal.

        The handoff is producer-side: it writes this allocation's durable audit state and
        delivers nothing. A failure to record it is recorded on the worker, not raised into
        the cycle, because losing the handoff must not lose the outcome.
        """
        try:
            from services.g02 import handoff

            job = self.store.job(job_id)
            if job is None:
                return
            handoff.from_job_state(self.store, job, now=self.now(),
                                   worker_id=self.config.worker_id)
        except Exception as exc:                              # noqa: BLE001 - recorded
            self.handoff_errors = list(getattr(self, "handoff_errors", [])) + [
                f"{type(exc).__name__}: {exc}"]

    # -- lease renewal ------------------------------------------------------ #
    def _start_renewal(self, claim: dict):
        """Renew a live lease while the handler runs, at a third of the lease."""
        lease_s = float(self.config.lease_s)
        interval = max(0.25, min(lease_s / 3.0, 30.0))
        stop = threading.Event()
        renewals: list[dict] = []
        failures: list[str] = []

        def loop():
            while not stop.wait(interval):
                try:
                    expires = self.store.renew(claim, lease_s=lease_s, now=self.now())
                except Exception as exc:                      # noqa: BLE001 - recorded
                    # A refused renewal is information: the job is no longer ours. The
                    # handler will fail its own fenced write, which is the truthful
                    # outcome; retrying here would only hide it.
                    failures.append(f"{type(exc).__name__}: {exc}")
                    return
                renewals.append({"at_utc": iso(self.now()), "expires_at_utc": expires})

        thread = threading.Thread(target=loop, name=f"g02-renewal-{claim['job_id'][:12]}",
                                  daemon=True)
        thread.start()
        return {"thread": thread, "stop": stop, "renewals": renewals, "failures": failures}

    def _stop_renewal(self, renewal) -> None:
        if not renewal:
            return
        renewal["stop"].set()
        renewal["thread"].join(timeout=5)
        self.last_renewal = {"renewals": list(renewal["renewals"]),
                             "failures": list(renewal["failures"])}

    @staticmethod
    def _effect_detail(decision, outcome) -> dict:
        """Every durable effect names the grant that authorized it."""
        detail = dict(outcome.detail_json or {"detail": outcome.detail})
        detail["authorization"] = {
            "subject": getattr(decision, "subject", None),
            "permission": getattr(decision, "permission", None),
            "mode": getattr(decision, "mode", None),
            "dimensions": dict(getattr(decision, "dimensions", {}) or {}),
            "identity": dict(getattr(decision, "identity", {}) or {}),
        }
        return detail

    # -- terminal disposition for a job whose worker dies mid-execution ----- #
    def abandon(self, claim: dict) -> None:
        """Release a claim without recording an outcome (used by fault controls).

        Deliberately does nothing to the job: the lease remains, and reconciliation
        decides what really happened. That is the honest representation of a worker
        that died between claim and effect.
        """
        self.store.heartbeat(self.config.worker_id, state="interrupted", now=self.now())
