"""The G02 durable scheduler store: claims, leases, fences, retries, health.

Design rules that are not negotiable in this file:

* **Every open goes through the accepted instrumentation.** ``ManagedSqliteOpener``
  takes the G01 allocation admission for the connection's whole lifetime and records
  one observation per operation, so the scheduler is inside the A6 population rather
  than beside it. ``sqlite3.connect`` is never called here.
* **A claim is a compare-and-swap inside ``BEGIN IMMEDIATE``.** Two workers racing for
  the same row cannot both win: the loser's ``UPDATE`` matches zero rows.
* **A lease is not a promise of exactly-once computation.** It bounds who may finish a
  job. Effects are made idempotent at the domain boundary and recorded as receipts;
  a job whose receipt exists is never executed again, whatever its lease said.
* **A stale worker cannot finish a job.** Completion and failure require the exact
  ``(lease_owner, lease_token, fence)`` triple it was granted; a bumped fence refuses.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from iot.f02_b23_executor import ProvisioningError
from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener
from services.g02 import schema

#: A6 operation ids owned by this component — one per authoritative call site, so the
#: reconciled population names the operation that actually opened the store rather than
#: a generic "some scheduler read". `services.g01.a6_integration` declares exactly these
#: in its additive G02 plan.
OP_INSTALL = "g02-scheduler-install"
OP_SCHEDULE = "g02-scheduler-schedule"
OP_ENQUEUE = "g02-scheduler-enqueue"
OP_CLAIM = "g02-scheduler-claim"
OP_COMPLETE = "g02-scheduler-complete"
OP_HEARTBEAT = "g02-scheduler-heartbeat"
OP_RECONCILE = "g02-scheduler-reconcile"
OP_CAMERA = "g02-scheduler-camera"
OP_READ = "g02-scheduler-read"
OP_MATERIALIZE = "g02-scheduler-materialize"
OP_PROBE = "g02-scheduler-effect-probe"
#: GC-G02 S03 / CP02: the effect-ordering boundary. One short transaction that validates
#: the claim (owner, token, fence, deadline, authority) and is held until the domain commit
#: is durable, so a reclaim cannot be ordered between the last read and the effect.
OP_EFFECT_GUARD = "g02-scheduler-effect-guard"
#: GC-G02 S03 / CP05: the P7 producer handoff writes into this allocation's durable audit
#: state, so it is an authoritative open of this store and is declared like every other.
OP_HANDOFF = "g02-scheduler-handoff"

#: GC-G02 S03 / CP06: operations that open *another owner's* store. They are authoritative
#: opens and must be named, but they cannot join this component's reconciled population:
#: declaring them here would count F02's and G01's opens as G02's and make the reconciliation
#: a fiction. They are therefore classified as *delegated* to their owner lanes, are opened
#: only through the accepted owner opener (``ManagedSqliteOpener``), and are named here so a
#: literal can never again escape the census (S02 left both of these as bare strings, which
#: is exactly the gap CP06 closes).
OP_VENT_READ = "g02-scheduler-vent-read"
OP_BINDING_READ = "g02-authority-binding-read"

#: Owner-store (delegated) operations, with the lane that owns the store they open.
DELEGATED_OPERATIONS = {OP_VENT_READ: "F02", OP_BINDING_READ: "G01"}

#: GC-G02-S03-R1: the sealed claim identity. It is a digest of everything that decides
#: *whose* claim this is, sealed when the lease is taken and recomputed by the effect
#: boundary from the durable row. A claim whose identity was re-labelled afterwards --
#: different subject, session, scope, family, mode, owner, token or fence -- is refused
#: rather than re-authorized on the strength of its new credentials.
_SEAL_FIELDS = ("job_id", "attempt_no", "fence", "lease_owner", "lease_token", "subject",
                "authz_session", "job_family", "mode", "farm", "plot", "resource")


def sealed_claim_digest(values: dict) -> str:
    import hashlib

    material = "|".join("" if values.get(name) is None else str(values.get(name))
                        for name in _SEAL_FIELDS)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


#: Operations the scheduler may open. Every one of them is instrumented.
OPERATIONS = (OP_INSTALL, OP_SCHEDULE, OP_ENQUEUE, OP_CLAIM, OP_COMPLETE,
              OP_HEARTBEAT, OP_RECONCILE, OP_CAMERA, OP_READ, OP_MATERIALIZE, OP_PROBE,
              OP_EFFECT_GUARD, OP_HANDOFF)

#: Effect dispositions. "Unknown" is a state, not a synonym for "nothing happened".
NO_EFFECT = "NO_EFFECT"
EFFECT_COMMITTED = "EFFECT_COMMITTED"
EFFECT_OUTCOME_UNCERTAIN = "EFFECT_OUTCOME_UNCERTAIN"
EFFECT_RECONCILED = "EFFECT_RECONCILED"
EFFECT_STATES = (NO_EFFECT, EFFECT_COMMITTED, EFFECT_OUTCOME_UNCERTAIN, EFFECT_RECONCILED)

#: ``g02_meta`` component row that holds the scheduler's durable trusted-time high water.
CLOCK_COMPONENT = "g02_clock_high_water"

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_BACKOFF_S = 2.0
MAX_BACKOFF_S = 900.0
MAX_LEASE_S = 900.0


class SchedulerError(RuntimeError):
    """A scheduler request was refused."""


class JobConflict(SchedulerError):
    """An idempotency key was reused for a different job identity."""


class ScopeChangeRefused(SchedulerError):
    """A revision would move an existing definition to another scope."""


class StaleRevisionRefused(SchedulerError):
    """The definition changed between the authorization decision and the write."""


class StaleWorkerRefused(SchedulerError):
    """The worker no longer holds this job: its lease expired or was fenced."""


class LeaseExpiredRefused(StaleWorkerRefused):
    """The worker still matches owner/token/fence, but its deadline has passed.

    Matching identity is not permission to write: a deadline the worker let lapse is
    the whole reason a second worker may re-claim the row.
    """


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime) -> str:
    """Canonical, fixed-width UTC instant.

    Fixed width matters because these strings are compared in SQL. ``isoformat()``
    drops trailing zeros, so ``…:00Z`` (no fraction) sorts *after* ``…:00.5Z``
    lexicographically — a fractional-second boundary would order backwards. Every
    instant is therefore written with exactly six fractional digits.
    """
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise SchedulerError("scheduler instants must be timezone-aware")
    moment = value.astimezone(timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond:06d}Z"


def parse(text: str) -> datetime:
    if not isinstance(text, str) or not text:
        raise SchedulerError("scheduler instant is empty")
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None or value.utcoffset() is None:
        raise SchedulerError("scheduler instants must be timezone-aware")
    return value


def scope_key(job_family: str, *, farm=None, plot=None, resource=None) -> str:
    """The independent-scope identity of a job family.

    Two jobs with the same key are the same work; two with different keys run
    independently. Window A and window B therefore never collide, and neither do two
    farms or two job families.
    """
    return "|".join((job_family or "", farm or "", plot or "", resource or ""))


def payload_digest(payload: dict) -> str:
    canonical = json.dumps(payload or {}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class SchedulerStore:
    """Durable scheduler state inside one allocation root."""

    def __init__(self, root, *, environment: str, opener=None, campaign_id: str | None = None,
                 effect_root=None):
        self.root = os.path.abspath(str(root))
        # GC-G02 S03: the sandbox an occurrence's *domain* effect lands in is deployment
        # configuration, not an accident of where the scheduler DB lives. The operational
        # gateway keeps the scheduler allocation and the F02 owner sandbox separate, and the
        # effect probe has to resolve the real one; defaulting to ``root`` keeps every
        # existing single-directory deployment identical.
        self.effect_root = os.path.abspath(str(effect_root or root))
        self.environment = environment
        self.path = os.path.join(self.root, schema.STORE_FILENAME)
        self._opener = opener
        self._campaign_id = campaign_id or f"g02-scheduler:{os.getpid()}"

    # -- plumbing ---------------------------------------------------------- #
    def _ledger(self) -> ManagedSqliteOpener:
        if self._opener is not None:
            return self._opener
        return ManagedSqliteOpener(campaign_id=self._campaign_id)

    def _connection(self, operation_id: str):
        """The one way this component opens its store."""
        if operation_id not in OPERATIONS:
            raise SchedulerError(f"undeclared scheduler operation {operation_id!r}")
        if not os.path.isdir(self.root):
            raise SchedulerError(f"allocation root is not a directory: {self.root}")
        return self._ledger().managed_connection(
            self.path, operation_id=operation_id, isolation_level=None,
            commit_on_success=False)

    def _begin(self, conn: sqlite3.Connection) -> None:
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("BEGIN IMMEDIATE")

    # -- installation ------------------------------------------------------ #
    def install(self, *, now: datetime | None = None) -> int:
        with self._connection(OP_INSTALL) as conn:
            try:
                version = schema.install(conn, environment=self.environment,
                                         installed_at_utc=iso(now or utc_now()))
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return version

    def validate(self) -> int:
        if not os.path.isfile(self.path):
            # Never open (and therefore never create) a store that does not exist: a
            # status check must not provision a database.
            raise schema.SchemaError(
                f"durable scheduler store is absent: {self.path}")
        with self._connection(OP_READ) as conn:
            return schema.validate(conn)

    def installed(self) -> bool:
        if not os.path.isfile(self.path):
            return False
        with self._connection(OP_READ) as conn:
            return schema.validate(conn, required=False) == schema.SCHEMA_VERSION

    # -- schedules --------------------------------------------------------- #
    def upsert_schedule(self, *, schedule_id: str, job_family: str, interval_s: float,
                        mode: str, due_at_utc: datetime, farm=None, plot=None,
                        resource=None, policy_id=None, policy_version=None,
                        payload: dict | None = None, enabled: bool = True,
                        authz_subject=None, authz_session=None,
                        now: datetime | None = None,
                        expect_scope: tuple | None = None,
                        expect_revision: int | None = None) -> int:
        """Insert or revise a definition.

        ``expect_scope`` / ``expect_revision`` make a revision a *guarded* one: the caller
        states the identity and revision it authorized, and the check happens inside the
        same transaction as the write. An unauthorized tenant therefore cannot replace
        another tenant's definition by naming its id, and the scope cannot change between
        the decision and the write.
        """
        if not schedule_id or not job_family:
            raise SchedulerError("schedule identity and family are required")
        if not isinstance(interval_s, (int, float)) or isinstance(interval_s, bool) \
                or not (interval_s > 0) or interval_s > 86400:
            raise SchedulerError("schedule interval must be > 0 and <= 86400 seconds")
        if mode not in ("monitor", "automate", "advisory"):
            raise SchedulerError("mode must be monitor, automate or advisory")
        moment = now or utc_now()
        with self._connection(OP_SCHEDULE) as conn:
            try:
                self._begin(conn)
                if expect_scope is not None or expect_revision is not None:
                    current = conn.execute(
                        "SELECT scope_farm, scope_plot, revision FROM g02_schedule"
                        " WHERE schedule_id=?", (schedule_id,)).fetchone()
                    if current is not None:
                        if expect_scope is not None:
                            wanted = ((expect_scope[0] or None), (expect_scope[1] or None))
                            actual = ((current[0] or None), (current[1] or None))
                            if wanted != actual:
                                raise ScopeChangeRefused(
                                    f"schedule {schedule_id!r} is bound to a different "
                                    f"scope; a revision may not move it")
                            if ((farm or None), (plot or None)) != actual:
                                raise ScopeChangeRefused(
                                    f"schedule {schedule_id!r} is bound to scope "
                                    f"{actual!r}; a revision may not move it to "
                                    f"{((farm or None), (plot or None))!r}")
                        if expect_revision is not None and int(current[2]) != expect_revision:
                            raise StaleRevisionRefused(
                                f"schedule {schedule_id!r} was revised after it was "
                                f"authorized (expected revision {expect_revision}, "
                                f"found {current[2]})")
                conn.execute(
                    "INSERT INTO g02_schedule (schedule_id, job_family, scope_farm, scope_plot,"
                    " scope_resource, interval_s, due_at_utc, mode, enabled, policy_id,"
                    " policy_version, payload_json, revision, created_at_utc, updated_at_utc,"
                    " authz_subject, authz_session)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)"
                    " ON CONFLICT(schedule_id) DO UPDATE SET job_family=excluded.job_family,"
                    "  scope_farm=excluded.scope_farm, scope_plot=excluded.scope_plot,"
                    "  scope_resource=excluded.scope_resource, interval_s=excluded.interval_s,"
                    "  due_at_utc=excluded.due_at_utc, mode=excluded.mode,"
                    "  enabled=excluded.enabled, policy_id=excluded.policy_id,"
                    "  policy_version=excluded.policy_version, payload_json=excluded.payload_json,"
                    "  revision=g02_schedule.revision+1, updated_at_utc=excluded.updated_at_utc,"
                    "  authz_subject=excluded.authz_subject,"
                    "  authz_session=excluded.authz_session",
                    (schedule_id, job_family, farm, plot, resource, float(interval_s),
                     iso(due_at_utc), mode, 1 if enabled else 0, policy_id, policy_version,
                     json.dumps(payload or {}, sort_keys=True), iso(moment), iso(moment),
                     authz_subject, authz_session))
                row = conn.execute("SELECT revision FROM g02_schedule WHERE schedule_id=?",
                                   (schedule_id,)).fetchone()
                conn.commit()
                return int(row[0])
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def due_schedules(self, *, now: datetime) -> list[dict]:
        with self._connection(OP_READ) as conn:
            rows = conn.execute(
                "SELECT schedule_id, job_family, scope_farm, scope_plot, scope_resource,"
                " interval_s, due_at_utc, mode, policy_id, policy_version, payload_json,"
                " revision FROM g02_schedule WHERE enabled=1 AND due_at_utc<=?"
                " ORDER BY due_at_utc, schedule_id", (iso(now),)).fetchall()
        return [self._schedule_row(row) for row in rows]

    def schedules(self) -> list[dict]:
        with self._connection(OP_READ) as conn:
            rows = conn.execute(
                "SELECT schedule_id, job_family, scope_farm, scope_plot, scope_resource,"
                " interval_s, due_at_utc, mode, policy_id, policy_version, payload_json,"
                " revision, enabled FROM g02_schedule ORDER BY schedule_id").fetchall()
        return [self._schedule_row(row) for row in rows]

    @staticmethod
    def _schedule_row(row) -> dict:
        return {
            "schedule_id": row[0], "job_family": row[1], "farm": row[2], "plot": row[3],
            "resource": row[4], "interval_s": row[5], "due_at_utc": row[6], "mode": row[7],
            "policy_id": row[8], "policy_version": row[9],
            "payload": json.loads(row[10] or "{}"), "revision": row[11],
            "enabled": bool(row[12]) if len(row) > 12 else True,
        }

    def set_schedule_enabled(self, schedule_id: str, *, enabled: bool,
                             now: datetime | None = None) -> None:
        """Enable or disable a definition. Accepted work is never deleted."""
        moment = now or utc_now()
        with self._connection(OP_SCHEDULE) as conn:
            try:
                self._begin(conn)
                changed = conn.execute(
                    "UPDATE g02_schedule SET enabled=?, updated_at_utc=?,"
                    " revision=revision+1 WHERE schedule_id=?",
                    (1 if enabled else 0, iso(moment), schedule_id))
                if changed.rowcount != 1:
                    raise SchedulerError(f"unknown schedule {schedule_id!r}")
                self._audit(conn, actor="operator", action="schedule_enabled",
                            subject=schedule_id, detail={"enabled": bool(enabled)},
                            now=moment)
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def advance_schedule(self, schedule_id: str, *, next_due: datetime,
                         now: datetime | None = None) -> None:
        with self._connection(OP_SCHEDULE) as conn:
            try:
                self._begin(conn)
                conn.execute(
                    "UPDATE g02_schedule SET due_at_utc=?, updated_at_utc=? WHERE schedule_id=?",
                    (iso(next_due), iso(now or utc_now()), schedule_id))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    # -- enqueue ----------------------------------------------------------- #
    def enqueue(self, *, job_family: str, payload: dict, idempotency_key: str,
                farm=None, plot=None, resource=None, subject=None,
                authz_session=None, mode=None,
                max_attempts: int = DEFAULT_MAX_ATTEMPTS, schedule_id=None,
                available_at: datetime | None = None, job_id: str | None = None,
                now: datetime | None = None) -> dict:
        """Accept one durable job, once per idempotency key.

        Returns ``{'state': 'created'|'duplicate'|'conflict', 'job': {...}}``.
        A duplicate with the *same* identity is a no-op; a duplicate key naming a
        different family, scope or payload is refused outright — silently collapsing
        two different intents into one job would be the worst of both worlds.
        """
        if not job_family or not idempotency_key:
            raise SchedulerError("job family and idempotency key are required")
        if type(max_attempts) is not int or not 1 <= max_attempts <= 10:
            raise SchedulerError("max_attempts must be 1..10")
        moment = now or utc_now()
        digest = payload_digest(payload)
        job_id = job_id or f"job-{secrets.token_hex(12)}"
        with self._connection(OP_ENQUEUE) as conn:
            try:
                self._begin(conn)
                existing = conn.execute(
                    "SELECT job_id, job_family, scope_farm, scope_plot, scope_resource,"
                    " payload_sha256, state FROM g02_job WHERE idempotency_key=?",
                    (idempotency_key,)).fetchone()
                if existing is not None:
                    same = (existing[1] == job_family and existing[2] == farm
                            and existing[3] == plot and existing[4] == resource
                            and existing[5] == digest)
                    conn.commit()
                    if not same:
                        raise JobConflict(
                            "idempotency key is already bound to a different job identity "
                            f"({existing[1]})")
                    return {"state": "duplicate",
                            "job": {"job_id": existing[0], "job_family": existing[1],
                                    "state": existing[6]}}
                conn.execute(
                    "INSERT INTO g02_job (job_id, job_family, scope_farm, scope_plot,"
                    " scope_resource, subject, authz_session, mode, payload_json,"
                    " payload_sha256, idempotency_key, state, attempt_count, max_attempts,"
                    " scheduled_at_utc, available_at_utc, fence, schedule_id,"
                    " created_at_utc, updated_at_utc)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?, 'pending', 0, ?, ?, ?, 0, ?, ?, ?)",
                    (job_id, job_family, farm, plot, resource, subject, authz_session, mode,
                     json.dumps(payload or {}, sort_keys=True), digest, idempotency_key,
                     max_attempts, iso(moment), iso(available_at or moment), schedule_id,
                     iso(moment), iso(moment)))
                self._audit(conn, actor="scheduler", action="enqueue", subject=job_id,
                            detail={"family": job_family, "scope": scope_key(
                                job_family, farm=farm, plot=plot, resource=resource)},
                            now=moment)
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return {"state": "created", "job": {"job_id": job_id, "job_family": job_family,
                                            "state": "pending"}}

    # -- occurrence materialization ---------------------------------------- #
    def materialize_due(self, *, now: datetime | None = None, default_catchup: int = 3) -> dict:
        """Turn every due schedule definition into durable jobs, exactly once per occurrence.

        This is the piece S01 was missing: the worker claimed jobs, but nothing ever
        turned a *schedule* into one. The sequence is one ``BEGIN IMMEDIATE``
        transaction, so two schedulers racing over the same definition cannot both
        materialize the same occurrence (the second ``INSERT OR IGNORE`` matches no row,
        and the occurrence key is unique in any case).

        Occurrence identity is server-derived and stable:

            occurrence_key = schedule_id | canonical due instant | definition revision

        Illegal-for-a-caller-to-choose: it comes from the durable definition, not from
        the payload. A revision produces a new identity on purpose — a redefined
        schedule is a different instruction, not a repeat of the old one.

        Catch-up policy (explicit, bounded, and recorded):

        * up to ``catchup_limit`` (default 3, column on the schedule) missed occurrences
          are materialized — a short outage does not silently skip work;
        * anything beyond that is *counted* in ``g02_schedule.missed_occurrences`` and
          audited, then the next due instant is advanced past ``now`` — a long outage
          cannot create an unbounded backlog of stale work;
        * a disabled schedule materializes nothing, and accepted (already materialized)
          work is never deleted.
        """
        moment = now or utc_now()
        stamp = iso(moment)
        report = {"materialized": [], "duplicates": [], "skipped_missed": 0,
                  "clock_regressed": False, "advanced": []}
        with self._connection(OP_MATERIALIZE) as conn:
            try:
                self._begin(conn)
                high_water = self._clock_high_water(conn)
                if high_water is not None and moment < parse(high_water):
                    # A backward clock must not re-materialize occurrences that were
                    # already produced; nothing is claimed and the anomaly is durable.
                    self._audit(conn, actor="scheduler", action="clock_regression",
                                subject="materialize",
                                detail={"now": stamp, "high_water": high_water}, now=moment)
                    conn.commit()
                    report["clock_regressed"] = True
                    return report
                rows = conn.execute(
                    "SELECT schedule_id, job_family, scope_farm, scope_plot, scope_resource,"
                    " interval_s, due_at_utc, mode, policy_id, policy_version, payload_json,"
                    " revision, catchup_limit, authz_subject, authz_session"
                " FROM g02_schedule WHERE enabled=1"
                    " AND due_at_utc<=? ORDER BY due_at_utc, schedule_id", (stamp,)).fetchall()
                for (schedule_id, family, farm, plot, resource, interval_s, due_text, mode,
                     policy_id, policy_version, payload_json, revision, catchup_limit,
                     grant_subject, grant_session) in rows:
                    interval = float(interval_s)
                    catchup = max(1, int(catchup_limit or default_catchup))
                    due = parse(due_text)
                    occurrences: list[datetime] = []
                    cursor = due
                    while cursor <= moment and len(occurrences) < catchup:
                        occurrences.append(cursor)
                        cursor = cursor + timedelta(seconds=interval)
                    missed = 0
                    if cursor <= moment:
                        gap = (moment - cursor).total_seconds()
                        missed = int(gap // interval) + 1
                        steps = int((moment - due).total_seconds() // interval) + 1
                        cursor = due + timedelta(seconds=interval * steps)
                    for occurrence in occurrences:
                        occurrence_key = f"{schedule_id}|{iso(occurrence)}|r{revision}"
                        job_id = "job-" + hashlib.sha256(
                            occurrence_key.encode("utf-8")).hexdigest()[:24]
                        payload = json.loads(payload_json or "{}")
                        changed = conn.execute(
                            "INSERT OR IGNORE INTO g02_job (job_id, job_family, scope_farm,"
                            " scope_plot, scope_resource, subject, authz_session, mode,"
                            " payload_json, payload_sha256, idempotency_key, state,"
                            " attempt_count, max_attempts, scheduled_at_utc,"
                            " available_at_utc, fence, schedule_id, occurrence_key,"
                            " created_at_utc, updated_at_utc)"
                            " VALUES (?,?,?,?,?,?,?,?,?,?,?, 'pending', 0, 3, ?, ?, 0, ?, ?,"
                            " ?, ?)",
                            (job_id, family, farm, plot, resource, grant_subject,
                             grant_session, mode, json.dumps(payload, sort_keys=True),
                             payload_digest(payload), occurrence_key, iso(occurrence),
                             iso(occurrence), schedule_id, occurrence_key, stamp, stamp))
                        if changed.rowcount == 1:
                            report["materialized"].append(
                                {"job_id": job_id, "schedule_id": schedule_id,
                                 "occurrence": iso(occurrence), "family": family})
                        else:
                            report["duplicates"].append(
                                {"job_id": job_id, "occurrence_key": occurrence_key})
                    conn.execute(
                        "UPDATE g02_schedule SET due_at_utc=?, updated_at_utc=?,"
                        " missed_occurrences=missed_occurrences+?"
                        " WHERE schedule_id=? AND revision=?",
                        (iso(cursor), stamp, missed, schedule_id, revision))
                    report["advanced"].append({"schedule_id": schedule_id,
                                               "next_due": iso(cursor), "missed": missed})
                    report["skipped_missed"] += missed
                self._set_clock_high_water(conn, stamp)
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return report

    # -- claim ------------------------------------------------------------- #
    def claim(self, worker_id: str, *, families=None, lease_s: float = 60.0,
              now: datetime | None = None) -> dict | None:
        """Atomically claim one due job, or return ``None``.

        The read and the claim are one ``BEGIN IMMEDIATE`` transaction, so two workers
        cannot both observe the same claimable row and then both write it.
        """
        if not worker_id:
            raise SchedulerError("a worker identity is required")
        if not 0 < lease_s <= MAX_LEASE_S:
            raise SchedulerError(f"lease must be (0, {MAX_LEASE_S}] seconds")
        moment = now or utc_now()
        stamp = iso(moment)
        expires = iso(moment + timedelta(seconds=lease_s))
        families = tuple(families) if families else None
        with self._connection(OP_CLAIM) as conn:
            try:
                self._begin(conn)
                sql = ("SELECT job_id, job_family, scope_farm, scope_plot, scope_resource,"
                       " subject, payload_json, idempotency_key, attempt_count, max_attempts,"
                       " fence, authz_session, mode FROM g02_job"
                       " WHERE state IN ('pending','retry_wait')"
                       " AND available_at_utc<=? AND (lease_expires_at_utc IS NULL"
                       " OR lease_expires_at_utc<=?)")
                params: list = [stamp, stamp]
                if families:
                    sql += " AND job_family IN (" + ",".join("?" * len(families)) + ")"
                    params.extend(families)
                sql += " ORDER BY available_at_utc, created_at_utc, job_id LIMIT 1"
                candidates = conn.execute(sql, params).fetchall()
                claim = None
                for row in candidates:
                    token = secrets.token_hex(16)
                    changed = conn.execute(
                        "UPDATE g02_job SET state='leased', lease_owner=?, lease_token=?,"
                        " fence=fence+1, lease_expires_at_utc=?, attempt_count=attempt_count+1,"
                        " updated_at_utc=? WHERE job_id=? AND state IN ('pending','retry_wait')"
                        " AND (lease_expires_at_utc IS NULL OR lease_expires_at_utc<=?)",
                        (worker_id, token, expires, stamp, row[0], stamp))
                    if changed.rowcount != 1:
                        continue        # another worker won this row; try the next
                    fence = int(conn.execute(
                        "SELECT fence FROM g02_job WHERE job_id=?", (row[0],)).fetchone()[0])
                    attempt_no = int(row[8]) + 1
                    # seal the claim identity in the SAME transaction that grants it
                    sealed = {"job_id": row[0], "attempt_no": attempt_no, "fence": fence,
                              "lease_owner": worker_id, "lease_token": token,
                              "subject": row[5], "authz_session": row[11],
                              "job_family": row[1], "mode": row[12], "farm": row[2],
                              "plot": row[3], "resource": row[4]}
                    seal = sealed_claim_digest(sealed)
                    conn.execute("UPDATE g02_job SET claim_seal=? WHERE job_id=?",
                                 (seal, row[0]))
                    conn.execute(
                        "INSERT INTO g02_attempt (attempt_id, job_id, attempt_no, worker_id,"
                        " fence, started_at_utc, outcome) VALUES (?,?,?,?,?,?,'executing')",
                        (f"att-{secrets.token_hex(10)}", row[0], attempt_no, worker_id,
                         fence, stamp))
                    self._audit(conn, actor=worker_id, action="claim", subject=row[0],
                                detail={"fence": fence, "attempt": attempt_no}, now=moment)
                    claim = {
                        "job_id": row[0], "job_family": row[1], "farm": row[2],
                        "plot": row[3], "resource": row[4], "subject": row[5],
                        "payload": json.loads(row[6] or "{}"),
                        "idempotency_key": row[7], "attempt_no": attempt_no,
                        "max_attempts": row[9], "fence": fence,
                        "lease_owner": worker_id, "lease_token": token,
                        "lease_expires_at_utc": expires,
                        "authz_session": row[11], "mode": row[12], "seal": seal,
                    }
                    break
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return claim

    def renew(self, claim: dict, *, lease_s: float = 60.0, now: datetime | None = None) -> str:
        moment = now or utc_now()
        expires = iso(moment + timedelta(seconds=lease_s))
        with self._connection(OP_HEARTBEAT) as conn:
            try:
                self._begin(conn)
                self._assert_fence(conn, claim, now=moment)
                changed = conn.execute(
                    "UPDATE g02_job SET lease_expires_at_utc=?, updated_at_utc=?"
                    " WHERE job_id=? AND state='leased' AND lease_owner=? AND lease_token=?"
                    " AND fence=?", (expires, iso(moment), claim["job_id"],
                                     claim["lease_owner"], claim["lease_token"],
                                     claim["fence"]))
                conn.commit()
                if changed.rowcount != 1:
                    raise StaleWorkerRefused("the lease is no longer held by this worker")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return expires

    def receipt_for(self, idempotency_key: str) -> dict | None:
        with self._connection(OP_READ) as conn:
            row = conn.execute(
                "SELECT idempotency_key, job_id, job_family, effect_kind, recorded_at_utc,"
                " detail_json FROM g02_effect_receipt WHERE idempotency_key=?",
                (idempotency_key,)).fetchone()
        if row is None:
            return None
        return {"idempotency_key": row[0], "job_id": row[1], "job_family": row[2],
                "effect_kind": row[3], "recorded_at_utc": row[4],
                "detail": json.loads(row[5] or "{}")}

    # -- completion -------------------------------------------------------- #
    def complete(self, claim: dict, *, outcome_code: str, effect_kind: str,
                 detail: dict | None = None, now: datetime | None = None,
                 effect_state: str = EFFECT_COMMITTED,
                 connection: sqlite3.Connection | None = None) -> dict:
        """Record the effect receipt and the terminal state in ONE transaction.

        Either both are durable or neither is. That is what makes "terminated after the
        effect but before acknowledgement" recoverable rather than ambiguous: the
        receipt is the evidence, and reconciliation completes the job from it.
        """
        moment = now or utc_now()
        if connection is not None:
            # GC-G02-S03-R1: the caller already holds this store's write transaction and
            # the G01 exclusion (the effect boundary). The receipt is the protected
            # mutation, so it is written on THAT transaction rather than on a second
            # connection that would have to wait for the caller's own lock.
            self._complete_on(connection, claim, outcome_code=outcome_code,
                              effect_kind=effect_kind, detail=detail, moment=moment,
                              effect_state=effect_state)
            connection.commit()
            return {"job_id": claim["job_id"], "state": "completed",
                    "outcome_code": outcome_code}
        with self._connection(OP_COMPLETE) as conn:
            try:
                self._begin(conn)
                self._assert_fence(conn, claim, now=moment)
                conn.execute(
                    "INSERT INTO g02_effect_receipt (idempotency_key, job_id, job_family,"
                    " effect_kind, recorded_at_utc, detail_json) VALUES (?,?,?,?,?,?)"
                    " ON CONFLICT(idempotency_key) DO NOTHING",
                    (claim["idempotency_key"], claim["job_id"], claim["job_family"],
                     effect_kind, iso(moment), json.dumps(detail or {}, sort_keys=True)))
                conn.execute(
                    "UPDATE g02_job SET state='completed', outcome_code=?, outcome_detail=?,"
                    " effect_state=?, completed_at_utc=?, lease_owner=NULL,"
                    " lease_token=NULL, lease_expires_at_utc=NULL, updated_at_utc=?"
                    " WHERE job_id=? AND state='leased' AND fence=?",
                    (outcome_code, json.dumps(detail or {}, sort_keys=True), effect_state,
                     iso(moment), iso(moment), claim["job_id"], claim["fence"]))
                conn.execute(
                    "UPDATE g02_attempt SET finished_at_utc=?, outcome='completed', detail=?"
                    " WHERE job_id=? AND attempt_no=?",
                    (iso(moment), json.dumps(detail or {}, sort_keys=True),
                     claim["job_id"], claim["attempt_no"]))
                self._audit(conn, actor=claim["lease_owner"], action="complete",
                            subject=claim["job_id"],
                            detail={"outcome": outcome_code, "effect": effect_kind},
                            now=moment)
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return {"job_id": claim["job_id"], "state": "completed", "outcome_code": outcome_code}

    def _complete_on(self, conn, claim: dict, *, outcome_code: str, effect_kind: str,
                     detail: dict | None, moment, effect_state: str) -> None:
        """The receipt mutation itself, on whatever transaction the caller protects."""
        self._assert_fence(conn, claim, now=moment)
        conn.execute(
            "INSERT INTO g02_effect_receipt (idempotency_key, job_id, job_family,"
            " effect_kind, recorded_at_utc, detail_json) VALUES (?,?,?,?,?,?)"
            " ON CONFLICT(idempotency_key) DO NOTHING",
            (claim["idempotency_key"], claim["job_id"], claim["job_family"],
             effect_kind, iso(moment), json.dumps(detail or {}, sort_keys=True)))
        conn.execute(
            "UPDATE g02_job SET state='completed', outcome_code=?, outcome_detail=?,"
            " effect_state=?, completed_at_utc=?, lease_owner=NULL,"
            " lease_token=NULL, lease_expires_at_utc=NULL, updated_at_utc=?"
            " WHERE job_id=? AND state='leased' AND fence=?",
            (outcome_code, json.dumps(detail or {}, sort_keys=True), effect_state,
             iso(moment), iso(moment), claim["job_id"], claim["fence"]))
        conn.execute(
            "UPDATE g02_attempt SET finished_at_utc=?, outcome='completed', detail=?"
            " WHERE job_id=? AND attempt_no=?",
            (iso(moment), json.dumps(detail or {}, sort_keys=True),
             claim["job_id"], claim["attempt_no"]))
        self._audit(conn, actor=claim["lease_owner"], action="complete",
                    subject=claim["job_id"],
                    detail={"outcome": outcome_code, "effect": effect_kind}, now=moment)

    def fail(self, claim: dict, *, error_kind: str, detail: str, retryable: bool = True,
             now: datetime | None = None) -> dict:
        """Record a truthful failure: retry with backoff, or a visible terminal state."""
        moment = now or utc_now()
        with self._connection(OP_COMPLETE) as conn:
            try:
                self._begin(conn)
                self._assert_fence(conn, claim, now=moment)
                row = conn.execute(
                    "SELECT attempt_count, max_attempts FROM g02_job WHERE job_id=?",
                    (claim["job_id"],)).fetchone()
                attempt_count, max_attempts = int(row[0]), int(row[1])
                terminal = (not retryable) or attempt_count >= max_attempts
                if terminal:
                    conn.execute(
                        "UPDATE g02_job SET state='failed', outcome_code=?, outcome_detail=?,"
                        " last_error_kind=?, last_error_detail=?, completed_at_utc=?,"
                        " lease_owner=NULL, lease_token=NULL, lease_expires_at_utc=NULL,"
                        " updated_at_utc=? WHERE job_id=? AND state='leased' AND fence=?",
                        (error_kind, detail, error_kind, detail, iso(moment), iso(moment),
                         claim["job_id"], claim["fence"]))
                else:
                    next_at = iso(moment + timedelta(seconds=self._backoff(attempt_count)))
                    conn.execute(
                        "UPDATE g02_job SET state='retry_wait', last_error_kind=?,"
                        " last_error_detail=?, available_at_utc=?, lease_owner=NULL,"
                        " lease_token=NULL, lease_expires_at_utc=NULL, updated_at_utc=?"
                        " WHERE job_id=? AND state='leased' AND fence=?",
                        (error_kind, detail, next_at, iso(moment), claim["job_id"],
                         claim["fence"]))
                conn.execute(
                    "UPDATE g02_attempt SET finished_at_utc=?, outcome=?, error_kind=?,"
                    " detail=? WHERE job_id=? AND attempt_no=?",
                    (iso(moment), "failed" if terminal else "retry_wait", error_kind, detail,
                     claim["job_id"], claim["attempt_no"]))
                self._audit(conn, actor=claim["lease_owner"],
                            action="fail" if terminal else "retry", subject=claim["job_id"],
                            detail={"error": error_kind, "retryable": retryable}, now=moment)
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return {"job_id": claim["job_id"], "state": "failed" if terminal else "retry_wait",
                "error_kind": error_kind}

    def block(self, claim: dict, *, code: str, detail: str,
              now: datetime | None = None) -> dict:
        """A job that cannot run for a structural reason (no handler, no policy).

        Terminal and truthful: it is *blocked*, not retried forever and not reported as
        a success.
        """
        moment = now or utc_now()
        with self._connection(OP_CLAIM) as conn:
            try:
                self._begin(conn)
                self._assert_fence(conn, claim, now=moment)
                conn.execute(
                    "UPDATE g02_job SET state='blocked', outcome_code=?, outcome_detail=?,"
                    " completed_at_utc=?, lease_owner=NULL, lease_token=NULL,"
                    " lease_expires_at_utc=NULL, updated_at_utc=?"
                    " WHERE job_id=? AND state='leased' AND fence=?",
                    (code, detail, iso(moment), iso(moment), claim["job_id"],
                     claim["fence"]))
                conn.execute(
                    "UPDATE g02_attempt SET finished_at_utc=?, outcome='blocked',"
                    " error_kind=?, detail=? WHERE job_id=? AND attempt_no=?",
                    (iso(moment), code, detail, claim["job_id"], claim["attempt_no"]))
                # GC-G02-S03-R1: the terminal disposition and its P7 handoff are ONE
                # durable fact. A process that dies between them cannot leave a blocked
                # job without the event that fact requires.
                self._handoff_in_transaction(conn, claim["job_id"], now=moment,
                                             actor=claim.get("lease_owner"))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return {"job_id": claim["job_id"], "state": "blocked", "code": code}

    # -- reconciliation ----------------------------------------------------- #
    def reconcile_expired(self, *, now: datetime | None = None, probes=None) -> dict:
        """Resolve jobs whose worker died holding a lease — without guessing.

        Four dispositions, and the difference between them is the whole point:

        ``NO_EFFECT``              the domain probe proved nothing was committed ⇒ the
                                   job may be retried (fence bumped, attempt consumed).
        ``EFFECT_COMMITTED``       the domain probe found the effect ⇒ completed as
                                   ``RECONCILED_AFTER_EFFECT``; never executed again.
        ``EFFECT_RECONCILED``      the scheduler receipt itself is the evidence.
        ``EFFECT_OUTCOME_UNCERTAIN`` nothing can prove either way ⇒ the job is *blocked*
                                   with that code and left for review. S01 called this
                                   "no effect" and retried; that silently re-ran work whose
                                   effect may already exist.

        ``probes`` maps a job family to ``probe(store, job_id)`` returning one of the four
        states. A family without a probe can only ever reach ``UNCERTAIN``: an undeclared
        retry is exactly the unsafe case Central named.

        The probe runs *outside* this store's transaction, on its own declared
        connection: evidence about a durable effect must be read from the durable state,
        not from the snapshot the reconciler happens to be holding.
        """
        moment = now or utc_now()
        stamp = iso(moment)
        probes = probes or {}

        # Phase 1 — read the expired leases, then close. Nothing mutates yet.
        with self._connection(OP_RECONCILE) as conn:
            rows = conn.execute(
                "SELECT j.job_id, j.lease_owner, j.fence, j.idempotency_key,"
                " j.attempt_count, j.max_attempts, j.job_family, r.effect_kind"
                " FROM g02_job j LEFT JOIN g02_effect_receipt r"
                " ON r.idempotency_key=j.idempotency_key"
                " WHERE j.state='leased' AND j.lease_expires_at_utc IS NOT NULL"
                " AND j.lease_expires_at_utc<=?", (stamp,)).fetchall()

        # Phase 2 — ask the domain, per expired lease.
        plan = []
        for (job_id, owner, fence, key, attempt_count, max_attempts, family,
             receipt_kind) in rows:
            disposition, detail = EFFECT_RECONCILED, None
            if receipt_kind is None:
                probe = probes.get(family)
                if probe is None:
                    disposition = EFFECT_OUTCOME_UNCERTAIN
                    detail = ("no domain probe is declared for this family; the "
                              "effect cannot be proven either way")
                else:
                    try:
                        disposition = probe(self, job_id)
                    except Exception as exc:                  # noqa: BLE001
                        disposition = EFFECT_OUTCOME_UNCERTAIN
                        detail = f"probe raised {type(exc).__name__}: {exc}"
                    if disposition not in EFFECT_STATES:
                        disposition = EFFECT_OUTCOME_UNCERTAIN
                        detail = f"probe returned an unknown state {disposition!r}"
            plan.append({"job_id": job_id, "owner": owner, "fence": fence,
                         "attempt_count": attempt_count, "max_attempts": max_attempts,
                         "family": family, "disposition": disposition, "detail": detail})

        # Phase 3 — apply, each conditional on the lease still being the expired one.
        recovered = []
        with self._connection(OP_RECONCILE) as conn:
            try:
                self._begin(conn)
                for item in plan:
                    job_id, fence = item["job_id"], item["fence"]
                    disposition = item["disposition"]
                    guard = (" WHERE job_id=? AND fence=? AND state='leased'"
                             " AND lease_expires_at_utc IS NOT NULL"
                             " AND lease_expires_at_utc<=?")
                    if disposition in (EFFECT_RECONCILED, EFFECT_COMMITTED):
                        cursor = conn.execute(
                            "UPDATE g02_job SET state='completed',"
                            " outcome_code='RECONCILED_AFTER_EFFECT', outcome_detail=?,"
                            " effect_state=?, completed_at_utc=?, lease_owner=NULL,"
                            " lease_token=NULL, lease_expires_at_utc=NULL,"
                            " updated_at_utc=?" + guard,
                            (f"effect proven durable before the lease expired ({disposition})",
                             disposition, stamp, stamp, job_id, fence, stamp))
                        attempt_outcome = "reconciled_after_effect"
                        state, code = "completed", "RECONCILED_AFTER_EFFECT"
                    elif disposition == NO_EFFECT:
                        if item["attempt_count"] >= item["max_attempts"]:
                            cursor = conn.execute(
                                "UPDATE g02_job SET state='failed',"
                                " outcome_code='LEASE_EXPIRED_ATTEMPTS_EXHAUSTED',"
                                " last_error_kind='LeaseExpired', effect_state=?,"
                                " lease_owner=NULL, lease_token=NULL,"
                                " lease_expires_at_utc=NULL, updated_at_utc=?" + guard,
                                (NO_EFFECT, stamp, job_id, fence, stamp))
                            state, code = "failed", "LEASE_EXPIRED_ATTEMPTS_EXHAUSTED"
                        else:
                            cursor = conn.execute(
                                "UPDATE g02_job SET state='retry_wait',"
                                " last_error_kind='LeaseExpired',"
                                " last_error_detail='probe proved no domain effect',"
                                " effect_state=?, available_at_utc=?, lease_owner=NULL,"
                                " lease_token=NULL, lease_expires_at_utc=NULL,"
                                " updated_at_utc=?" + guard,
                                (NO_EFFECT, stamp, stamp, job_id, fence, stamp))
                            state, code = "retry_wait", "LEASE_EXPIRED_NO_EFFECT"
                        attempt_outcome = "interrupted"
                    else:
                        # UNCERTAIN: terminal, visible, and deliberately NOT retried.
                        cursor = conn.execute(
                            "UPDATE g02_job SET state='blocked',"
                            " outcome_code='EFFECT_OUTCOME_UNCERTAIN', outcome_detail=?,"
                            " effect_state=?, lease_owner=NULL, lease_token=NULL,"
                            " lease_expires_at_utc=NULL, updated_at_utc=?" + guard,
                            (item["detail"] or
                             "the domain effect could not be proven either way",
                             EFFECT_OUTCOME_UNCERTAIN, stamp, job_id, fence, stamp))
                        state, code = "blocked", "EFFECT_OUTCOME_UNCERTAIN"
                        attempt_outcome, disposition = (
                            "effect_uncertain", EFFECT_OUTCOME_UNCERTAIN)
                    if cursor.rowcount != 1:
                        # Another worker or reconciler already moved it; do not claim it.
                        recovered.append({"job_id": job_id, "state": "raced",
                                          "code": "RECONCILE_RACED", "effect_state": None})
                        continue
                    conn.execute(
                        "UPDATE g02_attempt SET finished_at_utc=?, outcome=?"
                        " WHERE job_id=? AND outcome='executing'",
                        (stamp, attempt_outcome, job_id))
                    self._audit(conn, actor="reconciler", action="reconcile", subject=job_id,
                                detail={"family": item["family"], "owner": item["owner"],
                                        "fence": fence, "disposition": disposition},
                                now=moment)
                    # GC-G02-S03-R1: a recovered or uncertain disposition is a fact a
                    # consumer must be able to rely on, so it is written in the same
                    # transaction as the reconciliation that decided it.
                    self._handoff_in_transaction(conn, job_id, now=moment, actor="reconciler")
                    recovered.append({"job_id": job_id, "state": state, "code": code,
                                      "effect_state": disposition})
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return {"recovered": recovered, "count": len(recovered)}

    # -- worker health ----------------------------------------------------- #
    def register_worker(self, worker_id: str, *, families=None, environment=None,
                        now: datetime | None = None) -> None:
        moment = now or utc_now()
        with self._connection(OP_HEARTBEAT) as conn:
            try:
                self._begin(conn)
                conn.execute(
                    "INSERT INTO g02_worker (worker_id, first_seen_utc, last_heartbeat_utc,"
                    " state, families, environment) VALUES (?,?,?,'registered',?,?)"
                    " ON CONFLICT(worker_id) DO UPDATE SET last_heartbeat_utc=excluded"
                    ".last_heartbeat_utc, families=excluded.families,"
                    " environment=excluded.environment",
                    (worker_id, iso(moment), iso(moment),
                     json.dumps(sorted(families or []), sort_keys=True),
                     environment or self.environment))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def heartbeat(self, worker_id: str, *, state: str | None = None,
                  degraded_reason: str | None = None, cycle: bool = False,
                  preserve_degraded: bool = False,
                  now: datetime | None = None) -> None:
        moment = now or utc_now()
        with self._connection(OP_HEARTBEAT) as conn:
            try:
                self._begin(conn)
                conn.execute(
                    "UPDATE g02_worker SET last_heartbeat_utc=?,"
                    " last_cycle_at_utc=CASE WHEN ? THEN ? ELSE last_cycle_at_utc END,"
                    " cycles=cycles+CASE WHEN ? THEN 1 ELSE 0 END,"
                    " state=COALESCE(?, state),"
                    " degraded_reason=CASE WHEN ? THEN degraded_reason ELSE ? END,"
                    " environment=COALESCE(environment, ?) WHERE worker_id=?",
                    (iso(moment), 1 if cycle else 0, iso(moment), 1 if cycle else 0,
                     state, 1 if preserve_degraded else 0, degraded_reason,
                     self.environment, worker_id))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def record_deferred(self, worker_id: str, *, detail: str | None = None,
                        now: datetime | None = None) -> None:
        """A deferred job is not a successful domain result and not a failure either.

        It leaves ``last_success_at_utc`` alone and keeps the worker visibly degraded,
        so a permanently owned sandbox cannot look like healthy autonomy.
        """
        moment = now or utc_now()
        with self._connection(OP_HEARTBEAT) as conn:
            try:
                self._begin(conn)
                conn.execute(
                    "UPDATE g02_worker SET last_heartbeat_utc=?, state='degraded',"
                    " degraded_reason=? WHERE worker_id=?",
                    (iso(moment), detail or "work deferred: the resource is owned by "
                                            "another live owner", worker_id))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def record_result(self, worker_id: str, *, completed: bool, detail: str | None = None,
                      now: datetime | None = None) -> None:
        moment = now or utc_now()
        with self._connection(OP_HEARTBEAT) as conn:
            try:
                self._begin(conn)
                if completed:
                    conn.execute(
                        "UPDATE g02_worker SET last_success_at_utc=?,"
                        " consecutive_failures=0, jobs_completed=jobs_completed+1,"
                        " state='healthy', degraded_reason=NULL WHERE worker_id=?",
                        (iso(moment), worker_id))
                else:
                    conn.execute(
                        "UPDATE g02_worker SET last_failure_at_utc=?,"
                        " consecutive_failures=consecutive_failures+1,"
                        " jobs_failed=jobs_failed+1,"
                        " state=CASE WHEN consecutive_failures+1>=3 THEN 'degraded'"
                        " ELSE state END,"
                        " degraded_reason=CASE WHEN consecutive_failures+1>=3 THEN ?"
                        " ELSE degraded_reason END WHERE worker_id=?",
                        (iso(moment), detail, worker_id))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def worker_health(self, worker_id: str | None = None) -> list[dict]:
        with self._connection(OP_READ) as conn:
            sql = ("SELECT worker_id, first_seen_utc, last_heartbeat_utc, state,"
                   " last_cycle_at_utc, last_success_at_utc, last_failure_at_utc,"
                   " consecutive_failures, cycles, jobs_completed, jobs_failed,"
                   " degraded_reason, families, environment FROM g02_worker")
            params: tuple = ()
            if worker_id is not None:
                sql += " WHERE worker_id=?"
                params = (worker_id,)
            rows = conn.execute(sql + " ORDER BY worker_id", params).fetchall()
        return [{
            "worker_id": row[0], "first_seen_utc": row[1], "last_heartbeat_utc": row[2],
            "state": row[3], "last_cycle_at_utc": row[4], "last_success_at_utc": row[5],
            "last_failure_at_utc": row[6], "consecutive_failures": row[7],
            "cycles": row[8], "jobs_completed": row[9], "jobs_failed": row[10],
            "degraded_reason": row[11], "families": json.loads(row[12] or "[]"),
            "environment": row[13],
        } for row in rows]

    # -- camera contract --------------------------------------------------- #
    def record_camera_request(self, *, job_id: str, capture_identity: str,
                              inference_identity: str | None, state: str,
                              consumer_state: str, farm=None, plot=None,
                              detail: dict | None = None, request_id: str | None = None,
                              claim: dict | None = None,
                              now: datetime | None = None,
                              connection=None) -> dict:
        """Record a scoped capture request with distinct capture/inference identities.

        GC-G02 S03 / CP02: the request names the job it belongs to, so it is created
        *under that job's claim*. A caller that did not hold the lease cannot create a
        request for someone else's job, and a request created before a reclaim is refused
        exactly like any other fenced write. ``claim`` is required: making it optional
        would leave the unfenced path in the product.
        """
        if not isinstance(claim, dict) or claim.get("job_id") != job_id:
            raise StaleWorkerRefused(
                "a capture request must be created under the job's current claim")
        moment = now or utc_now()
        request_id = request_id or f"cam-{secrets.token_hex(10)}"
        if connection is not None:
            # GC-G02-S03-R2: the caller holds a validated protected-effect window (the G01
            # writer exclusion plus the sealed claim) and the insert lands on THAT
            # transaction, exactly like the receipt. Opening a second write connection here
            # would either deadlock against the first or commit outside the boundary.
            return self._record_camera_on(connection, job_id=job_id,
                                          capture_identity=capture_identity,
                                          inference_identity=inference_identity, state=state,
                                          consumer_state=consumer_state, detail=detail,
                                          request_id=request_id, claim=claim, moment=moment)
        with self._connection(OP_CAMERA) as conn:
            try:
                self._begin(conn)
                record = self._record_camera_on(
                    conn, job_id=job_id, capture_identity=capture_identity,
                    inference_identity=inference_identity, state=state,
                    consumer_state=consumer_state, detail=detail, request_id=request_id,
                    claim=claim, moment=moment)
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return record

    def _record_camera_on(self, conn, *, job_id: str, capture_identity: str,
                          inference_identity: str | None, state: str, consumer_state: str,
                          detail: dict | None, request_id: str, claim: dict,
                          moment: datetime) -> dict:
        """The request insert, on a transaction the CALLER owns (and commits).

        Shared by the standalone path and by the protected-effect window, so the two can
        never diverge: the fence assertion, the server-derived scope read and the
        read-back are the same three statements in both.
        """
        self._assert_fence(conn, claim, now=moment)
        # The scope is the job's own authoritative scope, read inside the same transaction:
        # a caller cannot widen or mislabel a request by passing a scope, and a job with no
        # scope cannot acquire one here.
        scoped = conn.execute(
            "SELECT scope_farm, scope_plot FROM g02_job WHERE job_id=?",
            (job_id,)).fetchone()
        if scoped is None:
            raise SchedulerError(f"no durable job {job_id!r} for this request")
        farm, plot = scoped[0], scoped[1]
        conn.execute(
            "INSERT INTO g02_camera_request (request_id, job_id, capture_identity,"
            " inference_identity, scope_farm, scope_plot, state, consumer_state,"
            " requested_at_utc, detail_json) VALUES (?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(request_id) DO NOTHING",
            (request_id, job_id, capture_identity, inference_identity, farm, plot,
             state, consumer_state, iso(moment),
             json.dumps(detail or {}, sort_keys=True)))
        # CP05: the request identity is stable, so a repeated occurrence reads the row that
        # already exists. Returning the *read-back* row — not the arguments this call passed
        # — is what makes creation one-time and inspectable.
        row = conn.execute(
            "SELECT request_id, job_id, capture_identity, inference_identity,"
            " scope_farm, scope_plot, state, consumer_state, requested_at_utc,"
            " detail_json FROM g02_camera_request WHERE request_id=?",
            (request_id,)).fetchone()
        return {"request_id": row[0], "job_id": row[1], "capture_identity": row[2],
                "inference_identity": row[3], "farm": row[4], "plot": row[5],
                "state": row[6], "consumer_state": row[7], "requested_at_utc": row[8],
                "detail": json.loads(row[9] or "{}")}

    def camera_requests(self) -> list[dict]:
        with self._connection(OP_READ) as conn:
            rows = conn.execute(
                "SELECT request_id, job_id, capture_identity, inference_identity,"
                " scope_farm, scope_plot, state, consumer_state, requested_at_utc,"
                " detail_json FROM g02_camera_request ORDER BY requested_at_utc, request_id"
            ).fetchall()
        return [{"request_id": r[0], "job_id": r[1], "capture_identity": r[2],
                 "inference_identity": r[3], "farm": r[4], "plot": r[5], "state": r[6],
                 "consumer_state": r[7], "requested_at_utc": r[8],
                 "detail": json.loads(r[9] or "{}")} for r in rows]

    # -- P7 producer handoff (durable, deduplicated, scoped) --------------- #
    HANDOFF_ACTION = "handoff.event"

    def record_handoff(self, event: dict, *, now: datetime | None = None) -> dict:
        """Persist one handoff event in the allocation's own durable audit state.

        The audit id is *derived from the event identity*, so emitting the same outcome
        twice is a no-op rather than a duplicate: dedup is a primary key, not a promise.
        """
        moment = now or utc_now()
        event = dict(event)
        event["recorded_at_utc"] = iso(moment)
        event_id = event.get("event_id")
        if not event_id:
            raise SchedulerError("a handoff event carries no identity")
        with self._connection(OP_HANDOFF) as conn:
            try:
                self._begin(conn)
                conn.execute(
                    "INSERT INTO g02_audit (audit_id, at_utc, actor, action, subject,"
                    " detail_json) VALUES (?,?,?,?,?,?)"
                    " ON CONFLICT(audit_id) DO NOTHING",
                    (f"handoff:{event_id}", iso(moment), "g02-scheduler",
                     self.HANDOFF_ACTION, event.get("source", {}).get("job_id"),
                     json.dumps(event, sort_keys=True)))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return event

    @staticmethod
    def _handoff_event_row(conn, job_id: str, *, now, actor=None) -> dict | None:
        """Build the handoff an outcome requires, from the durable row itself."""
        from services.g02 import handoff

        row = conn.execute(
            "SELECT job_id, job_family, schedule_id, state, attempt_count, fence,"
            " outcome_code, outcome_detail, effect_state, scope_farm, scope_plot,"
            " scope_resource, subject, mode, updated_at_utc, occurrence_key"
            " FROM g02_job WHERE job_id=?",
            (job_id,)).fetchone()
        if row is None:
            return None
        job = {"job_id": row[0], "job_family": row[1], "schedule_id": row[2], "state": row[3],
               "attempt_count": row[4], "fence": row[5], "outcome_code": row[6],
               "outcome_detail": row[7], "effect_state": row[8], "farm": row[9],
               "plot": row[10], "resource": row[11], "subject": row[12], "mode": row[13],
               "updated_at_utc": row[14], "occurrence_key": row[15]}
        kind = handoff.kind_for(job)
        if kind is None:
            return None
        return handoff.build(job, kind=kind, now=now, worker_id=actor, environment="broker")

    def _handoff_in_transaction(self, conn, job_id: str, *, now, actor=None) -> dict | None:
        """Insert the required handoff event inside the caller's transaction."""
        event = self._handoff_event_row(conn, job_id, now=now, actor=actor)
        if event is None:
            return None
        return self._handoff_insert(conn, event, now=now)

    @staticmethod
    def _handoff_insert(conn, event: dict, *, now) -> dict:
        event = dict(event)
        event["recorded_at_utc"] = iso(now)
        conn.execute(
            "INSERT INTO g02_audit (audit_id, at_utc, actor, action, subject, detail_json)"
            " VALUES (?,?,?,?,?,?) ON CONFLICT(audit_id) DO NOTHING",
            (f"handoff:{event['event_id']}", iso(now), "g02-scheduler",
             SchedulerStore.HANDOFF_ACTION, event["source"]["job_id"],
             json.dumps(event, sort_keys=True)))
        return event

    def reconcile_handoffs(self, *, now: datetime | None = None) -> dict:
        """Emit every required handoff that durable state says is missing.

        The terminal write and its handoff are atomic, so in a healthy store this is a
        no-op. It exists because "atomic" is a claim about one build, while recovery must
        hold for stores written by an older one -- and because an uncertain or recovered
        disposition is emitted outside that transaction by design. Identity is
        deterministic, so running this any number of times, in any process, cannot produce
        a duplicate.
        """
        from services.g02 import handoff

        moment = now or utc_now()
        emitted = []
        existing = {row["detail"].get("event_id") for row in self.audit()
                    if row["action"] == self.HANDOFF_ACTION}
        for job in self.jobs():
            required = handoff.kind_for(job)
            if required is None:
                continue
            identity = handoff.event_id(job, required)
            if identity in existing:
                continue
            emitted.append(self.emit_handoff(job, kind=required, now=moment))
            existing.add(identity)
        return {"emitted": len(emitted), "events": emitted}

    def emit_handoff(self, job: dict, *, kind: str, now: datetime | None = None,
                     worker_id: str | None = None) -> dict:
        """Emit one handoff for a job inside its own transaction (idempotent)."""
        from services.g02 import handoff

        moment = now or utc_now()
        event = handoff.build(job, kind=kind, now=moment, worker_id=worker_id,
                              environment=self.environment)
        with self._connection(OP_HANDOFF) as conn:
            try:
                self._begin(conn)
                written = self._handoff_insert(conn, event, now=moment)
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return written

    def handoff_events(self, *, farm=None, plot=None, kind=None) -> list[dict]:
        """Read the handoff stream, optionally constrained to one authorized scope."""
        events = []
        for row in self.audit():
            if row["action"] != self.HANDOFF_ACTION:
                continue
            event = row["detail"] or {}
            scope = event.get("authority_scope") or {}
            if farm is not None and (scope.get("farm") or "") != farm:
                continue
            if plot is not None and (scope.get("plot") or "") != plot:
                continue
            if kind is not None and event.get("kind") != kind:
                continue
            events.append(event)
        return events

    # -- inspection -------------------------------------------------------- #
    def job(self, job_id: str) -> dict | None:
        with self._connection(OP_READ) as conn:
            row = conn.execute(
                "SELECT job_id, job_family, scope_farm, scope_plot, scope_resource, subject,"
                " payload_json, idempotency_key, state, attempt_count, max_attempts,"
                " fence, lease_owner, lease_expires_at_utc, outcome_code, outcome_detail,"
                " last_error_kind, schedule_id, occurrence_key, effect_state,"
                " authz_session, mode FROM g02_job WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            return None
        return {"job_id": row[0], "job_family": row[1], "farm": row[2], "plot": row[3],
                "resource": row[4], "subject": row[5], "payload": json.loads(row[6] or "{}"),
                "idempotency_key": row[7], "state": row[8], "attempt_count": row[9],
                "max_attempts": row[10], "fence": row[11], "lease_owner": row[12],
                "lease_expires_at_utc": row[13], "outcome_code": row[14],
                "outcome_detail": row[15], "last_error_kind": row[16],
                "schedule_id": row[17], "occurrence_key": row[18],
                "effect_state": row[19], "authz_session": row[20], "mode": row[21]}

    def jobs(self, *, state: str | None = None) -> list[dict]:
        with self._connection(OP_READ) as conn:
            sql = ("SELECT job_id FROM g02_job")
            params: tuple = ()
            if state is not None:
                sql += " WHERE state=?"
                params = (state,)
            ids = [row[0] for row in conn.execute(sql + " ORDER BY created_at_utc, job_id",
                                                  params)]
        return [self.job(job_id) for job_id in ids]

    def attempts(self, job_id: str) -> list[dict]:
        with self._connection(OP_READ) as conn:
            rows = conn.execute(
                "SELECT attempt_id, job_id, attempt_no, worker_id, fence, started_at_utc,"
                " finished_at_utc, outcome, error_kind, detail FROM g02_attempt"
                " WHERE job_id=? ORDER BY attempt_no", (job_id,)).fetchall()
        return [{"attempt_id": r[0], "job_id": r[1], "attempt_no": r[2], "worker_id": r[3],
                 "fence": r[4], "started_at_utc": r[5], "finished_at_utc": r[6],
                 "outcome": r[7], "error_kind": r[8], "detail": r[9]} for r in rows]

    def audit(self) -> list[dict]:
        with self._connection(OP_READ) as conn:
            rows = conn.execute(
                "SELECT audit_id, at_utc, actor, action, subject, detail_json FROM g02_audit"
                " ORDER BY at_utc, audit_id").fetchall()
        return [{"audit_id": r[0], "at_utc": r[1], "actor": r[2], "action": r[3],
                 "subject": r[4], "detail": json.loads(r[5] or "{}")} for r in rows]

    # -- clock high water --------------------------------------------------- #
    def _clock_high_water(self, conn: sqlite3.Connection) -> str | None:
        row = conn.execute("SELECT environment FROM g02_meta WHERE component=?",
                           (CLOCK_COMPONENT,)).fetchone()
        return row[0] if row else None

    def _set_clock_high_water(self, conn: sqlite3.Connection, stamp: str) -> None:
        conn.execute(
            "INSERT INTO g02_meta (component, schema_version, installed_at_utc, environment)"
            " VALUES (?, 0, ?, ?) ON CONFLICT(component) DO UPDATE SET"
            " installed_at_utc=excluded.installed_at_utc", (CLOCK_COMPONENT, stamp, stamp))

    # -- internals --------------------------------------------------------- #
    @staticmethod
    def _backoff(attempt_count: int) -> float:
        delay = DEFAULT_BACKOFF_S * (2 ** max(0, attempt_count - 1))
        return min(delay, MAX_BACKOFF_S)

    @staticmethod
    def _assert_fence(conn: sqlite3.Connection, claim: dict, *,
                      now: datetime) -> None:
        """Prove the worker may still write: identity AND deadline.

        S01 checked owner/token/fence only. That let a worker whose lease had already
        lapsed finish a job another worker was entitled to re-claim — the fence alone
        forbids a *newer* lease, not an *expired* one. The deadline is checked here, at
        the mutation boundary, against the caller's trusted instant.
        """
        row = conn.execute(
            "SELECT state, lease_owner, lease_token, fence, lease_expires_at_utc"
            " FROM g02_job WHERE job_id=?", (claim["job_id"],)).fetchone()
        if row is None:
            raise StaleWorkerRefused("the job no longer exists")
        if row[0] != "leased" or row[1] != claim["lease_owner"] \
                or row[2] != claim["lease_token"] or int(row[3]) != int(claim["fence"]):
            raise StaleWorkerRefused(
                "the worker no longer holds this job (fenced by a newer lease)")
        deadline = row[4]
        if deadline is None or parse(deadline) <= now:
            raise LeaseExpiredRefused(
                f"the lease expired at {deadline}; a lapsed deadline is not permission "
                "to write, whoever still matches the fence")

    @staticmethod
    def _audit(conn: sqlite3.Connection, *, actor: str, action: str, subject: str | None,
               detail: dict, now: datetime) -> None:
        conn.execute(
            "INSERT INTO g02_audit (audit_id, at_utc, actor, action, subject, detail_json)"
            " VALUES (?,?,?,?,?,?)",
            (f"aud-{secrets.token_hex(10)}", iso(now), actor, action, subject,
             json.dumps(detail, sort_keys=True)))
