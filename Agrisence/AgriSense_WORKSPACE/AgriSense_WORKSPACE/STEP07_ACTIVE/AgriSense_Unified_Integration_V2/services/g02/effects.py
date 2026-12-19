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

import os
import threading

from services.g02 import authz
from services.g02.store import (EFFECT_OUTCOME_UNCERTAIN, OP_EFFECT_GUARD, SchedulerError,
                                SchedulerStore, StaleWorkerRefused, iso, parse,
                                sealed_claim_digest, utc_now)


class EffectOrderingRefused(SchedulerError):
    """The effect may not be written: the claim or the authority no longer holds."""


#: The effect-scope declaration is shared with authority (``services.g02.authz``) so the
#: decision and the boundary can never disagree about what class of effect a family is.
EFFECT_SCOPE_CLASS = authz.EFFECT_SCOPE_CLASS
DEFAULT_EFFECT_SCOPE_CLASS = authz.DEFAULT_EFFECT_SCOPE_CLASS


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
                 authority=None, clock=None, pause=None, hold_authority_exclusion=True,
                 exclusion_timeout_s: float = 5.0, require_exclusion: bool = False,
                 expect_claim: dict | None = None):
        self._store = store
        self._cycle_id = cycle_id
        self._environment = environment
        self._authority = authority
        self._clock = clock or utc_now
        self._pause = pause
        self._hold_exclusion = hold_authority_exclusion
        self._require_exclusion = require_exclusion
        self._exclusion_timeout_s = exclusion_timeout_s
        #: The ORIGINATING claim identity a queued request carried when it was enqueued
        #: (the durable seal plus the attempt/owner/fence/occurrence/scope/payload
        #: identity). It is compared to durable state after dequeue; a request whose
        #: originating claim cannot be reproduced is refused rather than re-derived.
        self._expect_claim = dict(expect_claim) if expect_claim else None
        self._conn = None
        self._context = None
        self._authority_guard = None
        self._authority_guard_context = None
        self.job: dict | None = None
        self.claim: dict | None = None
        self.authorization = None
        self.exclusion: dict | None = None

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
            # (a) the SEALED claim identity, not a reconstruction. The digest was sealed
            # when the lease was granted; recomputing it from the durable row proves the
            # claim still describes the same identity (subject, session, scope, family,
            # mode, owner, token, fence, attempt). A row whose identity was re-labelled --
            # or re-derived from credentials that changed since -- does not match.
            seal_row = conn.execute(
                "SELECT claim_seal FROM g02_job WHERE job_id=?", (job_id,)).fetchone()
            stored_seal = seal_row[0] if seal_row else None
            recomputed = sealed_claim_digest({
                "job_id": job_id, "attempt_no": job["attempt_count"],
                "fence": job["fence"], "lease_owner": job["lease_owner"],
                "lease_token": self._lease_token(conn, job_id, job["fence"]),
                "subject": job["subject"], "authz_session": job["authz_session"],
                "job_family": job["job_family"], "mode": job["mode"],
                "farm": job["farm"], "plot": job["plot"], "resource": job["resource"]})
            if not stored_seal or stored_seal != recomputed:
                raise EffectOrderingRefused(
                    "CLAIM_SEAL_MISMATCH: the durable claim identity no longer matches the "
                    "identity sealed when the lease was granted; authority is not re-derived "
                    "for a claim that was re-labelled")
            self._require_originating_claim(job, recomputed)
            self.job = job
            self.claim = {"job_id": job_id, "lease_owner": job["lease_owner"],
                          "lease_token": self._lease_token(conn, job_id, job["fence"]),
                          "fence": job["fence"], "seal": recomputed,
                          "attempt_no": job["attempt_count"],
                          # GC-M4-B05-S01-R1: the granted lease's own expiry travels with
                          # the claim. `camera.request_capture` reads exactly this field to
                          # build the P6 capture binding, and a binding with no absolute
                          # expiry is refused downstream ("an absent expiry is not an
                          # infinite one"). Without it the operational worker could create
                          # capture requests that no consumer could ever bind an image to.
                          "lease_expires_at_utc": job.get("lease_expires_at_utc")}
            # (b) G01 WRITER EXCLUSION, held through the domain commit.
            # The scheduler store's BEGIN IMMEDIATE protects scheduler mutations and
            # nothing else: the G01 authority store is a separate file, so a revocation
            # could commit between the last authority read and the domain commit and be
            # silently ignored. The accepted G01 mechanism closes exactly that interval
            # (allocation admission + BEGIN IMMEDIATE on the authority store, through the
            # managed opener), so it is acquired BEFORE the final read and released only
            # after the caller's domain commit. Lock order, always:
            #     scheduler store -> G01 authority -> F02
            # which is the order the accepted ingress path already uses (G01 -> F02), so
            # no cycle can be formed.
            if self._hold_exclusion:
                self._acquire_authority_exclusion()
            # authority is re-derived *here*, after dequeue, inside the guard's window.
            # The composition hands in the operational authority object, so the same
            # six-dimension decision the worker uses is the one taken at the boundary.
            held = self._excluded_connection()
            if self._authority is None:
                self.authorization = authz.authorize(job, connection=held)
            elif hasattr(self._authority, "authorize"):
                self.authorization = (self._authority.authorize(job, connection=held)
                                      if held is not None else self._authority.authorize(job))
            else:
                self.authorization = authz.authorize(job, authority=self._authority,
                                                     connection=held)
            if not self.authorization.allowed:
                raise EffectOrderingRefused(
                    f"{self.authorization.code}: {self.authorization.detail}")
            # (c) scope correspondence: allocation-wide monitoring is not farm-scoped work,
            # and farm-scoped work is not allocation-wide. The decision's scope must be the
            # job's scope, in the class the family declares.
            self._require_scope_correspondence(job)
            if callable(self._pause):
                # a named statement for causal controls: the final authority read has
                # happened and the exclusion is held; another process may now try to
                # revoke, and the ordering is exactly what the control measures.
                self._pause(self)
            return self
        except BaseException:
            self.close()
            raise

    # -- exclusion and correspondence ------------------------------------- #
    def _authority_db(self) -> str | None:
        """The allocation's accepted G01 authority store, from the composition."""
        import os

        authority = getattr(self._authority, "authority", None)
        path = getattr(authority, "db_path", None)
        if path:
            return path
        allocation = getattr(self._authority, "allocation", None)
        if allocation:
            candidate = os.path.join(str(allocation), authz.AUTHORITY_DB)
            return candidate if os.path.isfile(candidate) else None
        return None

    def _acquire_authority_exclusion(self) -> None:
        from services.g01.device_authority import DeviceAuthorityRefused, binding_ordering_guard

        path = self._authority_db()
        if path is None:
            if not self._require_exclusion:
                # a control may compose a non-G01 authority object; there is then no
                # authority store to exclude, and no claim of exclusion is made
                self.exclusion = {"held": False, "reason": "no authority store composed"}
                return
            raise EffectOrderingRefused(
                "AUTHORITY_EXCLUSION_UNAVAILABLE: no accepted G01 authority store is "
                "composed, so no writer exclusion can be held across the effect")
        guard = binding_ordering_guard(timeout_s=self._exclusion_timeout_s, db_path=path)
        try:
            handle = guard.__enter__()
            import sqlite3

            handle.row_factory = sqlite3.Row    # the authority readers index by column
            self._authority_guard_handle = handle
        except DeviceAuthorityRefused as exc:
            raise EffectOrderingRefused(
                f"AUTHORITY_EXCLUSION_REFUSED: {exc}") from exc
        self._authority_guard_context = guard
        self._authority_guard = True
        self.exclusion = {"operation": "g01-admission-ordering", "db": path,
                          "held": True}

    def connection(self):
        """The transaction this boundary holds, for the protected mutation itself."""
        return self._conn

    def commit(self) -> None:
        """Commit the protected mutation **inside** the window.

        A handler whose durable mutation is the effect itself (the pending camera request)
        writes on ``connection()`` and commits here, before ``close()`` releases the G01
        exclusion. Completion does the same thing through
        ``SchedulerStore.complete(..., connection=...)``; both therefore make the mutation
        durable while the authority store is still unwritable, which is the only ordering
        that closes the check-to-use interval.
        """
        if self._conn is None:
            raise EffectOrderingRefused(
                "PROTECTED_WINDOW_CLOSED: the boundary was not entered, or was released, so "
                "there is no protected transaction to commit")
        if self._conn.in_transaction:
            self._conn.commit()

    def _excluded_connection(self):
        """The connection the authority exclusion is held over, if any."""
        getattr_handle = getattr(self, "_authority_guard_handle", None)
        return getattr_handle

    def _require_scope_correspondence(self, job: dict) -> None:
        """Allocation-wide monitoring versus farm-scoped scheduled work.

        The correspondence that matters is between the occurrence's own scope and the
        scope the decision was taken for: an allocation-wide occurrence (no farm) may not
        be authorized by a farm-scoped decision, and a farm-scoped occurrence may not be
        authorized by a decision that does not cover its farm. Monitoring is the family
        for which allocation-wide is the *expected* class, so a monitoring occurrence that
        names a plot without a farm is refused as incoherent rather than silently widened.
        """
        family = job.get("job_family")
        farm, plot = job.get("farm"), job.get("plot")
        scope = getattr(self.authorization, "scope", None)
        decided_farm = scope.get("farm") if isinstance(scope, dict) else None
        decided_plot = scope.get("plot") if isinstance(scope, dict) else None
        decided_class = scope.get("class") if isinstance(scope, dict) else None
        required_class = EFFECT_SCOPE_CLASS.get(family, DEFAULT_EFFECT_SCOPE_CLASS)
        if not farm and plot:
            # coherence first: a plot without its farm is not a scope, whatever the family
            raise EffectOrderingRefused(
                "SCOPE_CLASS_MISMATCH: an allocation-wide occurrence names no plot")
        if required_class == "allocation_wide":
            # The effect itself reaches every node in the environment, so no narrower
            # decision can authorize it -- not even when the occurrence names a farm.
            if decided_class != "allocation_wide":
                raise EffectOrderingRefused(
                    f"SCOPE_CLASS_MISMATCH: {family!r} projects every node in the "
                    f"environment, so its effect is allocation-wide, but the decision was "
                    f"taken at {decided_class or 'an unstated'} scope"
                    + (f" (farm {decided_farm!r})" if decided_farm else ""))
            self.exclusion = {**(self.exclusion or {}),
                              "scope_class": "allocation_wide",
                              "effect_scope_class": required_class}
            return
        if not farm:
            if decided_class != "allocation_wide" or decided_farm:
                raise EffectOrderingRefused(
                    f"SCOPE_CLASS_MISMATCH: an allocation-wide occurrence of {family!r} needs "
                    f"allocation-wide authority, but the decision was taken at "
                    f"{decided_class or 'an unstated'} scope"
                    + (f" (farm {decided_farm!r})" if decided_farm else ""))
            self.exclusion = {**(self.exclusion or {}),
                              "scope_class": "allocation_wide",
                              "effect_scope_class": required_class}
            return
        if decided_farm not in (None, farm) or (plot and decided_plot not in (None, plot)):
            raise EffectOrderingRefused(
                f"SCOPE_CLASS_MISMATCH: the decision covers {decided_farm!r}/"
                f"{decided_plot!r} but the occurrence is {farm!r}/{plot!r}")
        if decided_class == "allocation_wide":
            # allocation-wide authority may act on a farm; the reverse is never true
            self.exclusion = {**(self.exclusion or {}), "scope_class": "farm_scoped",
                              "effect_scope_class": required_class,
                              "decided_at": "allocation_wide"}
            return
        self.exclusion = {**(self.exclusion or {}), "scope_class": "farm_scoped",
                          "effect_scope_class": required_class}

    def _require_originating_claim(self, job: dict, recomputed_seal: str) -> None:
        """Compare the queued request's ORIGINATING claim with durable state.

        The request was built by the worker that held this claim; it carries the seal that
        was minted when the lease was granted, plus the attempt/owner/fence/occurrence,
        scope and payload identity. Everything here is compared, never re-derived: a
        request that presents the current cycle identity but a different originating claim
        is refused, because accepting it would let one claim's window write another
        claim's effect. The lease token itself is never part of this comparison's report.
        """
        expected = self._expect_claim
        if not expected:
            return

        def refuse(reason: str) -> None:
            raise EffectOrderingRefused(f"ORIGINATING_CLAIM_MISMATCH: {reason}")

        expected_job = expected.get("job_id")
        if expected_job and expected_job != job["job_id"]:
            refuse("the request names a different job")
        expected_seal = expected.get("seal") or expected.get("claim_seal")
        if not expected_seal:
            refuse("the request carries no originating claim seal")
        if expected_seal != recomputed_seal:
            refuse("the originating claim seal is not the seal of the durable claim")
        if "attempt_no" in expected and expected["attempt_no"] != job["attempt_count"]:
            refuse(f"the request was enqueued for attempt {expected['attempt_no']}, "
                   f"durable state holds attempt {job['attempt_count']}")
        if "fence" in expected and expected["fence"] != job["fence"]:
            refuse("the originating fence is not the durable fence")
        if "lease_owner" in expected and expected["lease_owner"] != job["lease_owner"]:
            refuse("the originating owner is not the durable lease owner")
        expected_occurrence = expected.get("occurrence_key")
        if expected_occurrence and expected_occurrence != self._cycle_id:
            refuse("the originating occurrence is not this cycle")
        scope = expected.get("scope")
        if isinstance(scope, dict):
            if scope.get("farm") != job.get("farm") or scope.get("plot") != job.get("plot"):
                refuse("the originating scope is not the durable scope")
            if "resource" in scope and scope["resource"] != job.get("resource"):
                refuse("the originating resource is not the durable resource")
        digest = expected.get("payload_digest")
        if digest:
            import hashlib
            import json

            material = json.dumps(job.get("payload") or {}, sort_keys=True,
                                  separators=(",", ":"))
            if hashlib.sha256(material.encode("utf-8")).hexdigest() != digest:
                refuse("the originating payload identity is not the durable payload")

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
        # the exclusion is released LAST: the domain commit must already be durable when
        # the G01 store becomes writable again, or the interval would reopen.
        guard = self._authority_guard_context
        self._authority_guard_context = None
        if guard is not None:
            try:
                guard.__exit__(None, None, None)
            except BaseException:                              # noqa: BLE001 - releasing
                pass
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
                "seal": (self.claim or {}).get("seal"),
                "exclusion": self.exclusion,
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
                 clock=None, pause=None, exclusion_timeout_s: float = 5.0,
                 require_claim: bool = False):
        self._store = store
        self._pause = pause
        self._exclusion_timeout_s = exclusion_timeout_s
        #: GC-G02-S03-R2: an OPERATIONAL guard only ever opens over a request that carries
        #: the originating claim. A request that arrives without one is refused, so the
        #: correspondence cannot be skipped by simply not binding it.
        self._require_claim = bool(require_claim)
        self._environment = environment
        self._authority = authority
        self._clock = clock
        self._lock = threading.Lock()
        self.last_boundary: dict | None = None
        #: The seal of the claim the boundary actually validated (never the lease token).
        self.last_claim_seal: str | None = None

    def open(self, request) -> EffectBoundary:
        originating = getattr(request, "claim", None)
        if originating is None and self._require_claim:
            raise EffectOrderingRefused(
                "ORIGINATING_CLAIM_ABSENT: this guard is composed operationally, so a "
                "queued projection must carry the claim it was enqueued under")
        if originating is not None:
            named = job_id_from_cycle_id(request.cycle_id)
            if originating.get("job_id") != named:
                raise EffectOrderingRefused(
                    "ORIGINATING_CLAIM_MISMATCH: the request names cycle "
                    f"{request.cycle_id!r} but carries job {originating.get('job_id')!r}")
        boundary = EffectBoundary(self._store, cycle_id=request.cycle_id,
                                  environment=self._environment,
                                  authority=self._authority, clock=self._clock,
                                  pause=self._pause,
                                  exclusion_timeout_s=self._exclusion_timeout_s,
                                  expect_claim=originating)
        boundary.__enter__()
        with self._lock:
            self.last_boundary = boundary.describe()
            self.last_claim_seal = (boundary.claim or {}).get("seal")
        return boundary
