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

#: Operations the scheduler may open. Every one of them is instrumented.
OPERATIONS = (OP_INSTALL, OP_SCHEDULE, OP_ENQUEUE, OP_CLAIM, OP_COMPLETE,
              OP_HEARTBEAT, OP_RECONCILE, OP_CAMERA, OP_READ)

DEFAULT_MAX_ATTEMPTS = 3
DEFAULT_BACKOFF_S = 2.0
MAX_BACKOFF_S = 900.0
MAX_LEASE_S = 900.0


class SchedulerError(RuntimeError):
    """A scheduler request was refused."""


class JobConflict(SchedulerError):
    """An idempotency key was reused for a different job identity."""


class StaleWorkerRefused(SchedulerError):
    """The worker no longer holds this job: its lease expired or was fenced."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise SchedulerError("scheduler instants must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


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

    def __init__(self, root, *, environment: str, opener=None, campaign_id: str | None = None):
        self.root = os.path.abspath(str(root))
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
                        now: datetime | None = None) -> int:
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
                conn.execute(
                    "INSERT INTO g02_schedule (schedule_id, job_family, scope_farm, scope_plot,"
                    " scope_resource, interval_s, due_at_utc, mode, enabled, policy_id,"
                    " policy_version, payload_json, revision, created_at_utc, updated_at_utc)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)"
                    " ON CONFLICT(schedule_id) DO UPDATE SET job_family=excluded.job_family,"
                    "  scope_farm=excluded.scope_farm, scope_plot=excluded.scope_plot,"
                    "  scope_resource=excluded.scope_resource, interval_s=excluded.interval_s,"
                    "  due_at_utc=excluded.due_at_utc, mode=excluded.mode,"
                    "  enabled=excluded.enabled, policy_id=excluded.policy_id,"
                    "  policy_version=excluded.policy_version, payload_json=excluded.payload_json,"
                    "  revision=g02_schedule.revision+1, updated_at_utc=excluded.updated_at_utc",
                    (schedule_id, job_family, farm, plot, resource, float(interval_s),
                     iso(due_at_utc), mode, 1 if enabled else 0, policy_id, policy_version,
                     json.dumps(payload or {}, sort_keys=True), iso(moment), iso(moment)))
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
                " revision FROM g02_schedule ORDER BY schedule_id").fetchall()
        return [self._schedule_row(row) for row in rows]

    @staticmethod
    def _schedule_row(row) -> dict:
        return {
            "schedule_id": row[0], "job_family": row[1], "farm": row[2], "plot": row[3],
            "resource": row[4], "interval_s": row[5], "due_at_utc": row[6], "mode": row[7],
            "policy_id": row[8], "policy_version": row[9],
            "payload": json.loads(row[10] or "{}"), "revision": row[11],
        }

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
                    " scope_resource, subject, payload_json, payload_sha256, idempotency_key,"
                    " state, attempt_count, max_attempts, scheduled_at_utc, available_at_utc,"
                    " fence, schedule_id, created_at_utc, updated_at_utc)"
                    " VALUES (?,?,?,?,?,?,?,?,?, 'pending', 0, ?, ?, ?, 0, ?, ?, ?)",
                    (job_id, job_family, farm, plot, resource, subject,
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
                       " fence FROM g02_job WHERE state IN ('pending','retry_wait')"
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
                 detail: dict | None = None, now: datetime | None = None) -> dict:
        """Record the effect receipt and the terminal state in ONE transaction.

        Either both are durable or neither is. That is what makes "terminated after the
        effect but before acknowledgement" recoverable rather than ambiguous: the
        receipt is the evidence, and reconciliation completes the job from it.
        """
        moment = now or utc_now()
        with self._connection(OP_COMPLETE) as conn:
            try:
                self._begin(conn)
                self._assert_fence(conn, claim)
                conn.execute(
                    "INSERT INTO g02_effect_receipt (idempotency_key, job_id, job_family,"
                    " effect_kind, recorded_at_utc, detail_json) VALUES (?,?,?,?,?,?)"
                    " ON CONFLICT(idempotency_key) DO NOTHING",
                    (claim["idempotency_key"], claim["job_id"], claim["job_family"],
                     effect_kind, iso(moment), json.dumps(detail or {}, sort_keys=True)))
                conn.execute(
                    "UPDATE g02_job SET state='completed', outcome_code=?, outcome_detail=?,"
                    " completed_at_utc=?, lease_owner=NULL, lease_token=NULL,"
                    " lease_expires_at_utc=NULL, updated_at_utc=?"
                    " WHERE job_id=? AND state='leased' AND fence=?",
                    (outcome_code, json.dumps(detail or {}, sort_keys=True), iso(moment),
                     iso(moment), claim["job_id"], claim["fence"]))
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

    def fail(self, claim: dict, *, error_kind: str, detail: str, retryable: bool = True,
             now: datetime | None = None) -> dict:
        """Record a truthful failure: retry with backoff, or a visible terminal state."""
        moment = now or utc_now()
        with self._connection(OP_COMPLETE) as conn:
            try:
                self._begin(conn)
                self._assert_fence(conn, claim)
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
                self._assert_fence(conn, claim)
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
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return {"job_id": claim["job_id"], "state": "blocked", "code": code}

    # -- reconciliation ----------------------------------------------------- #
    def reconcile_expired(self, *, now: datetime | None = None) -> dict:
        """Recover jobs whose worker died holding a lease.

        Two outcomes, and the distinction is the whole point:

        * a receipt exists ⇒ the effect is durable, so the job is *completed* from the
          evidence: ``RECONCILED_AFTER_EFFECT``. Nothing is executed again.
        * no receipt ⇒ the effect is unknown, so the job returns to ``retry_wait`` with
          its attempt consumed and its fence bumped (or ``failed`` if attempts are
          exhausted). Execution is safe to repeat only because the handler's effect is
          idempotent, which each family declares.
        """
        moment = now or utc_now()
        stamp = iso(moment)
        recovered = []
        with self._connection(OP_RECONCILE) as conn:
            try:
                self._begin(conn)
                rows = conn.execute(
                    "SELECT job_id, lease_owner, fence, idempotency_key, attempt_count,"
                    " max_attempts, job_family FROM g02_job WHERE state='leased'"
                    " AND lease_expires_at_utc IS NOT NULL AND lease_expires_at_utc<=?",
                    (stamp,)).fetchall()
                for job_id, owner, fence, key, attempt_count, max_attempts, family in rows:
                    receipt = conn.execute(
                        "SELECT effect_kind FROM g02_effect_receipt WHERE idempotency_key=?",
                        (key,)).fetchone()
                    if receipt is not None:
                        conn.execute(
                            "UPDATE g02_job SET state='completed',"
                            " outcome_code='RECONCILED_AFTER_EFFECT', outcome_detail=?,"
                            " completed_at_utc=?, lease_owner=NULL, lease_token=NULL,"
                            " lease_expires_at_utc=NULL, updated_at_utc=?"
                            " WHERE job_id=? AND fence=?",
                            (f"effect {receipt[0]} was durable before the lease expired",
                             stamp, stamp, job_id, fence))
                        conn.execute(
                            "UPDATE g02_attempt SET finished_at_utc=?,"
                            " outcome='reconciled_after_effect'"
                            " WHERE job_id=? AND outcome='executing'",
                            (stamp, job_id))
                        recovered.append({"job_id": job_id, "state": "completed",
                                          "code": "RECONCILED_AFTER_EFFECT"})
                    elif attempt_count >= max_attempts:
                        conn.execute(
                            "UPDATE g02_job SET state='failed',"
                            " outcome_code='LEASE_EXPIRED_ATTEMPTS_EXHAUSTED',"
                            " last_error_kind='LeaseExpired', lease_owner=NULL,"
                            " lease_token=NULL, lease_expires_at_utc=NULL, updated_at_utc=?"
                            " WHERE job_id=? AND fence=?", (stamp, job_id, fence))
                        conn.execute(
                            "UPDATE g02_attempt SET finished_at_utc=?, outcome='interrupted',"
                            " error_kind='LeaseExpired' WHERE job_id=? AND outcome='executing'",
                            (stamp, job_id))
                        recovered.append({"job_id": job_id, "state": "failed",
                                          "code": "LEASE_EXPIRED_ATTEMPTS_EXHAUSTED"})
                    else:
                        conn.execute(
                            "UPDATE g02_job SET state='retry_wait',"
                            " last_error_kind='LeaseExpired',"
                            " last_error_detail='worker did not finish before the lease expired',"
                            " available_at_utc=?, lease_owner=NULL, lease_token=NULL,"
                            " lease_expires_at_utc=NULL, updated_at_utc=?"
                            " WHERE job_id=? AND fence=?",
                            (stamp, stamp, job_id, fence))
                        conn.execute(
                            "UPDATE g02_attempt SET finished_at_utc=?, outcome='interrupted',"
                            " error_kind='LeaseExpired' WHERE job_id=? AND outcome='executing'",
                            (stamp, job_id))
                        recovered.append({"job_id": job_id, "state": "retry_wait",
                                          "code": "LEASE_EXPIRED_NO_EFFECT"})
                    self._audit(conn, actor="reconciler", action="reconcile", subject=job_id,
                                detail={"family": family, "owner": owner, "fence": fence},
                                now=moment)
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
                  now: datetime | None = None) -> None:
        moment = now or utc_now()
        with self._connection(OP_HEARTBEAT) as conn:
            try:
                self._begin(conn)
                conn.execute(
                    "UPDATE g02_worker SET last_heartbeat_utc=?,"
                    " last_cycle_at_utc=CASE WHEN ? THEN ? ELSE last_cycle_at_utc END,"
                    " cycles=cycles+CASE WHEN ? THEN 1 ELSE 0 END,"
                    " state=COALESCE(?, state), degraded_reason=?,"
                    " environment=COALESCE(environment, ?) WHERE worker_id=?",
                    (iso(moment), 1 if cycle else 0, iso(moment), 1 if cycle else 0,
                     state, degraded_reason, self.environment, worker_id))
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
                              now: datetime | None = None) -> dict:
        """Record a scoped capture request with distinct capture/inference identities."""
        moment = now or utc_now()
        request_id = request_id or f"cam-{secrets.token_hex(10)}"
        with self._connection(OP_CAMERA) as conn:
            try:
                self._begin(conn)
                conn.execute(
                    "INSERT INTO g02_camera_request (request_id, job_id, capture_identity,"
                    " inference_identity, scope_farm, scope_plot, state, consumer_state,"
                    " requested_at_utc, detail_json) VALUES (?,?,?,?,?,?,?,?,?,?)"
                    " ON CONFLICT(request_id) DO NOTHING",
                    (request_id, job_id, capture_identity, inference_identity, farm, plot,
                     state, consumer_state, iso(moment),
                     json.dumps(detail or {}, sort_keys=True)))
                conn.commit()
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        return {"request_id": request_id, "state": state, "consumer_state": consumer_state}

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

    # -- inspection -------------------------------------------------------- #
    def job(self, job_id: str) -> dict | None:
        with self._connection(OP_READ) as conn:
            row = conn.execute(
                "SELECT job_id, job_family, scope_farm, scope_plot, scope_resource, subject,"
                " payload_json, idempotency_key, state, attempt_count, max_attempts,"
                " fence, lease_owner, lease_expires_at_utc, outcome_code, outcome_detail,"
                " last_error_kind, schedule_id FROM g02_job WHERE job_id=?",
                (job_id,)).fetchone()
        if row is None:
            return None
        return {"job_id": row[0], "job_family": row[1], "farm": row[2], "plot": row[3],
                "resource": row[4], "subject": row[5], "payload": json.loads(row[6] or "{}"),
                "idempotency_key": row[7], "state": row[8], "attempt_count": row[9],
                "max_attempts": row[10], "fence": row[11], "lease_owner": row[12],
                "lease_expires_at_utc": row[13], "outcome_code": row[14],
                "outcome_detail": row[15], "last_error_kind": row[16],
                "schedule_id": row[17]}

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

    # -- internals --------------------------------------------------------- #
    @staticmethod
    def _backoff(attempt_count: int) -> float:
        delay = DEFAULT_BACKOFF_S * (2 ** max(0, attempt_count - 1))
        return min(delay, MAX_BACKOFF_S)

    @staticmethod
    def _assert_fence(conn: sqlite3.Connection, claim: dict) -> None:
        row = conn.execute(
            "SELECT state, lease_owner, lease_token, fence FROM g02_job WHERE job_id=?",
            (claim["job_id"],)).fetchone()
        if row is None:
            raise StaleWorkerRefused("the job no longer exists")
        if row[0] != "leased" or row[1] != claim["lease_owner"] \
                or row[2] != claim["lease_token"] or int(row[3]) != int(claim["fence"]):
            raise StaleWorkerRefused(
                "the worker no longer holds this job (fenced by a newer lease)")

    @staticmethod
    def _audit(conn: sqlite3.Connection, *, actor: str, action: str, subject: str | None,
               detail: dict, now: datetime) -> None:
        conn.execute(
            "INSERT INTO g02_audit (audit_id, at_utc, actor, action, subject, detail_json)"
            " VALUES (?,?,?,?,?,?)",
            (f"aud-{secrets.token_hex(10)}", iso(now), actor, action, subject,
             json.dumps(detail, sort_keys=True)))
