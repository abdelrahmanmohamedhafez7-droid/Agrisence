"""M3-E CP-03A — Persistent vent simulation lifecycle tests.

Coverage: positive traces A-G, service/property-oriented negative cases,
idempotency, cross-scope isolation, concurrency, stale versions, expiry and
restart persistence. Deterministic injected clocks; test-local DBs; synthetic
fixtures only. No physical window/actuator is involved anywhere.
"""
from __future__ import annotations

import os
import tempfile
from datetime import datetime, timezone, timedelta

import pytest

from rules.common import Reading
from services.persistence import GreenhouseStore
from services.vent_simulation import (
    VentSimulation,
    VentSimulationError,
)

NOW = datetime(2026, 11, 23, 12, 0, 0, tzinfo=timezone.utc)
FARM = "al_zahra"
PLOT = "A-7"

# Provisional timing constants (synthetic)
AGE_OPEN = 360      # seconds past init before first movement
AGE_SETTLED = 600   # seconds past confirmed transition before a new movement


def _tmp_db(name="vent.db"):
    tmp = tempfile.mkdtemp()
    return os.path.join(tmp, name)


def _mk_read(v, u, ts):
    return Reading(value=v, unit=u, timestamp=ts, quality="ok", source="synthetic_fixture")


def _weather(ts, hazard="clear"):
    return {
        "hazard_state": hazard,
        "quality": "ok",
        "timestamp": ts.isoformat(),
        "provenance": "synthetic_fixture",
        "scope": {"farm": FARM, "plot": PLOT},
        "wind_speed_m_s": 2.0,
        "rain_mm": 0.0,
    }


def _init(sim, state="closed", now=NOW):
    return sim.initialize_state(FARM, PLOT, state=state, quality="ok",
        initialization_evidence={"provenance": "synthetic_fixture", "synthetic": True},
        event_id="init-1", simulation=True, simulation_confirmed=True, now=now)


def _setup(tmp_db_path=None):
    db = tmp_db_path or _tmp_db()
    store = GreenhouseStore(db)
    sim = VentSimulation(store)
    return store, sim


def _cooling_create(sim, now, **overrides):
    kwargs = dict(
        event_id="create-1",
        farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative", environment="greenhouse",
        air_t=_mk_read(30.5, "°C", now),
        air_rh=_mk_read(70.0, "%RH", now),
        outside_t=_mk_read(25.0, "°C", now),
        outside_rh=_mk_read(55.0, "%RH", now),
        weather_safety=_weather(now),
        simulation=True, simulation_confirmed=True,
        now=now,
        desired_state=None,
    )
    kwargs.update(overrides)
    return sim.create_operation(**kwargs)


def _ack(sim, op, now, **overrides):
    kwargs = dict(
        event_id="ack-1", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=1,
        simulation=True, simulation_confirmed=True, now=now,
    )
    kwargs.update(overrides)
    return sim.acknowledge_operation(**kwargs)


def _start(sim, op, now, **overrides):
    kwargs = dict(
        event_id="start-1", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=2,
        air_t=_mk_read(30.5, "°C", now),
        air_rh=_mk_read(70.0, "%RH", now),
        outside_t=_mk_read(25.0, "°C", now),
        outside_rh=_mk_read(55.0, "%RH", now),
        weather_safety=_weather(now),
        simulation=True, simulation_confirmed=True,
        now=now,
    )
    kwargs.update(overrides)
    return sim.start_operation(**kwargs)


def _mark_pending(sim, op, now, **overrides):
    kwargs = dict(
        event_id="rp-1", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=3,
        simulation=True, simulation_confirmed=True, now=now,
    )
    kwargs.update(overrides)
    return sim.mark_result_pending(**kwargs)


def _confirm(sim, op, now, reported_state="open", **overrides):
    kwargs = dict(
        event_id="conf-1", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=4,
        reported_state=reported_state, reported_quality="ok",
        evidence_timestamp=(now).isoformat(),
        provenance="synthetic_fixture",
        simulation=True, simulation_confirmed=True, now=now,
    )
    kwargs.update(overrides)
    return sim.confirm_result(**kwargs)


