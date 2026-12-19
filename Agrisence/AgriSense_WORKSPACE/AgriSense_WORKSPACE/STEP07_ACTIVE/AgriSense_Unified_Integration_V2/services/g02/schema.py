"""The G02 durable scheduler schema.

Versioned and additive. It lives in ``g02_scheduler.sqlite3`` inside the allocation
root, next to — never inside — the F02/F03/G01 stores, so no accepted schema is
altered and backup/restore of those stores is untouched.

What is durable, and why each piece exists:

``g02_meta``        schema version/identity, so an old store is refused rather than
                    silently reinterpreted.
``g02_schedule``    the schedule definition: family, trusted scope, cadence, policy
                    identity and enablement. A scheduler restart re-reads these; it
                    never regenerates them.
``g02_job``         one unit of work with server-owned identity, a durable
                    idempotency key, a state, a lease (owner/token/expiry) and a
                    monotonic fence so a stale worker cannot finish a job it no
                    longer holds.
``g02_attempt``     every execution attempt, including the ones that failed or were
                    interrupted. A restart can therefore tell "never ran" from "ran
                    and the outcome is uncertain".
``g02_worker``      worker identity and health: last heartbeat, last success, last
                    failure, consecutive failures, degraded reason.
``g02_effect_receipt`` the durable record that an effect was produced for an
                    idempotency key. It is the only thing that makes a retry safe:
                    a job whose receipt exists is never re-executed blindly.
``g02_camera_request`` the P6 capture/receipt surface: distinct capture and
                    inference identities, scoped, durable, with an honest consumer
                    state when G03 is not installed.
``g02_audit``       attributable transitions (enqueue, claim, complete, fail,
                    reconcile, revoke) for after-the-fact reconstruction.
"""
from __future__ import annotations

import sqlite3

SCHEMA_VERSION = 3
COMPONENT = "g02_durable_scheduler"

#: The store file, inside the allocation root.
STORE_FILENAME = "g02_scheduler.sqlite3"


class SchemaError(RuntimeError):
    """The durable scheduler store is absent, malformed or of the wrong version."""


