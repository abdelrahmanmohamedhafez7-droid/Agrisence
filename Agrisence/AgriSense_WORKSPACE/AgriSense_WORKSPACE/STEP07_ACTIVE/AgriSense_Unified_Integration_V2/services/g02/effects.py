"""The G02 effect-ordering boundary.

Central's S02 finding: the store checked the lease deadline *during completion*, which
does not protect an earlier domain write. Three concrete holes were named:

* ``monitoring_projection()`` revalidated authority before the request went into the
  owner-thread queue, not at the queued projection's own boundary;
* the G02 effect gate took a fresh read but did not hold writer exclusion across the
  protected commit;
* reconciliation could probe an absent effect while a stale operation remained able to
  commit later.

This module closes the first two by ordering, not by hoping:

    scheduler write transaction (BEGIN IMMEDIATE, validated once, held)
        -> domain effect (F02 transaction and commit)
        -> release

Because the lock is taken **before** the F02 transaction is opened and released after it
commits, a reclaim (``claim``, ``reconcile_expired``, ``complete``) either happened *before*
this boundary -- and is refused here, on durable state -- or waits until the domain effect
is durable. The lock order is therefore always scheduler → authority → F02, the same order
the accepted ingress path already uses for G01 → F02, so nothing can invert it.

The third hole is answered by the S02 reconciliation disposition table: an interrupted
attempt is resolved by a *probe* over durable domain state (``EFFECT_COMMITTED`` /
``NO_EFFECT`` / ``EFFECT_OUTCOME_UNCERTAIN``), and an unprovable outcome blocks the job
rather than retrying a write that may already exist.

Nothing here is a generic callable channel: the guard is constructed from the store and the
environment, it is installed by the operational composition (never by a submitter), and the
only thing the executor can do with it is run one projection under it.
"""
from __future__ import annotations

import threading

from services.g02 import authz
from services.g02.store import (EFFECT_OUTCOME_UNCERTAIN, OP_EFFECT_GUARD, SchedulerError,
                                SchedulerStore, StaleWorkerRefused, iso, parse, utc_now)


class EffectOrderingRefused(SchedulerError):
    """The effect may not be written: the claim or the authority no longer holds."""


def job_id_from_cycle_id(cycle_id: str) -> str | None:
    """``g02:<job_id>:<attempt>`` -> ``<job_id>``; anything else is not ours."""
    if not isinstance(cycle_id, str) or not cycle_id.startswith("g02:"):
        return None
    parts = cycle_id.split(":")
    if len(parts) != 3 or not parts[1]:
        return None
    return parts[1]


def attempt_from_cycle_id(cycle_id: str) -> int | None:
    """``g02:<job_id>:<attempt>`` -> ``<attempt>``; the claim identity, not a hint."""
    if not isinstance(cycle_id, str) or not cycle_id.startswith("g02:"):
        return None
    parts = cycle_id.split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[2])
    except (TypeError, ValueError):
        return None


