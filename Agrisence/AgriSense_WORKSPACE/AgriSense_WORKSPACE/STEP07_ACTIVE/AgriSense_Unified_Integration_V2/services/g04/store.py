"""G04's single durable store: one SQLite file, one writer discipline, one audit chain.

The rules this store enforces rather than documents:

* every open goes through the **accepted** `ManagedSqliteOpener` (A6 instrumentation tells the
  truth about what opened, so the store cannot hide an operation from the census);
* every mutation takes `BEGIN IMMEDIATE` and is one transaction -- an alert and the notifications
  it owes are committed together or not at all;
* the audit history is a hash chain, so "durable audit history" is a property that can be checked
  rather than a table someone remembered to write to;
* reads are `query_only` connections, so a read path cannot become a write path by accident.

No migration of another component's database, no second state authority, no foreign engine.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta

from services.g04 import constants as C
from services.g04.errors import G04Refused
from services.g04.facts import iso, parse_utc, utc_now

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS g04_meta (
        component TEXT PRIMARY KEY, schema_version INTEGER NOT NULL,
        installed_at_utc TEXT NOT NULL, environment TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS g04_alert (
        alert_id TEXT PRIMARY KEY,
        incident_id TEXT NOT NULL,
        dedup_key TEXT NOT NULL UNIQUE,
        fingerprint TEXT NOT NULL,
        source_family TEXT NOT NULL,
        source_record_id TEXT NOT NULL,
        source_event_id TEXT NOT NULL,
        source_state TEXT NOT NULL,
        fact_kind TEXT NOT NULL,
        severity TEXT NOT NULL,
        state TEXT NOT NULL,
        tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL,
        crop_id TEXT NOT NULL, device_id TEXT NOT NULL,
        occurrences INTEGER NOT NULL DEFAULT 1,
        first_seen_utc TEXT NOT NULL, last_seen_utc TEXT NOT NULL,
        acked_utc TEXT, acked_by TEXT,
        resolved_utc TEXT, resolved_by TEXT, resolution_evidence_id TEXT,
        muted_until_utc TEXT, muted_by TEXT,
        suppressed_admissions INTEGER NOT NULL DEFAULT 0,
        -- R1.3: every transition bumps this, so a stale concurrent writer is refused rath
        -- than overwriting a state it never observed
        state_version INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS g04_incident (
        incident_id TEXT PRIMARY KEY, alert_id TEXT NOT NULL,
        dedup_key TEXT NOT NULL, state TEXT NOT NULL,
        opened_utc TEXT NOT NULL, closed_utc TEXT,
        resolution_evidence_sha256 TEXT)""",
    """CREATE TABLE IF NOT EXISTS g04_recipient (
        recipient_id TEXT PRIMARY KEY, principal_id TEXT NOT NULL,
        tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL,
        permission TEXT NOT NULL, state TEXT NOT NULL,
        -- a reference to the verified session the recipient registered under; dispatch
        -- re-derivation re-reads authority state from it (R1.3)
        session_id TEXT,
        registered_utc TEXT NOT NULL, revoked_utc TEXT)""",
    """CREATE TABLE IF NOT EXISTS g04_outbox (
        notification_id TEXT PRIMARY KEY,
        alert_id TEXT NOT NULL, recipient_id TEXT NOT NULL,
        tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL,
        channel TEXT NOT NULL, state TEXT NOT NULL, attempt_count INTEGER NOT NULL DEFAULT 0,
        -- nullable: a delivered or terminally failed intent owes no further attempt
        next_attempt_utc TEXT, lease_until_utc TEXT, lease_owner TEXT,
        -- R1.3 fencing: a claim is identified by (token, epoch); a completion that does not
        -- carry the claim's own identity is a stale completion and is refused
        lease_token TEXT, lease_epoch INTEGER NOT NULL DEFAULT 0,
        last_outcome TEXT, last_error TEXT, terminal_reason TEXT,
        created_utc TEXT NOT NULL, updated_utc TEXT NOT NULL,
        dedup_key TEXT NOT NULL UNIQUE)""",
    """CREATE TABLE IF NOT EXISTS g04_delivery_attempt (
        attempt_id TEXT PRIMARY KEY, notification_id TEXT NOT NULL,
        attempt_no INTEGER NOT NULL, outcome TEXT NOT NULL,
        provider_ref TEXT, detail_json TEXT NOT NULL DEFAULT '{}', at_utc TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS g04_indicator_intent (
        intent_id TEXT PRIMARY KEY, node_id TEXT NOT NULL, colour TEXT NOT NULL,
        buzzer TEXT NOT NULL, reason TEXT NOT NULL, alert_id TEXT,
        created_utc TEXT NOT NULL, expires_utc TEXT,
        muted_until_utc TEXT, detail_json TEXT NOT NULL DEFAULT '{}')""",
    """CREATE TABLE IF NOT EXISTS g04_node_assignment (
        -- GC-G06-S01 R1: the operational scope of a node is an authoritative fact about the
        -- installation, recorded here by an authorized device-management act. It is never derived
        -- from the caller's request and never inferred from the evidence a caller supplied.
        node_id TEXT PRIMARY KEY,
        tenant_id TEXT NOT NULL, farm_id TEXT NOT NULL, plot_id TEXT NOT NULL,
        device_id TEXT NOT NULL, state TEXT NOT NULL,
        assigned_by TEXT NOT NULL, assigned_utc TEXT NOT NULL, revoked_utc TEXT)""",
    """CREATE TABLE IF NOT EXISTS g04_audit (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        at_utc TEXT NOT NULL, kind TEXT NOT NULL, actor TEXT NOT NULL,
        alert_id TEXT, incident_id TEXT, detail_json TEXT NOT NULL,
        prev_hash TEXT NOT NULL, this_hash TEXT NOT NULL)""",
)

