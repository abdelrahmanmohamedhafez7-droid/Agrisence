"""G03's durable state: captures, receipts, conflicts, inference jobs and results.

One SQLite file, ``g03.sqlite3``, ``synchronous=FULL``, every write inside ``BEGIN IMMEDIATE``.
The three guarantees this store owns are:

* **one receipt per capture** — the receipt identity policy decides; a retry of the same
  identity returns the same receipt, and any divergence is a ``CAPTURE_CONFLICT`` with an audit
  row naming the field that disagreed;
* **one terminal result per inference job** — the terminal flip and the result insert share a
  transaction, so a second publication is ``ALREADY_PUBLISHED`` rather than an overwrite;
* **recoverable leases** — a job whose lease expired is returned to ``RETRY_PENDING`` by
  ``recover_expired``, and a stale fencing token can never complete a job.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

from services.g03.constants import (
    ALREADY_PUBLISHED,
    CLAIM_NO_LONGER_CURRENT,
    DECLARED_OPERATIONS,
    UNDECLARED_OPERATION,
    ALREADY_TERMINAL,
    ATTEMPTS_EXHAUSTED,
    CAPTURE_CONFLICT,
    CLAIMABLE_STATES,
    CONTRACT_VERSION,
    FENCED_OUT,
    JOB_NOT_CLAIMABLE,
    LEASE_EXPIRED_FENCED_OUT,
    LEASE_HELD,
    OP_G03_STATE_READ,
    OP_G03_STATE_WRITE,
    RECEIPT_IDENTITY_FIELDS,
    RECEIPT_IDENTITY_MISMATCH,
    RECEIPT_IDENTITY_POLICY,
    STATE_CLAIMED,
    STATE_INCONCLUSIVE,
    STATE_PENDING,
    STATE_RETRY,
    STATE_SUCCEEDED,
    STATE_TERMINAL_FAILURE,
    STATE_UNAVAILABLE,
    STATUS_AVAILABLE,
    STATUS_FAILED,
    STATUS_INCONCLUSIVE,
    STATUS_PENDING,
    STATUS_UNAVAILABLE,
    STORED_BYTES_MISSING,
    TERMINAL_STATES,
)
from services.g03.errors import G03Refused, G03Unavailable

DB_NAME = "g03.sqlite3"

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS g03_capture (
  capture_id TEXT PRIMARY KEY,
  request_id TEXT NOT NULL,
  job_id TEXT NOT NULL,
  scope_json TEXT NOT NULL,
  binding_json TEXT NOT NULL,
  binding_digest TEXT NOT NULL,
  request_contract_version TEXT,
  admitted_at_utc TEXT NOT NULL
)""",
    """CREATE TABLE IF NOT EXISTS g03_image (
  capture_id TEXT PRIMARY KEY,
  media_type TEXT NOT NULL,
  byte_length INTEGER NOT NULL,
  bytes_sha256 TEXT NOT NULL,
  object_key TEXT NOT NULL,
  width INTEGER NOT NULL,
  height INTEGER NOT NULL,
  decoder TEXT NOT NULL,
  stored_at_utc TEXT NOT NULL,
  FOREIGN KEY(capture_id) REFERENCES g03_capture(capture_id)
)""",
    """CREATE TABLE IF NOT EXISTS g03_receipt (
  receipt_id TEXT PRIMARY KEY,
  capture_id TEXT NOT NULL UNIQUE,
  identity_json TEXT NOT NULL,
  identity_digest TEXT NOT NULL,
  identity_policy TEXT NOT NULL,
  receipt_at_utc TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'DURABLE_UPLOAD_RECEIPT'
)""",
    """CREATE TABLE IF NOT EXISTS g03_receipt_conflict (
  conflict_id INTEGER PRIMARY KEY AUTOINCREMENT,
  capture_id TEXT NOT NULL,
  mismatch_field TEXT NOT NULL,
  attempted_identity_json TEXT NOT NULL,
  recorded_at_utc TEXT NOT NULL
)""",
    #: F-02. The capture's crop identity and the model that was pinned for it, written once
    #: inside the receipt transaction. Additive: no P6 binding field is stored or read here.
    """CREATE TABLE IF NOT EXISTS g03_capture_crop (
  capture_id TEXT PRIMARY KEY,
  contract TEXT NOT NULL,
  state TEXT NOT NULL,
  crop TEXT,
  crop_session_id TEXT,
  binding_json TEXT NOT NULL,
  binding_digest TEXT NOT NULL,
  resolved_at_utc TEXT NOT NULL,
  FOREIGN KEY(capture_id) REFERENCES g03_capture(capture_id)
)""",
    """CREATE TABLE IF NOT EXISTS g03_inference_job (
  job_id TEXT PRIMARY KEY,
  capture_id TEXT NOT NULL,
  receipt_id TEXT NOT NULL,
  state TEXT NOT NULL,
  attempt INTEGER NOT NULL DEFAULT 0,
  fencing_token INTEGER NOT NULL DEFAULT 0,
  worker_id TEXT,
  lease_id TEXT,
  lease_expires_at_utc TEXT,
  attempts_exhausted INTEGER NOT NULL DEFAULT 0,
  last_reason TEXT,
  created_at_utc TEXT NOT NULL,
  updated_at_utc TEXT NOT NULL
)""",
    """CREATE TABLE IF NOT EXISTS g03_inference_attempt (
  job_id TEXT NOT NULL,
  attempt INTEGER NOT NULL,
  fencing_token INTEGER NOT NULL,
  worker_id TEXT NOT NULL,
  lease_id TEXT NOT NULL,
  started_at_utc TEXT NOT NULL,
  finished_at_utc TEXT,
  outcome TEXT,
  PRIMARY KEY (job_id, attempt)
)""",
    """CREATE TABLE IF NOT EXISTS g03_inference_result (
  job_id TEXT PRIMARY KEY,
  result_digest TEXT NOT NULL,
  execution_class TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  published_at_utc TEXT NOT NULL
)""",
)
WRITE_STATEMENTS = ("INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "REPLACE")


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


def _parse(text: str) -> datetime:
    return datetime.fromisoformat(str(text).replace("Z", "+00:00")).astimezone(timezone.utc)


def result_digest(payload: dict) -> str:
    """The digest of a result payload, computed over the payload minus its own digest."""
    material = {key: value for key, value in payload.items() if key != "result_digest"}
    import rfc8785

    return hashlib.sha256(rfc8785.dumps(material)).hexdigest()


class G03Store:
    """The durable side of G03. One connection per operation, never shared across threads."""

    def __init__(self, root: str, *, environment: str = "broker", observer=None,
                 opener=None, campaign_id: str | None = None):
        self.root = os.path.abspath(str(root))
        self.environment = environment
        self.db_path = os.path.join(self.root, DB_NAME)
        self._observer = observer
        #: GC-G03-S02: the accepted ``ManagedSqliteOpener``. G03 does not open its own
        #: database behind the A6 instrumentation's back; an uninstrumented open here would
        #: be an operation the reconciled population could never see.
        self._opener = opener
        self._campaign_id = campaign_id or f"g03-camera-lifecycle:{os.getpid()}"

    # -- lifecycle --------------------------------------------------------- #
    def install(self) -> str:  # noqa: D401 - see _ensure_columns for the additive part
        os.makedirs(self.root, mode=0o700, exist_ok=True)
        # journal mode is a database property, not a transaction: set it on an autocommit
        # connection before any transaction exists, then create the schema.
        stack, connection = self._open(OP_G03_STATE_WRITE, query_only=False)
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            for statement in SCHEMA:
                connection.execute(statement)
            # additive only: a store created before a column existed is widened, never rebuilt
            columns = {row[1] for row in connection.execute(
                "PRAGMA table_info(g03_inference_job)").fetchall()}
            if "last_reason" not in columns:
                connection.execute("ALTER TABLE g03_inference_job ADD COLUMN last_reason TEXT")
        finally:
            stack.close()
        return self.db_path

    def installed(self) -> bool:
        return os.path.isfile(self.db_path)

    # -- connections ------------------------------------------------------- #
    def _ledger(self):
        """The one opener this store uses: supplied (A6 campaign) or its own instrumented one."""
        if self._opener is not None:
            return self._opener
        from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener

        return ManagedSqliteOpener(campaign_id=self._campaign_id)

    def _open(self, operation: str, *, query_only: bool):
        """Open through the accepted ``ManagedSqliteOpener``; never a bare ``sqlite3.connect``."""
        if operation not in DECLARED_OPERATIONS:
            raise G03Refused(UNDECLARED_OPERATION,
                             f"{operation!r} is not a declared G03 store operation")
        if self._observer is not None:
            self._observer(operation, self.db_path)
        stack = contextlib.ExitStack()
        try:
            connection = stack.enter_context(
                self._ledger().managed_connection(self.db_path, operation_id=operation,
                                                  isolation_level=None,
                                                  commit_on_success=False))
        except BaseException:
            stack.close()
            raise
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA foreign_keys=ON")
        if query_only:
            # a read operation may not become a write because a statement was mis-specified
            connection.execute("PRAGMA query_only=ON")
        return stack, connection

    class _Write:
        def __init__(self, store):
            self.store = store
            self.stack = None
            self.connection = None

        def __enter__(self) -> sqlite3.Connection:
            self.stack, self.connection = self.store._open(OP_G03_STATE_WRITE, query_only=False)
            self.connection.execute("PRAGMA busy_timeout = 5000")
            self.connection.execute("BEGIN IMMEDIATE")
            return self.connection

        def __exit__(self, typ, value, tb):
            connection = self.connection
            try:
                if typ is None:
                    connection.execute("COMMIT")
                else:
                    connection.execute("ROLLBACK")
            finally:
                self.stack.close()
            return False

    class _Read:
        """A read connection that closes through the managed opener's own context."""

        def __init__(self, store):
            self.store = store
            self.stack = None
            self.connection = None

        def __enter__(self):
            return self

        def __exit__(self, typ, value, tb):
            self.close()
            return False

        def _ensure(self):
            if self.connection is None:
                self.stack, self.connection = self.store._open(OP_G03_STATE_READ, query_only=True)
            return self.connection

        def execute(self, *args, **kwargs):
            return self._ensure().execute(*args, **kwargs)

        def close(self) -> None:
            if self.stack is not None:
                try:
                    self.stack.close()
                finally:
                    self.stack = None
                    self.connection = None

    def _write(self) -> "G03Store._Write":
        return G03Store._Write(self)

    def _read(self) -> "G03Store._Read":
        return G03Store._Read(self)

    # -- capture admission record ------------------------------------------ #
    def record_capture(self, admission, *, moment: datetime) -> None:
        with self._write() as connection:
            connection.execute(
                "INSERT INTO g03_capture (capture_id, request_id, job_id, scope_json,"
                " binding_json, binding_digest, request_contract_version, admitted_at_utc)"
                " VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(capture_id) DO NOTHING",
                (admission.capture_id, admission.request_id, admission.job_id,
                 json.dumps(admission.scope, sort_keys=True),
                 json.dumps(admission.binding, sort_keys=True), admission.binding_digest,
                 admission.request_contract_version, _iso(moment)))

    def capture(self, capture_id: str) -> dict | None:
        connection = self._read()
        try:
            row = connection.execute("SELECT * FROM g03_capture WHERE capture_id=?",
                                     (capture_id,)).fetchone()
            if row is None:
                return None
            image = connection.execute("SELECT * FROM g03_image WHERE capture_id=?",
                                       (capture_id,)).fetchone()
            receipt = connection.execute("SELECT * FROM g03_receipt WHERE capture_id=?",
                                         (capture_id,)).fetchone()
            job = connection.execute("SELECT * FROM g03_inference_job WHERE capture_id=?",
                                     (capture_id,)).fetchone()
        finally:
            connection.close()
        return {"capture_id": row["capture_id"], "request_id": row["request_id"],
                "job_id": row["job_id"], "scope": json.loads(row["scope_json"]),
                "binding": json.loads(row["binding_json"]),
                "binding_digest": row["binding_digest"], "admitted_at_utc": row["admitted_at_utc"],
                "image": _row(image) if image else None,
                "receipt": _row(receipt) if receipt else None,
                "inference": _row(job) if job else None}

    # -- durable receipt --------------------------------------------------- #
    def receipt_identity(self, *, admission, evidence, object_key: str) -> dict:
        return {
            "capture_id": admission.capture_id,
            "job_id": admission.job_id,
            "request_id": admission.request_id,
            "scope": admission.scope,
            "media_type": "image/jpeg",
            "byte_length": evidence.byte_length,
            "bytes_sha256": evidence.bytes_sha256,
            "storage_object_key": object_key,
            "binding_digest": admission.binding_digest,
            "contract_version": CONTRACT_VERSION,
            "request_contract_version": admission.request_contract_version,
            "capture_identity": admission.capture_id,
        }

    def commit_receipt(self, *, admission, evidence, object_key: str, moment: datetime,
                       precommit=None, crop_binding=None) -> dict:
        """Commit the image row and the receipt, or return the receipt that already exists.

        A conflict is durable *and* non-destructive: the audit row is committed in its own
        transaction after the receipt transaction rolls back, so the refusal cannot erase the
        evidence that it happened, and the original receipt is never touched.
        """
        identity = self.receipt_identity(admission=admission, evidence=evidence,
                                         object_key=object_key)
        digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        existing = self._existing_receipt(admission.capture_id)
        mismatch = _first_difference(existing["identity"], identity) if existing else None
        if existing is not None and mismatch is None:
            return {"receipt_id": existing["receipt_id"], "idempotent": True,
                    "conflict_recorded": False, "identity": existing["identity"],
                    "receipt_at_utc": existing["receipt_at_utc"], "state": existing["state"]}
        if existing is not None:
            self._record_conflict(admission.capture_id, mismatch, identity, moment)
            raise G03Refused(CAPTURE_CONFLICT,
                             f"the capture already has a receipt; {mismatch!r} disagrees")
        try:
            receipt_id = "rcpt-" + digest[:24]
            with self._write() as connection:
                if precommit is not None:
                    # the final admission revalidation runs INSIDE this transaction
                    precommit(connection)
                raced = connection.execute(
                    "SELECT * FROM g03_receipt WHERE capture_id=?",
                    (admission.capture_id,)).fetchone()
                if raced is not None:
                    recorded = json.loads(raced["identity_json"])
                    field = _first_difference(recorded, identity)
                    if field is None:
                        return {"receipt_id": raced["receipt_id"], "idempotent": True,
                                "conflict_recorded": False, "identity": recorded,
                                "receipt_at_utc": raced["receipt_at_utc"],
                                "state": raced["state"]}
                    raise _Conflict(field)
                connection.execute(
                    "INSERT INTO g03_capture (capture_id, request_id, job_id, scope_json,"
                    " binding_json, binding_digest, request_contract_version, admitted_at_utc)"
                    " VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(capture_id) DO NOTHING",
                    (admission.capture_id, admission.request_id, admission.job_id,
                     json.dumps(admission.scope, sort_keys=True),
                     json.dumps(admission.binding, sort_keys=True), admission.binding_digest,
                     admission.request_contract_version, _iso(moment)))
                connection.execute(
                    "INSERT INTO g03_image (capture_id, media_type, byte_length, bytes_sha256,"
                    " object_key, width, height, decoder, stored_at_utc)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (admission.capture_id, "image/jpeg", evidence.byte_length,
                     evidence.bytes_sha256, object_key, evidence.width, evidence.height,
                     evidence.decoder, _iso(moment)))
                if crop_binding:
                    # The crop identity commits with the receipt, in the same transaction: a
                    # receipt can never exist whose crop was recorded some other time (or not
                    # at all) because a second process died in between.
                    connection.execute(
                        "INSERT INTO g03_capture_crop (capture_id, contract, state, crop,"
                        " crop_session_id, binding_json, binding_digest, resolved_at_utc)"
                        " VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(capture_id) DO NOTHING",
                        (admission.capture_id, crop_binding.get("contract"),
                         crop_binding.get("state"), crop_binding.get("crop"),
                         crop_binding.get("crop_session_id"),
                         json.dumps(crop_binding, sort_keys=True),
                         crop_binding.get("binding_digest"),
                         crop_binding.get("resolved_at_utc") or _iso(moment)))
                connection.execute(
                    "INSERT INTO g03_receipt (receipt_id, capture_id, identity_json,"
                    " identity_digest, identity_policy, receipt_at_utc) VALUES (?,?,?,?,?,?)",
                    (receipt_id, admission.capture_id, json.dumps(identity, sort_keys=True),
                     digest, RECEIPT_IDENTITY_POLICY, _iso(moment)))
        except _Conflict as conflict:
            self._record_conflict(admission.capture_id, str(conflict), identity, moment)
            raise G03Refused(CAPTURE_CONFLICT,
                             f"the capture already has a receipt; {conflict} disagrees") from None
        return {"receipt_id": receipt_id, "idempotent": False, "conflict_recorded": False,
                "identity": identity, "receipt_at_utc": _iso(moment),
                "state": "DURABLE_UPLOAD_RECEIPT"}

    def _existing_receipt(self, capture_id: str) -> dict | None:
        connection = self._read()
        try:
            row = connection.execute("SELECT * FROM g03_receipt WHERE capture_id=?",
                                     (capture_id,)).fetchone()
        finally:
            connection.close()
        if row is None:
            return None
        return {**_row(row), "identity": json.loads(row["identity_json"])}

    def _record_conflict(self, capture_id: str, field: str, identity: dict,
                         moment: datetime) -> None:
        with self._write() as connection:
            connection.execute(
                "INSERT INTO g03_receipt_conflict (capture_id, mismatch_field,"
                " attempted_identity_json, recorded_at_utc) VALUES (?,?,?,?)",
                (capture_id, str(field), json.dumps(identity, sort_keys=True), _iso(moment)))

    def receipt(self, capture_id: str) -> dict | None:
        connection = self._read()
        try:
            row = connection.execute("SELECT * FROM g03_receipt WHERE capture_id=?",
                                     (capture_id,)).fetchone()
        finally:
            connection.close()
        if row is None:
            return None
        return {**_row(row), "identity": json.loads(row["identity_json"])}

    def conflicts(self, capture_id: str | None = None) -> list[dict]:
        connection = self._read()
        try:
            if capture_id is None:
                rows = connection.execute(
                    "SELECT * FROM g03_receipt_conflict ORDER BY conflict_id").fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM g03_receipt_conflict WHERE capture_id=? ORDER BY conflict_id",
                    (capture_id,)).fetchall()
        finally:
            connection.close()
        return [_row(row) for row in rows]

    # -- inference jobs ----------------------------------------------------- #
    def enqueue_inference(self, *, capture_id: str, receipt_id: str, job_id: str,
                          moment: datetime) -> dict:
        with self._write() as connection:
            connection.execute(
                "INSERT INTO g03_inference_job (job_id, capture_id, receipt_id, state,"
                " created_at_utc, updated_at_utc) VALUES (?,?,?,?,?,?)"
                " ON CONFLICT(job_id) DO NOTHING",
                (job_id, capture_id, receipt_id, STATE_PENDING, _iso(moment), _iso(moment)))
            row = connection.execute("SELECT * FROM g03_inference_job WHERE job_id=?",
                                     (job_id,)).fetchone()
        return _row(row)

    def crop_binding(self, capture_id: str) -> dict | None:
        """The crop identity recorded for one capture, or None when it was never recorded."""
        connection = self._read()
        try:
            row = connection.execute(
                "SELECT * FROM g03_capture_crop WHERE capture_id=?", (capture_id,)).fetchone()
        finally:
            connection.close()
        if row is None:
            return None
        return json.loads(row["binding_json"])

    def job(self, job_id: str) -> dict | None:
        connection = self._read()
        try:
            row = connection.execute("SELECT * FROM g03_inference_job WHERE job_id=?",
                                     (job_id,)).fetchone()
        finally:
            connection.close()
        return _row(row) if row else None

    def jobs(self, *, state: str | None = None) -> list[dict]:
        connection = self._read()
        try:
            if state is None:
                rows = connection.execute(
                    "SELECT * FROM g03_inference_job ORDER BY created_at_utc, job_id").fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM g03_inference_job WHERE state=? ORDER BY created_at_utc",
                    (state,)).fetchall()
        finally:
            connection.close()
        return [_row(row) for row in rows]

    def claim(self, job_id: str, *, worker_id: str, lease_s: float, moment: datetime,
              max_attempts: int = 3) -> dict:
        """Take the job's lease: monotonic fencing token, one attempt, one owner."""
        lease_id = f"lease:{job_id}:{worker_id}:{_iso(moment)}"
        exhausted = None
        with self._write() as connection:
            row = connection.execute("SELECT * FROM g03_inference_job WHERE job_id=?",
                                     (job_id,)).fetchone()
            if row is None:
                raise G03Refused(JOB_NOT_CLAIMABLE, f"no inference job {job_id!r}")
            if row["state"] in TERMINAL_STATES:
                raise G03Refused(ALREADY_TERMINAL, f"job is {row['state']}")
            if row["state"] not in CLAIMABLE_STATES:
                if row["state"] == STATE_CLAIMED:
                    expires = row["lease_expires_at_utc"]
                    if expires and _parse(expires) > moment:
                        raise G03Refused(LEASE_HELD,
                                         f"worker {row['worker_id']!r} holds the lease until "
                                         f"{expires}")
                else:
                    raise G03Refused(JOB_NOT_CLAIMABLE, f"job is {row['state']}")
            if int(row["attempt"]) >= int(max_attempts):
                # GC-G03-S02: exhaustion is a DISPOSITION, not a silently stuck job -- and a
                # disposition has to be COMMITTED before the caller is refused. Raising here
                # used to roll the disposition back with the transaction, leaving a job that
                # could never be claimed and never said why. A real lapse-and-exhaust control
                # found it; the flag defers the refusal until the write is durable.
                self._exhaust(connection, job_id=job_id, row=row, moment=moment,
                              max_attempts=int(max_attempts))
                exhausted = (int(row["attempt"]), int(max_attempts))
            else:
                # the claim itself is the else-branch: writing it after an exhaustion would
                # overwrite the disposition with a claim nobody can honour
                attempt = int(row["attempt"]) + 1
                token = int(row["fencing_token"]) + 1
                expires_at = moment + timedelta(seconds=float(lease_s))
                connection.execute(
                    "UPDATE g03_inference_job SET state=?, attempt=?, fencing_token=?,"
                    " worker_id=?, lease_id=?, lease_expires_at_utc=?, updated_at_utc=?,"
                    " last_reason=NULL WHERE job_id=?",
                    (STATE_CLAIMED, attempt, token, worker_id, lease_id, _iso(expires_at),
                     _iso(moment), job_id))
                connection.execute(
                    "INSERT INTO g03_inference_attempt (job_id, attempt, fencing_token,"
                    " worker_id, lease_id, started_at_utc) VALUES (?,?,?,?,?,?)",
                    (job_id, attempt, token, worker_id, lease_id, _iso(moment)))
        if exhausted is not None:
            used, limit = exhausted
            raise G03Refused(ATTEMPTS_EXHAUSTED,
                             f"{used} attempts reached max {limit}; the job is now "
                             f"TERMINAL_FAILURE with reason {ATTEMPTS_EXHAUSTED}")
        return {"job_id": job_id, "attempt": attempt, "fencing_token": token,
                "worker_id": worker_id, "lease_id": lease_id,
                "lease_expires_at_utc": _iso(expires_at)}

    @staticmethod
    def _transactional_moment(moment: datetime, now) -> datetime:
        """The later of the caller's sample and the time observed with the lock held."""
        if now is None:
            return moment
        observed = now()
        return observed if observed > moment else moment

    def _assert_current(self, connection, job_id: str, attempt: dict, moment: datetime,
                        *, allow_retryable: bool = False) -> dict:
        """The whole claim, transactionally: state, attempt, fence, worker, lease, deadline.

        GC-G03-S02. A completion was previously validated by its fencing token and its
        deadline alone. That is enough to stop a *stale token*, not enough to stop a stale
        *claim*: two attempts can share a fence if a recovery re-issues one, and a worker that
        lost its lease can still hold a token nobody re-issued. So every identity the claim
        consists of is compared here -- the row, its attempt number, its fence, its worker,
        its lease id and its own completion deadline -- inside the same transaction that
        publishes or settles. A mismatch is a refusal, never an overwrite.
        """
        row = connection.execute("SELECT * FROM g03_inference_job WHERE job_id=?",
                                 (job_id,)).fetchone()
        if row is None:
            raise G03Refused(JOB_NOT_CLAIMABLE, f"no inference job {job_id!r}")
        if row["state"] in TERMINAL_STATES:
            raise G03Refused(ALREADY_PUBLISHED, f"job is already {row['state']}")
        if not allow_retryable and row["state"] != STATE_CLAIMED:
            raise G03Refused(CLAIM_NO_LONGER_CURRENT,
                             f"job is {row['state']!r}, not a live claim")
        # the fence is the most specific cause: reporting it as anything else would hide a
        # superseded attempt behind a generic "claim is stale"
        if str(row["fencing_token"]) != str(attempt.get("fencing_token")):
            raise G03Refused(FENCED_OUT,
                             f"attempt holds fence {attempt.get('fencing_token')}, job is at "
                             f"{row['fencing_token']}")
        differences = [name for name in ("attempt", "worker_id", "lease_id")
                       if str(row[name]) != str(attempt.get(name))]
        if differences:
            raise G03Refused(CLAIM_NO_LONGER_CURRENT,
                             f"the claim no longer matches the job: {differences} disagree")
        deadline = row["lease_expires_at_utc"]
        if deadline is None or _parse(deadline) < moment:
            raise G03Refused(LEASE_EXPIRED_FENCED_OUT,
                             f"the completion deadline {deadline} has passed at "
                             f"{_iso(moment)}")
        return _row(row)

    def complete(self, job_id: str, *, attempt: dict, state: str, payload: dict | None,
                 moment: datetime, now=None) -> dict:
        """Publish the job's single terminal result, or record an honest unavailability.

        GC-G03-S03 / CP02.1B. ``moment`` is the time the caller *sampled* -- before it waited
        for anything. Waiting is exactly what a caller must not be allowed to hide: a
        publication can queue behind another process's write lock, and a timestamp taken
        before that queue would authorize a completion whose lease expired while it waited.
        So when a clock is supplied the deadline is compared against the time observed INSIDE
        the transaction, after the lock is held, and the later of the two is what gets
        published. A lease that expired during the wait is a refusal, not a formality.
        """
        if state in (STATE_UNAVAILABLE, STATE_RETRY):
            reason = (payload or {}).get("unavailable_reason") or (
                (payload or {}).get("retry_reason"))
            detail = (payload or {}).get("unavailable_detail")
            return self._settle_retryable(job_id, attempt=attempt, state=state,
                                          moment=moment, reason=reason, detail=detail,
                                          now=now)
        if state not in TERMINAL_STATES:
            raise G03Refused(JOB_NOT_CLAIMABLE,
                             f"{state!r} is not a terminal or retryable outcome")
        with self._write() as connection:
            moment = self._transactional_moment(moment, now)
            row = self._assert_current(connection, job_id, attempt, moment)
            published = connection.execute(
                "SELECT job_id FROM g03_inference_result WHERE job_id=?", (job_id,)).fetchone()
            if published is not None:
                raise G03Refused(ALREADY_PUBLISHED, "a result is already published")
            body = dict(payload or {})
            digest = result_digest(body)
            body["result_digest"] = digest
            connection.execute(
                "INSERT INTO g03_inference_result (job_id, result_digest, execution_class,"
                " payload_json, published_at_utc) VALUES (?,?,?,?,?)",
                (job_id, digest, body.get("execution_class", "UNSPECIFIED"),
                 json.dumps(body, sort_keys=True), _iso(moment)))
            connection.execute(
                "UPDATE g03_inference_job SET state=?, updated_at_utc=? WHERE job_id=?",
                (state, _iso(moment), job_id))
            connection.execute(
                "UPDATE g03_inference_attempt SET finished_at_utc=?, outcome=?"
                " WHERE job_id=? AND attempt=?",
                (_iso(moment), state, job_id, attempt["attempt"]))
        return {"job_id": job_id, "state": state, "result_digest": digest,
                "execution_class": body.get("execution_class")}

    def _exhaust(self, connection, *, job_id: str, row, moment: datetime,
                 max_attempts: int) -> None:
        payload = {"failure_code": ATTEMPTS_EXHAUSTED,
                   "failure_detail": f"{row['attempt']} attempts reached max {max_attempts}",
                   "attempts_used": int(row["attempt"]), "max_attempts": max_attempts,
                   "last_worker_id": row["worker_id"],
                   "last_lease_id": row["lease_id"],
                   "execution_class": "NOT_EXECUTED"}
        digest = result_digest(payload)
        connection.execute(
            "UPDATE g03_inference_job SET state=?, worker_id=NULL, lease_id=NULL,"
            " lease_expires_at_utc=NULL, updated_at_utc=?, last_reason=? WHERE job_id=?",
            (STATE_TERMINAL_FAILURE, _iso(moment), ATTEMPTS_EXHAUSTED, job_id))
        # GC-G03-S02: this INSERT was written against a result schema that no longer exists and
        # raised on the first real exhaustion. The control that found it is the control that
        # matters: exhaustion had no disposition, it had a crash.
        connection.execute(
            "INSERT OR REPLACE INTO g03_inference_result (job_id, result_digest,"
            " execution_class, payload_json, published_at_utc) VALUES (?,?,?,?,?)",
            (job_id, digest, "NOT_EXECUTED", json.dumps(payload, sort_keys=True),
             _iso(moment)))
        connection.execute(
            "UPDATE g03_inference_attempt SET finished_at_utc=?, outcome=?"
            " WHERE job_id=? AND attempt=?",
            (_iso(moment), ATTEMPTS_EXHAUSTED, job_id, int(row["attempt"])))

    def _settle_retryable(self, job_id: str, *, attempt: dict, state: str,
                          moment: datetime, reason: str | None = None,
                          detail: str | None = None, now=None) -> dict:
        with self._write() as connection:
            moment = self._transactional_moment(moment, now)
            row = self._assert_current(connection, job_id, attempt, moment,
                                       allow_retryable=True)
            if row["state"] in TERMINAL_STATES:
                raise G03Refused(ALREADY_TERMINAL, f"job is already {row['state']}")
            connection.execute(
                "UPDATE g03_inference_job SET state=?, worker_id=NULL, lease_id=NULL,"
                " lease_expires_at_utc=NULL, updated_at_utc=?, last_reason=? WHERE job_id=?",
                (state, _iso(moment),
                 f"{reason}: {detail}" if reason and detail else reason, job_id))
            connection.execute(
                "UPDATE g03_inference_attempt SET finished_at_utc=?, outcome=?"
                " WHERE job_id=? AND attempt=?",
                (_iso(moment), state, job_id, attempt["attempt"]))
        return {"job_id": job_id, "state": state, "result_digest": None,
                "execution_class": None, "reason": reason}

    def recover_expired(self, *, moment: datetime) -> list[dict]:
        """Return every expired live lease to RETRY_PENDING. Never fabricates an outcome.

        GC-G03-S02. The candidate list is a SNAPSHOT, and a snapshot goes stale: between the
        read and the update another process may have recovered the job and re-claimed it. The
        update is therefore conditioned on the exact claim the snapshot observed -- state,
        attempt number, fencing token and the deadline itself -- and closes the attempt only
        when it actually changed the row. A stale recovery can now only do nothing, which is
        the only safe thing a stale recovery may do.
        """
        recovered = []
        connection = self._read()
        try:
            rows = connection.execute(
                "SELECT job_id, lease_expires_at_utc, attempt, fencing_token"
                " FROM g03_inference_job WHERE state=?", (STATE_CLAIMED,)).fetchall()
        finally:
            connection.close()
        for row in rows:
            expires = row["lease_expires_at_utc"]
            if expires and _parse(expires) > moment:
                continue
            with self._write() as connection:
                changed = connection.execute(
                    "UPDATE g03_inference_job SET state=?, worker_id=NULL, lease_id=NULL,"
                    " lease_expires_at_utc=NULL, updated_at_utc=?"
                    " WHERE job_id=? AND state=? AND attempt=? AND fencing_token=?"
                    " AND lease_expires_at_utc IS NOT NULL AND lease_expires_at_utc <= ?",
                    (STATE_RETRY, _iso(moment), row["job_id"], STATE_CLAIMED,
                     int(row["attempt"]), int(row["fencing_token"]), _iso(moment))).rowcount
                if changed != 1:
                    continue          # the snapshot was stale: somebody else owns the claim
                connection.execute(
                    "UPDATE g03_inference_attempt SET finished_at_utc=?, outcome=?"
                    " WHERE job_id=? AND attempt=?",
                    (_iso(moment), STATE_RETRY, row["job_id"], row["attempt"]))
            recovered.append({"job_id": row["job_id"], "state": STATE_RETRY})
        return recovered

    # -- recovery of a receipt that never got its job ----------------------- #
    def receipts_without_jobs(self) -> list[dict]:
        """Durable receipts that have no inference job: the crash-between-two-commits case."""
        connection = self._read()
        try:
            rows = connection.execute(
                "SELECT r.receipt_id, r.capture_id, r.identity_json FROM g03_receipt r"
                " LEFT JOIN g03_inference_job j ON j.receipt_id = r.receipt_id"
                " WHERE j.job_id IS NULL ORDER BY r.receipt_at_utc, r.receipt_id").fetchall()
        finally:
            connection.close()
        return [{"receipt_id": row["receipt_id"], "capture_id": row["capture_id"],
                 "identity": json.loads(row["identity_json"])} for row in rows]

    def jobs_without_captures(self) -> list[dict]:
        """Inference jobs whose capture row is gone: the reverse inconsistency."""
        connection = self._read()
        try:
            rows = connection.execute(
                "SELECT j.job_id FROM g03_inference_job j"
                " LEFT JOIN g03_capture c ON c.capture_id = j.capture_id"
                " WHERE c.capture_id IS NULL").fetchall()
        finally:
            connection.close()
        return [row["job_id"] for row in rows]

    def orphan_attempts(self) -> list[dict]:
        """Attempts that never reached a disposition: reported, never silently completed."""
        connection = self._read()
        try:
            rows = connection.execute(
                "SELECT a.job_id, a.attempt, a.fencing_token, a.worker_id, a.lease_id,"
                " a.started_at_utc, j.state AS job_state FROM g03_inference_attempt a"
                " JOIN g03_inference_job j ON j.job_id = a.job_id"
                " WHERE a.finished_at_utc IS NULL ORDER BY a.started_at_utc").fetchall()
        finally:
            connection.close()
        return [_row(row) for row in rows]

    def result(self, job_id: str) -> dict | None:
        connection = self._read()
        try:
            row = connection.execute("SELECT * FROM g03_inference_result WHERE job_id=?",
                                     (job_id,)).fetchone()
        finally:
            connection.close()
        if row is None:
            return None
        return {**_row(row), "payload": json.loads(row["payload_json"])}

    # -- history ------------------------------------------------------------ #
    def capture_history(self, *, farm: str, plot: str | None = None,
                        limit: int = 25) -> list[dict]:
        """The durable capture record for one scope, newest first — one read, no invention.

        Every row is what G03 itself wrote: the admission, the receipt's digest, the crop the
        capture was bound to and the job's own state. A capture with no crop row reports
        ``UNBOUND``; a capture whose job has not settled reports the job state verbatim.
        """
        connection = self._read()
        try:
            rows = connection.execute(
                "SELECT c.capture_id, c.request_id, c.admitted_at_utc, c.scope_json,"
                " r.receipt_id, r.identity_json, j.job_id, j.state, j.last_reason,"
                " k.binding_json, res.payload_json"
                " FROM g03_capture c"
                " LEFT JOIN g03_receipt r ON r.capture_id = c.capture_id"
                " LEFT JOIN g03_inference_job j ON j.capture_id = c.capture_id"
                " LEFT JOIN g03_capture_crop k ON k.capture_id = c.capture_id"
                " LEFT JOIN g03_inference_result res ON res.job_id = j.job_id"
                " ORDER BY c.admitted_at_utc DESC, c.capture_id DESC LIMIT ?",
                (int(max(1, min(int(limit), 200))) * 8,)).fetchall()
        finally:
            connection.close()
        wanted_plot = None if plot in (None, "") else str(plot).strip().lower()
        out = []
        for row in rows:
            try:
                scope = json.loads(row["scope_json"] or "{}")
            except ValueError:
                continue
            if str(scope.get("farm") or "").strip().lower() != str(farm).strip().lower():
                continue
            if wanted_plot is not None and str(scope.get("plot") or "").strip().lower()                     != wanted_plot:
                continue
            binding = json.loads(row["binding_json"]) if row["binding_json"] else None
            payload = json.loads(row["payload_json"]) if row["payload_json"] else {}
            prediction = (payload or {}).get("prediction") or {}
            identity = json.loads(row["identity_json"]) if row["identity_json"] else {}
            out.append({
                "capture_id": row["capture_id"], "request_id": row["request_id"],
                "admitted_at_utc": row["admitted_at_utc"], "scope": scope,
                "receipt_id": row["receipt_id"],
                "bytes_sha256": identity.get("bytes_sha256"),
                "byte_length": identity.get("byte_length"),
                "job_id": row["job_id"], "job_state": row["state"],
                "reason": row["last_reason"],
                "crop_binding": {"state": (binding or {}).get("state", "UNBOUND"),
                                 "crop": (binding or {}).get("crop"),
                                 "model_version": ((binding or {}).get("model") or {}).get(
                                     "version"),
                                 "confidence_unit": ((binding or {}).get("model") or {}).get(
                                     "confidence_unit")},
                "label": prediction.get("label"),
                "confidence": prediction.get("confidence"),
                "confidence_unit": prediction.get("confidence_unit"),
            })
            if len(out) >= int(limit):
                break
        return out

    # -- reporting ---------------------------------------------------------- #
    def status(self, capture_id: str) -> dict:
        """The status DTO: an explicit state, never a collapsed "done"."""
        capture = self.capture(capture_id)
        if capture is None:
            return {"capture_id": capture_id, "state": STATUS_PENDING,
                    "reason": "NO_ADMITTED_CAPTURE", "label": None, "confidence": None}
        job = capture["inference"]
        if job is None:
            return {"capture_id": capture_id, "state": STATUS_PENDING,
                    "reason": "INFERENCE_JOB_NOT_REGISTERED", "label": None,
                    "confidence": None, "receipt_id": (capture["receipt"] or {}).get(
                        "receipt_id")}
        result = self.result(job["job_id"])
        binding = self.crop_binding(capture_id)
        base = {"capture_id": capture_id, "job_id": job["job_id"],
                "receipt_id": job["receipt_id"], "inference_state": job["state"],
                "attempt": job["attempt"],
                # A reader must be able to tell a tomato result from a cucumber one without
                # trusting the page. Legacy captures report "UNBOUND" -- never a crop.
                "crop_binding": {"state": (binding or {}).get("state", "UNBOUND"),
                                 "crop": (binding or {}).get("crop"),
                                 "crop_session_id": (binding or {}).get("crop_session_id"),
                                 "contract": (binding or {}).get("contract"),
                                 "model_version": (binding or {}).get("model", {}).get("version")
                                 if binding else None,
                                 "weights_sha256": (binding or {}).get("model", {}).get(
                                     "weights_sha256") if binding else None}}
        if job["state"] == STATE_SUCCEEDED and result is not None:
            prediction = result["payload"].get("prediction") or {}
            return {**base, "state": STATUS_AVAILABLE, "label": prediction.get("label"),
                    "confidence": prediction.get("confidence"),
                    "execution_class": result["execution_class"],
                    "result_digest": result["result_digest"], "diagnosis_confirmed": False}
        if job["state"] == STATE_INCONCLUSIVE and result is not None:
            return {**base, "state": STATUS_INCONCLUSIVE, "label": None, "confidence": 0.0,
                    "execution_class": result["execution_class"],
                    "result_digest": result["result_digest"], "diagnosis_confirmed": False}
        if job["state"] == STATE_UNAVAILABLE:
            # GC-G03-S02: the reason the model could not run was computed and then dropped, so
            # an unavailable result reported a generic code. It is now durable on the job.
            return {**base, "state": STATUS_UNAVAILABLE, "label": None, "confidence": None,
                    "reason": (result or {}).get("payload", {}).get("unavailable_reason")
                    or job.get("last_reason") or "MODEL_OR_DEPENDENCY_UNAVAILABLE"}
        if job["state"] == STATE_TERMINAL_FAILURE:
            return {**base, "state": STATUS_FAILED, "label": None, "confidence": None,
                    "reason": (result or {}).get("payload", {}).get("failure_code")
                    or job.get("last_reason") or "TERMINAL_FAILURE"}
        return {**base, "state": STATUS_PENDING, "label": None, "confidence": None}

    def reconcile(self, *, byte_store, moment: datetime) -> dict:
        """Compare what the store says with what exists: no row is trusted on its own."""
        present = set(byte_store.scan())
        connection = self._read()
        try:
            images = connection.execute(
                "SELECT capture_id, object_key, bytes_sha256 FROM g03_image").fetchall()
        finally:
            connection.close()
        missing, corrupt = [], []
        recorded = set()
        for row in images:
            recorded.add(row["object_key"])
            try:
                data = byte_store.read(row["object_key"])
            except G03Refused:
                missing.append({"capture_id": row["capture_id"],
                                "object_key": row["object_key"]})
                continue
            if hashlib.sha256(data).hexdigest() != row["bytes_sha256"]:
                corrupt.append({"capture_id": row["capture_id"],
                                "object_key": row["object_key"]})
        recovered = self.recover_expired(moment=moment)
        return {"objects_present": len(present), "rows_with_objects": len(recorded),
                "orphan_objects": sorted(present - recorded),
                "missing_objects": missing, "corrupt_objects": corrupt,
                "conflicts": self.conflicts(), "orphan_attempts": self.orphan_attempts(),
                "receipts_without_jobs": [r["receipt_id"]
                                          for r in self.receipts_without_jobs()],
                "recovered_jobs": recovered,
                "receipts": self._count("g03_receipt"),
                "jobs": {state: self._count("g03_inference_job", state)
                         for state in ("PENDING", "CLAIMED_OR_RUNNING", "RETRY_PENDING",
                                       "SUCCEEDED", "INCONCLUSIVE", "UNAVAILABLE_OR_DEGRADED",
                                       "TERMINAL_FAILURE")},
                "results": self._count("g03_inference_result")}

    def _count(self, table: str, state: str | None = None) -> int:
        connection = self._read()
        try:
            if state is None:
                return int(connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
            return int(connection.execute(
                f"SELECT count(*) FROM {table} WHERE state=?", (state,)).fetchone()[0])
        finally:
            connection.close()


class _Conflict(Exception):
    """Internal: a receipt identity divergence detected inside the write transaction."""


def _row(row: sqlite3.Row) -> dict:
    return {key: row[key] for key in row.keys()}


def _first_difference(recorded: dict, attempted: dict) -> str | None:
    for name in RECEIPT_IDENTITY_FIELDS:
        if recorded.get(name) != attempted.get(name):
            return name
    return None


def require_identity_fields(identity: dict) -> None:
    missing = [name for name in RECEIPT_IDENTITY_FIELDS if name not in identity]
    if missing:
        raise G03Refused(RECEIPT_IDENTITY_MISMATCH,
                         f"the receipt identity is missing {sorted(missing)}")


def verify_stored(receipt: dict, *, byte_store) -> bytes:
    """Re-read the durable bytes: a receipt row alone is not durability."""
    key = receipt["identity"]["storage_object_key"]
    data = byte_store.read(key)
    if hashlib.sha256(data).hexdigest() != receipt["identity"]["bytes_sha256"]:
        raise G03Refused("STORED_BYTES_CORRUPT", f"the object at {key!r} is not the receipt's bytes")
    if len(data) != receipt["identity"]["byte_length"]:
        raise G03Refused(STORED_BYTES_MISSING,
                         "the object length disagrees with the receipt")
    return data


__all__ = ["DB_NAME", "G03Store", "require_identity_fields", "result_digest",
           "verify_stored"]