class EffectBoundary:
    """One validated, exclusive window in which a covered effect may commit.

    Instances are single use. ``close()`` is idempotent and always releases the
    transaction, so a refusal inside the domain work cannot leave the scheduler store
    locked.
    """

    def __init__(self, store: SchedulerStore, *, cycle_id: str, environment: str,
                 authority=None, clock=None):
        self._store = store
        self._cycle_id = cycle_id
        self._environment = environment
        self._authority = authority
        self._clock = clock or utc_now
        self._conn = None
        self._context = None
        self.job: dict | None = None
        self.claim: dict | None = None
        self.authorization = None

    # -- acquisition ------------------------------------------------------ #
    def __enter__(self) -> "EffectBoundary":
        job_id = job_id_from_cycle_id(self._cycle_id)
        if job_id is None:
            raise EffectOrderingRefused(
                f"cycle identity {self._cycle_id!r} is not a scheduled occurrence identity")
        now = self._clock()
        iso(now)
        self._context = self._store._connection(OP_EFFECT_GUARD)
        conn = self._context.__enter__()
        self._conn = conn
        try:
            self._store._begin(conn)
            row = conn.execute(
                "SELECT job_id, job_family, scope_farm, scope_plot, scope_resource, subject,"
                " payload_json, idempotency_key, state, attempt_count, fence, lease_owner,"
                " lease_expires_at_utc, mode, authz_session"
                " FROM g02_job WHERE job_id=?", (job_id,)).fetchone()
            if row is None:
                raise EffectOrderingRefused(f"no durable job for cycle {self._cycle_id}")
            job = {"job_id": row[0], "job_family": row[1], "farm": row[2], "plot": row[3],
                   "resource": row[4], "subject": row[5], "state": row[8],
                   "attempt_count": row[9], "fence": row[10], "lease_owner": row[11],
                   "lease_expires_at_utc": row[12], "mode": row[13],
                   "authz_session": row[14], "idempotency_key": row[7],
                   "occurrence_key": self._cycle_id}
            import json

            job["payload"] = json.loads(row[6] or "{}")
            if job["state"] != "leased":
                raise EffectOrderingRefused(
                    f"job {job_id} is {job['state']!r}, not leased: its occurrence was "
                    f"finished or reclaimed, so this effect is stale")
            # The cycle identity names the attempt it belongs to. A replacement claim
            # increments the attempt, so an interrupted worker whose attempt was
            # superseded cannot open a window over the fresh claim's lease.
            attempt = attempt_from_cycle_id(self._cycle_id)
            if attempt is not None and attempt != job["attempt_count"]:
                raise StaleWorkerRefused(
                    f"cycle {self._cycle_id} belongs to attempt {attempt}, but the durable "
                    f"claim is attempt {job['attempt_count']}: a replacement claim owns it")
            deadline = job["lease_expires_at_utc"]
            if deadline is None or parse(deadline) <= now:
                raise StaleWorkerRefused(
                    f"the lease on {job_id} expired at {deadline}; an expired deadline is "
                    f"not permission to write the domain effect")
            self.job = job
            self.claim = {"job_id": job_id, "lease_owner": job["lease_owner"],
                          "lease_token": self._lease_token(conn, job_id, job["fence"]),
                          "fence": job["fence"]}
            # authority is re-derived *here*, after dequeue, inside the guard's window.
            # The composition hands in the operational authority object, so the same
            # six-dimension decision the worker uses is the one taken at the boundary.
            if self._authority is None:
                self.authorization = authz.authorize(job)
            elif hasattr(self._authority, "authorize"):
                self.authorization = self._authority.authorize(job)
            else:
                self.authorization = authz.authorize(job, authority=self._authority)
            if not self.authorization.allowed:
                raise EffectOrderingRefused(
                    f"{self.authorization.code}: {self.authorization.detail}")
            return self
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _lease_token(conn, job_id: str, fence: int) -> str:
        row = conn.execute(
            "SELECT lease_token FROM g02_job WHERE job_id=? AND fence=?",
            (job_id, fence)).fetchone()
        if row is None or row[0] is None:
            raise EffectOrderingRefused(f"job {job_id} carries no current lease token")
        return row[0]

    # -- release ---------------------------------------------------------- #
    def close(self) -> None:
        if self._context is not None:
            try:
                self._context.__exit__(None, None, None)
            except BaseException:                              # noqa: BLE001 - releasing
                pass
            self._context = None
            self._conn = None

    def __exit__(self, typ, value, tb):
        self.close()
        return False

    # -- what the executor and the worker report back --------------------- #
    def describe(self) -> dict:
        return {"cycle_id": self._cycle_id, "job_id": (self.job or {}).get("job_id"),
                "fence": (self.claim or {}).get("fence"),
                "lease_owner": (self.claim or {}).get("lease_owner"),
                "authorization": (getattr(self.authorization, "code", None)
                                  if self.authorization is not None else
                                  EFFECT_OUTCOME_UNCERTAIN)}


class ProjectionGuard:
    """Adapter the F02 executor holds: one boundary per queued projection request.

    The executor calls ``open(request)`` after dequeue and closes the returned boundary
    after the projection has committed. It has no other capability: it cannot submit,
    retry, read or write anything else.
    """

    def __init__(self, store: SchedulerStore, *, environment: str, authority=None,
                 clock=None):
        self._store = store
        self._environment = environment
        self._authority = authority
        self._clock = clock
        self._lock = threading.Lock()
        self.last_boundary: dict | None = None

    def open(self, request) -> EffectBoundary:
        boundary = EffectBoundary(self._store, cycle_id=request.cycle_id,
                                  environment=self._environment,
                                  authority=self._authority, clock=self._clock)
        boundary.__enter__()
        with self._lock:
            self.last_boundary = boundary.describe()
        return boundary
