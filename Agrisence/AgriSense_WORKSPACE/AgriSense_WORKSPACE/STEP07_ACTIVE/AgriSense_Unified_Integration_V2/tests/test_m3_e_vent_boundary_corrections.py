"""M3-E CP-03B — Boundary corrections A–D (§3.2).

Durable regression coverage for the remaining CP-03B boundary corrections:

A  — confirm evidence must be compatible with the recorded result-pending
      event (not merely with movement start); missing/malformed required
      lifecycle timestamps fail closed (explicit unit tests on the shared
      evidence check + a service-level behavioral test).
B  — the read-only projection distinguishes last-confirmed historical
      position, current simulated position and computed-timeout reconciliation.
C  — concurrent creation across independent service/store instances (two
      connections to one SQLite database) yields exactly one authorized
      operation; a persistence failure inside the mutation transaction rolls
      back operation, event and state — no partial write is left behind.
D  — the trusted farm-timezone resolution drives the daypart used by the
      server-side decision, consistently across evaluation and creation.

Deterministic injected clocks; test-local SQLite databases; synthetic
fixtures only; no real-time sleeps.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

import pytest

from services.persistence import GreenhouseStore
from services.weather_provider import reset_farm_locations_cache
from services.vent_simulation import (
    VentSimulation,
    VentSimulationError,
    _local_daypart_dt,
    _trusted_farm_timezone,
    _confirm_evidence_invalid,
)

from test_m3_e_vent_simulation import (
    NOW, FARM, PLOT, AGE_OPEN,
    _setup, _init, _cooling_create, _ack, _start, _mark_pending,
    _mk_read, _weather,
)


def _make_result_pending(sim, T0, event_id_suffix=""):
    """Build a result_pending operation through the real service path."""
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    _mark_pending(sim, op, T0 + timedelta(seconds=15))
    return op


# ---------------------------------------------------------------------------
# A — confirmation evidence timing vs result-pending
# ---------------------------------------------------------------------------

def test_A_evidence_at_or_after_result_pending_confirms():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _make_result_pending(sim, T0)
    out = sim.confirm_result(
        event_id="conf-a-ok", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=4,
        reported_state="open", reported_quality="ok",
        evidence_timestamp=(T0 + timedelta(seconds=15)).isoformat(),
        provenance="synthetic_fixture",
        simulation=True, simulation_confirmed=True,
        now=T0 + timedelta(seconds=20))
    assert out["status"] == "confirmed"


def test_A_evidence_predating_result_pending_fails():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _make_result_pending(sim, T0)
    # result-pending recorded at T0+15; evidence at T0+12 is contradictory.
    out = sim.confirm_result(
        event_id="conf-a-pre", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=4,
        reported_state="open", reported_quality="ok",
        evidence_timestamp=(T0 + timedelta(seconds=12)).isoformat(),
        provenance="synthetic_fixture",
        simulation=True, simulation_confirmed=True,
        now=T0 + timedelta(seconds=20))
    assert out["status"] == "failed"
    events = out.get("events") or []
    assert events[-1]["outcome"] == "result_evidence_invalid"
    assert "result-pending" in out["mismatch_reason"]


def test_A_missing_movement_start_timestamp_fails_closed():
    at = NOW + timedelta(seconds=AGE_OPEN)
    evidence_ts = at + timedelta(seconds=20)
    # required movement input is missing — must report evidence-invalid
    invalid = _confirm_evidence_invalid({"movement_started_at": None}, evidence_ts, at)
    assert any("movement_started_at" in reason for reason in invalid)


def test_A_malformed_movement_start_timestamp_fails_closed():
    at = NOW + timedelta(seconds=AGE_OPEN)
    evidence_ts = at + timedelta(seconds=20)
    invalid = _confirm_evidence_invalid({"movement_started_at": "not-a-timestamp"}, evidence_ts, at)
    assert any("unreadable" in reason for reason in invalid)


def test_A_missing_result_pending_timestamp_fails_closed():
    at = NOW + timedelta(seconds=AGE_OPEN)
    evidence_ts = at + timedelta(seconds=20)
    started = at + timedelta(seconds=10)
    invalid = _confirm_evidence_invalid({"movement_started_at": started.isoformat()}, evidence_ts, at)
    assert any("result_pending_at" in reason for reason in invalid)


def test_A_malformed_result_pending_timestamp_fails_closed():
    at = NOW + timedelta(seconds=AGE_OPEN)
    evidence_ts = at + timedelta(seconds=20)
    started = at + timedelta(seconds=10)
    invalid = _confirm_evidence_invalid({
        "movement_started_at": started.isoformat(),
        "result_pending_at": "garbage",
    }, evidence_ts, at)
    assert any("unreadable" in reason for reason in invalid)


def test_A_result_pending_before_movement_start_fails_closed():
    at = NOW + timedelta(seconds=AGE_OPEN)
    started = at + timedelta(seconds=10)
    pending = at + timedelta(seconds=5)  # before the movement start — impossible
    invalid = _confirm_evidence_invalid({
        "movement_started_at": started.isoformat(),
        "result_pending_at": pending.isoformat(),
    }, at + timedelta(seconds=20), at)
    assert any("precedes movement_started_at" in reason for reason in invalid)


def test_A_evidence_valid_across_lifecycle_timestamps():
    at = NOW + timedelta(seconds=AGE_OPEN)
    started = at + timedelta(seconds=10)
    pending = at + timedelta(seconds=15)
    evidence_ts = at + timedelta(seconds=20)
    invalid = _confirm_evidence_invalid({
        "movement_started_at": started.isoformat(),
        "result_pending_at": pending.isoformat(),
    }, evidence_ts, at)
    assert invalid == []


# ---------------------------------------------------------------------------
# B — projection distinguishes position trust
# ---------------------------------------------------------------------------

def test_B_position_trust_and_computed_timeout_distinctions():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    # Just past the movement deadline (120s): computed timeout, no persisted
    # expiry yet (reads never reconcile).
    proj = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=150))
    # Last confirmed historical position stays available...
    assert proj["last_confirmed_reported_state"] == "closed"
    # ...but it must NOT be presented as trusted, and the computed timeout
    # must be distinguishable from the persisted status...
    assert proj["position_trusted"] is False
    assert proj["position_unknown_pending_reconciliation"] is True
    assert proj["awaiting_reconciliation"] is True
    assert proj["active_command_stale"] is True
    assert proj["active_command"] is None
    # ...and the persisted operation status is honestly carried alongside.
    overdue = [a for a in proj["active_operations"] if a["due_timeout"]]
    assert len(overdue) == 1
    assert overdue[0]["persisted_status"] == "moving"
    assert overdue[0]["status"] == "expired"
    assert overdue[0]["due_timeout"] is True


def test_B_non_overdue_active_op_keeps_position_trusted():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    proj = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=10))
    assert proj["awaiting_reconciliation"] is False
    assert proj["position_trusted"] is True
    assert proj["position_unknown_pending_reconciliation"] is False
    assert proj["active_command"] is not None
    assert proj["active_operations"][0]["persisted_status"] == "awaiting_ack"


# ---------------------------------------------------------------------------
# C — concurrent creation + rollback
# ---------------------------------------------------------------------------

def test_C_simultaneous_creation_authorizes_exactly_one(tmp_path):
    db = str(tmp_path / "concurrent.sqlite3")
    init_store = GreenhouseStore(db)
    init_sim = VentSimulation(init_store)
    _init(init_sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    results = {}
    barrier = threading.Barrier(2)

    def worker(event_id):
        store = GreenhouseStore(db)
        sim = VentSimulation(store)
        try:
            barrier.wait(timeout=10)
            op = sim.create_operation(
                event_id=event_id, farm=FARM, plot=PLOT,
                crop="tomato", stage="vegetative", environment="greenhouse",
                air_t=_mk_read(30.5, "°C", T0), air_rh=_mk_read(70.0, "%RH", T0),
                outside_t=_mk_read(25.0, "°C", T0), outside_rh=_mk_read(55.0, "%RH", T0),
                weather_safety=_weather(T0), simulation=True, simulation_confirmed=True,
                now=T0)
            results[event_id] = ("ok", op["operation_id"])
        except Exception as exc:
            results[event_id] = ("error", str(exc))

    threads = [threading.Thread(target=worker, args=(evt,)) for evt in ("create-thread-1", "create-thread-2")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    succeeded = [evt for evt, (kind, _) in results.items() if kind == "ok"]
    errors = [evt for evt, (kind, _) in results.items() if kind == "error"]
    assert len(results) == 2, f"both threads must report a result (results={results})"
    assert len(succeeded) == 1, f"exactly one operation may be authorized (results={results})"
    assert len(errors) == 1

    conn = sqlite3.connect(db)
    n_ops = conn.execute(
        "SELECT count(*) FROM vent_simulation_operations WHERE farm=? AND plot=?",
        (FARM.lower(), PLOT.strip().lower())).fetchone()[0]
    n_events = conn.execute(
        "SELECT count(*) FROM vent_simulation_events WHERE event_type='create'").fetchone()[0]
    conn.close()
    assert n_ops == 1, f"expected exactly 1 authorized operation, saw {n_ops}"
    assert n_events == 1


def test_C_failed_create_rolls_back_op_event_state(tmp_path):
    db = str(tmp_path / "rollback.sqlite3")
    store = GreenhouseStore(db)
    sim = VentSimulation(store)
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)

    # Fail the state write AFTER the op and event inserts (partial write).
    orig = sim._persist_state

    def boom(conn, resource_key, payload):
        raise RuntimeError("injected state write failure")

    sim._persist_state = boom
    try:
        with pytest.raises(RuntimeError, match="injected state write failure"):
            sim.create_operation(
                event_id="create-rollback", farm=FARM, plot=PLOT,
                crop="tomato", stage="vegetative", environment="greenhouse",
                air_t=_mk_read(30.5, "°C", T0), air_rh=_mk_read(70.0, "%RH", T0),
                outside_t=_mk_read(25.0, "°C", T0), outside_rh=_mk_read(55.0, "%RH", T0),
                weather_safety=_weather(T0), simulation=True, simulation_confirmed=True,
                now=T0)
    finally:
        sim._persist_state = orig

    conn = sqlite3.connect(db)
    n_ops = conn.execute("SELECT count(*) FROM vent_simulation_operations").fetchone()[0]
    n_events = conn.execute("SELECT count(*) FROM vent_simulation_events WHERE event_type='create'").fetchone()[0]
    state_rows = conn.execute("SELECT reported_state FROM vent_simulation_states").fetchall()
    conn.close()
    assert n_ops == 0, "rollback left an operation behind"
    assert n_events == 0, "rollback left a create event behind"
    assert len(state_rows) == 1, "rollback must not destroy the initialized state row"
    assert state_rows[0][0] == "closed"


# ---------------------------------------------------------------------------
# D — trusted farm timezone drives the local daypart
# ---------------------------------------------------------------------------

def _weather_cairo(ts):
    return {
        "hazard_state": "clear",
        "quality": "ok",
        "timestamp": ts.isoformat(),
        "provenance": "synthetic_fixture",
        "scope": {"farm": "cairo-farm", "plot": PLOT},
        "wind_speed_m_s": 2.0,
        "rain_mm": 0.0,
    }


def test_D_trusted_farm_timezone_drives_daypart_for_creation(tmp_path, monkeypatch):
    loc_file = tmp_path / "farm_locations.json"
    loc_file.write_text(json.dumps({
        "farms": {
            "cairo-farm": {
                "latitude": 30.0, "longitude": 31.2,
                "timezone": "Africa/Cairo",
            }
        }
    }))
    monkeypatch.setenv("AGRISENCE_FARM_LOCATIONS", str(loc_file))
    reset_farm_locations_cache()
    try:
        # UTC 05:30 is Cairo 07:30 — UTC is night, the farm is in the day profile.
        at = datetime(2026, 11, 23, 5, 30, tzinfo=timezone.utc)
        local = _local_daypart_dt(at, "cairo-farm")
        assert local.hour == 7
        assert datetime(2026, 11, 23, 5, 30, tzinfo=timezone.utc).hour == 5

        tz = _trusted_farm_timezone("cairo-farm")
        assert tz == ZoneInfo("Africa/Cairo")

        db = str(tmp_path / "cairo.sqlite3")
        store = GreenhouseStore(db)
        sim = VentSimulation(store)
        sim.initialize_state(
            "cairo-farm", PLOT, state="closed", quality="ok",
            initialization_evidence={"provenance": "synthetic_fixture", "synthetic": True},
            event_id="init-cairo", simulation=True, simulation_confirmed=True,
            now=at - timedelta(seconds=AGE_OPEN))
        op = sim.create_operation(
            event_id="create-cairo", farm="cairo-farm", plot=PLOT,
            crop="tomato", stage="vegetative", environment="greenhouse",
            air_t=_mk_read(30.5, "°C", at), air_rh=_mk_read(70.0, "%RH", at),
            outside_t=_mk_read(25.0, "°C", at), outside_rh=_mk_read(55.0, "%RH", at),
            weather_safety=_weather_cairo(at),
            simulation=True, simulation_confirmed=True,
            now=at)

        snap = op["authorization_snapshot"]
        # Day profile (Cairo is in the day): open threshold = day target upper bound.
        from pathlib import Path as _Path
        data = json.loads(_Path("config/profiles_dynamic_draft.json").read_text())
        day_upper = data["crops"]["tomato"]["environments"]["greenhouse"]["environmental_requirements"]["air"]["vegetative"]["day"]["t"][1]
        assert snap["effective_policy"]["open_temperature_c"] == float(day_upper), (
            f"expected day-profile open threshold {day_upper!r} (trusted farm daypart), got "
            f"{snap['effective_policy']['open_temperature_c']!r}")

        # Sanity: without the trusted locations, the same instant is night in UTC.
        monkeypatch.delenv("AGRISENCE_FARM_LOCATIONS", raising=False)
        reset_farm_locations_cache()
        untrusted = _local_daypart_dt(at, "cairo-farm")
        assert untrusted.hour == 5  # UTC fallback — night profile
    finally:
        reset_farm_locations_cache()