_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS g02_meta (
        component        TEXT PRIMARY KEY,
        schema_version   INTEGER NOT NULL,
        installed_at_utc TEXT NOT NULL,
        environment      TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS g02_schedule (
        schedule_id     TEXT PRIMARY KEY,
        job_family      TEXT NOT NULL,
        scope_farm      TEXT,
        scope_plot      TEXT,
        scope_resource  TEXT,
        interval_s      REAL NOT NULL,
        due_at_utc      TEXT NOT NULL,
        mode            TEXT NOT NULL,
        enabled         INTEGER NOT NULL DEFAULT 1,
        policy_id       TEXT,
        policy_version  INTEGER,
        payload_json    TEXT NOT NULL DEFAULT '{}',
        revision        INTEGER NOT NULL DEFAULT 1,
        created_at_utc  TEXT NOT NULL,
        updated_at_utc  TEXT NOT NULL,
        CHECK (interval_s > 0),
        CHECK (mode IN ('monitor', 'automate', 'advisory'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS g02_job (
        job_id            TEXT PRIMARY KEY,
        job_family        TEXT NOT NULL,
        scope_farm        TEXT,
        scope_plot        TEXT,
        scope_resource    TEXT,
        subject           TEXT,
        payload_json      TEXT NOT NULL,
        payload_sha256    TEXT NOT NULL,
        idempotency_key   TEXT NOT NULL UNIQUE,
        state             TEXT NOT NULL,
        attempt_count     INTEGER NOT NULL DEFAULT 0,
        max_attempts      INTEGER NOT NULL DEFAULT 3,
        scheduled_at_utc  TEXT NOT NULL,
        available_at_utc  TEXT NOT NULL,
        lease_owner       TEXT,
        lease_token       TEXT,
        fence             INTEGER NOT NULL DEFAULT 0,
        lease_expires_at_utc TEXT,
        last_error_kind   TEXT,
        last_error_detail TEXT,
        outcome_code      TEXT,
        outcome_detail    TEXT,
        schedule_id       TEXT,
        created_at_utc    TEXT NOT NULL,
        updated_at_utc    TEXT NOT NULL,
        completed_at_utc  TEXT,
        occurrence_key    TEXT,
        effect_state      TEXT NOT NULL DEFAULT 'NO_EFFECT',
        CHECK (state IN ('pending','leased','retry_wait','completed','failed','blocked')),
        CHECK (attempt_count >= 0),
        CHECK (max_attempts >= 1)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS g02_attempt (
        attempt_id      TEXT PRIMARY KEY,
        job_id          TEXT NOT NULL,
        attempt_no      INTEGER NOT NULL,
        worker_id       TEXT NOT NULL,
        fence           INTEGER NOT NULL,
        started_at_utc  TEXT NOT NULL,
        finished_at_utc TEXT,
        outcome         TEXT NOT NULL,
        error_kind      TEXT,
        detail          TEXT,
        UNIQUE (job_id, attempt_no)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS g02_worker (
        worker_id            TEXT PRIMARY KEY,
        first_seen_utc       TEXT NOT NULL,
        last_heartbeat_utc   TEXT,
        state                TEXT NOT NULL DEFAULT 'registered',
        last_cycle_at_utc    TEXT,
        last_success_at_utc  TEXT,
        last_failure_at_utc  TEXT,
        consecutive_failures INTEGER NOT NULL DEFAULT 0,
        cycles               INTEGER NOT NULL DEFAULT 0,
        jobs_completed       INTEGER NOT NULL DEFAULT 0,
        jobs_failed          INTEGER NOT NULL DEFAULT 0,
        degraded_reason      TEXT,
        families             TEXT,
        environment          TEXT
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS g02_effect_receipt (
        idempotency_key TEXT PRIMARY KEY,
        job_id          TEXT NOT NULL,
        job_family      TEXT NOT NULL,
        effect_kind     TEXT NOT NULL,
        recorded_at_utc TEXT NOT NULL,
        detail_json     TEXT NOT NULL DEFAULT '{}'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS g02_camera_request (
        request_id        TEXT PRIMARY KEY,
        job_id            TEXT NOT NULL,
        capture_identity  TEXT NOT NULL,
        inference_identity TEXT,
        scope_farm        TEXT,
        scope_plot        TEXT,
        state             TEXT NOT NULL,
        consumer_state    TEXT NOT NULL,
        requested_at_utc  TEXT NOT NULL,
        detail_json       TEXT NOT NULL DEFAULT '{}'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS g02_audit (
        audit_id    TEXT PRIMARY KEY,
        at_utc      TEXT NOT NULL,
        actor       TEXT NOT NULL,
        action      TEXT NOT NULL,
        subject     TEXT,
        detail_json TEXT NOT NULL DEFAULT '{}'
    )
    """,
)

#: Additive v1 -> v2 migration. A store created by S01 keeps every row; the new
#: columns are added in place and the version row is advanced. There is no rewrite,
#: no table copy and no destructive statement.
_V2_COLUMNS = (
    ("g02_job", "occurrence_key", "TEXT"),
    ("g02_job", "effect_state", "TEXT NOT NULL DEFAULT 'NO_EFFECT'"),
    ("g02_job", "authz_session", "TEXT"),
    ("g02_job", "mode", "TEXT"),
    ("g02_schedule", "catchup_limit", "INTEGER NOT NULL DEFAULT 3"),
    ("g02_schedule", "missed_occurrences", "INTEGER NOT NULL DEFAULT 0"),
    ("g02_schedule", "authz_subject", "TEXT"),
    ("g02_schedule", "authz_session", "TEXT"),
)

#: Additive v2 -> v3 migration (GC-G02-S03-R1). ``claim_seal`` is the digest of the claim
#: identity sealed when the lease was taken: job, attempt, fence, owner, token, subject,
#: session, family, mode and scope. The effect boundary recomputes it from the durable row
#: and refuses on any difference, so a claim cannot be re-labelled with a different
#: identity (or different credentials) after it was granted.
_V3_COLUMNS = (
    ("g02_job", "claim_seal", "TEXT"),
)

_INDEXES = (
    "CREATE INDEX IF NOT EXISTS g02_job_claimable ON g02_job (state, available_at_utc)",
    "CREATE INDEX IF NOT EXISTS g02_job_scope ON g02_job (scope_farm, scope_plot, job_family)",
    "CREATE INDEX IF NOT EXISTS g02_job_schedule ON g02_job (schedule_id)",
    "CREATE INDEX IF NOT EXISTS g02_attempt_job ON g02_attempt (job_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS g02_job_occurrence ON g02_job (occurrence_key)",
)

#: The complete set of tables this component owns.
TABLES = ("g02_meta", "g02_schedule", "g02_job", "g02_attempt", "g02_worker",
          "g02_effect_receipt", "g02_camera_request", "g02_audit")

JOB_STATES = ("pending", "leased", "retry_wait", "completed", "failed", "blocked")


def install(conn: sqlite3.Connection, *, environment: str, installed_at_utc: str) -> int:
    """Create the additive schema and record its version. Idempotent.

    ``CREATE TABLE IF NOT EXISTS`` on every object means an existing store keeps its
    rows: installation on a nonempty database adds the missing tables and never
    rewrites data.
    """
    if not isinstance(environment, str) or not environment:
        raise SchemaError("environment is required")
    existing = _table_names(conn)
    if "g02_meta" in existing:
        row = conn.execute(
            "SELECT schema_version FROM g02_meta WHERE component=?", (COMPONENT,)).fetchone()
        if row is None:
            raise SchemaError("g02_meta exists without this component's version row")
        version = int(row[0])
        if version not in (1, 2, SCHEMA_VERSION):
            raise SchemaError(
                f"durable scheduler store is version {version}, this build requires "
                f"{SCHEMA_VERSION}")
    for statement in _SCHEMA:
        conn.execute(statement)
    for statement in _INDEXES:
        conn.execute(statement)
    _migrate(conn)
    if conn.execute("SELECT 1 FROM g02_meta WHERE component=?",
                    (COMPONENT,)).fetchone() is None:
        conn.execute(
            "INSERT INTO g02_meta (component, schema_version, installed_at_utc, environment) "
            "VALUES (?, ?, ?, ?)",
            (COMPONENT, SCHEMA_VERSION, installed_at_utc, environment))
    conn.execute("UPDATE g02_meta SET schema_version=? WHERE component=?",
                 (SCHEMA_VERSION, COMPONENT))
    conn.commit()
    return SCHEMA_VERSION


def _migrate(conn: sqlite3.Connection) -> None:
    """Add the v2 and v3 columns in place (additive, idempotent)."""
    for table, column, definition in (*_V2_COLUMNS, *_V3_COLUMNS):
        columns = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        if not columns:
            continue                      # table not created yet; CREATE covers it
        if column not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def validate(conn: sqlite3.Connection, *, required: bool = True) -> int:
    """Prove the store is the one this build understands, or raise."""
    names = _table_names(conn)
    missing = [name for name in TABLES if name not in names]
    if missing:
        if not required:
            return 0
        raise SchemaError(
            "durable scheduler schema is not installed; missing " + ", ".join(missing))
    row = conn.execute(
        "SELECT schema_version FROM g02_meta WHERE component=?", (COMPONENT,)).fetchone()
    if row is None:
        raise SchemaError("durable scheduler version row is absent")
    version = int(row[0])
    if version != SCHEMA_VERSION:
        raise SchemaError(
            f"durable scheduler store is version {version}, this build requires "
            f"{SCHEMA_VERSION}")
    return version


def _table_names(conn: sqlite3.Connection) -> set[str]:
    return {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