# ---------------------------------------------------------------------------
# A–G positive traces
# ---------------------------------------------------------------------------

def test_trace_a_explicit_init_with_timing_history():
    """A: explicit init (closed) with timing history (conservative)."""
    store, sim = _setup()
    _init(sim)
    # Before the interval has passed, creating a movement is refused (timing basis).
    with pytest.raises(VentSimulationError, match="not an eligible movement"):
        _cooling_create(sim, NOW)
    proj = sim.project_state(FARM, PLOT, now=NOW)
    assert proj["reported_state"] == "closed"
    assert proj["initialization_confirmed"] is True
    assert proj["last_confirmed_transition_at"] is None


def test_trace_b_climate_driven_open_creation():
    """B: climate-driven open creation (fresh evidence, valid demand)."""
    store, sim = _setup()
    _init(sim)
    T = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T)
    assert op["status"] == "awaiting_ack"
    assert op["desired_state"] == "open"
    assert op["version"] == 1
    assert op["previous_reported_state"] == "closed"
    assert op["authorization_snapshot"]["intended_desired_state"] == "open"
    assert op["authorization_snapshot"]["previous_reported_state"] == "closed"


def test_trace_c_full_open_lifecycle_to_confirmed():
    """C: create→ack→start→result_pending→confirmed (open)."""
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    op_id = op["operation_id"]
    ack = _ack(sim, op, T0 + timedelta(seconds=5))
    assert ack["status"] == "acknowledged"
    assert ack["version"] == 2
    start = _start(sim, op, T0 + timedelta(seconds=10))
    assert start["status"] == "moving"
    rp = _mark_pending(sim, op, T0 + timedelta(seconds=15))
    assert rp["status"] == "result_pending"
    conf = _confirm(sim, op, T0 + timedelta(seconds=20))
    assert conf["status"] == "confirmed"
    assert conf["version"] == 5
    state = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=20))
    assert state["reported_state"] == "open"
    assert state["last_confirmed_transition_at"] == (T0 + timedelta(seconds=20)).isoformat()
    assert state["active_command"] is None


def test_trace_d_read_persisted_state_after_restart():
    """D: durable persisted open state after store restart."""
    db = _tmp_db()
    store, sim = _setup(db)
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    _mark_pending(sim, op, T0 + timedelta(seconds=15))
    _confirm(sim, op, T0 + timedelta(seconds=20))
    # Restart: new store/sim instances on the same DB.
    store2 = GreenhouseStore(db)
    sim2 = VentSimulation(store2)
    proj = sim2.project_state(FARM, PLOT, now=T0 + timedelta(seconds=25))
    assert proj["reported_state"] == "open"
    assert proj["reported_quality"] == "ok"
    assert proj["active_command"] is None
    assert proj["last_confirmed_transition_at"] is not None


def test_trace_e_minimum_open_dwell_blocks_immediate_close():
    """E: minimum open dwell — immediate close refused after confirmation."""
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    _mark_pending(sim, op, T0 + timedelta(seconds=15))
    _confirm(sim, op, T0 + timedelta(seconds=20))

    T1 = T0 + timedelta(seconds=25)  # well under min_open_dwell (300s)
    # Conditions are now calm — demand cleared — but dwell blocks close.
    with pytest.raises(VentSimulationError, match="not an eligible movement"):
        sim.create_operation(
            event_id="close-1", farm=FARM, plot=PLOT,
            crop="tomato", stage="vegetative", environment="greenhouse",
            air_t=_mk_read(26.0, "°C", T1), air_rh=_mk_read(70.0, "%RH", T1),
            outside_t=_mk_read(22.0, "°C", T1), outside_rh=_mk_read(55.0, "%RH", T1),
            weather_safety=_weather(T1),
            simulation=True, simulation_confirmed=True, now=T1,
        )


