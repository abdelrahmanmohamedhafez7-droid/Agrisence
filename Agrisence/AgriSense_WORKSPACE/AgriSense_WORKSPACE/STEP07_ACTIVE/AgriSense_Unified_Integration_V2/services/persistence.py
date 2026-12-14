"""Durable SQLite persistence for greenhouse light history and irrigation state.

This module stores measurements and confirmed decision state only. It never
issues actuator commands or assumes that a recommended dose was delivered.

Scope model: irrigation state and confirmed-delivery events are keyed by an
explicit scope `(crop, medium, method) + optional farm + optional plot`.
Omitting farm/plot selects the legacy/unscoped key, which keeps existing
integrations working. Callers are expected to use a trusted adapter/control
layer: a farm/plot scope is *not* an authentication boundary. Callers that
need multi-tenant isolation must deploy these endpoints behind an adapter or
reverse-proxy layer that authenticates and pins the scope for the caller.

Confirmed-event ordering policy (M1-B, deterministic and safe):
  * Events are immutable and keyed by a global event_id (primary key).
  * Same event_id + same scope + identical payload is an idempotent duplicate
    (zero or more recorded state unchanged, duplicate=True).
  * Same event_id + same scope + different timestamp/dose/moisture is a
    conflict (PersistenceError; nothing is mutated).
  * Same event_id + different scope is a conflict (PersistenceError).
  * A distinct event is applied in chronological order against the current
    authoritative state:
      - If the scope has no persisted state, the event initializes it.
      - If the event is newer than the persisted last_dose_time (compared in
        UTC), it is applied normally (daily rollover resets the daily counter,
        cycle counters grow, last_dose_time/ml advance).
      - If the event is older or equal (out-of-order), it is recorded in the
        immutable event log but does NOT roll back or reduce the authoritative
        state: daily_date/daily_used_ml are only grown for the same local day;
        last_dose_time/last_dose_ml and cooldown state are never replaced with
        an older delivery. cycle_used_ml always accumulates confirmed delivered
        water so dose limits remain conservative.
  * Trusted timezone policy (P0-1): the irrigation calendar day is derived
    ONLY in a trusted, explicitly configured timezone. An incoming timestamp's
    own offset is never used to redefine the farm's daily consumption day.
      - The store is created with a trusted timezone: an IANA name
        (e.g. "Africa/Cairo") or a datetime.timezone. When omitted, UTC
        (Etc/UTC) is used — the canonical, offset-free default.
      - A per-call `timezone=` argument (str IANA name or tzinfo) overrides the
        store default for that call only. Deployments should pass the farm's
        trusted timezone (from the trusted farm-location config) per scope.
      - All day boundaries (rollover, daily accumulation, requested-date
        comparison, the record path's local_day) are computed in the effective
        trusted zone. Two events that are on the same trusted-zone day are the
        same daily bucket no matter which offset each arrived with.
      - Immutable event records are unaffected: timestamp_utc is still stored
        as the exact UTC instant the event represents.
  * Read-only contract (P0-1, corrected): `get_irrigation_state` is a pure read.
    No read, future-dated or past-dated query can rewrite authoritative irrigation
    history or reset daily usage. Requests for newer days return a read-only
    derived view (empty day) derived from the trusted clock and event-derived
    authoritative state; the persisted record is never touched.

The store never issues actuator commands or assumes that a recommended dose
was delivered.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import RLock
from typing import Any


_UTC = timezone.utc

# CP03C-B dual-window schema version (PRAGMA user_version):
#   0/1 = pre-dual-window single-vent databases (never stamped historically)
#   2   = dual-window resource identity + legacy reconciliation ledger
# The migration is additive-only: existing vent tables, columns, rows,
# payloads, operation/event ids and fingerprints are NEVER rewritten.
# v1: initial vent schema (legacy lane). v2: CP03C-B dual-window additive
# migration (vent_legacy_reconciliation). The CP04A override tables are
# additive CREATE IF NOT EXISTS at open (same convention as the pump
# simulation tables), so the data-migration version stays 2.
VENT_SCHEMA_VERSION = 2

# Frozen copy of vent_simulation's non-terminal statuses — active operations
# present at migration time are ambiguous legacy movements and must be
# blocked pending explicit reconciliation. persistence.py may not import the
# service layer; tests/test_m3_e_vent_dual_window_migration.py pins equality
# with services.vent_simulation.NON_TERMINAL_STATES.
VENT_NON_TERMINAL_STATES = ("awaiting_ack", "acknowledged", "moving", "result_pending")

# Frozen copy of vent_contracts' resource-key prefix — persistence may not
# import the service/contract layer. Used ONLY for STRUCTURAL identity
# validation in the migration seed (never suffix matching: a genuine
# two-element legacy key whose PLOT is named 'a'/'b' ends with `,"a"]`
# too). tests/test_m3_e_vent_cp03cb_review.py pins equality with
# services.vent_contracts.VENT_RESOURCE_KEY_PREFIX.
VENT_RESOURCE_KEY_PREFIX = "vent_v1:"


class PersistenceError(RuntimeError):
    pass


class TrustedTimezoneUnavailable(PersistenceError):
    """Trusted farm calendar configuration is unreadable or invalid."""


class ConfirmedDeliveryInputError(ValueError):
    """A specifically validated confirmed-delivery caller error."""


class ConfirmedDeliveryConflict(PersistenceError):
    """An idempotency conflict with an existing immutable event."""


class CorruptIrrigationState(PersistenceError):
    """Persisted confirmed-delivery state cannot be decoded or validated."""


class GreenhouseStore:
    def __init__(self, db_path: str | Path, timezone=None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        # Trusted timezone for all calendar-day boundaries (P0-1).
        self._tz = self._resolve_timezone(timezone, "timezone")
        self._initialize()

    # -- trusted timezone helpers -------------------------------------------
    @staticmethod
    def _resolve_timezone(value, field):
        """Parse a trusted timezone specification (IANA name, tzinfo or None).

        Anything unparseable raises ValueError — misconfiguration is never
        silently substituted with a default. Timestamp-aware callers are the
        only way to set the trusted zone; incoming timestamp offsets are not
        trusted.
        """
        if value is None:
            return timezone.utc
        if isinstance(value, str):
            name = value.strip()
            if not name:
                return timezone.utc
            try:
                from zoneinfo import ZoneInfo
                return ZoneInfo(name)
            except Exception as exc:
                raise ValueError(f"{field} is not a resolvable IANA timezone {name!r}: {exc}") from exc
        if isinstance(value, datetime) and value.utcoffset() is not None:
            # A bare datetime is not a tz spec; guard against accidents.
            raise ValueError(f"{field} must be a timezone name or tzinfo, not a datetime")
        tzinfo = getattr(value, "utcoffset", None)
        if callable(tzinfo):
            try:
                value.utcoffset(None)
            except Exception as exc:
                raise ValueError(f"{field} is not a valid tzinfo: {exc}") from exc
            return value
        raise ValueError(f"{field} must be an IANA timezone name or tzinfo")

    @property
    def trusted_tz(self):
        """The store's trusted timezone (constructor-default, not incoming-call)."""
        return self._tz

    def _effective_tz(self, override=None):
        if override is None:
            return self._tz
        return self._resolve_timezone(override, "timezone")

    @staticmethod
    def _local_day(ts: datetime, tz) -> str:
        """The calendar day of an instant in the trusted zone, as an ISO date."""
        return ts.astimezone(tz).date().isoformat()

    def _connect(self):
        # F02's managed database has an exclusive typed-lease contract. A raw
        # domain connection cannot publish its fingerprint or participate in an
        # interrupted recovery, so do not initialize or write that database
        # through this separate API. Identify the database itself (including
        # WAL content), not merely a caller-selected filename or marker.
        path = self.db_path.resolve(strict=False)
        record = path.parent / '.f02-provision.json'
        record_present = record.exists() or record.is_symlink()
        if path.name == 'f02-simulation.sqlite3' and record_present and not path.exists():
            raise PersistenceError('managed F02 database is missing; direct domain open refused')
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        try:
            managed = conn.execute("SELECT 1 FROM main.sqlite_schema WHERE "
                "lower(name) IN ('iot_schema_meta','iot_deployment','iot_ingest_attempt',"
                "'iot_registry_audit') OR lower(tbl_name) IN "
                "('iot_schema_meta','iot_deployment','iot_ingest_attempt','iot_registry_audit') LIMIT 1").fetchone()
            if managed:
                raise PersistenceError('managed F02 database requires the typed ownership lease')
            if record_present:
                # The provision record also binds the real file identity. It
                # catches a damaged/partial schema while a renamed/symlinked
                # fully initialized F02 is detected by its SQLite schema.
                from iot.f02_database import _record_read
                try:
                    info = _record_read(record)
                except Exception as exc:
                    if path.name == 'f02-simulation.sqlite3':
                        raise PersistenceError('managed F02 ownership record is invalid') from exc
                else:
                    fp = info.get('published_fingerprint')
                    st = os.stat(path)
                    if (isinstance(fp, dict) and type(fp.get('device')) is int and
                        type(fp.get('inode')) is int and (fp['device'], fp['inode']) == (st.st_dev, st.st_ino)):
                        raise PersistenceError('managed F02 database requires the typed ownership lease')
                    if path.name == 'f02-simulation.sqlite3' and info.get('state') != 'ready':
                        raise PersistenceError('managed F02 initialization or recovery is incomplete')
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA busy_timeout=10000")
            conn.execute("PRAGMA synchronous=FULL")
            return conn
        except BaseException:
            conn.close()
            raise

    def _initialize(self):
        with self._lock, self._connect() as conn:
            # CP03C-B review B-R3: an unsupported FUTURE schema version is
            # rejected before any pragma, DDL or migration step runs — a
            # newer database is never modified and never silently treated
            # as already migrated.
            self._reject_future_vent_schema(conn)
            conn.execute("PRAGMA journal_mode=WAL")
            self._ensure_light_samples_table(conn)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_light_timestamp ON light_samples(timestamp_utc)")
            conn.execute("""CREATE TABLE IF NOT EXISTS irrigation_states (
                state_key TEXT PRIMARY KEY,
                crop TEXT NOT NULL,
                medium TEXT NOT NULL,
                method TEXT NOT NULL,
                payload TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""")
            conn.execute("""CREATE TABLE IF NOT EXISTS irrigation_events (
                event_id TEXT PRIMARY KEY,
                state_key TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL,
                payload TEXT NOT NULL,
                FOREIGN KEY(state_key) REFERENCES irrigation_states(state_key)
            )""")
            self._ensure_pump_simulation_tables(conn)
            self._ensure_vent_simulation_tables(conn)
            self._migrate_vent_dual_window(conn)

    @staticmethod
    def _reject_future_vent_schema(conn):
        """Refuse to open a database from a NEWER vent schema version.

        Fails closed with PersistenceError before touching anything: the
        data belongs to a future migration we do not know, so it must stay
        byte-identical for whatever newer code owns it (CP03C-B review
        B-R3).
        """
        version = int(conn.execute("PRAGMA user_version").fetchone()[0])
        if version > VENT_SCHEMA_VERSION:
            raise PersistenceError(
                f"unsupported vent schema version {version} "
                f"(supported up to {VENT_SCHEMA_VERSION}); refusing to open "
                "the database so a newer schema is never modified or "
                "silently treated as migrated"
            )
        return version

    def _migrate_vent_dual_window(self, conn):
        """Conservative, versioned, transactional dual-window migration.

        CP03C-B / owner decision D1. On every open:
          - schema v2 databases are a no-op (idempotent restart);
          - FUTURE schema versions (> 2) are rejected with
            PersistenceError before anything is touched;
          - pre-dual-window (v0/v1) databases are migrated inside ONE
            ``BEGIN IMMEDIATE`` transaction: the schema version is
            rechecked AFTER the write lock is held (a concurrent opener
            that already migrated makes this one a complete no-op — no
            reseed of migrated or newly created operations), then the
            additive ``vent_legacy_reconciliation`` ledger is created,
            every non-terminal legacy (window-less) operation is blocked
            by recording it there, and ``user_version=2`` is stamped.
        Existing vent tables/rows/payloads and all pump/irrigation data are
        never modified — migrated records keep their exact historical
        identities and fingerprints. Nothing is ever assigned to window A or
        window B: the legacy lane keeps its original window-less resource
        key, and no second-window state is fabricated. Any injected failure
        rolls the whole migration back (the database stays pre-migration
        with history intact) and is retried on the next open.
        """
        # Fast path outside the transaction (idempotent restart): an
        # already-current database needs no write lock at all. FUTURE
        # versions are rejected here too — and again, authoritatively,
        # inside the transaction below.
        version = self._reject_future_vent_schema(conn)
        if version >= VENT_SCHEMA_VERSION:
            return {"migrated": False, "version": version,
                    "blocked_active_operations": 0}
        if conn.in_transaction:
            # Finalize the idempotent table-ensure steps (they may have
            # opened an implicit transaction); the migration itself always
            # runs in its OWN transaction so it can roll back atomically.
            conn.commit()
        conn.execute("BEGIN IMMEDIATE")
        try:
            # CP03C-B review B-R3: schema-version verification lives INSIDE
            # the migration transaction and is RECHECKED after the database
            # write lock is held. A concurrent store initialization may
            # have migrated (or the schema may have advanced) while this
            # transaction waited for the lock — in that case this opener
            # must do NOTHING: no reseed of already-migrated operations,
            # no reseed of operations created after the migration, no
            # re-stamping.
            version_in_txn = self._reject_future_vent_schema(conn)
            if version_in_txn >= VENT_SCHEMA_VERSION:
                conn.execute("COMMIT")
                return {"migrated": False, "version": version_in_txn,
                        "blocked_active_operations": 0}
            conn.execute("""CREATE TABLE IF NOT EXISTS vent_legacy_reconciliation (
                operation_id TEXT PRIMARY KEY,
                blocked_at TEXT NOT NULL,
                reason TEXT NOT NULL
            )""")
            seeded = self._seed_legacy_reconciliation(conn)
            conn.execute(f"PRAGMA user_version={VENT_SCHEMA_VERSION}")
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        return {"migrated": True, "version": VENT_SCHEMA_VERSION,
                "blocked_active_operations": int(seeded)}

    @staticmethod
    def _is_windowed_vent_identity(resource_key):
        """STRUCTURAL check: is this a genuine windowed (A/B) identity?

        True only for a well-formed three-element key whose third element
        is 'a' or 'b'. Everything else — including genuine two-element
        legacy keys whose PLOT itself is named 'a' or 'b' — is NOT a
        windowed identity. Suffix/LIKE matching is wrong here because
        `vent_v1:["farm","a"]` (legacy, plot 'a') and
        `vent_v1:["farm","a","a"]` (windowed) are distinguishable only
        structurally (CP03C-B closure finding 3).
        """
        if not isinstance(resource_key, str):
            return False
        if not resource_key.startswith(VENT_RESOURCE_KEY_PREFIX):
            return False
        try:
            parts = json.loads(resource_key[len(VENT_RESOURCE_KEY_PREFIX):])
        except Exception:
            return False
        if not isinstance(parts, list) or len(parts) != 3:
            return False
        farm, plot, window = parts
        return (
            isinstance(farm, str) and bool(farm)
            and isinstance(plot, str) and bool(plot)
            and window in ("a", "b")
        )

    def _seed_legacy_reconciliation(self, conn):
        """Record every non-terminal pre-migration LEGACY operation as blocked.

        Active legacy movement (awaiting_ack/acknowledged/moving/
        result_pending) is ambiguous physical history: it must remain
        blocked pending explicit reconciliation and must never be silently
        advanced, mapped onto a window, or discarded. Terminal operations
        (confirmed/expired/failed/cancelled) are untouched history.
        Identities are classified STRUCTURALLY (see
        _is_windowed_vent_identity): only operations that are NOT genuine
        windowed A/B identities are seeded, so legacy plots named 'a'/'b'
        stay blocked while windowed operations created around a concurrent
        migration are never recorded as legacy. Runs inside the migration
        transaction (atomic, INSERT OR IGNORE idempotent).
        Injectable seam: migration-failure tests monkeypatch this method.
        """
        now = datetime.now(timezone.utc).isoformat()
        reason = ("active operation present at dual-window migration; "
                  "advancing it requires explicit legacy reconciliation")
        placeholders = ",".join("?" * len(VENT_NON_TERMINAL_STATES))
        rows = conn.execute(
            f"""SELECT operation_id, resource_key
                FROM vent_simulation_operations
                WHERE status IN ({placeholders})""",
            tuple(VENT_NON_TERMINAL_STATES),
        ).fetchall()
        candidates = [
            (row[0], now, reason)
            for row in rows
            if not self._is_windowed_vent_identity(row[1])
        ]
        if not candidates:
            return 0
        before = conn.total_changes
        conn.executemany(
            """INSERT OR IGNORE INTO vent_legacy_reconciliation
               (operation_id, blocked_at, reason) VALUES (?,?,?)""",
            candidates,
        )
        # total_changes counts only rows actually inserted (IGNOREd
        # duplicates do not count) — the honest seed count.
        return int(conn.total_changes - before)

    def _ensure_vent_simulation_tables(self, conn):
        """Create (or verify) the M3-E vent-simulation ledger tables.

        Backward-compatible, additive-only migration: databases created by the
        accepted M3-D version gain these new tables on open. No destructive
        migration is performed and existing tables are never touched.

        The vent ledger is a SEPARATE software-only simulation accounting
        boundary. It is never the confirmed-delivery ledger and never grants
        hardware control. Identity is (farm, plot)-scoped only.
        """
        conn.execute("""CREATE TABLE IF NOT EXISTS vent_simulation_states (
            resource_key TEXT PRIMARY KEY,
            farm TEXT,
            plot TEXT,
            reported_state TEXT NOT NULL,
            reported_quality TEXT NOT NULL,
            initialization_timestamp TEXT NOT NULL,
            last_confirmed_transition_at TEXT,
            desired_state TEXT,
            active_command_identity TEXT,
            active_ventilation_reasons TEXT,
            state_version INTEGER NOT NULL DEFAULT 1,
            policy_identity TEXT,
            updated_at TEXT NOT NULL,
            payload TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS vent_simulation_operations (
            operation_id TEXT PRIMARY KEY,
            resource_key TEXT NOT NULL,
            farm TEXT,
            plot TEXT,
            status TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 0,
            desired_state TEXT NOT NULL,
            previous_reported_state TEXT NOT NULL,
            created_by_event_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            ack_at TEXT,
            movement_started_at TEXT,
            result_pending_at TEXT,
            confirmed_at TEXT,
            expired_at TEXT,
            failed_at TEXT,
            cancelled_at TEXT,
            payload TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS vent_simulation_events (
            event_id TEXT PRIMARY KEY,
            operation_id TEXT,
            resource_key TEXT NOT NULL,
            event_type TEXT NOT NULL,
            expected_version INTEGER NOT NULL,
            timestamp_utc TEXT NOT NULL,
            outcome TEXT NOT NULL,
            payload TEXT NOT NULL
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vent_ops_resource ON vent_simulation_operations(resource_key, status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vent_ops_created ON vent_simulation_operations(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_vent_events_op ON vent_simulation_events(operation_id)")
        # CP04A persistent manual override: additive empty tables ensured at
        # open (pump-table convention; runs only AFTER the future-schema
        # rejection, so a newer database is never touched). Existing rows
        # are never rewritten; created only if absent.
        conn.execute("""CREATE TABLE IF NOT EXISTS vent_overrides (
            override_id TEXT PRIMARY KEY,
            farm TEXT NOT NULL,
            plot TEXT NOT NULL,
            scope TEXT NOT NULL,
            requested_position TEXT NOT NULL,
            operator TEXT NOT NULL,
            reason TEXT NOT NULL,
            status TEXT NOT NULL,
            version INTEGER NOT NULL,
            duration_s REAL NOT NULL,
            activated_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            released_at TEXT,
            created_by_event_id TEXT NOT NULL,
            payload TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS vent_override_events (
            event_id TEXT PRIMARY KEY,
            override_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            version INTEGER NOT NULL,
            at TEXT NOT NULL,
            payload TEXT NOT NULL
        )""")
        conn.execute("""CREATE INDEX IF NOT EXISTS idx_vent_override_events_by_override
            ON vent_override_events (override_id, version)""")

    def _ensure_pump_simulation_tables(self, conn):
        """Create (or verify) the M3-D pump-simulation ledger tables.

        Backward-compatible, additive-only migration: databases created by the
        accepted M3-C version gain these new tables on open. No destructive
        migration is performed and existing tables are never touched.

        The ledger is a SEPARATE software-only simulation accounting boundary.
        It is never the confirmed-delivery ledger: simulated deliveries are
        permanently marked simulated and are never written to irrigation_events
        (which records measured physically-delivered water).
        """
        conn.execute("""CREATE TABLE IF NOT EXISTS pump_simulation_operations (
            operation_id TEXT PRIMARY KEY,
            resource_key TEXT NOT NULL,
            farm TEXT,
            plot TEXT,
            crop TEXT NOT NULL,
            medium TEXT NOT NULL,
            method TEXT NOT NULL,
            environment TEXT NOT NULL,
            status TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 0,
            proposed_dose_ml REAL NOT NULL,
            estimated_run_s REAL NOT NULL,
            nominal_flow_ml_per_min REAL NOT NULL,
            reservation_ml REAL NOT NULL DEFAULT 0,
            delivered_ml REAL NOT NULL DEFAULT 0,
            uncertain_ml REAL NOT NULL DEFAULT 0,
            created_by_event_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            cycle_number INTEGER NOT NULL DEFAULT 1,
            payload TEXT NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS pump_simulation_events (
            event_id TEXT PRIMARY KEY,
            operation_id TEXT NOT NULL,
            resource_key TEXT NOT NULL,
            event_type TEXT NOT NULL,
            expected_version INTEGER NOT NULL,
            timestamp_utc TEXT NOT NULL,
            outcome TEXT NOT NULL,
            cycle_number INTEGER NOT NULL DEFAULT 1,
            payload TEXT NOT NULL,
            FOREIGN KEY(operation_id) REFERENCES pump_simulation_operations(operation_id)
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pump_ops_resource ON pump_simulation_operations(resource_key, status)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pump_ops_created ON pump_simulation_operations(created_at)")
        # Server-governed simulated-resource limit policy (M3-D hardening, P0-6).
        # Limits are synthetic software parameters, never production
        # agricultural recommendations. One policy per stable farm/plot resource.
        conn.execute("""CREATE TABLE IF NOT EXISTS pump_simulation_policies (
            resource_key TEXT PRIMARY KEY,
            max_daily_ml REAL NOT NULL,
            max_cycle_ml REAL NOT NULL,
            max_run_s REAL NOT NULL,
            nominal_flow_ml_per_min REAL NOT NULL,
            tolerance_pct REAL NOT NULL DEFAULT 15.0,
            configured_by_event_id TEXT NOT NULL,
            configured_at TEXT NOT NULL,
            changes_audit TEXT NOT NULL DEFAULT '[]'
        )""")
        self._ensure_policy_columns(conn)
        self._ensure_operation_cycle_column(conn)
        self._ensure_events_cycle_column(conn)
        self._ensure_pump_stop_authorizations(conn)
        # Separate admission evidence distinguishes normal owner admission from a
        # lone raw authorization row. Neither table is dispatch authority by itself.
        conn.execute("""CREATE TABLE IF NOT EXISTS pump_stop_admissions (
            authorization_id TEXT PRIMARY KEY NOT NULL,
            admission_digest TEXT NOT NULL,
            FOREIGN KEY(authorization_id) REFERENCES pump_stop_authorizations(authorization_id)
        )""")
        admission_cols = conn.execute('PRAGMA table_info(pump_stop_admissions)').fetchall()
        if [(r['name'], r['type'], r['notnull'], r['pk']) for r in admission_cols] != [
                ('authorization_id', 'TEXT', 1, 1), ('admission_digest', 'TEXT', 1, 0)]:
            raise PersistenceError('incompatible pump stop admission storage')
        admission_fk = conn.execute('PRAGMA foreign_key_list(pump_stop_admissions)').fetchall()
        if not any(r['table'] == 'pump_stop_authorizations' and r['from'] == 'authorization_id'
                   and r['to'] == 'authorization_id' for r in admission_fk):
            raise PersistenceError('pump stop admission foreign key missing')
        self._ensure_pump_stop_bindings(conn)
        self._ensure_pump_stop_publication_admissions(conn)
        self._ensure_pump_stop_publication_consumptions(conn)
        self._ensure_pump_stop_receipt_provenance(conn)
        self._ensure_pump_measurement_provenance(conn)
        # M3-D irrigation-cycle lifecycle (P0-5): one persisted record per
        # (resource, cycle_number). The cycle is the coherent accounting unit
        # distinguishing lifetime quantities from the current cycle budget:
        # budget/identity/usage/completion/unresolved uncertainty are never
        # conflated.
        conn.execute("""CREATE TABLE IF NOT EXISTS pump_simulation_cycles (
            resource_key TEXT NOT NULL,
            cycle_number INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            budget_ml REAL NOT NULL,
            wait_s REAL NOT NULL DEFAULT 0,
            opened_at TEXT NOT NULL,
            closed_at TEXT,
            completion_reason TEXT,
            unresolved_uncertainty_ml REAL NOT NULL DEFAULT 0,
            notes TEXT,
            PRIMARY KEY (resource_key, cycle_number)
        )""")

    def _ensure_pump_stop_bindings(self, conn):
        """Owner-only immutable binding and possible-send intent, not a send."""
        statements = {
            'pump_stop_command_bindings': """CREATE TABLE IF NOT EXISTS pump_stop_command_bindings (
                authorization_id TEXT PRIMARY KEY NOT NULL,
                command_id TEXT NOT NULL UNIQUE,
                wire_sha256 TEXT NOT NULL CHECK(length(wire_sha256)=64 AND wire_sha256 NOT GLOB '*[^0-9a-f]*'),
                authority_revision INTEGER NOT NULL CHECK(typeof(authority_revision)='integer' AND authority_revision>0),
                session_id TEXT NOT NULL,
                bound_at_utc TEXT NOT NULL,
                FOREIGN KEY(authorization_id) REFERENCES pump_stop_authorizations(authorization_id)
            )""",
            'pump_stop_publication_intents': """CREATE TABLE IF NOT EXISTS pump_stop_publication_intents (
                authorization_id TEXT PRIMARY KEY NOT NULL,
                attempt_no INTEGER NOT NULL CHECK(typeof(attempt_no)='integer' AND attempt_no>0),
                owner_token_sha256 TEXT NOT NULL CHECK(length(owner_token_sha256)=64 AND owner_token_sha256 NOT GLOB '*[^0-9a-f]*'),
                entered_at_utc TEXT NOT NULL,
                FOREIGN KEY(authorization_id) REFERENCES pump_stop_command_bindings(authorization_id)
            )""",
        }
        for table in tuple(statements):
            for action in ('UPDATE', 'DELETE'):
                name = table + '_no_' + action.lower()
                statements[name] = (f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {action} ON {table} "
                                    "BEGIN SELECT RAISE(ABORT, 'immutable stop evidence'); END")
        statements['pump_stop_command_bindings_no_replace'] = (
            "CREATE TRIGGER IF NOT EXISTS pump_stop_command_bindings_no_replace "
            "BEFORE INSERT ON pump_stop_command_bindings "
            "WHEN EXISTS(SELECT 1 FROM pump_stop_command_bindings WHERE "
            "authorization_id=NEW.authorization_id OR command_id=NEW.command_id) "
            "BEGIN SELECT RAISE(ABORT, 'immutable stop evidence'); END")
        statements['pump_stop_publication_intents_no_replace'] = (
            "CREATE TRIGGER IF NOT EXISTS pump_stop_publication_intents_no_replace "
            "BEFORE INSERT ON pump_stop_publication_intents "
            "WHEN EXISTS(SELECT 1 FROM pump_stop_publication_intents WHERE "
            "authorization_id=NEW.authorization_id) "
            "BEGIN SELECT RAISE(ABORT, 'immutable stop evidence'); END")
        # Exact DDL validation refuses partial uniqueness, missing FKs/checks and
        # substituted triggers. Never bless or modify incompatible existing data.
        # SQLite stores the submitted CREATE statement without its optional
        # IF NOT EXISTS clause. Compare that exact stored representation; case
        # and whitespace inside SQL literals (including GLOB patterns) matter.
        def stored_ddl(sql):
            return sql.replace(' IF NOT EXISTS ', ' ', 1)
        table_names = ('pump_stop_command_bindings', 'pump_stop_publication_intents')
        present = [conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
                   is not None for name in table_names]
        if any(present) and not all(present):
            raise PersistenceError('incomplete pump stop binding storage')
        for name, ddl in statements.items():
            existing = conn.execute('SELECT sql FROM sqlite_master WHERE name=?', (name,)).fetchone()
            if all(present) and existing is None:
                raise PersistenceError(f'missing pump stop binding schema {name}')
            if existing is not None and existing['sql'] != stored_ddl(ddl):
                raise PersistenceError(f'incompatible pump stop binding schema {name}')
            conn.execute(ddl)

    def _ensure_pump_stop_publication_admissions(self, conn):
        """Add a strictly immutable owner publication admission; not a send."""
        table = 'pump_stop_publication_admissions'
        statements = {
            table: """CREATE TABLE IF NOT EXISTS pump_stop_publication_admissions (
                authorization_id TEXT PRIMARY KEY NOT NULL,
                command_id TEXT NOT NULL UNIQUE,
                wire_sha256 TEXT NOT NULL CHECK(length(wire_sha256)=64 AND wire_sha256 NOT GLOB '*[^0-9a-f]*'),
                wrapper_sha256 TEXT NOT NULL CHECK(length(wrapper_sha256)=64 AND wrapper_sha256 NOT GLOB '*[^0-9a-f]*'),
                attempt_no INTEGER NOT NULL CHECK(typeof(attempt_no)='integer' AND attempt_no>0),
                owner_token_sha256 TEXT NOT NULL CHECK(length(owner_token_sha256)=64 AND owner_token_sha256 NOT GLOB '*[^0-9a-f]*'),
                reserved_at_utc TEXT NOT NULL,
                admitted_at_utc TEXT NOT NULL,
                FOREIGN KEY(authorization_id) REFERENCES pump_stop_publication_intents(authorization_id)
            )""",
        }
        for action in ('UPDATE','DELETE'):
            name=table+'_no_'+action.lower()
            statements[name]=(f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {action} ON {table} "
                              "BEGIN SELECT RAISE(ABORT, 'immutable stop evidence'); END")
        name=table+'_no_replace'
        statements[name]=(f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE INSERT ON {table} "
            f"WHEN EXISTS(SELECT 1 FROM {table} WHERE authorization_id=NEW.authorization_id OR command_id=NEW.command_id) "
            "BEGIN SELECT RAISE(ABORT, 'immutable stop evidence'); END")
        present=conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone() is not None
        for name,ddl in statements.items():
            existing=conn.execute('SELECT sql FROM sqlite_master WHERE name=?',(name,)).fetchone()
            if present and existing is None:
                raise PersistenceError(f'missing pump stop publication admission schema {name}')
            if existing is not None and existing['sql'] != ddl.replace(' IF NOT EXISTS ',' ',1):
                raise PersistenceError(f'incompatible pump stop publication admission schema {name}')
            conn.execute(ddl)

    def _ensure_pump_stop_publication_consumptions(self, conn):
        """Immutable one-shot handoff evidence; never an execution receipt."""
        table = 'pump_stop_publication_consumptions'
        statements = {
            table: """CREATE TABLE IF NOT EXISTS pump_stop_publication_consumptions (
                authorization_id TEXT PRIMARY KEY NOT NULL,
                command_id TEXT NOT NULL UNIQUE,
                consumed_at_utc TEXT NOT NULL,
                FOREIGN KEY(authorization_id) REFERENCES pump_stop_publication_admissions(authorization_id)
            )""",
        }
        for action in ('UPDATE', 'DELETE'):
            name = table + '_no_' + action.lower()
            statements[name] = (f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {action} ON {table} "
                                "BEGIN SELECT RAISE(ABORT, 'immutable stop consumption'); END")
        name = table + '_no_replace'
        statements[name] = (f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE INSERT ON {table} "
            f"WHEN EXISTS(SELECT 1 FROM {table} WHERE authorization_id=NEW.authorization_id OR command_id=NEW.command_id) "
            "BEGIN SELECT RAISE(ABORT, 'stop admission already consumed'); END")
        present = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None
        for name, ddl in statements.items():
            existing = conn.execute('SELECT sql FROM sqlite_master WHERE name=?', (name,)).fetchone()
            if present and existing is None:
                raise PersistenceError(f'missing pump stop consumption schema {name}')
            if existing is not None and existing['sql'] != ddl.replace(' IF NOT EXISTS ', ' ', 1):
                raise PersistenceError(f'incompatible pump stop consumption schema {name}')
            conn.execute(ddl)

    def _ensure_pump_stop_receipt_provenance(self, conn):
        """Add versioned immutable gateway evidence; never alter F03 receipts."""
        table = 'pump_stop_receipt_provenance'
        statements = {table: """CREATE TABLE IF NOT EXISTS pump_stop_receipt_provenance (
            receipt_id TEXT PRIMARY KEY NOT NULL,
            command_id TEXT NOT NULL UNIQUE,
            version INTEGER NOT NULL CHECK(version=1),
            raw_message BLOB NOT NULL,
            evidence_json TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256)=64),
            authorization_id TEXT NOT NULL,
            FOREIGN KEY(authorization_id) REFERENCES pump_stop_publication_consumptions(authorization_id)
        )"""}
        for action in ('UPDATE', 'DELETE'):
            name = table + '_no_' + action.lower()
            statements[name] = (f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {action} ON {table} "
                                "BEGIN SELECT RAISE(ABORT, 'immutable receipt provenance'); END")
        name = table + '_no_replace'
        statements[name] = (f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE INSERT ON {table} "
            f"WHEN EXISTS(SELECT 1 FROM {table} WHERE receipt_id=NEW.receipt_id OR command_id=NEW.command_id) "
            "BEGIN SELECT RAISE(ABORT, 'receipt provenance conflict'); END")
        present = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None
        for name, ddl in statements.items():
            existing = conn.execute('SELECT sql FROM sqlite_master WHERE name=?', (name,)).fetchone()
            if present and existing is None:
                raise PersistenceError(f'missing stop receipt provenance schema {name}')
            if existing is not None and existing['sql'] != ddl.replace(' IF NOT EXISTS ', ' ', 1):
                raise PersistenceError(f'incompatible stop receipt provenance schema {name}')
            conn.execute(ddl)

    def _ensure_pump_measurement_provenance(self, conn):
        """Immutable supplemental broker evidence; no F03 receipt is rewritten."""
        table='pump_measurement_provenance'
        statements={table: """CREATE TABLE IF NOT EXISTS pump_measurement_provenance (
            receipt_id TEXT PRIMARY KEY NOT NULL,
            run_command_id TEXT NOT NULL UNIQUE,
            stop_command_id TEXT NOT NULL,
            authorization_id TEXT NOT NULL,
            version INTEGER NOT NULL CHECK(version=1),
            raw_message BLOB NOT NULL,
            evidence_json TEXT NOT NULL,
            evidence_sha256 TEXT NOT NULL CHECK(length(evidence_sha256)=64),
            FOREIGN KEY(authorization_id) REFERENCES pump_stop_publication_consumptions(authorization_id)
        )"""}
        for action in ('UPDATE','DELETE'):
            name=table+'_no_'+action.lower()
            statements[name]=(f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE {action} ON {table} "
                              "BEGIN SELECT RAISE(ABORT, 'immutable measurement provenance'); END")
        name=table+'_no_replace'
        statements[name]=(f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE INSERT ON {table} "
            f"WHEN EXISTS(SELECT 1 FROM {table} WHERE receipt_id=NEW.receipt_id OR run_command_id=NEW.run_command_id) "
            "BEGIN SELECT RAISE(ABORT, 'measurement provenance conflict'); END")
        present=conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone() is not None
        for name,ddl in statements.items():
            old=conn.execute('SELECT sql FROM sqlite_master WHERE name=?',(name,)).fetchone()
            if present and old is None:
                raise PersistenceError(f'missing measurement provenance schema {name}')
            if old is not None and old['sql']!=ddl.replace(' IF NOT EXISTS ',' ',1):
                raise PersistenceError(f'incompatible measurement provenance schema {name}')
            conn.execute(ddl)

    def _ensure_pump_stop_authorizations(self, conn):
        """Add inert owner-specific stop-intent storage without altering events.

        Presence of a row is not yet dispatch authority. F04's stop gate remains
        closed until owner validation, lifecycle fencing, and recovery are implemented.
        This does not use PRAGMA user_version, which belongs to vent migrations.
        """
        conn.execute("""CREATE TABLE IF NOT EXISTS pump_stop_authorizations (
            authorization_id TEXT PRIMARY KEY NOT NULL,
            request_key TEXT NOT NULL UNIQUE,
            run_command_id TEXT NOT NULL,
            device_operation_id TEXT NOT NULL,
            domain_operation_id TEXT NOT NULL,
            owner_version INTEGER NOT NULL CHECK(owner_version > 0),
            creation_event_id TEXT NOT NULL,
            resource_key TEXT NOT NULL,
            deployment_mode TEXT NOT NULL,
            deployment_environment TEXT NOT NULL,
            tenant_id TEXT NOT NULL,
            node_id TEXT NOT NULL,
            issuance_session_id TEXT NOT NULL,
            expires_at_utc TEXT NOT NULL,
            request_digest TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN
                ('authorized','queued','possibly_sent','observed','invalidated','resolved')),
            created_at_utc TEXT NOT NULL,
            FOREIGN KEY(domain_operation_id) REFERENCES pump_simulation_operations(operation_id)
        )""")
        # Refuse incompatible pre-existing storage; never silently adopt it as
        # an owner authority or rewrite a table that may contain someone else's data.
        columns = conn.execute('PRAGMA table_info(pump_stop_authorizations)').fetchall()
        actual = [(row['name'], row['type'], row['notnull'], row['pk']) for row in columns]
        names = ['authorization_id', 'request_key', 'run_command_id', 'device_operation_id',
                 'domain_operation_id', 'owner_version', 'creation_event_id', 'resource_key',
                 'deployment_mode', 'deployment_environment', 'tenant_id', 'node_id',
                 'issuance_session_id', 'expires_at_utc', 'request_digest', 'state',
                 'created_at_utc']
        expected = [(name, 'INTEGER' if name == 'owner_version' else 'TEXT', 1,
                     1 if name == 'authorization_id' else 0) for name in names]
        if actual != expected:
            raise PersistenceError('incompatible pump stop authorization storage')
        ddl = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND "
                           "name='pump_stop_authorizations'").fetchone()['sql'].lower()
        normalized = ''.join(ddl.split()).replace('"', '').replace('`', '')
        if ('check(owner_version>0)' not in normalized or
                "check(statein('authorized','queued','possibly_sent','observed','invalidated','resolved'))"
                not in normalized):
            raise PersistenceError('pump stop authorization constraints missing')
        keys = conn.execute('PRAGMA foreign_key_list(pump_stop_authorizations)').fetchall()
        if not any(row['table'] == 'pump_simulation_operations'
                   and row['from'] == 'domain_operation_id' and row['to'] == 'operation_id'
                   for row in keys):
            raise PersistenceError('pump stop authorization foreign key missing')
        unique_request = False
        for idx in conn.execute('PRAGMA index_list(pump_stop_authorizations)').fetchall():
            # A partial unique index does not constrain all authorization states.
            # Require an ordinary, unconditional single-column BINARY key.
            if idx['unique'] and not idx['partial']:
                cols = conn.execute('SELECT name, coll, key FROM pragma_index_xinfo(?) ORDER BY seqno',
                                    (idx['name'],)).fetchall()
                keys = [(r['name'], r['coll']) for r in cols if r['key']]
                if keys == [('request_key', 'BINARY')]:
                    unique_request = True
        if not unique_request:
            raise PersistenceError('pump stop authorization request uniqueness missing')

    def _ensure_policy_columns(self, conn):
        """Additive policy-column migration: the original policy table gains the
        authorized-safety-constraint columns without touching existing data.
        Every new column is NOT NULL-defaulted from its fail-closed value so
        existing rows remain valid."""
        rows = conn.execute("PRAGMA table_info(pump_simulation_policies)").fetchall()
        cols = [row[1] for row in rows]
        additions = (
            ("low_tank_pct", "REAL NOT NULL DEFAULT 5.0"),
            ("tank_max_age_s", "REAL NOT NULL DEFAULT 600"),
            ("wait_s", "REAL NOT NULL DEFAULT 300"),
            ("min_response_pct", "REAL NOT NULL DEFAULT 0.5"),
        )
        for name, coldef in additions:
            if name not in cols:
                conn.execute(f"ALTER TABLE pump_simulation_policies ADD COLUMN {name} {coldef}")

    def _ensure_operation_cycle_column(self, conn):
        """Additive-only cycle_number backfill migration.

        databases created by the accepted M3-D schema gain the cycle_number
        column; existing rows are backfilled from their stored payload so the
        column always mirrors the authoritative ledger record.
        """
        rows = conn.execute("PRAGMA table_info(pump_simulation_operations)").fetchall()
        cols = [row[1] for row in rows]
        if "cycle_number" not in cols:
            conn.execute("ALTER TABLE pump_simulation_operations ADD COLUMN cycle_number INTEGER NOT NULL DEFAULT 1")
        for row in conn.execute(
            "SELECT operation_id, payload FROM pump_simulation_operations"
        ).fetchall():
            try:
                payload = json.loads(row["payload"] or "{}")
                cn = int(payload.get("cycle_number", 1)) if isinstance(payload, dict) else 1
            except Exception:
                cn = 1
            conn.execute(
                "UPDATE pump_simulation_operations SET cycle_number=? WHERE operation_id=?",
                (cn, row["operation_id"]),
            )

    @staticmethod
    def _aware_timestamp(value: Any, field: str) -> datetime:
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"{field} must be ISO-8601") from exc
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field} must include timezone information")
        return value

    def _ensure_events_cycle_column(self, conn):
        """Additive-only cycle_number backfill migration for events.

        Existing event rows carry no reliable cycle provenance (transition
        payloads predate the column), so they default to 1; new inserts always
        carry the binding cycle. Because the column carries a NOT NULL default,
        the ledger remains complete without rewriting historical meaning.
        """
        rows = conn.execute("PRAGMA table_info(pump_simulation_events)").fetchall()
        cols = [row[1] for row in rows]
        if "cycle_number" not in cols:
            conn.execute("ALTER TABLE pump_simulation_events ADD COLUMN cycle_number INTEGER NOT NULL DEFAULT 1")
        conn.execute(
            "UPDATE pump_simulation_events SET cycle_number = 1 WHERE cycle_number IS NULL OR cycle_number < 1"
        )

    def _ensure_light_samples_table(self, conn):
        """Create or migrate the light_samples table.

        Scope model: light samples are keyed by (kind, timestamp_utc) plus an
        optional explicit farm/plot scope. Omitting both selects the legacy
        unscoped (empty-string) key, preserving older integrations. The
        migration is data-preserving and idempotent.
        """
        rows = conn.execute("PRAGMA table_info(light_samples)").fetchall()
        cols = [row[1] for row in rows]
        if "farm" in cols and "plot" in cols:
            return
        if not cols:
            conn.execute("""CREATE TABLE light_samples (
                kind TEXT NOT NULL CHECK(kind IN ('ppfd','lux')),
                timestamp_utc TEXT NOT NULL,
                farm TEXT NOT NULL DEFAULT '',
                plot TEXT NOT NULL DEFAULT '',
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY(kind, timestamp_utc, farm, plot)
            )""")
            return
        # Legacy shape: (kind, timestamp_utc) PK without scope columns.
        conn.execute("""CREATE TABLE light_samples_mig (
            kind TEXT NOT NULL CHECK(kind IN ('ppfd','lux')),
            timestamp_utc TEXT NOT NULL,
            farm TEXT NOT NULL DEFAULT '',
            plot TEXT NOT NULL DEFAULT '',
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY(kind, timestamp_utc, farm, plot)
        )""")
        conn.execute("""INSERT INTO light_samples_mig (kind, timestamp_utc, farm, plot, payload, created_at)
                       SELECT kind, timestamp_utc, '', '', payload, created_at FROM light_samples""")
        conn.execute("DROP TABLE light_samples")
        conn.execute("ALTER TABLE light_samples_mig RENAME TO light_samples")

    @staticmethod
    def _scope(farm, plot):
        if farm is not None and (not isinstance(farm, str) or not farm.strip()):
            raise ValueError("farm must be a non-empty string when provided")
        if plot is not None and (not isinstance(plot, str) or not plot.strip()):
            raise ValueError("plot must be a non-empty string when provided")
        farm_s = (farm or "").strip().lower()
        plot_s = (plot or "").strip().lower()
        return farm_s, plot_s

    def _scope_filter(self, conn, farm, plot):
        farm_s, plot_s = self._scope(farm, plot)
        return (farm_s, plot_s)

    def add_light_samples(self, kind: str, samples: list[dict[str, Any]],
                           farm: str | None = None, plot: str | None = None) -> int:
        if kind not in {"ppfd", "lux"}:
            raise ValueError("light kind must be ppfd or lux")
        if not isinstance(samples, list):
            raise ValueError("light samples must be a list")
        farm_s, plot_s = self._scope(farm, plot)
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        retention_cutoff = (now_dt - timedelta(days=30)).isoformat(timespec="microseconds")
        inserted = 0
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM light_samples WHERE timestamp_utc < ?", (retention_cutoff,))
            for i, sample in enumerate(samples):
                if not isinstance(sample, dict):
                    raise ValueError(f"light sample {i} must be an object")
                ts = self._aware_timestamp(sample.get("timestamp"), f"light sample {i}.timestamp")
                # Normalize the key to UTC, while preserving original timestamp in payload.
                ts_utc = ts.astimezone(timezone.utc).isoformat(timespec="microseconds")
                payload = json.dumps(sample, ensure_ascii=False, allow_nan=False)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO light_samples(kind,timestamp_utc,farm,plot,payload,created_at) VALUES(?,?,?,?,?,?)",
                    (kind, ts_utc, farm_s, plot_s, payload, now),
                )
                inserted += cur.rowcount
                # A duplicate timestamp is idempotent. Do not silently replace an earlier measurement.
        return inserted

    def event_is_missing(self, event_id: str) -> bool:
        """Test/verification helper: True if the immutable event log does NOT contain event_id."""
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT 1 FROM irrigation_events WHERE event_id=?", (event_id,)).fetchone()
        return row is None

    def get_light_samples(self, kind: str, local_date, tzinfo, *, since=None, until=None,
                           farm: str | None = None, plot: str | None = None) -> list[dict[str, Any]]:
        if kind not in {"ppfd", "lux"}:
            raise ValueError("light kind must be ppfd or lux")
        farm_s, plot_s = self._scope(farm, plot)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT payload FROM light_samples WHERE kind=? AND farm=? AND plot=? ORDER BY timestamp_utc",
                (kind, farm_s, plot_s),
            ).fetchall()
        start = self._aware_timestamp(since, "since") if since is not None else None
        end = self._aware_timestamp(until, "until") if until is not None else None
        result = []
        for row in rows:
            item = json.loads(row["payload"])
            ts = self._aware_timestamp(item["timestamp"], "stored timestamp")
            if start is not None or end is not None:
                if start is not None and ts.astimezone(timezone.utc) < start.astimezone(timezone.utc):
                    continue
                if end is not None and ts.astimezone(timezone.utc) > end.astimezone(timezone.utc):
                    continue
                result.append(item)
            elif ts.astimezone(tzinfo).date() == local_date:
                result.append(item)
        return result

    @staticmethod
    def irrigation_key(crop: str, medium: str | None, method: str | None,
                       farm: str | None = None, plot: str | None = None) -> str:
        if not crop or not isinstance(crop, str):
            raise ValueError("crop is required for irrigation state")
        parts = [crop.strip().lower(), (medium or "").strip().lower(),
                 (method or "").strip().lower()]
        if farm:
            if not isinstance(farm, str) or not farm.strip():
                raise ValueError("farm must be a non-empty string when provided")
            parts.append(f"farm={farm.strip().lower()}")
        if plot:
            if not isinstance(plot, str) or not plot.strip():
                raise ValueError("plot must be a non-empty string when provided")
            parts.append(f"plot={plot.strip().lower()}")
        return "|".join(parts)

    @staticmethod
    def validate_irrigation_state(state: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(state, dict):
            raise ValueError("irrigation state must be an object")
        clean = dict(state)
        for key in ("daily_used_ml", "cycle_used_ml"):
            value = clean.get(key, 0)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or value < 0:
                raise ValueError(f"{key} must be a finite non-negative number")
            clean[key] = float(value)
        if not isinstance(clean.get("irrigating", False), bool):
            raise ValueError("irrigating must be boolean")
        if clean.get("last_dose_time") is not None:
            ts = GreenhouseStore._aware_timestamp(clean["last_dose_time"], "last_dose_time")
            dose = clean.get("last_dose_ml")
            if isinstance(dose, bool) or not isinstance(dose, (int, float)) or not math.isfinite(float(dose)) or dose <= 0:
                raise ValueError("last_dose_ml must be finite and positive when last_dose_time is set")
            clean["last_dose_time"] = ts.isoformat()
            clean["last_dose_ml"] = float(dose)
        clean.setdefault("irrigating", False)
        clean["duplicate"] = False
        return clean

    def get_irrigation_state(self, crop: str, medium: str | None, method: str | None, local_date,
                              farm: str | None = None, plot: str | None = None,
                              timezone=None) -> dict[str, Any] | None:
        """Return the authoritative irrigation state for the requested day.

        Pure read — this method NEVER mutates the store. A read or future-dated
        query cannot rewrite authoritative irrigation history or reset usage
        (M1-B + P0-1, corrected).

        Read semantics:
          * no persisted state      -> None (caller owns the honest empty baseline)
          * requested day == saved  -> the persisted state, verbatim
          * requested day older     -> the persisted state, flagged
            `requested_date_before_authoritative` (never resets usage)
          * requested day newer     -> a read-only DERIVED view (empty day,
            `daily_used_ml=0.0`, `daily_date=<requested day>`) returned in memory;
            the persisted authoritative record is untouched. Cycle totals and
            last-dose history are preserved on the view. An empty-but-fresher
            day is the legitimate rollover semantic; it is never written.

        Rollover is derived only from the trusted trusted clock and event-derived
        state; incoming timestamps/offsets/host-local time are never trusted.
        Future-dated requested days are reported with `future_date_not_trusted`
        and are never persisted either.
        """
        tz = self._effective_tz(timezone)
        # A caller may pass a tz-aware datetime as `local_date`; it is converted
        # to the trusted zone (P0-1). A plain `date` is already a trusted-zone
        # calendar day and is used as-is.
        if isinstance(local_date, datetime):
            if local_date.tzinfo is None or local_date.utcoffset() is None:
                raise ValueError("local_date must include timezone information when passed as a datetime")
            local_date = local_date.astimezone(tz).date()
        if local_date is not None and not hasattr(local_date, "isoformat"):
            raise ValueError("local_date must be a date (or tz-aware datetime)")
        key = self.irrigation_key(crop, medium, method, farm=farm, plot=plot)
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT payload FROM irrigation_states WHERE state_key=?", (key,)).fetchone()
        if row is None:
            return None
        try:
            state = self.validate_irrigation_state(json.loads(row["payload"]))
        except (ValueError, TypeError) as exc:
            # Corrupt authoritative state is unavailable, never an empty baseline.
            raise PersistenceError("persisted irrigation state is unreadable or invalid") from exc
        saved_day = state.get("daily_date")
        requested_day = local_date.isoformat()
        if saved_day == requested_day:
            return state
        if saved_day and saved_day > requested_day:
            # Requested day is OLDER than the authoritative day: flag it, never
            # reset usage, never move the state backward.
            state["requested_date_before_authoritative"] = True
            state["requested_date"] = requested_day
            return state
        # Requested day is NEWER than the authoritative day (or the saved date
        # is missing/unparseable). The requested day was never recorded: return
        # a read-only derived view, never persist it. Last-dose history and
        # cycle totals are preserved verbatim on the view.
        today_day = datetime.now(_UTC).astimezone(tz).date().isoformat()
        view = dict(state)
        view["daily_used_ml"] = 0.0
        view["daily_date"] = requested_day
        view["rollover_pending"] = True
        view["state_basis"] = "read_only_derived"
        view["authoritative_date"] = saved_day
        view["requested_date"] = requested_day
        if requested_day > today_day:
            view["future_date_not_trusted"] = True
        return view

    def save_irrigation_state(self, crop: str, medium: str | None, method: str | None, state: dict[str, Any],
                              farm: str | None = None, plot: str | None = None) -> dict[str, Any]:
        key = self.irrigation_key(crop, medium, method, farm=farm, plot=plot)
        clean = self.validate_irrigation_state(state)
        clean.setdefault("daily_date", self._local_day(datetime.now(timezone.utc), self._tz))
        payload = json.dumps(clean, ensure_ascii=False, allow_nan=False)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute("""INSERT INTO irrigation_states(state_key,crop,medium,method,payload,updated_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(state_key) DO UPDATE SET
                payload=excluded.payload, updated_at=excluded.updated_at""",
                (key, crop, medium or "", method or "", payload, now))
        return clean

    def record_confirmed_irrigation(self, crop: str, medium: str | None, method: str | None,
                                    event_id: str, timestamp: Any, delivered_ml: float,
                                    moisture_vwc_pct: float | None = None,
                                    farm: str | None = None, plot: str | None = None,
                                    timezone=None) -> dict[str, Any]:
        """Record a confirmed physical delivery.

        M1-B policy (see module docstring): immutable events, deterministic
        ordering, no rollback of authoritative state. Returns the authoritative
        state with non-stored marker keys (``event_recorded``/``duplicate``)
        added; the stored payload never holds markers.

        P0-1 policy (see module docstring): the calendar day used for rollover
        and daily accumulation is derived in the effective trusted timezone,
        never from the incoming timestamp's own offset.
        """
        if not isinstance(event_id, str) or not event_id.strip():
            raise ConfirmedDeliveryInputError("event_id is required for idempotent irrigation recording")
        try:
            ts = self._aware_timestamp(timestamp, "timestamp")
        except ValueError as exc:
            raise ConfirmedDeliveryInputError(str(exc)) from exc
        if ts.astimezone(_UTC) > datetime.now(_UTC) + timedelta(seconds=60):
            raise ConfirmedDeliveryInputError("confirmed irrigation timestamp cannot be in the future")
        if isinstance(delivered_ml, bool) or not isinstance(delivered_ml, (int, float)) or not math.isfinite(float(delivered_ml)) or delivered_ml <= 0:
            raise ConfirmedDeliveryInputError("delivered_ml must be finite and positive")
        if moisture_vwc_pct is not None and (isinstance(moisture_vwc_pct, bool) or not isinstance(moisture_vwc_pct, (int, float)) or not math.isfinite(float(moisture_vwc_pct)) or not 0 <= moisture_vwc_pct <= 100):
            raise ConfirmedDeliveryInputError("moisture_vwc_pct must be between 0 and 100")
        tz = self._effective_tz(timezone)
        try:
            key = self.irrigation_key(crop, medium, method, farm=farm, plot=plot)
        except ValueError as exc:
            raise ConfirmedDeliveryInputError(str(exc)) from exc
        local_day = self._local_day(ts, tz)
        event_utc_iso = ts.astimezone(_UTC).isoformat()
        moisture = None if moisture_vwc_pct is None else float(moisture_vwc_pct)
        def stored_state(row):
            try:
                return self.validate_irrigation_state(json.loads(row["payload"]))
            except (ValueError, TypeError, KeyError, IndexError, OverflowError) as exc:
                raise CorruptIrrigationState("persisted irrigation state is invalid") from exc

        with self._lock, self._connect() as conn:
            # Serialize read-modify-write so concurrent API workers cannot count
            # the same confirmed delivery twice.
            conn.execute("BEGIN IMMEDIATE")
            event_row = conn.execute(
                "SELECT state_key, timestamp_utc, payload FROM irrigation_events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if event_row is not None:
                # Duplicate event ID: only a duplicate when it belongs to the same scope.
                if event_row["state_key"] != key:
                    raise ConfirmedDeliveryConflict(
                        "event_id %r is already recorded for a different farm/plot scope; "
                        "use a distinct event_id for this scope" % event_id
                    )
                try:
                    stored_payload = json.loads(event_row["payload"] or "{}")
                    stored_ts = self._aware_timestamp(event_row["timestamp_utc"], "stored event timestamp").astimezone(_UTC)
                    incoming_ts = ts.astimezone(_UTC)
                    identical = (
                        stored_ts == incoming_ts
                        and float(stored_payload.get("delivered_ml", 0)) == float(delivered_ml)
                        and (float(stored_payload["moisture_vwc_pct"]) if stored_payload.get("moisture_vwc_pct") is not None else None) == moisture
                    )
                except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
                    raise CorruptIrrigationState("persisted irrigation event is invalid") from exc
                row = conn.execute("SELECT payload FROM irrigation_states WHERE state_key=?", (key,)).fetchone()
                state = stored_state(row) if row else {}
                if identical:
                    return {**state, "duplicate": True,
                            "event_recorded": {"duplicate": True, "out_of_order": False, "note": None}}
                raise ConfirmedDeliveryConflict(
                    "event_id %r is already recorded with a different payload; "
                    "refusing to overwrite inconsistent delivery data" % event_id
                )
            row = conn.execute("SELECT payload FROM irrigation_states WHERE state_key=?", (key,)).fetchone()
            state = stored_state(row) if row else {
                "daily_used_ml": 0.0, "cycle_used_ml": 0.0, "irrigating": False,
                "daily_date": local_day,
            }
            state_last_dose_iso = state.get("last_dose_time")
            state_last_dose = None
            if state_last_dose_iso is not None:
                try:
                    state_last_dose = self._aware_timestamp(state_last_dose_iso, "state.last_dose_time")
                    state_last_dose = state_last_dose.astimezone(_UTC)
                except ValueError:
                    state_last_dose = None
            incoming_ts = ts.astimezone(_UTC)
            out_of_order = state_last_dose is not None and incoming_ts <= state_last_dose
            newer_than_current = state_last_dose is None or incoming_ts > state_last_dose

            if newer_than_current:
                # Normal, chronological application.
                if state.get("daily_date") != local_day:
                    state["daily_used_ml"] = 0.0
                state["daily_date"] = local_day
                state["daily_used_ml"] = float(state.get("daily_used_ml", 0.0)) + float(delivered_ml)
                state["cycle_used_ml"] = float(state.get("cycle_used_ml", 0.0)) + float(delivered_ml)
                state["last_dose_time"] = ts.isoformat()
                state["last_dose_ml"] = float(delivered_ml)
                state["irrigating"] = False
                if moisture is not None:
                    state["prev_moisture_vwc_pct"] = moisture
                note = None
            else:
                # Out-of-order delivery: recorded immutably, but never rolls back
                # current usage, last-dose time or cooldown semantics.
                if state.get("daily_date") == local_day:
                    # Same local day: accumulate the actual same-day consumption
                    # without reducing (or double counting) the authoritative figure.
                    state["daily_used_ml"] = float(state.get("daily_used_ml", 0.0)) + float(delivered_ml)
                state["cycle_used_ml"] = float(state.get("cycle_used_ml", 0.0)) + float(delivered_ml)
                if moisture is not None and state.get("prev_moisture_vwc_pct") is None:
                    state["prev_moisture_vwc_pct"] = moisture
                note = (
                    "out-of-order confirmed delivery recorded; authoritative daily/last-dose state preserved"
                )
            clean = self.validate_irrigation_state(state)
            payload = json.dumps(clean, ensure_ascii=False, allow_nan=False)
            conn.execute("""INSERT INTO irrigation_states(state_key,crop,medium,method,payload,updated_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(state_key) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at""",
                (key, crop, medium or "", method or "", payload, datetime.now(_UTC).isoformat()))
            event_payload = {"delivered_ml": float(delivered_ml)}
            if moisture is not None:
                event_payload["moisture_vwc_pct"] = moisture
            conn.execute("""INSERT INTO irrigation_events(event_id,state_key,timestamp_utc,payload)
                VALUES(?,?,?,?) ON CONFLICT(event_id) DO NOTHING""",
                         (event_id, key, event_utc_iso, json.dumps(event_payload, ensure_ascii=False, allow_nan=False)))
        return {**clean, "event_recorded": {
            "duplicate": False,
            "out_of_order": out_of_order,
            "note": note,
        }}
