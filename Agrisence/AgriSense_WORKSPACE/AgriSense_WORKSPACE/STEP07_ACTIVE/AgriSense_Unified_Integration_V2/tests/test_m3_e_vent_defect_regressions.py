"""M3-E CP-03B — Defect A–G regression tests (Increment 1 corrections).

These tests pin the CP-03B Increment 1 corrections as durable, repository-level
regression coverage for the §3 defects:

A  — confirm_result must validate evidence (provenance / future / pre-movement
     timestamps) and fail the operation (never treat invalid evidence as success).
B  — read-only projection must honestly report an in-flight operation past its
     computed deadline (active_command_stale / due_timeout), never fabricate state.
C  — attempted-command timing history must reach the controller's dwell/anti-chatter
     gates (last_command_attempt_at), so a pre-movement failure blocks new movement.
D  — malformed resource scope parts must be rejected, never coerced to unscoped.
E  — replay identity must cover expected_version + stored event identity; exact replay
     idempotent; internal timeout-event namespace reserved for the server.
F  — immutable authorization snapshot pinned to the validated nested effective-policy
     timing contract and verified at persistence load time.
G  — confirmed position, timestamps and ventilation reasons must remain honest across
     uncertainty (confirm success restores reasons; fail/cancel clear stale reasons;
     post-movement failure marks position unknown/uncertain while retaining history).

Deterministic injected clocks; test-local DBs; synthetic fixtures only.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta

import pytest

from services.vent_simulation import VentSimulationError

from test_m3_e_vent_simulation import (
    NOW, FARM, PLOT, AGE_OPEN,
    _setup, _init, _cooling_create, _ack, _start, _mark_pending, _confirm,
    _mk_read, _weather,
)


def _future_ops(sim, T0):
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    _mark_pending(sim, op, T0 + timedelta(seconds=15))
    return op


def _confirm_at(sim, op, now, event_id, **overrides):
    kwargs = dict(
        event_id=event_id, operation_id=op["operation_id"],
        farm=FARM, plot=PLOT, expected_version=4,
        reported_state="open", reported_quality="ok",
        evidence_timestamp=now.isoformat(),
        provenance="synthetic_fixture",
        simulation=True, simulation_confirmed=True, now=now,
    )
    kwargs.update(overrides)
    return sim.confirm_result(**kwargs)


# ---------------------------------------------------------------------------
# A — evidence validation on confirm
# ---------------------------------------------------------------------------

def test_A1_future_evidence_fails_operation():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _future_ops(sim, T0)
    out = _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-a1",
                      evidence_timestamp=(T0 + timedelta(hours=5)).isoformat())
    assert out["status"] == "failed"
    assert out.get("mismatch_evidence") is not None
    events = out.get("events") or []
    assert events[-1]["outcome"] == "result_evidence_invalid"


def test_A2_unsupported_provenance_fails_operation():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _future_ops(sim, T0)
    out = _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-a2",
                      provenance="invented_label_xyz")
    assert out["status"] == "failed"
    assert (out.get("events") or [])[-1]["outcome"] == "result_evidence_invalid"


def test_A3_evidence_before_movement_start_fails_operation():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _future_ops(sim, T0)
    # movement start is recorded at T0+10; evidence at T0+1 precedes it
    out = _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-a3",
                      evidence_timestamp=(T0 + timedelta(seconds=1)).isoformat())
    assert out["status"] == "failed"
    assert (out.get("events") or [])[-1]["outcome"] == "result_evidence_invalid"


def test_A4_valid_evidence_confirms_operation():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _future_ops(sim, T0)
    out = _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-a4")
    assert out["status"] == "confirmed"


# ---------------------------------------------------------------------------
# B — honest awaiting-reconciliation markers
# ---------------------------------------------------------------------------

def test_B_read_only_projection_reports_stale_active_command():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    # Past the movement deadline: computed-timeout awaiting reconciliation.
    proj = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=150))
    assert proj["active_command"] is None
    assert proj["active_command_stale"] is True
    assert proj["awaiting_reconciliation"] is True
    assert proj["active_operations"][0]["due_timeout"] is True
    assert proj["active_operations"][0]["status"] == "expired"


def test_B_controller_input_projection_carries_markers():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    _start(sim, op, T0 + timedelta(seconds=10))
    info = sim.controller_input_projection(FARM, PLOT, now=T0 + timedelta(seconds=150))
    assert info["active_command_stale"] is True
    assert info["awaiting_reconciliation"] is True


# ---------------------------------------------------------------------------
# C — attempted-command history reaches the timing gates
# ---------------------------------------------------------------------------

def test_C_attempt_timestamp_forwarded_and_blocks_new_op():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    sim.fail_operation(event_id="fail-c", operation_id=op["operation_id"],
                       farm=FARM, plot=PLOT, expected_version=2,
                       reason="pre-movement failure", simulation=True,
                       simulation_confirmed=True,
                       now=T0 + timedelta(seconds=8))
    proj = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=20))
    assert proj["last_command_attempt_at"] is not None
    # Anti-chatter (30s) and min-transition interval (120s) must both hold:
    # a new movement 12s after the attempt is refused.
    with pytest.raises(VentSimulationError, match="not an eligible movement"):
        _cooling_create(sim, T0 + timedelta(seconds=20), event_id="create-after-fail")


# ---------------------------------------------------------------------------
# D — malformed scope parts rejected, never coerced
# ---------------------------------------------------------------------------

def test_D_whitespace_farm_rejected():
    store, sim = _setup()
    _init(sim)
    with pytest.raises(VentSimulationError, match="non-empty string"):
        sim.create_operation(
            event_id="scope-1", farm="   ", plot=PLOT, crop="tomato",
            stage="vegetative", environment="greenhouse",
            air_t=None, air_rh=None, weather_safety={"hazard_state": "clear"},
            simulation=True, simulation_confirmed=True, now=NOW)


def test_D_non_string_farm_rejected():
    store, sim = _setup()
    _init(sim)
    with pytest.raises(VentSimulationError, match="must be a string"):
        sim.create_operation(
            event_id="scope-1", farm=123, plot=PLOT, crop="tomato",
            stage="vegetative", environment="greenhouse",
            air_t=None, air_rh=None, weather_safety={"hazard_state": "clear"},
            simulation=True, simulation_confirmed=True, now=NOW)


# ---------------------------------------------------------------------------
# E — replay identity and internal namespace
# ---------------------------------------------------------------------------

def test_E1_differential_replay_rejected_and_E1b_exact_replay_idempotent():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    _ack(sim, op, T0 + timedelta(seconds=5))
    # Replay with a different expected_version: different intent → reject.
    with pytest.raises(VentSimulationError, match="already recorded with a different intent"):
        _ack(sim, op, T0 + timedelta(seconds=5), expected_version=99)
    # Exact replay with identical intent: idempotent.
    r = _ack(sim, op, T0 + timedelta(seconds=5))
    assert r.get("duplicate") is True


def test_E2_internal_timeout_namespace_never_claimed_by_client():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    with pytest.raises(VentSimulationError, match="reserved internal timeout-event namespace"):
        sim.acknowledge_operation(
            event_id="timeout:vent-op-x:1", operation_id=op["operation_id"],
            farm=FARM, plot=PLOT, expected_version=1,
            simulation=True, simulation_confirmed=True, now=T0)


def test_E3_failed_confirm_replay_is_idempotent():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _future_ops(sim, T0)
    # Mismatching reported state → failed op; replaying must be idempotent.
    out = _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-e3", reported_state="closed")
    assert out["status"] == "failed"
    r2 = _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-e3", reported_state="closed")
    assert r2.get("duplicate") is True


# ---------------------------------------------------------------------------
# F — immutable authorization snapshot and pinned timing contract
# ---------------------------------------------------------------------------

def test_F_snapshot_pins_nested_timing_contract():
    store, sim = _setup()
    _init(sim)
    op = _cooling_create(sim, NOW + timedelta(seconds=AGE_OPEN))
    snap = op["authorization_snapshot"]
    assert set(snap.get("effective_policy", {}).keys()) >= {
        "open_temperature_c", "close_temperature_c", "hysteresis_band_c",
        "provisional", "timing", "version"}
    pinned = snap["expiry_constraints"]
    assert pinned["acknowledgment_deadline_s"] > 0
    assert pinned["movement_start_deadline_s"] > 0
    assert pinned["movement_deadline_s"] > 0
    assert pinned["result_deadline_s"] > 0


def test_F_lifecycle_deadlines_come_from_the_pinned_contract():
    store, sim = _setup()
    _init(sim)
    op = _cooling_create(sim, NOW + timedelta(seconds=AGE_OPEN))
    pinned = op["authorization_snapshot"]["expiry_constraints"]
    assert sim._policy_deadlines(op) == {
        "movement_deadline_s": pinned["movement_deadline_s"],
        "result_deadline_s": pinned["result_deadline_s"],
    }


def test_F_tampered_snapshot_fails_closed_on_read_and_transition():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _cooling_create(sim, T0)
    conn = store._connect()
    row = conn.execute(
        "SELECT payload FROM vent_simulation_operations WHERE operation_id=?",
        (op["operation_id"],)).fetchone()
    payload = json.loads(row["payload"])
    payload["authorization_snapshot"]["expiry_constraints"]["movement_deadline_s"] = 9999.0
    conn.execute(
        "UPDATE vent_simulation_operations SET payload=? WHERE operation_id=?",
        (json.dumps(payload, ensure_ascii=False, allow_nan=False), op["operation_id"]))
    conn.commit()
    conn.close()
    # Any read of the tampered operation fails closed.
    with pytest.raises(VentSimulationError, match="snapshot fingerprint mismatch"):
        sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=10))
    # Mutations fail closed too.
    with pytest.raises(VentSimulationError, match="snapshot fingerprint mismatch"):
        _ack(sim, op, T0 + timedelta(seconds=5))


# ---------------------------------------------------------------------------
# G — honest state across uncertainty
# ---------------------------------------------------------------------------

def test_G_confirm_success_restores_reasons_and_position():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _future_ops(sim, T0)
    out = _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-g")
    assert out["status"] == "confirmed"
    proj = sim.project_state(FARM, PLOT, now=T0 + timedelta(seconds=25))
    assert proj["reported_state"] == "open"
    assert proj["last_confirmed_reported_state"] == "open"
    assert proj["active_ventilation_reasons"] == ["temperature_cooling"]


def test_G_post_movement_fail_marks_unknown_retains_history_clears_reasons():
    store, sim = _setup()
    _init(sim)
    T0 = NOW + timedelta(seconds=AGE_OPEN)
    op = _future_ops(sim, T0)
    # First confirm → position open (so history exists).
    _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-g2")
    # New op under calm conditions (a legitimate heat-loss close), then fail
    # AFTER movement start.
    T1 = T0 + timedelta(seconds=AGE_OPEN + 360)
    op2 = sim.create_operation(
        event_id="create-g2", farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative", environment="greenhouse",
        air_t=_mk_read(26.0, "°C", T1), air_rh=_mk_read(70.0, "%RH", T1),
        outside_t=_mk_read(22.0, "°C", T1), outside_rh=_mk_read(55.0, "%RH", T1),
        weather_safety=_weather(T1), simulation=True, simulation_confirmed=True,
        now=T1)
    _ack(sim, op2, T1 + timedelta(seconds=5), event_id="ack-g2")
    _start(sim, op2, T1 + timedelta(seconds=10), event_id="start-g2",
           air_t=_mk_read(26.0, "°C", T1 + timedelta(seconds=10)),
           outside_t=_mk_read(22.0, "°C", T1 + timedelta(seconds=10)),
           weather_safety=_weather(T1 + timedelta(seconds=10)))
    out = sim.fail_operation(event_id="fail-g2", operation_id=op2["operation_id"],
                             farm=FARM, plot=PLOT, expected_version=3,
                             reason="lost result", simulation=True,
                             simulation_confirmed=True,
                             now=T1 + timedelta(seconds=15))
    assert out["status"] == "failed"
    proj = sim.project_state(FARM, PLOT, now=T1 + timedelta(seconds=15))
    assert proj["reported_state"] == "unknown"
    assert proj["reported_quality"] == "uncertain"
    # Previous confirmed position/history retained as historical evidence.
    assert proj["last_confirmed_reported_state"] == "open"
    assert proj["last_confirmed_transition_at"] is not None
    # Stale reasons must not survive the failure.
    assert proj["active_ventilation_reasons"] == []


def test_G_pre_movement_fail_and_cancel_preserve_established_position_and_reasons():
    for event_id, cancel in (("fail-g3", False), ("cancel-g3", True)):
        store, sim = _setup()
        _init(sim)
        T0 = NOW + timedelta(seconds=AGE_OPEN)
        op = _cooling_create(sim, T0)
        _ack(sim, op, T0 + timedelta(seconds=5))
        _start(sim, op, T0 + timedelta(seconds=10))
        _mark_pending(sim, op, T0 + timedelta(seconds=15))
        _confirm_at(sim, op, T0 + timedelta(seconds=20), "conf-g3")
        # Established position + reasons exist; only the next operation is aborted
        # BEFORE movement starts.
        T1 = T0 + timedelta(seconds=AGE_OPEN + 360)
        op2 = sim.create_operation(
            event_id="create-g3", farm=FARM, plot=PLOT,
            crop="tomato", stage="vegetative", environment="greenhouse",
            air_t=_mk_read(26.0, "°C", T1), air_rh=_mk_read(70.0, "%RH", T1),
            outside_t=_mk_read(22.0, "°C", T1), outside_rh=_mk_read(55.0, "%RH", T1),
            weather_safety=_weather(T1), simulation=True, simulation_confirmed=True,
            now=T1)
        _ack(sim, op2, T1 + timedelta(seconds=5), event_id=f"ack-{event_id}")
        if cancel:
            out = sim.cancel_operation(event_id=event_id, operation_id=op2["operation_id"],
                                       farm=FARM, plot=PLOT, expected_version=2,
                                       reason="cancelled", simulation=True,
                                       simulation_confirmed=True,
                                       now=T1 + timedelta(seconds=10))
            assert out["status"] == "cancelled"
        else:
            out = sim.fail_operation(event_id=event_id, operation_id=op2["operation_id"],
                                     farm=FARM, plot=PLOT, expected_version=2,
                                     reason="pre-movement failure", simulation=True,
                                     simulation_confirmed=True,
                                     now=T1 + timedelta(seconds=10))
            assert out["status"] == "failed"
        proj = sim.project_state(FARM, PLOT, now=T1 + timedelta(seconds=10))
        # The previously confirmed position and rationale must be preserved.
        assert proj["reported_state"] == "open"
        assert proj["active_ventilation_reasons"] == ["temperature_cooling"]