def test_trace_f_and_g_demand_clear_release_close_and_confirmed_close():
    """F/G: demand cleared beyond release boundary → close lifecycle + confirm."""
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)  # open (cooling demand)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    _mark_pending(sim, op, T0 + timedelta(seconds=15))
    _confirm(sim, op, T0 + timedelta(seconds=20))

    # Conditions clear beyond the release boundary (indoor within band, cooler
    # outside; RH within range). Past the min-transition-interval window.
    T1 = T0 + timedelta(seconds=AGE_OPEN + 360)
    close_op = sim.create_operation(
        event_id="close-1", farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative", environment="greenhouse",
        air_t=_mk_read(26.0, "°C", T1), air_rh=_mk_read(70.0, "%RH", T1),
        outside_t=_mk_read(22.0, "°C", T1), outside_rh=_mk_read(55.0, "%RH", T1),
        weather_safety=_weather(T1),
        simulation=True, simulation_confirmed=True, now=T1,
    )
    assert close_op["desired_state"] == "closed"
    assert close_op["previous_reported_state"] == "open"

    ack = _ack(sim, close_op, T1 + timedelta(seconds=5), event_id="ack-close-1", expected_version=1)
    start = _start(sim, close_op, T1 + timedelta(seconds=10), event_id="start-close-1",
                   expected_version=2,
                   air_t=_mk_read(26.0, "°C", T1 + timedelta(seconds=10)),
                   outside_t=_mk_read(22.0, "°C", T1 + timedelta(seconds=10)),
                   weather_safety=_weather(T1 + timedelta(seconds=10)))
    rp = _mark_pending(sim, close_op, T1 + timedelta(seconds=15), event_id="rp-close-1", expected_version=3)
    conf = _confirm(sim, close_op, T1 + timedelta(seconds=20), reported_state="closed",
                    event_id="conf-close-1", expected_version=4)
    assert conf["status"] == "confirmed"
    state = sim.project_state(FARM, PLOT, now=T1 + timedelta(seconds=20))
    assert state["reported_state"] == "closed"


# ---------------------------------------------------------------------------
# Negative / property cases
# ---------------------------------------------------------------------------

def test_uninitialized_projection_unknown_and_creation_rejected():
    store, sim = _setup()
    proj = sim.project_state(FARM, PLOT, now=NOW)
    assert proj["reported_state"] == "unknown"
    with pytest.raises(VentSimulationError, match="not initialized"):
        _cooling_create(sim, NOW)


def test_missing_init_evidence_rejected():
    store, sim = _setup()
    with pytest.raises(VentSimulationError, match="synthetic"):
        sim.initialize_state(FARM, PLOT, state="closed", quality="ok",
            initialization_evidence={"provenance": "synthetic_fixture"},
            event_id="init-1", simulation=True, simulation_confirmed=True, now=NOW)


def test_reinit_rejection():
    store, sim = _setup()
    _init(sim)
    with pytest.raises(VentSimulationError, match="already initialized"):
        sim.initialize_state(FARM, PLOT, state="open", quality="ok",
            initialization_evidence={"provenance": "synthetic_fixture", "synthetic": True},
            event_id="init-2", simulation=True, simulation_confirmed=True, now=NOW)


@pytest.mark.parametrize("flag", ["simulation", "simulation_confirmed"])
def test_missing_nonliteral_opt_in_rejected(flag):
    store, sim = _setup()
    _init(sim)
    T = NOW + timedelta(seconds=AGE_OPEN)
    with pytest.raises(VentSimulationError, match="literal booleans"):
        kwargs = dict(
            event_id="create-1", farm=FARM, plot=PLOT,
            crop="tomato", stage="vegetative", environment="greenhouse",
            air_t=_mk_read(30.5, "°C", T), air_rh=_mk_read(70.0, "%RH", T),
            outside_t=_mk_read(25.0, "°C", T), outside_rh=_mk_read(55.0, "%RH", T),
            weather_safety=_weather(T), simulation=True, simulation_confirmed=True, now=T,
        )
        kwargs[flag] = "true"  # truthy string, never valid
        sim.create_operation(**kwargs)


