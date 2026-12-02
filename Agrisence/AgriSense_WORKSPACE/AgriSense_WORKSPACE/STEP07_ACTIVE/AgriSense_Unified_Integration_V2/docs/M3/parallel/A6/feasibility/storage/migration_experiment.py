"""Isolated PROPOSED migration experiment. NOT a production migration.

Two source-derived plans are exercised:

G-PLAN (GreenhouseStore legacy v1 shape):
  * additive: create the exact source-defined vent_legacy_reconciliation table;
  * deterministic reconciliation of non-terminal legacy vent operations using
    the source's structural windowed-identity rule (no A/B assignment);
  * light_samples legacy (kind,timestamp_utc) -> scoped (kind,timestamp_utc,
    farm,plot) table rebuild exactly as services/persistence.py performs it;
  * stamp PRAGMA user_version=2 only after all steps.

I-PLAN (F02 IoT v1 -> v1+A6 scope shadow):
  * additive shadow mapping tables that do not alter existing IoT rows;
  * tenant scope bindings for users/devices are PROPOSED G01 entities;
  * idempotence marker in iot_schema_meta is deliberately NOT used because
    the pinned schema has CHECK(version=1); the experiment uses a separate
    marker table to preserve the exact authoritative schema.

No production migration registry is touched. Every plan runs only on
synthetic disposable databases created from pinned source DDL.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Callable

from feasibility.fixtures.builders import load_schema, logical_snapshot, digest_snapshot

TS = "2026-01-02T06:07:08Z"
VENT_NON_TERMINAL = ("awaiting_ack", "acknowledged", "moving", "result_pending")
VENT_PREFIX = "vent_v1:"


class MigrationError(RuntimeError):
    """A controlled migration state violation."""


def is_windowed_vent_identity(resource_key) -> bool:
    """Structural copy of the pinned source rule (persistence.py:296-323)."""
    if not isinstance(resource_key, str) or not resource_key.startswith(VENT_PREFIX):
        return False
    try:
        parts = json.loads(resource_key[len(VENT_PREFIX):])
    except Exception:
        return False
    if not isinstance(parts, list) or len(parts) != 3:
        return False
    farm, plot, window = parts
    return isinstance(farm, str) and bool(farm) and isinstance(plot, str) and bool(plot) and window in ("a", "b")


def _assert_legacy_greenhouse(conn: sqlite3.Connection) -> int:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > 2:
        raise MigrationError(f"future greenhouse user_version {version} rejected")
    required = {"irrigation_states", "irrigation_events", "vent_simulation_operations", "light_samples"}
    present = {r[0] for r in conn.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
    if not required <= present:
        raise MigrationError(f"missing legacy tables: {sorted(required - present)}")
    return version


def _light_columns(conn: sqlite3.Connection) -> list[str]:
    return [r[1] for r in conn.execute("PRAGMA table_info(light_samples)")]


def apply_greenhouse_plan(conn: sqlite3.Connection, *, fail_at: str | None = None) -> dict:
    """Idempotent additive plan. Caller owns transaction; no implicit commits."""
    version = _assert_legacy_greenhouse(conn)
    if version >= 2:
        # Same idempotent-restart convention as services/persistence.py.
        return {"already_current": True, "reconciliation_seeded": 0,
                "light_migrated": False, "version": version}
    result = {"already_current": False, "reconciliation_seeded": 0,
              "light_migrated": False, "version": None}
    ddl = load_schema()["greenhouse_legacy"]["ddl"]
    if "farm" not in _light_columns(conn):
        conn.execute(ddl["light_samples_scoped_target"])
        conn.execute(
            "INSERT INTO light_samples_mig (kind,timestamp_utc,farm,plot,payload,created_at) "
            "SELECT kind,timestamp_utc,'','',payload,created_at FROM light_samples"
        )
        if fail_at == "after_light_copy":
            raise MigrationError("injected failure after light copy")
        conn.execute("DROP TABLE light_samples")
        conn.execute("ALTER TABLE light_samples_mig RENAME TO light_samples")
        result["light_migrated"] = True
    elif _light_columns(conn) != ["kind", "timestamp_utc", "farm", "plot", "payload", "created_at"]:
        raise MigrationError("light_samples has unexpected partial/scoped shape")
    if fail_at == "after_light_migration":
        raise MigrationError("injected failure after light migration")

    conn.execute(ddl["vent_legacy_reconciliation"])
    placeholders = ",".join("?" for _ in VENT_NON_TERMINAL)
    rows = conn.execute(
        f"SELECT operation_id,resource_key FROM vent_simulation_operations WHERE status IN ({placeholders})",
        VENT_NON_TERMINAL,
    ).fetchall()
    candidates = [(op, TS, "active legacy operation at A6 isolated migration")
                  for op, key in rows if not is_windowed_vent_identity(key)]
    if candidates:
        before = conn.total_changes
        conn.executemany(
            "INSERT OR IGNORE INTO vent_legacy_reconciliation(operation_id,blocked_at,reason) VALUES(?,?,?)",
            candidates,
        )
        result["reconciliation_seeded"] = int(conn.total_changes - before)
    if fail_at == "after_reconciliation":
        raise MigrationError("injected failure after reconciliation")
    conn.execute("PRAGMA user_version=2")
    result["version"] = 2
    return result


def greenhouse_v2_invariants(conn: sqlite3.Connection, before: dict) -> dict:
    """Compare full logical state, allowing only additive/scoped changes."""
    after = logical_snapshot(conn)
    problems = []
    # Historical authoritative records must be byte-identical.
    for table in ("irrigation_states", "irrigation_events", "vent_simulation_states",
                  "vent_simulation_operations", "vent_simulation_events", "vent_overrides",
                  "vent_override_events", "pump_simulation_operations",
                  "pump_simulation_events", "pump_simulation_policies", "pump_simulation_cycles"):
        if before["tables"][table] != after["tables"][table]:
            problems.append(f"historical table changed: {table}")
    # Light rows preserve exact values; only scope key columns are added.
    old_light = before["tables"]["light_samples"]
    new_light = after["tables"]["light_samples"]
    expected_rows = [[r[0], r[1], "", "", r[2], r[3]] for r in old_light["rows"]]
    if new_light["columns"] != ["kind", "timestamp_utc", "farm", "plot", "payload", "created_at"]:
        problems.append("light_samples columns not exact scoped shape")
    if new_light["rows"] != expected_rows:
        problems.append("light_samples historical values changed")
    # Reconciliation rows are additive and only for legacy non-terminal operations.
    rec = after["tables"].get("vent_legacy_reconciliation")
    if rec is None:
        problems.append("missing reconciliation ledger")
    else:
        ids = {r[0] for r in rec["rows"]}
        if ids != {"op-vent-0002"}:
            problems.append(f"unexpected reconciliation ids {sorted(ids)}")
        if "op-vent-0001" in ids:
            problems.append("terminal operation was rewritten/blocked")
    if after["user_version"] != 2:
        problems.append("user_version not stamped 2")
    if conn.execute("PRAGMA foreign_key_check").fetchall():
        problems.append("foreign key violations after migration")
    if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        problems.append("integrity_check failed")
    return {"preserved": not problems, "problems": problems,
            "before_digest": digest_snapshot(before), "after_digest": digest_snapshot(after)}


# --- F02 IoT additive shadow scope plan (PROPOSED G01 entities) ---

IOT_SHADOW_DDL = [
    """CREATE TABLE IF NOT EXISTS a6_g01_principal_scope (
        mode TEXT NOT NULL,
        environment TEXT NOT NULL,
        principal_ref TEXT NOT NULL,
        tenant_id TEXT NOT NULL,
        farm_key TEXT NOT NULL,
        plot_key TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('owner','operator','viewer')),
        status TEXT NOT NULL CHECK(status IN ('active','revoked')),
        created_at_utc TEXT NOT NULL,
        PRIMARY KEY(mode,environment,principal_ref,tenant_id,farm_key,plot_key),
        FOREIGN KEY(mode,environment,tenant_id,farm_key,plot_key)
            REFERENCES iot_plot(mode,environment,tenant_id,farm_key,plot_key)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )""",
    """CREATE TABLE IF NOT EXISTS a6_g01_device_ownership (
        mode TEXT NOT NULL,
        environment TEXT NOT NULL,
        node_id TEXT NOT NULL,
        tenant_id TEXT NOT NULL,
        farm_key TEXT NOT NULL,
        plot_key TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('active','revoked')),
        enrolled_at_utc TEXT NOT NULL,
        PRIMARY KEY(mode,environment,node_id),
        FOREIGN KEY(mode,environment,node_id,tenant_id)
            REFERENCES iot_node(mode,environment,node_id,tenant_id)
            ON UPDATE RESTRICT ON DELETE RESTRICT,
        FOREIGN KEY(mode,environment,tenant_id,farm_key,plot_key)
            REFERENCES iot_plot(mode,environment,tenant_id,farm_key,plot_key)
            ON UPDATE RESTRICT ON DELETE RESTRICT
    )""",
    """CREATE TABLE IF NOT EXISTS a6_g01_migration_marker (
        plan TEXT PRIMARY KEY NOT NULL,
        version INTEGER NOT NULL,
        applied_at_utc TEXT NOT NULL
    )""",
]


EXPECTED_SHADOW_TABLES = {
    "a6_g01_principal_scope",
    "a6_g01_device_ownership",
    "a6_g01_migration_marker",
}


def _expected_shadow_reference() -> dict:
    """Build reference metadata by executing the declared experimental DDL.

    The reference is derived from IOT_SHADOW_DDL itself in an in-memory
    database. No production schema is consulted and no file is created.
    """
    from feasibility.common import isolation as _isolation
    ref = _isolation.connect_in_memory_reference(
        purpose="structural_reference_in_memory",
        test_identity="feasibility.storage.migration_experiment._expected_shadow_reference")
    try:
        for sql in IOT_SHADOW_DDL:
            ref.execute(sql)
        tables = {}
        for name in sorted(EXPECTED_SHADOW_TABLES):
            info = [tuple(r) for r in ref.execute(f'PRAGMA table_info("{name}")')]
            indexes = [tuple(r) for r in ref.execute(f'PRAGMA index_list("{name}")')]
            fks = [tuple(r) for r in ref.execute(f'PRAGMA foreign_key_list("{name}")')]
            sql = ref.execute(
                "SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (name,)
            ).fetchone()[0]
            tables[name] = {"table_info": info, "index_list": indexes,
                            "foreign_keys": fks, "sql": sql}
        return tables
    finally:
        ref.close()


def validate_shadow_structure(conn: sqlite3.Connection) -> dict:
    """R04: finite structural validation of the complete proposed shadow plan.

    Covers exact table set, columns, declared types, NOT NULL, primary-key
    semantics, uniqueness, foreign-key relationships and normalized declared
    DDL (including CHECK semantics). Derived from the declared experimental
    DDL; the authoritative F02 validator is untouched.
    """
    expected = _expected_shadow_reference()
    problems: list[str] = []
    actual_tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name LIKE 'a6_g01_%'")}
    if actual_tables != EXPECTED_SHADOW_TABLES:
        problems.append(f"shadow table set mismatch: expected {sorted(EXPECTED_SHADOW_TABLES)}, "
                        f"actual {sorted(actual_tables)}")
    for name, exp in expected.items():
        if name not in actual_tables:
            continue
        info = [tuple(r) for r in conn.execute(f'PRAGMA table_info("{name}")')]
        indexes = [tuple(r) for r in conn.execute(f'PRAGMA index_list("{name}")')]
        fks = [tuple(r) for r in conn.execute(f'PRAGMA foreign_key_list("{name}")')]
        sql_row = conn.execute(
            "SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (name,)
        ).fetchone()
        sql = sql_row[0] if sql_row else None
        # Normalize only whitespace: semantic tokens (types, nullability,
        # PK, UNIQUE, FK, CHECK) remain exact.
        norm = lambda value: " ".join(str(value).split())
        if info != exp["table_info"]:
            problems.append(f"{name}: column/type/nullability/PK metadata differs")
        if indexes != exp["index_list"]:
            problems.append(f"{name}: uniqueness/index metadata differs")
        if fks != exp["foreign_keys"]:
            problems.append(f"{name}: foreign-key relationship differs")
        if norm(sql) != norm(exp["sql"]):
            problems.append(f"{name}: declared DDL/CHECK semantics differ")
    extra_objects = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_schema WHERE name LIKE 'a6_g01_%' "
        "AND type IN ('index','trigger','view')")}
    if extra_objects:
        problems.append(f"unexpected auxiliary a6_g01 objects: {sorted(extra_objects)}")
    return {"valid": not problems, "problems": problems}


def validate_marker(conn: sqlite3.Connection) -> dict:
    try:
        row = conn.execute(
            "SELECT plan,version,applied_at_utc FROM a6_g01_migration_marker"
        ).fetchall()
    except sqlite3.Error as exc:
        return {"valid": False, "problems": [f"marker table malformed: {exc}"],
                "version": None}
    if (len(row) == 1 and row[0][0] == "a6-g01-scope-shadow"
            and isinstance(row[0][1], int) and row[0][1] != 1):
        return {"valid": False, "unsupported_version": True,
                "problems": [f"unsupported shadow plan version {row[0][1]}"],
                "version": row[0][1]}
    if row != [("a6-g01-scope-shadow", 1, TS)]:
        version = row[0][1] if row and len(row[0]) > 1 else None
        return {"valid": False, "problems": [f"unexpected migration marker rows {row!r}"],
                "version": version}
    return {"valid": True, "problems": [], "version": 1}


def validate_iot_shadow_plan(conn: sqlite3.Connection) -> dict:
    """Complete structural + marker validation required before idempotence."""
    structure = validate_shadow_structure(conn)
    marker = validate_marker(conn)
    source = expected_source_schema_objects(conn)
    problems = list(structure["problems"]) + list(marker["problems"])
    if not source["exact"]:
        problems.append(f"authoritative source schema mismatch: {source['mismatches'][:5]}")
    return {"valid": not problems, "problems": problems,
            "marker_version": marker.get("version")}


def apply_iot_shadow_plan(conn: sqlite3.Connection, *, fail_at: str | None = None) -> dict:
    """Additive PROPOSED G01 scope entities; never modifies existing IoT rows."""
    before_objects = {r[0] for r in conn.execute("SELECT name FROM sqlite_schema WHERE name LIKE 'a6_g01_%'")}
    if "a6_g01_migration_marker" in before_objects:
        marker = validate_marker(conn)
        if marker.get("unsupported_version"):
            raise MigrationError(f"unsupported shadow plan version {marker.get('version')}")
        if not marker["valid"]:
            raise MigrationError("invalid migration marker: " + "; ".join(marker["problems"]))
        row = conn.execute("SELECT version FROM a6_g01_migration_marker WHERE plan='a6-g01-scope-shadow'").fetchone()
        if row is None:
            raise MigrationError("partial marker table without plan row")
        if row[0] != 1:
            raise MigrationError(f"unsupported shadow plan version {row[0]}")
        verdict = validate_iot_shadow_plan(conn)
        if not verdict["valid"]:
            raise MigrationError(
                "marker present but complete shadow state invalid: " + "; ".join(verdict["problems"]))
        return {"already_applied": True, "version": row[0], "validated": True}
    if before_objects:
        raise MigrationError(f"inconsistent partial shadow state: {sorted(before_objects)}")
    for index, sql in enumerate(IOT_SHADOW_DDL):
        conn.execute(sql)
        if fail_at == f"shadow_ddl:{index}":
            raise MigrationError(f"injected failure at shadow_ddl:{index}")
    conn.execute(
        "INSERT INTO a6_g01_migration_marker(plan,version,applied_at_utc) VALUES('a6-g01-scope-shadow',1,?)",
        (TS,),
    )
    if fail_at == "after_shadow_marker":
        raise MigrationError("injected failure after shadow marker")
    verdict = validate_iot_shadow_plan(conn)
    if not verdict["valid"]:
        raise MigrationError("new shadow state failed structural validation: " + "; ".join(verdict["problems"]))
    return {"already_applied": False, "version": 1, "validated": True}


def iot_shadow_invariants(conn: sqlite3.Connection, before: dict) -> dict:
    after = logical_snapshot(conn)
    problems = []
    for table in before["tables"]:
        if before["tables"][table] != after["tables"].get(table):
            problems.append(f"authoritative IoT table changed: {table}")
    expected_new = {"a6_g01_principal_scope", "a6_g01_device_ownership", "a6_g01_migration_marker"}
    new_tables = set(after["tables"]) - set(before["tables"])
    if new_tables != expected_new:
        problems.append(f"unexpected new tables {sorted(new_tables)}")
    marker = after["tables"]["a6_g01_migration_marker"]["rows"]
    if marker != [["a6-g01-scope-shadow", 1, TS]]:
        problems.append(f"unexpected marker {marker}")
    if conn.execute("PRAGMA foreign_key_check").fetchall():
        problems.append("foreign key violations after shadow plan")
    return {"preserved": not problems, "problems": problems,
            "before_digest": digest_snapshot(before), "after_digest": digest_snapshot(after)}


def expected_source_schema_objects(conn: sqlite3.Connection) -> dict:
    """Compare migrated IoT schema objects to the exact pinned reference DDL."""
    spec = load_schema()["iot_v1"]
    actual = {r[0]: r[1] for r in conn.execute(
        "SELECT name,sql FROM sqlite_schema WHERE sql IS NOT NULL AND (name LIKE 'iot_%' OR name LIKE 'a6_g01_%')"
    )}
    missing = []
    for group in ("tables",):
        for name, sql in spec[group].items():
            if actual.get(name) != sql:
                missing.append(name)
    import re
    for sql in spec["indexes"] + spec["triggers"]:
        match = re.match(r"CREATE\s+(?:UNIQUE\s+)?(?:INDEX|TRIGGER)\s+([A-Za-z0-9_]+)", sql)
        if not match:
            missing.append(f"unparseable:{sql[:40]}")
        elif match.group(1) not in actual:
            missing.append(match.group(1))
    return {"exact": not missing, "mismatches": missing}
