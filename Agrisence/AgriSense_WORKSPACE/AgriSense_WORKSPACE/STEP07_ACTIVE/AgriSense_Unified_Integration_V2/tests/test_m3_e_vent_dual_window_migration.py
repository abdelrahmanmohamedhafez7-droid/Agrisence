"""CP03C-B: dual-window schema migration regressions.

Covers (owner decision D1 / plan CP03C-B exit evidence):
  - genuine pre-migration fixture integrity (frozen sha256 pins),
  - migration, restart and migration idempotency,
  - preservation of historical events, operations, versions and payloads,
  - active (ambiguous) legacy operations blocked pending reconciliation,
  - transactional rollback on injected migration failure,
  - pump/irrigation data preservation,
  - no fabricated window assignment (legacy records keep their identity).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from services.persistence import (
    GreenhouseStore,
    VENT_SCHEMA_VERSION,
    VENT_NON_TERMINAL_STATES,
)
from services.vent_simulation import NON_TERMINAL_STATES, TERMINAL_STATES

FIXTURES = Path(__file__).resolve().parent / "fixtures"

MOVING_SHA = "fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8"
AWAITING_SHA = "616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c"

VENT_TABLES = (
    "vent_simulation_states",
    "vent_simulation_operations",
    "vent_simulation_events",
)
ALL_TABLES = VENT_TABLES + (
    "pump_simulation_operations",
    "pump_simulation_events",
    "irrigation_states",
    "irrigation_events",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_fixture(name: str, tmp_path: Path) -> Path:
    src = FIXTURES / name
    dst = tmp_path / name
    shutil.copy(src, dst)
    return dst


def _dump(db_path: Path, table: str) -> list:
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
    finally:
        conn.close()
    return rows


def _user_version(db_path: Path) -> int:
    conn = sqlite3.connect(str(db_path))
    try:
        return int(conn.execute("PRAGMA user_version").fetchone()[0])
    finally:
        conn.close()


def _table_exists(db_path: Path, table: str) -> bool:
    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
            (table,),
        ).fetchone()
    finally:
        conn.close()
    return row is not None


def _blocked_ids(db_path: Path) -> list:
    conn = sqlite3.connect(str(db_path))
    try:
        rows = conn.execute(
            "SELECT operation_id FROM vent_legacy_reconciliation ORDER BY operation_id"
        ).fetchall()
    finally:
        conn.close()
    return [r[0] for r in rows]


# ---------------------------------------------------------------------------
# Fixture integrity (frozen pre-migration evidence)
# ---------------------------------------------------------------------------

def test_fixture_assets_are_frozen_pre_migration_schema(tmp_path):
    moving_source = FIXTURES / "vent_legacy_v1_moving.sqlite3"
    awaiting_source = FIXTURES / "vent_legacy_v1_awaiting.sqlite3"
    assert _sha256(moving_source) == MOVING_SHA
    assert _sha256(awaiting_source) == AWAITING_SHA
    # Open only per-test copies: the isolation plug-in blocks every SQLite
    # connection to shared workspace/owner paths, including fixture originals.
    moving = tmp_path / moving_source.name
    awaiting = tmp_path / awaiting_source.name
    shutil.copyfile(moving_source, moving)
    shutil.copyfile(awaiting_source, awaiting)
    assert _sha256(moving) == MOVING_SHA
    assert _sha256(awaiting) == AWAITING_SHA
    # Both are genuine v0 (pre-versioning) databases with nonempty history.
    assert _user_version(moving) == 0
    assert _user_version(awaiting) == 0
    assert not _table_exists(moving, "vent_legacy_reconciliation")
    assert len(_dump(moving, "vent_simulation_operations")) == 3
    assert len(_dump(moving, "vent_simulation_events")) == 12
    assert len(_dump(moving, "vent_simulation_states")) == 1
    assert len(_dump(awaiting, "vent_simulation_operations")) == 1
    assert len(_dump(awaiting, "vent_simulation_events")) == 2


# ---------------------------------------------------------------------------
# Migration + preservation + restart/idempotency
# ---------------------------------------------------------------------------

def test_migrates_moving_fixture_preserving_all_history(tmp_path):
    db = _copy_fixture("vent_legacy_v1_moving.sqlite3", tmp_path)
    pre = {t: _dump(db, t) for t in ALL_TABLES}
    assert _user_version(db) == 0

    store = GreenhouseStore(db)  # constructor runs the migration
    del store

    assert _user_version(db) == VENT_SCHEMA_VERSION
    # Every pre-existing row in every table is byte-identical after migration.
    for table in ALL_TABLES:
        assert _dump(db, table) == pre[table], f"{table} rows changed"
    # Only the moving operation is ambiguous/active and gets blocked.
    assert _blocked_ids(db) == ["vent-op-fx-c3"]
    # Terminal history is NOT blocked: confirmed (v5) and failed (v3) stay put.
    conn = sqlite3.connect(str(db))
    versions = dict(conn.execute(
        "SELECT operation_id, version FROM vent_simulation_operations"
    ).fetchall())
    statuses = dict(conn.execute(
        "SELECT operation_id, status FROM vent_simulation_operations"
    ).fetchall())
    conn.close()
    assert versions["vent-op-fx-c1"] == 5 and statuses["vent-op-fx-c1"] == "confirmed"
    assert versions["vent-op-fx-c2"] == 3 and statuses["vent-op-fx-c2"] == "failed"
    assert versions["vent-op-fx-c3"] == 3 and statuses["vent-op-fx-c3"] == "moving"


def test_migrates_awaiting_fixture_blocking_the_active_operation(tmp_path):
    db = _copy_fixture("vent_legacy_v1_awaiting.sqlite3", tmp_path)
    pre_events = _dump(db, "vent_simulation_events")
    store = GreenhouseStore(db)
    del store
    assert _user_version(db) == VENT_SCHEMA_VERSION
    assert _blocked_ids(db) == ["vent-op-fy-c1"]
    assert _dump(db, "vent_simulation_events") == pre_events
    conn = sqlite3.connect(str(db))
    status, version = conn.execute(
        "SELECT status, version FROM vent_simulation_operations"
    ).fetchone()
    conn.close()
    assert (status, version) == ("awaiting_ack", 1)


def test_restart_and_migration_idempotency(tmp_path):
    db = _copy_fixture("vent_legacy_v1_moving.sqlite3", tmp_path)
    GreenhouseStore(db)
    after_first = {t: _dump(db, t) for t in ALL_TABLES}
    blocked_first = _blocked_ids(db)

    # Reopen twice: restart must not re-migrate, re-seed or touch anything.
    for _ in range(2):
        store = GreenhouseStore(db)
        del store
    assert _user_version(db) == VENT_SCHEMA_VERSION
    assert _blocked_ids(db) == blocked_first
    for table in ALL_TABLES:
        assert _dump(db, table) == after_first[table], f"{table} changed on restart"


def test_migration_never_assigns_records_to_either_window(tmp_path):
    """D1: no silent window mapping — legacy records keep their original
    window-less identity and no window B state is fabricated."""
    db = _copy_fixture("vent_legacy_v1_moving.sqlite3", tmp_path)
    store = GreenhouseStore(db)
    del store
    conn = sqlite3.connect(str(db))
    state_keys = [r[0] for r in conn.execute(
        "SELECT resource_key FROM vent_simulation_states"
    ).fetchall()]
    op_keys = [r[0] for r in conn.execute(
        "SELECT DISTINCT resource_key FROM vent_simulation_operations"
    ).fetchall()]
    conn.close()
    # Every key stays the original 2-element legacy identity.
    for key in state_keys + op_keys:
        payload = key.split(":", 1)[1]
        assert len(json.loads(payload)) == 2, f"window assigned silently: {key}"
    assert len(state_keys) == 1  # exactly one legacy state row; no A, no B


def test_fresh_database_starts_at_v2_with_no_blocks(tmp_path):
    db = tmp_path / "fresh.sqlite3"
    store = GreenhouseStore(db)
    del store
    assert _user_version(db) == VENT_SCHEMA_VERSION
    assert _blocked_ids(db) == []
    # Idempotent on every subsequent open.
    GreenhouseStore(db)
    assert _user_version(db) == VENT_SCHEMA_VERSION
    assert _blocked_ids(db) == []


# ---------------------------------------------------------------------------
# Transactional rollback on injected migration failure
# ---------------------------------------------------------------------------

def test_injected_migration_failure_rolls_back_and_retries(tmp_path, monkeypatch):
    db = _copy_fixture("vent_legacy_v1_moving.sqlite3", tmp_path)
    pre = {t: _dump(db, t) for t in ALL_TABLES}

    def _boom(self, conn):
        raise RuntimeError("injected migration failure")

    monkeypatch.setattr(GreenhouseStore, "_seed_legacy_reconciliation", _boom)
    with pytest.raises(RuntimeError, match="injected migration failure"):
        GreenhouseStore(db)
    monkeypatch.undo()

    # Atomic rollback: the database is still pre-migration with history intact.
    assert _user_version(db) == 0
    assert not _table_exists(db, "vent_legacy_reconciliation")
    for table in ALL_TABLES:
        assert _dump(db, table) == pre[table], f"{table} changed after rollback"

    # The next open retries and completes the migration.
    store = GreenhouseStore(db)
    del store
    assert _user_version(db) == VENT_SCHEMA_VERSION
    assert _blocked_ids(db) == ["vent-op-fx-c3"]
    for table in ALL_TABLES:
        assert _dump(db, table) == pre[table]


# ---------------------------------------------------------------------------
# Pump / irrigation preservation (shared database)
# ---------------------------------------------------------------------------

def test_pump_and_irrigation_data_preserved_across_migration(tmp_path):
    db = _copy_fixture("vent_legacy_v1_moving.sqlite3", tmp_path)
    pre_pump_ops = _dump(db, "pump_simulation_operations")
    pre_pump_events = _dump(db, "pump_simulation_events")
    pre_irr_states = _dump(db, "irrigation_states")
    pre_irr_events = _dump(db, "irrigation_events")
    assert pre_pump_ops and pre_irr_states  # genuinely nonempty fixture

    store = GreenhouseStore(db)
    del store

    assert _dump(db, "pump_simulation_operations") == pre_pump_ops
    assert _dump(db, "pump_simulation_events") == pre_pump_events
    assert _dump(db, "irrigation_states") == pre_irr_states
    assert _dump(db, "irrigation_events") == pre_irr_events


# ---------------------------------------------------------------------------
# Status-tuple contract (persistence frozen copy vs service source of truth)
# ---------------------------------------------------------------------------

def test_persistence_status_tuples_match_vent_simulation():
    assert VENT_NON_TERMINAL_STATES == NON_TERMINAL_STATES
    assert set(VENT_NON_TERMINAL_STATES).isdisjoint(TERMINAL_STATES)