def test_incompatible_desired_state_rejected():
    """Caller-requested desired state must match the server recommendation."""
    store, sim = _setup()
    _init(sim)
    T = NOW + timedelta(seconds=AGE_OPEN)
    # Cooling demand → server recommends OPEN; caller insists on CLOSED.
    with pytest.raises(VentSimulationError, match="does not match the server-derived"):
        _cooling_create(sim, T, desired_state="closed")


def test_validation_rejects_bad_rule3_context():
    store, sim = _setup()
    _init(sim)
    T = NOW + timedelta(seconds=AGE_OPEN)
    with pytest.raises(VentSimulationError):
        _cooling_create(sim, T, crop="")
    with pytest.raises(VentSimulationError):
        _cooling_create(sim, T, environment="mars_bay")


def test_adverse_weather_blocks_creation():
    store, sim = _setup()
    _init(sim)
    T = NOW + timedelta(seconds=AGE_OPEN)
    with pytest.raises(VentSimulationError, match="not an eligible movement"):
        _cooling_create(sim, T, weather_safety=_weather(T, hazard="adverse"))


def test_missing_weather_blocks_creation():
    store, sim = _setup()
    _init(sim)
    T = NOW + timedelta(seconds=AGE_OPEN)
    with pytest.raises(VentSimulationError, match="weather_safety"):
        _cooling_create(sim, T, weather_safety=None)


def test_ack_after_deadline_expires_and_persists_timeout():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    with pytest.raises(VentSimulationError):
        _ack(sim, op, T0 + timedelta(seconds=35))  # beyond 30s ack deadline
    state = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=35))
    assert state["active_command"] is None
    assert state["active_command_stale"] is False
    # Timeout persisted (idempotent event exists).
    with store._connect() as conn:
        rows = conn.execute(
            "SELECT event_type FROM vent_simulation_events WHERE event_type='expire'"
        ).fetchall()
    assert len(rows) == 1


def test_start_after_movement_start_window_expires():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    with pytest.raises(VentSimulationError):
        _start(sim, op, T0 + timedelta(seconds=40))  # beyond 30s movement-start window


def test_result_pending_after_movement_deadline_expires():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    with pytest.raises(VentSimulationError):
        _mark_pending(sim, op, T0 + timedelta(seconds=10 + 125))  # beyond 120s movement deadline


def test_confirm_after_result_deadline_expires():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    _mark_pending(sim, op, T0 + timedelta(seconds=15))
    with pytest.raises(VentSimulationError):
        _confirm(sim, op, T0 + timedelta(seconds=15 + 305))  # beyond 300s result deadline


def test_mismatched_position_result_fails_and_preserves_evidence():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    _mark_pending(sim, op, T0 + timedelta(seconds=15))
    result = _confirm(sim, op, T0 + timedelta(seconds=20), reported_state="closed")
    assert result["status"] == "failed"
    assert result["outcome"] == "failed"
    # Mismatch evidence preserved.
    assert result["mismatch_evidence"]["reported_state"] == "closed"
    assert result["mismatch_reason"] == "position_mismatch"
    state = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=20))
    assert state["reported_state"] == "unknown"
    assert state["reported_quality"] == "uncertain"


def test_fail_after_movement_marks_unknown_position():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    result = sim.fail_operation(
        event_id="fail-1", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=3, reason="movement failure",
        evidence={"detail": "results lost"},
        simulation=True, simulation_confirmed=True, now=T0 + timedelta(seconds=15),
    )
    assert result["status"] == "failed"
    state = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=15))
    assert state["reported_state"] == "unknown"
    assert state["reported_quality"] == "uncertain"


def test_pre_movement_cancellation_preserves_previous_position():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    result = sim.cancel_operation(
        event_id="cancel-1", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=1, reason="deliberate abort",
        simulation=True, simulation_confirmed=True, now=T0 + timedelta(seconds=5),
    )
    assert result["status"] == "cancelled"
    state = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=5))
    assert state["reported_state"] == "closed"
    assert state["reported_quality"] == "ok"


