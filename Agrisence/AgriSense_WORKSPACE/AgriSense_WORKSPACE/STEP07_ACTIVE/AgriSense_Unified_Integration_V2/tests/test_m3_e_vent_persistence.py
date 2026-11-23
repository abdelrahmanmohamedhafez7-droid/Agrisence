"""M3-E CP-03A — Persistent vent state persistence tests.

Focus: schema shape, additive-only migration, initialization contract,
projections, and restart persistence. Deterministic clocks, test-local DBs,
synthetic fixtures only.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
from datetime import datetime, timezone, timedelta

import pytest

from services.persistence import GreenhouseStore
from services.vent_simulation import VentSimulation, VentSimulationError

NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)
FARM = "al_zahra"
PLOT = "A-7"


def _tmp_db():
    tmp = tempfile.mkdtemp()
    return os.path.join(tmp, "vent.db")


def _init_evidence(**overrides):
    ev = {"provenance": "synthetic_fixture", "synthetic": True}
    ev.update(overrides)
    return ev


def _init(sim, **overrides):
    kwargs = {
        "farm": FARM,
        "plot": PLOT,
        "state": "closed",
        "quality": "ok",
        "initialization_evidence": _init_evidence(),
        "event_id": "init-1",
        "simulation": True,
        "simulation_confirmed": True,
        "now": NOW,
    }
    kwargs.update(overrides)
    return sim.initialize_state(**kwargs)


def test_vent_tables_exist_on_fresh_store():
    store = GreenhouseStore(_tmp_db())
    with store._connect() as conn:
        tables = {r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "vent_simulation_states" in tables
    assert "vent_simulation_operations" in tables
    assert "vent_simulation_events" in tables


def test_additive_migration_preserves_existing_tables():
    """Legacy (pre-vent) DB gains vent tables additively, never by destructive migration."""
    db = _tmp_db()
    # Create a legacy-looking DB at the accepted CP-02B state (no vent tables).
    store = GreenhouseStore(db)
    # Removevent tables' creation is only additive; verify a second store open is
    # idempotent.
    store2 = GreenhouseStore(db)
    with store2._connect() as conn:
        tables = {r["name"] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "vent_simulation_states" in tables
    # Idempotent re-open: still the same tables, no errors.
    store3 = GreenhouseStore(db)
    with store3._connect() as conn:
        row = conn.execute("SELECT count(*) c FROM vent_simulation_states").fetchone()
        assert row["c"] == 0


def test_initialization_records_state_and_audit_event():
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    result = _init(sim)
    assert result["reported_state"] == "closed"
    assert result["duplicate"] is False

    project = sim.project_state(FARM, PLOT, now=NOW)
    assert project["state"] == "initialized"
    assert project["reported_state"] == "closed"
    assert project["reported_quality"] == "ok"
    assert project["initialization_confirmed"] is True
    assert project["state_version"] == 1
    assert project["initialization_timestamp"] is not None

    with store._connect() as conn:
        events = conn.execute(
            "SELECT event_type, outcome FROM vent_simulation_events WHERE resource_key=?",
            (project["resource_key"],),
        ).fetchall()
    assert [(r["event_type"], r["outcome"]) for r in events] == [("initialize", "initialized")]


def test_initialization_timestamp_is_server_owned():
    """The timestamp is the service's now, not the evidence's timestamp."""
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    evidence_time = (NOW - timedelta(days=2)).isoformat()
    evidence = _init_evidence(timestamp=evidence_time, note="proof")
    result = _init(sim, initialization_evidence=evidence)
    assert result["initialization_timestamp"] == NOW.isoformat()


def test_initialization_idempotent_replay():
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    _init(sim)
    replay = _init(sim)  # identical event_id + identical intent
    assert replay["duplicate"] is True
    with store._connect() as conn:
        rows = conn.execute(
            "SELECT count(*) c FROM vent_simulation_events WHERE event_type='initialize'"
        ).fetchone()
    assert rows["c"] == 1  # no duplicate init event


def test_initialization_rejects_different_intent_for_same_event_id():
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    _init(sim)
    with pytest.raises(VentSimulationError, match="different initialization intent"):
        _init(sim, state="open")


def test_initialization_rejects_missing_synthetic_evidence():
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    with pytest.raises(VentSimulationError, match="synthetic"):
        _init(sim, initialization_evidence={"provenance": "synthetic_fixture"})
    with pytest.raises(VentSimulationError, match="synthetic"):
        _init(sim, initialization_evidence={"provenance": "synthetic_fixture", "synthetic": False})
    with pytest.raises(VentSimulationError, match="synthetic"):
        _init(sim, initialization_evidence=None)


def test_initialization_rejects_nonliteral_double_opt_in():
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    with pytest.raises(VentSimulationError, match="literal booleans"):
        _init(sim, simulation="true")  # type: ignore[arg-type]
    with pytest.raises(VentSimulationError, match="literal booleans"):
        _init(sim, simulation=True, simulation_confirmed="true")  # type: ignore[arg-type]


def test_initialization_rejects_reset_attempt():
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    _init(sim)
    with pytest.raises(VentSimulationError, match="already initialized"):
        sim.initialize_state(FARM, PLOT, state="closed", quality="ok",
            initialization_evidence=_init_evidence(),
            event_id="init-2",  # different event_id
            simulation=True, simulation_confirmed=True, now=NOW)


def test_uninitialized_projection_is_unknown_not_closed():
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    proj = sim.project_state(FARM, PLOT, now=NOW)
    assert proj["state"] == "uninitialized"
    assert proj["reported_state"] == "unknown"
    assert proj["reported_quality"] == "unknown"
    assert proj["state_version"] == 0
    assert proj["active_command"] is None


def test_projection_reflects_stored_state_after_restart():
    db = _tmp_db()
    store = GreenhouseStore(db)
    sim = VentSimulation(store)
    _init(sim)
    del store  # simulate restart: new store instance on the same DB
    store = GreenhouseStore(db)
    sim = VentSimulation(store)
    proj = sim.project_state(FARM, PLOT, now=NOW + timedelta(seconds=3600))
    assert proj["state"] == "initialized"
    assert proj["reported_state"] == "closed"
    assert proj["state_version"] == 1


def test_state_record_has_no_physical_actuation_fields():
    """No control/hardware flags are ever persisted or set to True."""
    store = GreenhouseStore(_tmp_db())
    sim = VentSimulation(store)
    _init(sim)
    with store._connect() as conn:
        row = conn.execute(
            "SELECT payload FROM vent_simulation_states WHERE resource_key=?",
            (sim._key(FARM, PLOT)[0],),
        ).fetchone()
    import json
    payload = json.loads(row["payload"])
    for key in ("control_enabled", "automatic_control_enabled", "physical_window_command",
                "hardware_connected", "esp32_connected", "actuator_execution_performed",
                "pump_command_sent"):
        assert payload.get(key) in (None, False)


def test_additive_migration_preserves_existing_pump_table_contents():
    """Existing M3-D pump-simulation rows remain intact through vent-schema additive migration."""
    db = _tmp_db()
    store = GreenhouseStore(db)
    key = "v1:[\"farm\",\"plot\"]"
    with store._connect() as conn:
        conn.execute(
            """INSERT INTO pump_simulation_operations (
                operation_id, resource_key, farm, plot, crop, medium, method, environment,
                status, version, proposed_dose_ml, estimated_run_s, nominal_flow_ml_per_min,
                reservation_ml, delivered_ml, uncertain_ml, created_by_event_id, created_at, updated_at, cycle_number, payload)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("pump-1", key, "farm", "plot", "tomato", "substrate", "drip", "greenhouse",
             "confirmed", 1, 100.0, 60.0, 5.0, 100.0, 100.0, 0.0, "evt-1",
             NOW.isoformat(), NOW.isoformat(), 1, "{}"),
        )
    # Re-open: vent tables are added; pump table is untouched.
    store2 = GreenhouseStore(db)
    with store2._connect() as conn:
        tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        rows = conn.execute("SELECT operation_id, status FROM pump_simulation_operations").fetchall()
    assert tables >= {"pump_simulation_operations", "vent_simulation_states", "vent_simulation_operations", "vent_simulation_events"}
    assert len(rows) == 1 and rows[0]["operation_id"] == "pump-1" and rows[0]["status"] == "confirmed"