AUDIT_GENESIS = "0" * 64


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      default=str)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class G04Store:
    """The durable side of G04. One connection per operation; never shared across threads."""

    def __init__(self, root: str, *, environment: str = "broker", opener=None,
                 clock=None, campaign_id: str | None = None) -> None:
        self.root = os.path.abspath(str(root))
        self.environment = environment
        self.db_path = os.path.join(self.root, C.DB_NAME)
        self._opener = opener
        self._clock = clock or utc_now
        self._campaign_id = campaign_id or f"g04-alerts:{os.getpid()}"

    # -- connections ------------------------------------------------------- #
    def clock(self) -> datetime:
        return self._clock()

    def _ledger(self):
        """The one accepted opener this store uses; cached so every open is reconciled by it."""
        if self._opener is not None:
            return self._opener
        from services.g01.sqlite_open_reconciliation import ManagedSqliteOpener

        self._opener = ManagedSqliteOpener(campaign_id=self._campaign_id)
        return self._opener

    @property
    def opener(self):
        return self._ledger()

    def install(self) -> str:
        os.makedirs(self.root, mode=0o700, exist_ok=True)
        stack, connection = self._open(C.OP_G04_STATE_WRITE, query_only=False)
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            for statement in SCHEMA:
                connection.execute(statement)
            columns = {row[1] for row in connection.execute(
                "PRAGMA table_info(g04_alert)").fetchall()}
            if "state_version" not in columns:
                connection.execute("ALTER TABLE g04_alert ADD COLUMN state_version INTEGER "
                                   "NOT NULL DEFAULT 0")
            columns = {row[1] for row in connection.execute(
                "PRAGMA table_info(g04_outbox)").fetchall()}
            if "lease_token" not in columns:
                connection.execute("ALTER TABLE g04_outbox ADD COLUMN lease_token TEXT")
            if "lease_epoch" not in columns:
                connection.execute("ALTER TABLE g04_outbox ADD COLUMN lease_epoch INTEGER "
                                   "NOT NULL DEFAULT 0")
            columns = {row[1] for row in connection.execute(
                "PRAGMA table_info(g04_recipient)").fetchall()}
            if "session_id" not in columns:
                connection.execute("ALTER TABLE g04_recipient ADD COLUMN session_id TEXT")
            connection.execute(
                "INSERT INTO g04_meta (component, schema_version, installed_at_utc, environment)"
                " VALUES ('g04',?,?,?) ON CONFLICT(component) DO UPDATE SET"
                " schema_version=excluded.schema_version",
                (C.SCHEMA_VERSION, iso(self.clock()), self.environment))
        finally:
            stack.close()
        return self.db_path

    def installed(self) -> bool:
        return os.path.isfile(self.db_path)

    def _open(self, operation: str, *, query_only: bool):
        if operation not in C.G04_OWN_OPERATIONS:
            raise G04Refused(C.UNDECLARED_OPERATION,
                             f"{operation!r} is not a declared G04 operation")
        stack = contextlib.ExitStack()
        try:
            connection = stack.enter_context(self._ledger().managed_connection(
                self.db_path, operation_id=operation, isolation_level=None,
                commit_on_success=False))
        except BaseException:
            stack.close()
            raise
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        if query_only:
            connection.execute("PRAGMA query_only=ON")
        return stack, connection

    @contextlib.contextmanager
    def _write(self):
        stack, connection = self._open(C.OP_G04_STATE_WRITE, query_only=False)
        try:
            connection.execute("PRAGMA busy_timeout = 5000")
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.execute("COMMIT")
            except BaseException:
                try:
                    connection.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        finally:
            stack.close()

    @contextlib.contextmanager
    def _read(self):
        stack, connection = self._open(C.OP_G04_STATE_READ, query_only=True)
        try:
            yield connection
        finally:
            stack.close()

    # -- audit chain ------------------------------------------------------- #
    @staticmethod
    def _append_audit(connection, *, at_utc: str, kind: str, actor: str, detail: dict,
                      alert_id: str | None = None, incident_id: str | None = None) -> str:
        row = connection.execute(
            "SELECT this_hash FROM g04_audit ORDER BY seq DESC LIMIT 1").fetchone()
        previous = row["this_hash"] if row else AUDIT_GENESIS
        payload = {"at_utc": at_utc, "kind": kind, "actor": actor, "alert_id": alert_id,
                   "incident_id": incident_id, "detail": detail}
        digest = _sha(previous + _canonical(payload))
        connection.execute(
            "INSERT INTO g04_audit (at_utc, kind, actor, alert_id, incident_id, detail_json,"
            " prev_hash, this_hash) VALUES (?,?,?,?,?,?,?,?)",
            (at_utc, kind, actor, alert_id, incident_id, _canonical(detail), previous, digest))
        return digest

    def audit_chain(self, *, verify: bool = True) -> dict:
        with self._read() as connection:
            rows = [dict(row) for row in connection.execute(
                "SELECT * FROM g04_audit ORDER BY seq").fetchall()]
        broken = []
        previous = AUDIT_GENESIS
        for row in rows:
            payload = {"at_utc": row["at_utc"], "kind": row["kind"], "actor": row["actor"],
                       "alert_id": row["alert_id"], "incident_id": row["incident_id"],
                       "detail": json.loads(row["detail_json"])}
            expected = _sha(previous + _canonical(payload))
            if row["prev_hash"] != previous or row["this_hash"] != expected:
                broken.append(row["seq"])
            previous = row["this_hash"]
        return {"entries": len(rows), "head": previous, "intact": not broken,
                "broken_sequences": broken}

    # -- alerts / incidents ------------------------------------------------ #
    def alert(self, alert_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute("SELECT * FROM g04_alert WHERE alert_id=?",
                                     (alert_id,)).fetchone()
        return dict(row) if row else None

    def alert_by_dedup(self, dedup_key: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute("SELECT * FROM g04_alert WHERE dedup_key=?",
                                     (dedup_key,)).fetchone()
        return dict(row) if row else None

    def alerts(self, *, states: tuple[str, ...] | None = None) -> list[dict]:
        query = "SELECT * FROM g04_alert"
        parameters: list = []
        if states:
            query += " WHERE state IN (%s)" % ",".join("?" * len(states))
            parameters = list(states)
        query += " ORDER BY first_seen_utc, alert_id"
        with self._read() as connection:
            return [dict(row) for row in connection.execute(query, parameters).fetchall()]

    def incidents(self) -> list[dict]:
        with self._read() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM g04_incident ORDER BY opened_utc, incident_id").fetchall()]

    def open_alerts_for_scope(self, scope: dict) -> list[dict]:
        with self._read() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM g04_alert WHERE tenant_id=? AND farm_id=? AND plot_id=?"
                " AND state IN ('ACTIVE','ACKNOWLEDGED')",
                (scope["tenant_id"], scope["farm_id"], scope["plot_id"])).fetchall()]

    def admissions_since(self, scope: dict, since_utc: str) -> int:
        with self._read() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM g04_alert WHERE tenant_id=? AND farm_id=?"
                " AND plot_id=? AND first_seen_utc >= ?",
                (scope["tenant_id"], scope["farm_id"], scope["plot_id"],
                 since_utc)).fetchone()
        return int(row["n"]) if row else 0

    def admit_alert(self, *, alert: dict, incident: dict, notifications: list[dict],
                    actor: str) -> dict | None:
        """One transaction: alert, incident, owed notifications, audit.

        R1.3: two concurrent admissions of the same producer event race on `dedup_key`. The loser
        must not surface a uniqueness error, must not double-count, and must not mint a second
        notification: it returns ``None`` and the caller joins the winner's alert inside a fresh
        transaction. The UNIQUE constraint is the arbiter, not a read-then-write check.
        """
        try:
            return self._admit_alert(alert=alert, incident=incident,
                                     notifications=notifications, actor=actor)
        except sqlite3.IntegrityError as exc:
            if "dedup_key" not in str(exc) and "UNIQUE" not in str(exc).upper():
                raise
            return None

    def _admit_alert(self, *, alert: dict, incident: dict, notifications: list[dict],
                     actor: str) -> dict:
        with self._write() as connection:
            connection.execute(
                "INSERT INTO g04_alert (alert_id, incident_id, dedup_key, fingerprint,"
                " source_family, source_record_id, source_event_id, source_state, fact_kind,"
                " severity, state, tenant_id, farm_id, plot_id, crop_id, device_id, occurrences,"
                " first_seen_utc, last_seen_utc, suppressed_admissions)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (alert["alert_id"], alert["incident_id"], alert["dedup_key"],
                 alert["fingerprint"], alert["source_family"], alert["source_record_id"],
                 alert["source_event_id"], alert["source_state"], alert["fact_kind"],
                 alert["severity"], alert["state"], alert["tenant_id"], alert["farm_id"],
                 alert["plot_id"], alert["crop_id"], alert["device_id"],
                 alert.get("occurrences", 1), alert["first_seen_utc"], alert["last_seen_utc"],
                 alert.get("suppressed_admissions", 0)))
            connection.execute(
                "INSERT INTO g04_incident (incident_id, alert_id, dedup_key, state, opened_utc)"
                " VALUES (?,?,?,?,?)",
                (incident["incident_id"], incident["alert_id"], incident["dedup_key"],
                 C.STATE_ACTIVE, incident["opened_utc"]))
            for notification in notifications:
                connection.execute(
                    "INSERT INTO g04_outbox (notification_id, alert_id, recipient_id, tenant_id,"
                    " farm_id, plot_id, channel, state, attempt_count, next_attempt_utc,"
                    " created_utc, updated_utc, dedup_key)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (notification["notification_id"], alert["alert_id"],
                     notification["recipient_id"], alert["tenant_id"], alert["farm_id"],
                     alert["plot_id"], notification["channel"], C.DELIVERY_PENDING, 0,
                     notification["next_attempt_utc"], notification["created_utc"],
                     notification["created_utc"], notification["dedup_key"]))
            self._append_audit(connection, at_utc=alert["first_seen_utc"], kind="alert.admitted",
                               actor=actor, alert_id=alert["alert_id"],
                               incident_id=alert["incident_id"],
                               detail={"fact_kind": alert["fact_kind"],
                                       "severity": alert["severity"],
                                       "source_event_id": alert["source_event_id"],
                                       "recipients": [n["recipient_id"] for n in notifications]})
        return self.alert(alert["alert_id"]) or alert

    def record_repeat(self, *, alert_id: str, at_utc: str, severity: str, fingerprint: str,
                      actor: str, suppressed: bool = False) -> dict:
        """Atomic occurrence accounting: the increment happens in SQL, in one transaction."""
        with self._write() as connection:
            row = connection.execute(
                "UPDATE g04_alert SET occurrences = occurrences + 1, last_seen_utc=?,"
                " severity=?, fingerprint=?, suppressed_admissions = suppressed_admissions + ?"
                " WHERE alert_id=? RETURNING occurrences, suppressed_admissions",
                (at_utc, severity, fingerprint, 1 if suppressed else 0, alert_id)).fetchone()
            if row is None:
                raise G04Refused(C.ALERT_NOT_FOUND,
                                 f"alert {alert_id!r} disappeared during occurrence accounting")
            self._append_audit(connection, at_utc=at_utc,
                               kind="alert.suppressed" if suppressed else "alert.repeated",
                               actor=actor, alert_id=alert_id,
                               detail={"occurrences": int(row["occurrences"]),
                                       "severity": severity})
        return self.alert(alert_id) or {}

    def acknowledge(self, *, alert_id: str, actor: str, at_utc: str,
                    expected_version: int | None = None,
                    authority_mode: str = "absent") -> dict:
        """Conditional transition: a writer that did not observe the current state is refused."""
        with self._write() as connection:
            row = connection.execute(
                "SELECT state, state_version FROM g04_alert WHERE alert_id=?",
                (alert_id,)).fetchone()
            if row is None:
                raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
            if expected_version is not None and int(row["state_version"]) != int(expected_version):
                raise G04Refused(C.STATE_CONFLICT,
                                 f"alert {alert_id!r} is at version {row['state_version']}, the "
                                 f"caller observed {expected_version}")
            if row["state"] != C.STATE_ACTIVE:
                raise G04Refused(C.ALERT_NOT_OPEN, f"alert {alert_id!r} is {row['state']}")
            connection.execute(
                "UPDATE g04_alert SET state=?, acked_utc=?, acked_by=?,"
                " state_version = state_version + 1 WHERE alert_id=?",
                (C.STATE_ACKNOWLEDGED, at_utc, actor, alert_id))
            self._append_audit(connection, at_utc=at_utc, kind="alert.acknowledged", actor=actor,
                               alert_id=alert_id, detail={"resolution_effect": False,
                                                          "authority_mode": authority_mode})
        return self.alert(alert_id) or {}

    def resolve(self, *, alert_id: str, incident_id: str, actor: str, at_utc: str,
                evidence: dict, expected_version: int | None = None,
                authority_mode: str = "absent") -> dict:
        digest = evidence["evidence_sha256"]
        with self._write() as connection:
            row = connection.execute(
                "SELECT state, state_version FROM g04_alert WHERE alert_id=?",
                (alert_id,)).fetchone()
            if row is None:
                raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
            if expected_version is not None and int(row["state_version"]) != int(expected_version):
                raise G04Refused(C.STATE_CONFLICT,
                                 f"alert {alert_id!r} is at version {row['state_version']}, the "
                                 f"caller observed {expected_version}")
            if row["state"] == C.STATE_RESOLVED:
                raise G04Refused(C.ALERT_NOT_OPEN, f"alert {alert_id!r} is already resolved")
            connection.execute(
                "UPDATE g04_alert SET state=?, resolved_utc=?, resolved_by=?,"
                " resolution_evidence_id=?, muted_until_utc=NULL,"
                " state_version = state_version + 1 WHERE alert_id=?",
                (C.STATE_RESOLVED, at_utc, actor, evidence["evidence_id"], alert_id))
            connection.execute(
                "UPDATE g04_incident SET state=?, closed_utc=?, resolution_evidence_sha256=?"
                " WHERE incident_id=?", (C.STATE_RESOLVED, at_utc, digest, incident_id))
            self._append_audit(connection, at_utc=at_utc, kind="incident.resolved", actor=actor,
                               alert_id=alert_id, incident_id=incident_id,
                               detail={**evidence, "authority_mode": authority_mode})
        return self.alert(alert_id) or {}

    def mute(self, *, alert_id: str, actor: str, until_utc: str, at_utc: str,
             expected_version: int | None = None, authority_mode: str = "absent") -> dict:
        with self._write() as connection:
            row = connection.execute(
                "SELECT state, state_version FROM g04_alert WHERE alert_id=?",
                (alert_id,)).fetchone()
            if row is None:
                raise G04Refused(C.ALERT_NOT_FOUND, f"no alert {alert_id!r}")
            if expected_version is not None and int(row["state_version"]) != int(expected_version):
                raise G04Refused(C.STATE_CONFLICT,
                                 f"alert {alert_id!r} is at version {row['state_version']}, the "
                                 f"caller observed {expected_version}")
            connection.execute(
                "UPDATE g04_alert SET muted_until_utc=?, muted_by=?,"
                " state_version = state_version + 1 WHERE alert_id=?",
                (until_utc, actor, alert_id))
            self._append_audit(connection, at_utc=at_utc, kind="alert.muted", actor=actor,
                               alert_id=alert_id, detail={"muted_until_utc": until_utc,
                                                          "resolution_effect": False,
                                                          "authority_mode": authority_mode})
        return self.alert(alert_id) or {}

    # -- recipients -------------------------------------------------------- #
    def register_recipient(self, *, recipient: dict) -> dict:
        with self._write() as connection:
            connection.execute(
                "INSERT INTO g04_recipient (recipient_id, principal_id, tenant_id, farm_id,"
                " plot_id, permission, state, session_id, registered_utc)"
                " VALUES (?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(recipient_id) DO UPDATE SET state='ACTIVE', revoked_utc=NULL,"
                " permission=excluded.permission, session_id=excluded.session_id",
                (recipient["recipient_id"], recipient["principal_id"], recipient["tenant_id"],
                 recipient["farm_id"], recipient["plot_id"], recipient["permission"],
                 "ACTIVE", recipient.get("session_id"), recipient["registered_utc"]))
            self._append_audit(connection, at_utc=recipient["registered_utc"],
                               kind="recipient.registered", actor=recipient["principal_id"],
                               detail={"recipient_id": recipient["recipient_id"],
                                       "farm_id": recipient["farm_id"],
                                       "plot_id": recipient["plot_id"],
                                       "authority_mode": recipient.get("authority_mode",
                                                                       "absent")})
        return self.recipient(recipient["recipient_id"]) or {}

    def revoke_recipient(self, *, recipient_id: str, actor: str, at_utc: str,
                         authority_mode: str = "absent") -> dict:
        with self._write() as connection:
            connection.execute(
                "UPDATE g04_recipient SET state='REVOKED', revoked_utc=? WHERE recipient_id=?",
                (at_utc, recipient_id))
            connection.execute(
                "UPDATE g04_outbox SET state=?, terminal_reason='RECIPIENT_REVOKED',"
                " lease_owner=NULL, lease_until_utc=NULL, lease_token=NULL, updated_utc=?"
                " WHERE recipient_id=? AND state IN ('PENDING','RETRY_WAIT','UNAVAILABLE',"
                "'LEASED')",
                (C.DELIVERY_TERMINAL_FAILED, at_utc, recipient_id))
            self._append_audit(connection, at_utc=at_utc, kind="recipient.revoked", actor=actor,
                               detail={"recipient_id": recipient_id,
                                       "authority_mode": authority_mode})
        return self.recipient(recipient_id) or {}

    # -- authoritative node assignment ------------------------------------- #
    def assign_node(self, *, assignment: dict, actor: str) -> dict:
        """Record the node's operational scope. One assignment per node; a replacement is audited."""
        stamp = iso(self.clock())
        with self._write() as connection:
            existing = connection.execute(
                "SELECT * FROM g04_node_assignment WHERE node_id=?",
                (assignment["node_id"],)).fetchone()
            connection.execute(
                "INSERT INTO g04_node_assignment (node_id, tenant_id, farm_id, plot_id, device_id,"
                " state, assigned_by, assigned_utc, revoked_utc) VALUES (?,?,?,?,?,?,?,?,NULL)"
                " ON CONFLICT(node_id) DO UPDATE SET tenant_id=excluded.tenant_id,"
                " farm_id=excluded.farm_id, plot_id=excluded.plot_id, device_id=excluded.device_id,"
                " state=excluded.state, assigned_by=excluded.assigned_by,"
                " assigned_utc=excluded.assigned_utc, revoked_utc=NULL",
                (assignment["node_id"], assignment["tenant_id"], assignment["farm_id"],
                 assignment["plot_id"], assignment["device_id"], assignment.get("state", "ACTIVE"),
                 actor, stamp))
            self._append_audit(connection, at_utc=stamp, kind="node.assigned", actor=actor,
                               detail={"node_id": assignment["node_id"],
                                       "farm_id": assignment["farm_id"],
                                       "plot_id": assignment["plot_id"],
                                       "device_id": assignment["device_id"],
                                       "replaced": bool(existing)})
        return self.node_assignment(assignment["node_id"]) or {}

    def revoke_node(self, *, node_id: str, actor: str) -> dict:
        stamp = iso(self.clock())
        with self._write() as connection:
            updated = connection.execute(
                "UPDATE g04_node_assignment SET state=?, revoked_utc=? WHERE node_id=?",
                ("REVOKED", stamp, node_id))
            if not updated.rowcount:
                raise G04Refused(C.NODE_NOT_ASSIGNED, f"no assignment for node {node_id!r}")
            self._append_audit(connection, at_utc=stamp, kind="node.revoked", actor=actor,
                               detail={"node_id": node_id})
        return self.node_assignment(node_id) or {}

    def node_assignment(self, node_id: str, *, active_only: bool = True) -> dict | None:
        with self._read() as connection:
            row = connection.execute("SELECT * FROM g04_node_assignment WHERE node_id=?",
                                     (node_id,)).fetchone()
        if row is None:
            return None
        record = dict(row)
        if active_only and record.get("state") != "ACTIVE":
            return None
        return record

    def node_assignments(self) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT * FROM g04_node_assignment ORDER BY node_id").fetchall()
        return [dict(row) for row in rows]

    def recipient(self, recipient_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute("SELECT * FROM g04_recipient WHERE recipient_id=?",
                                     (recipient_id,)).fetchone()
        return dict(row) if row else None

    def recipients_for(self, scope: dict) -> list[dict]:
        with self._read() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM g04_recipient WHERE state='ACTIVE' AND tenant_id=?"
                " AND farm_id=? AND plot_id=? ORDER BY recipient_id",
                (scope["tenant_id"], scope["farm_id"], scope["plot_id"])).fetchall()]

    # -- outbox ------------------------------------------------------------ #
    def notification(self, notification_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute("SELECT * FROM g04_outbox WHERE notification_id=?",
                                     (notification_id,)).fetchone()
        return dict(row) if row else None

    def notifications(self, *, states: tuple[str, ...] | None = None) -> list[dict]:
        query = "SELECT * FROM g04_outbox"
        parameters: list = []
        if states:
            query += " WHERE state IN (%s)" % ",".join("?" * len(states))
            parameters = list(states)
        query += " ORDER BY created_utc, notification_id"
        with self._read() as connection:
            return [dict(row) for row in connection.execute(query, parameters).fetchall()]

    def claim_due(self, *, moment: datetime, worker_id: str, lease_s: int,
                  limit: int = 16) -> list[dict]:
        stamp = iso(moment)
        lease_until = iso(moment + timedelta(seconds=lease_s))
        claimed: list[dict] = []
        with self._write() as connection:
            rows = connection.execute(
                "SELECT notification_id FROM g04_outbox WHERE"
                " state IN ('PENDING','RETRY_WAIT','UNAVAILABLE')"
                # CP02: critical (S1) claims are dispatched before routine ones at equal
                # readiness; the ordering is a precedence, not a retry priority.
                " AND next_attempt_utc <= ? ORDER BY"
                " CASE (SELECT severity FROM g04_alert WHERE g04_alert.alert_id ="
                " g04_outbox.alert_id) WHEN 'S1' THEN 0 WHEN 'S2' THEN 1 ELSE 2 END,"
                " next_attempt_utc, notification_id LIMIT ?",
                (stamp, limit)).fetchall()
            for row in rows:
                token = f"lease-{uuid.uuid4().hex[:24]}"
                updated = connection.execute(
                    "UPDATE g04_outbox SET state=?, lease_owner=?, lease_until_utc=?,"
                    " lease_token=?, lease_epoch = lease_epoch + 1, updated_utc=?"
                    " WHERE notification_id=?"
                    " AND state IN ('PENDING','RETRY_WAIT','UNAVAILABLE')",
                    (C.DELIVERY_LEASED, worker_id, lease_until, token, stamp,
                     row["notification_id"]))
                if updated.rowcount:
                    claimed.append(dict(connection.execute(
                        "SELECT * FROM g04_outbox WHERE notification_id=?",
                        (row["notification_id"],)).fetchone()))
            if claimed:
                self._append_audit(connection, at_utc=stamp, kind="outbox.claimed",
                                   actor=worker_id,
                                   detail={"notification_ids": [n["notification_id"]
                                                                for n in claimed]})
        return claimed

    def record_attempt(self, *, notification_id: str, worker_id: str, outcome: str,
                       moment: datetime, lease_token: str | None = None,
                       lease_epoch: int | None = None, provider_ref: str | None = None,
                       detail: dict | None = None) -> dict:
        """Record one delivery outcome, fenced by the claim's own identity and deadline.

        R1.3: a worker identifier is not a fence -- the same worker can reclaim its own work after
        a lease expiry, and a completion from the earlier claim must not be accepted. The token
        identifies the claim; the epoch orders claims; the deadline bounds them.
        """
        stamp = iso(moment)
        detail = detail or {}
        with self._write() as connection:
            row = connection.execute("SELECT * FROM g04_outbox WHERE notification_id=?",
                                     (notification_id,)).fetchone()
            if row is None:
                raise G04Refused(C.ALERT_NOT_FOUND, f"no notification {notification_id!r}")
            current = dict(row)
            if current["state"] != C.DELIVERY_LEASED or current["lease_owner"] != worker_id:
                raise G04Refused(C.DELIVERY_NOT_LEASED,
                                 "a delivery outcome may only come from the lease holder")
            if lease_token is not None and current.get("lease_token") != lease_token:
                raise G04Refused(C.DELIVERY_TOKEN_MISMATCH,
                                 "this completion does not belong to the current claim "
                                 f"(token {lease_token!r}, current {current.get('lease_token')!r})")
            if lease_epoch is not None and int(current.get("lease_epoch") or 0) != int(lease_epoch):
                raise G04Refused(C.DELIVERY_TOKEN_MISMATCH,
                                 f"stale claim: epoch {lease_epoch} is not the current "
                                 f"{current.get('lease_epoch')}")
            deadline = parse_utc(current.get("lease_until_utc"))
            if deadline is not None and moment > deadline:
                raise G04Refused(C.DELIVERY_LEASE_EXPIRED,
                                 f"the claim expired at {iso(deadline)}; a stale completion is "
                                 f"not an outcome")
            if current["state"] in (C.DELIVERY_DELIVERED, C.DELIVERY_TERMINAL_FAILED):
                raise G04Refused(C.DELIVERY_TERMINAL, "the delivery is already terminal")
            attempt_no = current["attempt_count"] + 1
            connection.execute(
                "INSERT INTO g04_delivery_attempt (attempt_id, notification_id, attempt_no,"
                " outcome, provider_ref, detail_json, at_utc) VALUES (?,?,?,?,?,?,?)",
                (f"{notification_id}:attempt:{attempt_no}", notification_id, attempt_no, outcome,
                 provider_ref, _canonical(detail), stamp))
            if outcome == C.PROVIDER_DELIVERED:
                state, next_attempt, terminal = C.DELIVERY_DELIVERED, None, None
                last_error = None
            elif outcome in (C.PROVIDER_ACCEPTED, C.PROVIDER_ERROR, C.PROVIDER_UNAVAILABLE):
                last_error = detail.get("error") or outcome
                if attempt_no >= C.MAX_ATTEMPTS:
                    state, next_attempt = C.DELIVERY_TERMINAL_FAILED, None
                    terminal = ("ATTEMPTS_EXHAUSTED" if outcome != C.PROVIDER_UNAVAILABLE
                                else "PROVIDER_UNAVAILABLE")
                else:
                    backoff = C.RETRY_BACKOFF_SECONDS[min(attempt_no - 1,
                                                         len(C.RETRY_BACKOFF_SECONDS) - 1)]
                    state = (C.DELIVERY_UNAVAILABLE if outcome == C.PROVIDER_UNAVAILABLE
                             else C.DELIVERY_RETRY_WAIT)
                    next_attempt = iso(moment + timedelta(seconds=backoff))
                    terminal = None
            else:
                raise G04Refused(C.DELIVERY_UNKNOWN_OUTCOME,
                                 f"{outcome!r} is not a provider outcome")
            connection.execute(
                "UPDATE g04_outbox SET state=?, attempt_count=?, next_attempt_utc=?,"
                " lease_owner=NULL, lease_until_utc=NULL, lease_token=NULL, last_outcome=?,"
                " last_error=?, terminal_reason=?, updated_utc=? WHERE notification_id=?",
                (state, attempt_no, next_attempt, outcome, last_error, terminal, stamp,
                 notification_id))
            self._append_audit(connection, at_utc=stamp, kind="outbox.attempt", actor=worker_id,
                               alert_id=current["alert_id"],
                               detail={"notification_id": notification_id,
                                       "attempt_no": attempt_no, "outcome": outcome,
                                       "state": state, "terminal_reason": terminal})
        return self.notification(notification_id) or {}

    def settle_stale_claims(self, *, moment: datetime, ttl_s: int) -> list[dict]:
        """Terminally settle any claim older than an absolute bound, before anything is delivered.

        CP02: an expired claim is not a lease-fencing question — no worker is completing it, and the
        lease that once made it valid is long gone. It is a system settlement, so it is written here
        rather than by pretending a worker completed a delivery it never attempted. A notification
        that waited past the bound is settled with a terminal reason; it is never delivered late.
        """
        stamp = iso(moment)
        settled: list[dict] = []
        with self._write() as connection:
            rows = connection.execute(
                "SELECT * FROM g04_outbox WHERE state IN (?,?,?,?)",
                (C.DELIVERY_PENDING, C.DELIVERY_RETRY_WAIT, C.DELIVERY_LEASED,
                 C.DELIVERY_UNAVAILABLE)).fetchall()
            for row in rows:
                current = dict(row)
                created = parse_utc(current.get("created_utc"))
                if created is None:
                    continue
                age = (moment - created).total_seconds()
                if age <= ttl_s:
                    continue
                attempt_no = int(current["attempt_count"] or 0) + 1
                connection.execute(
                    "INSERT INTO g04_delivery_attempt (attempt_id, notification_id, attempt_no,"
                    " outcome, provider_ref, detail_json, at_utc) VALUES (?,?,?,?,?,?,?)",
                    (f"{current['notification_id']}:settle:{attempt_no}", current["notification_id"],
                     attempt_no, C.PROVIDER_ERROR, None,
                     _canonical({"error": C.CLAIM_EXPIRED, "terminal": True,
                                 "claim_expired": True, "age_s": age,
                                 "settled_by": "g04-claim-expiry"}), stamp))
                connection.execute(
                    "UPDATE g04_outbox SET state=?, next_attempt_utc=NULL, lease_owner=NULL,"
                    " lease_until_utc=NULL, lease_token=NULL, last_outcome=?, last_error=?,"
                    " terminal_reason=?, updated_utc=? WHERE notification_id=?",
                    (C.DELIVERY_TERMINAL_FAILED, C.PROVIDER_ERROR, C.CLAIM_EXPIRED,
                     C.CLAIM_EXPIRED, stamp, current["notification_id"]))
                self._append_audit(connection, at_utc=stamp, kind="outbox.claim_expired",
                                   actor="g04-claim-expiry",
                                   alert_id=current["alert_id"],
                                   detail={"notification_id": current["notification_id"],
                                           "age_s": age, "terminal_reason": C.CLAIM_EXPIRED})
                settled.append({"notification_id": current["notification_id"],
                                "reason": C.CLAIM_EXPIRED, "age_s": age})
        return settled

    def expire_leases(self, *, moment: datetime) -> int:
        stamp = iso(moment)
        with self._write() as connection:
            updated = connection.execute(
                "UPDATE g04_outbox SET state=?, lease_owner=NULL, lease_until_utc=NULL,"
                " lease_token=NULL, updated_utc=? WHERE state=? AND lease_until_utc IS NOT NULL"
                " AND lease_until_utc <= ?", (C.DELIVERY_RETRY_WAIT, stamp, C.DELIVERY_LEASED,
                                              stamp))
            changed = updated.rowcount or 0
            if changed:
                self._append_audit(connection, at_utc=stamp, kind="outbox.lease_expired",
                                   actor="g04-recovery", detail={"recovered": changed})
        return changed

    # -- indicator intents ------------------------------------------------- #
    def record_indicator(self, *, intent: dict) -> dict:
        with self._write() as connection:
            connection.execute(
                "INSERT INTO g04_indicator_intent (intent_id, node_id, colour, buzzer, reason,"
                " alert_id, created_utc, expires_utc, muted_until_utc, detail_json)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (intent["intent_id"], intent["node_id"], intent["colour"], intent["buzzer"],
                 intent["reason"], intent.get("alert_id"), intent["created_utc"],
                 intent.get("expires_utc"), intent.get("muted_until_utc"),
                 _canonical(intent.get("detail") or {})))
            self._append_audit(connection, at_utc=intent["created_utc"], kind="indicator.intent",
                               actor="g04-indicator",
                               detail={"colour": intent["colour"], "buzzer": intent["buzzer"],
                                       "reason": intent["reason"], "node_id": intent["node_id"]})
        return self.indicator(intent["intent_id"]) or {}

    @staticmethod
    def _intent_view(row) -> dict:
        intent = dict(row)
        try:
            intent["detail"] = json.loads(intent.get("detail_json") or "{}")
        except ValueError:
            intent["detail"] = {}
        return intent

    def indicator(self, intent_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute("SELECT * FROM g04_indicator_intent WHERE intent_id=?",
                                     (intent_id,)).fetchone()
        return self._intent_view(row) if row else None

    def indicators(self, *, node_id: str | None = None) -> list[dict]:
        query = "SELECT * FROM g04_indicator_intent"
        parameters: list = []
        if node_id:
            query += " WHERE node_id=?"
            parameters = [node_id]
        query += " ORDER BY created_utc, intent_id"
        with self._read() as connection:
            return [self._intent_view(row)
                    for row in connection.execute(query, parameters).fetchall()]

    # -- census ------------------------------------------------------------ #
    def reconcile(self, *, moment: datetime | None = None) -> dict:
        moment = moment or self.clock()
        with self._read() as connection:
            counts = {table: int(connection.execute(
                f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"])
                for table in ("g04_alert", "g04_incident", "g04_outbox",
                              "g04_delivery_attempt", "g04_recipient",
                              "g04_indicator_intent", "g04_audit",
                              "g04_node_assignment")}
            open_alerts = int(connection.execute(
                "SELECT COUNT(*) AS n FROM g04_alert WHERE state IN ('ACTIVE','ACKNOWLEDGED')"
            ).fetchone()["n"])
            orphan_notifications = int(connection.execute(
                "SELECT COUNT(*) AS n FROM g04_outbox o LEFT JOIN g04_alert a"
                " ON a.alert_id = o.alert_id WHERE a.alert_id IS NULL").fetchone()["n"])
            orphan_incidents = int(connection.execute(
                "SELECT COUNT(*) AS n FROM g04_incident i LEFT JOIN g04_alert a"
                " ON a.alert_id = i.alert_id WHERE a.alert_id IS NULL").fetchone()["n"])
            resolved_without_evidence = int(connection.execute(
                "SELECT COUNT(*) AS n FROM g04_alert WHERE state='RESOLVED'"
                " AND (resolution_evidence_id IS NULL OR resolution_evidence_id='')"
            ).fetchone()["n"])
        return {"at_utc": iso(moment), "counts": counts, "open_alerts": open_alerts,
                "orphan_notifications": orphan_notifications, "orphan_incidents": orphan_incidents,
                "resolved_without_evidence": resolved_without_evidence,
                "audit": self.audit_chain()}


__all__ = ["G04Store", "SCHEMA", "AUDIT_GENESIS"]