def test_repeated_failure_anti_chatter_blocks_immediate_new_op():
    """Failed movement evidence does not bypass anti-chatter."""
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    # Blocked/unauthorized attempt must NOT create a movement (no partial op).
    ack = _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, ack, T0 + timedelta(seconds=10))
    sim.fail_operation(
        event_id="fail-1", operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=3, reason="movement failure",
        simulation=True, simulation_confirmed=True, now=T0 + timedelta(seconds=15),
    )
    # Position is now unknown → a fresh operation is rejected at the state gate.
    with pytest.raises(VentSimulationError, match="not initialized"):
        _cooling_create(sim, T0 + timedelta(seconds=20), event_id="create-2")
    # So the anti-chatter anti-jump rule cannot be bypassed by repeated failures:
    # nothing reopened, nothing was authorized.
    state = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=20))
    assert state["state"] == "initialized"
    assert state["reported_state"] == "unknown"


def test_exact_replay_is_idempotent():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    replay = _cooling_create(sim, T0)
    assert replay["duplicate"] is True
    assert replay["operation_id"] == op["operation_id"]
    ack = _ack(sim, op, T0 + timedelta(seconds=5))
    ack_replay = _ack(sim, op, T0 + timedelta(seconds=5))
    assert ack_replay["duplicate"] is True


def test_altered_replay_rejected():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    _cooling_create(sim, T0)
    with pytest.raises(VentSimulationError, match="different create payload"):
        _cooling_create(sim, T0, air_rh=_mk_read(71.0, "%RH", T0))  # changed evidence


def test_cross_scope_injection_rejected():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    with pytest.raises(VentSimulationError, match="does not belong"):
        sim.acknowledge_operation(
            event_id="ack-x", operation_id=op["operation_id"],
            farm="OTHER_FARM", plot=PLOT, expected_version=1,
            simulation=True, simulation_confirmed=True, now=T0 + timedelta(seconds=5),
        )


def test_concurrent_creation_rejected():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    _cooling_create(sim, T0)  # holds the active operation
    with pytest.raises(VentSimulationError, match="incompatible active"):
        _cooling_create(sim, T0, event_id="create-2")


def test_stale_expected_version_rejected():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    with pytest.raises(VentSimulationError, match="expected_version"):
        _ack(sim, op, T0 + timedelta(seconds=5), expected_version=99)


def test_failed_creation_leaves_no_partial_state():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    with pytest.raises(VentSimulationError):
        _cooling_create(sim, T0, weather_safety=_weather(T0, hazard="adverse"))
    with store._connect() as conn:
        ops = conn.execute("SELECT count(*) c FROM vent_simulation_operations").fetchone()
        events = conn.execute("SELECT count(*) c FROM vent_simulation_events WHERE event_type='create'").fetchone()
    assert ops["c"] == 0
    assert events["c"] == 0


def test_duplicate_event_id_across_operations_rejected():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    # The init event id is different — reuse an operation event id as a create event.
    with pytest.raises(VentSimulationError, match="different create payload"):
        _cooling_create(sim, T0, event_id="init-1")


def test_no_physical_actuation_flags_anywhere():
    """The service must never persist or claim hardware control."""
    source = open(os.path.join(os.path.dirname(__file__), "..", "services", "vent_simulation.py")).read()
    for forbidden in ("control_enabled=True", "automatic_control_enabled=True",
                      "physical_window_command=True", "hardware_connected=True",
                      "esp32_connected=True", "actuator_execution_performed=True",
                      "pump_command_sent=True",
                      "import esp32", "import serial", "import paho", "import RPi",
                      "servo_angle", "actuator.execute", "physical_window_command"):
        assert forbidden not in source
    store, sim = _setup()
    _init(sim)
    with store._connect() as conn:
        row = conn.execute("SELECT payload FROM vent_simulation_states").fetchone()
    import json
    payload = json.loads(row["payload"])
    for key in ("control_enabled", "automatic_control_enabled", "physical_window_command",
                "hardware_connected", "esp32_connected", "actuator_execution_performed",
                "pump_command_sent"):
        assert payload.get(key) in (None, False)
    assert payload.get("simulation") in (None, True)
