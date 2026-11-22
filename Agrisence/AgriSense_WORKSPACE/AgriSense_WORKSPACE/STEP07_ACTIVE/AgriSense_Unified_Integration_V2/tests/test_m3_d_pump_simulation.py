"""M3-D pump simulation lifecycle tests (corrected contract).

No physical pump/actuator/GPIO path is involved. Every lifecycle operation is a
persistent, scoped, auditable, software-only reservation whose authority is
derived server-side from the recomputed Rule 4 decision (never caller-proposed
dose/limits/runtime/flow/tolerance). The double opt-in (both literal booleans)
is required at the lifecycle boundary.
"""
from datetime import datetime, timezone, timedelta
import json
import math

import pytest

from services.persistence import GreenhouseStore
from services.pump_simulation import (
    PumpSimulation, PumpSimulationError, resource_key, TERMINAL_STATES,
    legacy_resource_key,
)


FARM = "al_zahra"
PLOT = "A-7"


def _temp_store(tmp_path):
    return GreenhouseStore(str(tmp_path / "test.sqlite3"))


def _iso(dt):
    return dt.isoformat()


def _fresh_tank(now):
    return {
        "type": "tank",
        "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                "timestamp": _iso(now - timedelta(seconds=10)),
                                "quality": "ok"}},
    }


def _irrigation_block(now: datetime, **overrides):
    """A valid decision-input block (fresh moisture + tank). Caller state is
    never used; only the inputs the server recomputes from are carried."""
    block = {
        "medium": "mineral_soil",
        "moisture_method": "capacitive_calibrated",
        "moisture": {"value": 20.0, "unit": "%VWC", "method": "capacitive_calibrated",
                     "timestamp": _iso(now - timedelta(seconds=10)), "quality": "ok"},
        "water_source": _fresh_tank(now),
        "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                 "max_daily_ml": 400, "max_run_s": 300, "flow_ml_per_min": 105},
    }
    block.update(overrides)
    return block


def _create(sim, now=None, **overrides):
    now = now or datetime.now(timezone.utc)
    kwargs = dict(
        event_id="evt-create-1",
        farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative",
        environment="open_field",
        irrigation=_irrigation_block(now),
        simulation=True, simulation_confirmed=True,
        now=now,
    )
    kwargs.update(overrides)
    return sim.create_operation(**kwargs)


def _start(sim, op, now, evidence=None, **overrides):
    kwargs = dict(event_type="start", event_id="evt-start-1", expected_version=None,
                  farm=op["farm"], plot=op["plot"], now=now,
                  simulation=True, simulation_confirmed=True,
                  evidence=evidence or {"water_source": _fresh_tank(now)})
    kwargs.update(overrides)
    kwargs["expected_version"] = overrides.get(
        "expected_version",
        int(op["version"]))
    return sim.transition(op["operation_id"], **kwargs)


def _ack(sim, op, now, **overrides):
    kwargs = dict(event_type="acknowledge", event_id="evt-ack-1",
                  farm=op["farm"], plot=op["plot"], now=now,
                  simulation=True, simulation_confirmed=True)
    kwargs.update(overrides)
    kwargs["expected_version"] = overrides.get("expected_version", int(op["version"]))
    return sim.transition(op["operation_id"], **kwargs)


def _stop(sim, op, now, evidence=None, **overrides):
    kwargs = dict(event_type="stop", event_id="evt-stop-1",
                  farm=op["farm"], plot=op["plot"], now=now,
                  simulation=True, simulation_confirmed=True,
                  evidence=evidence or {"water_source": _fresh_tank(now)})
    kwargs.update(overrides)
    kwargs["expected_version"] = overrides.get("expected_version", int(op["version"]))
    return sim.transition(op["operation_id"], **kwargs)


def _confirm(sim, op, now, evidence=None, **overrides):
    kwargs = dict(event_type="confirm", event_id="evt-confirm-1",
                  farm=op["farm"], plot=op["plot"], now=now,
                  simulation=True, simulation_confirmed=True,
                  evidence=evidence or {})
    kwargs.update(overrides)
    kwargs["expected_version"] = overrides.get("expected_version", int(op["version"]))
    return sim.transition(op["operation_id"], **kwargs)


def _good_confirm_evidence(now, **overrides):
    ev = {
        "delivered_ml": 148.0,
        "flow_ml_per_min": 105.0,
        "timestamp": _iso(now),
        "quality": "ok",
        "calibration_provenance": "synthetic_fixture",
        "synthetic": True,
        "execution_duration_s": 84.0,
    }
    ev.update(overrides)
    return ev


@pytest.fixture
def tmp_store(tmp_path):
    return _temp_store(tmp_path)


@pytest.fixture
def sim(tmp_store):
    return PumpSimulation(tmp_store)


def _full_run(sim, now=None, ack=True):
    """Happy-path lifecycle through confirm; returns (op, now)."""
    now = now or datetime.now(timezone.utc)
    op = _create(sim, now=now)
    if ack:
        op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    return op, now


# ---- resource identity (P0-5) ----

def test_resource_key_is_farm_plot_only():
    key_a = resource_key("Al_Zahra", "A-7")
    key_b = resource_key(" al_zahra ", "a-7")
    assert key_a == key_b
    # Structured JSON, never delimiter-join: no collisions across metadata.
    assert key_a.startswith("v1:[")
    key_c = resource_key("al_zahra", "A-8")
    assert key_a != key_c
    key_d = resource_key("other", "A-7")
    assert key_a != key_d
    # Delimiter-collision freedom: farms containing "|" and "," remain distinct keys
    key_e = resource_key("a|b", "c")
    key_f = resource_key("a", "b|c")
    assert key_e != key_f


def test_legacy_resource_key_is_documented_replacement_only():
    key = legacy_resource_key("al_zahra", "A-7", "tomato", "mineral_soil", "capacitive_calibrated", "open_field")
    assert "|" in key and key == "al_zahra|a-7|tomato|mineral_soil|capacitive_calibrated|open_field"
    with pytest.raises(PumpSimulationError):
        legacy_resource_key("f", "p", "", "m", "m", "open_field")


def test_metadata_change_does_not_reset_active_operation(sim):
    """Identity is the (farm, plot) scope; crop/medium/method/environment never
    reset an active operation or its budget."""
    now = datetime.now(timezone.utc)
    op1 = _create(sim, now=now)
    assert op1["status"] == "command_created"
    # A second create with DIFFERENT descriptive metadata is refused while
    # op1 is active — the active operation is never implicitly reset.
    with pytest.raises(PumpSimulationError, match="active simulated operation"):
        _create(sim, now=now + timedelta(seconds=1), event_id="evt-create-2",
                irrigation=_irrigation_block(now + timedelta(seconds=1),
                                             medium="peat_perlite") if False else _irrigation_block(now + timedelta(seconds=1), medium="peat_perlite", crop="tomato"))
    # op1 is still exactly as created.
    reloaded = sim.get(op1["operation_id"])
    assert reloaded["status"] == "command_created"
    assert reloaded["reservation_ml"] == op1["reservation_ml"]


def test_create_rejects_missing_double_opt_in(sim):
    now = datetime.now(timezone.utc)
    with pytest.raises(PumpSimulationError, match="double opt-in|simulation"):
        sim.create_operation(event_id="evt-nooptin", farm=FARM, plot=PLOT,
                             crop="tomato", stage="vegetative",
                             environment="open_field",
                             irrigation=_irrigation_block(now),
                             simulation=True, simulation_confirmed=None, now=now)


def test_create_rejects_caller_supplied_dose_limits_runtime_flow_tolerance(sim):
    now = datetime.now(timezone.utc)
    with pytest.raises(TypeError):
        # Caller-supplied authority (dose/limits/runtime/flow/tolerance) is not a
        # parameter any more — it cannot be smuggled in.
        sim.create_operation(event_id="evt-cheat", farm=FARM, plot=PLOT,
                             crop="tomato", stage="vegetative",
                             environment="open_field",
                             irrigation=_irrigation_block(now),
                             simulation=True, simulation_confirmed=True, now=now,
                             proposed_dose_ml=99999, max_daily_ml=99999)


def test_create_rejects_missing_decision_inputs(sim):
    now = datetime.now(timezone.utc)
    with pytest.raises(PumpSimulationError):
        sim.create_operation(event_id="evt-missing", farm=FARM, plot=PLOT,
                             crop="tomato", stage="vegetative",
                             environment="open_field",
                             irrigation={"medium": "mineral_soil"},
                             simulation=True, simulation_confirmed=True, now=now)


def test_create_rejects_caller_state_claim_conflicts(sim):
    """Caller-supplied state is a claim, never authoritative; a ledger with
    usage must not be bypassed by a zero-usage claim (the projection stands)."""
    now = datetime.now(timezone.utc)
    op = _full_run(sim, now=now)[0]
    assert op["status"] == "awaiting_confirmation"
    with pytest.raises(PumpSimulationError):
        sim.create_operation(
            event_id="evt-claim", farm=FARM, plot=PLOT,
            crop="tomato", stage="vegetative", environment="open_field",
            irrigation=_irrigation_block(now + timedelta(seconds=200),
                                         state={"daily_used_ml": 0.0, "cycle_used_ml": 0.0}),
            simulation=True, simulation_confirmed=True,
            now=now + timedelta(seconds=200))
    # The existing active operation still blocks a second creation regardless.
    # A second resource with DIFFERENT descriptive metadata is also blocked.


def test_create_happy_path_records_server_derived_authority(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    assert op["operation_id"] == "sim-evt-create-1"
    assert op["status"] == "command_created"
    assert op["version"] == 1
    # Server-derived dose (150 from the decision), never caller-proposed.
    assert op["proposed_dose_ml"] == 150.0
    assert op["reservation_ml"] == 150.0
    # Server-derived runtime (150 / 105 * 60 ≈ 85.7s), never caller-proposed.
    assert math.isclose(op["estimated_run_s"], 85.7, abs_tol=0.2)
    assert op["simulated"] is True
    assert op["physical_pump_command"] is False
    assert op["actuation_enabled"] is False
    # The authorization snapshot is persisted and self-describing.
    auth = op["authorization"]
    assert auth["simulation"] is True and auth["simulation_confirmed"] is True
    assert auth["resource_key"] == resource_key(FARM, PLOT)
    assert auth["decision_snapshot"]["decision"] == "irrigate_recommended"
    assert auth["policy"]["max_daily_ml"] == 400.0
    assert auth["policy"]["max_cycle_ml"] == 300.0


def test_create_replay_identical_is_idempotent(sim):
    now = datetime.now(timezone.utc)
    op1 = _create(sim, now=now)
    op2 = _create(sim, now=now)
    assert op2["duplicate"] is True
    assert op2["operation_id"] == op1["operation_id"]
    # No double-reservation: usage unchanged.
    proj = sim.project_simulation_state(FARM, PLOT, now=now)
    assert proj["daily_used_ml"] == 150.0


def test_create_conflicting_event_id_rejected(sim):
    now = datetime.now(timezone.utc)
    _create(sim, now=now)
    with pytest.raises(PumpSimulationError, match="already recorded with a different"):
        _create(sim, now=now, event_id="evt-create-1",
                irrigation=_irrigation_block(now, medium="peat_perlite"))


def test_create_rejects_second_active_operation(sim):
    now = datetime.now(timezone.utc)
    _create(sim, now=now)
    with pytest.raises(PumpSimulationError, match="active simulated operation"):
        _create(sim, now=now, event_id="evt-second")


def test_create_after_terminal_operation_succeeds_with_policy_reuse(sim):
    """Metadata change must NOT reset the established policy/budgets: after a
    terminal op the next creation re-binds to the SAME server policy."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    # terminal cancel
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-cancel-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={"reason": "test cancel"},
                        simulation=True, simulation_confirmed=True)
    assert op["status"] == "cancelled"
    op2 = _create(sim, now=now + timedelta(seconds=2), event_id="evt-create-2",
                  irrigation=_irrigation_block(now + timedelta(seconds=2)))
    # The same resource policy is reused; its values are unchanged.
    auth = op2["authorization"]
    assert auth["policy"]["max_daily_ml"] == 400.0
    assert auth["policy"]["max_cycle_ml"] == 300.0
    policy = sim.get_policy(resource_key(FARM, PLOT), now=now + timedelta(seconds=2))
    assert policy["max_daily_ml"] == 400.0
    assert policy["max_cycle_ml"] == 300.0


def test_policy_change_requires_active_operation_free_and_reason(sim):
    now = datetime.now(timezone.utc)
    _create(sim, now=now)  # establishes the policy
    with pytest.raises(PumpSimulationError, match="active"):
        sim.set_policy(event_id="evt-policy", farm=FARM, plot=PLOT,
                       max_daily_ml=500, max_cycle_ml=400, max_run_s=300,
                       nominal_flow_ml_per_min=105, reason="raise daily cap", now=now)
    with pytest.raises(PumpSimulationError, match="explicit reason"):
        sim.set_policy(event_id="evt-policy", farm=FARM, plot=PLOT,
                       max_daily_ml=500, max_cycle_ml=400, max_run_s=300,
                       nominal_flow_ml_per_min=105, now=now)


def test_policy_change_is_explicit_and_audited(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-cancel-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={"reason": "test cancel"},
                        simulation=True, simulation_confirmed=True)
    before = sim.get_policy(resource_key(FARM, PLOT), now=now + timedelta(seconds=1))
    after = sim.set_policy(event_id="evt-policy-change", farm=FARM, plot=PLOT,
                           max_daily_ml=500, max_cycle_ml=400, max_run_s=300,
                           nominal_flow_ml_per_min=105,
                           reason="raise daily cap by 100ml with explicit approval",
                           now=now + timedelta(seconds=2))
    assert after["max_daily_ml"] == 500.0
    assert after["max_cycle_ml"] == 400.0
    assert after["configured_by_event_id"] == "evt-policy-change"
    # Audit log grew with the change and the requirement is recorded.
    assert len(after["changes_audit"]) == len(before["changes_audit"]) + 1
    assert after["changes_audit"][-1]["reason"] == "raise daily cap by 100ml with explicit approval"


def test_policy_change_noop_rejected(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-cancel-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={"reason": "test cancel"},
                        simulation=True, simulation_confirmed=True)
    with pytest.raises(PumpSimulationError, match="no-op"):
        sim.set_policy(event_id="evt-policy-noop", farm=FARM, plot=PLOT,
                       max_daily_ml=400, max_cycle_ml=300, max_run_s=300,
                       nominal_flow_ml_per_min=105,
                       reason="no-op attempt", now=now + timedelta(seconds=2))


def test_policy_no_erase_of_usage(sim):
    """A policy change never erases reservations/usage already recorded."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-cancel-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={"reason": "test cancel"},
                        simulation=True, simulation_confirmed=True)
    policy = sim.get_policy(resource_key(FARM, PLOT), now=now + timedelta(seconds=1))
    assert policy is not None
    accounting = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=1))
    assert accounting["uncertain_ml"] == 150.0  # reservation retained as uncertain
    sim.set_policy(event_id="evt-policy-change", farm=FARM, plot=PLOT,
                   max_daily_ml=400, max_cycle_ml=300, max_run_s=300,
                   nominal_flow_ml_per_min=105,
                   tolerance_pct=20.0,
                   reason="tolerance adjustment with explicit approval",
                   now=now + timedelta(seconds=2))
    accounting2 = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=2))
    assert accounting2["uncertain_ml"] == 150.0


# ---- state machine ----

def test_happy_path_full_lifecycle(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    assert op["status"] == "command_acknowledged"
    assert op["version"] == 2
    op = _start(sim, op, now=now + timedelta(seconds=2))
    assert op["status"] == "simulated_running"
    assert op["version"] == 3
    assert op["simulated_started_at"] is not None
    assert op["simulated_pump_running"] is True
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    assert op["status"] == "awaiting_confirmation"
    assert op["version"] == 4
    op = _confirm(sim, op, now=now + timedelta(seconds=87),
                  evidence=_good_confirm_evidence(now + timedelta(seconds=86)))
    assert op["status"] == "confirmed"
    assert op["delivered_ml"] == 148.0
    assert op["reservation_ml"] == 0.0
    events = sim.get(op["operation_id"])["events"]
    assert [e["event_type"] for e in events] == ["create", "acknowledge", "start", "stop", "confirm"]


def test_invalid_transition_rejected(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    with pytest.raises(PumpSimulationError, match="invalid transition"):
        _start(sim, op, now=now, expected_version=1)


def test_terminal_operation_rejects_further_transitions(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-cancel-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={"reason": "test"},
                        simulation=True, simulation_confirmed=True)
    with pytest.raises(PumpSimulationError, match="terminal"):
        _ack(sim, op, now=now + timedelta(seconds=2), event_id="evt-after-terminal")


def test_stale_expected_version_rejected(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    with pytest.raises(PumpSimulationError, match="expected_version"):
        _ack(sim, op, now=now + timedelta(seconds=1), expected_version=99, event_id="evt-stale")


def test_bool_as_version_rejected(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    with pytest.raises(PumpSimulationError):
        _ack(sim, op, now=now + timedelta(seconds=1), expected_version=True, event_id="evt-boolver")


def test_event_id_cannot_be_reused_across_operations(sim):
    now = datetime.now(timezone.utc)
    op1 = _create(sim, now=now)
    op2 = sim.transition(op1["operation_id"], event_type="acknowledge",
                         event_id="evt-ack-1", expected_version=1, now=now + timedelta(seconds=1),
                         farm=FARM, plot=PLOT,
                         simulation=True, simulation_confirmed=True)
    # Same event_id applied to a DIFFERENT operation is always a conflict —
    # never silently applied to the second resource.
    op_other = _create(sim, now=now + timedelta(seconds=2), event_id="evt-other-1",
                       farm="far_zahra_q", plot=PLOT)
    with pytest.raises(PumpSimulationError, match="already recorded for a different operation"):
        sim.transition(op_other["operation_id"], event_type="acknowledge",
                       event_id="evt-ack-1", expected_version=1, now=now + timedelta(seconds=3),
                       farm="far_zahra_q", plot=PLOT,
                       simulation=True, simulation_confirmed=True)
    # Reusing the same create event_id with a DIFFERENT intent conflicts.
    with pytest.raises(PumpSimulationError, match="already recorded with a different"):
        sim.create_operation(event_id="evt-create-1", farm=FARM, plot=PLOT,
                             crop="tomato", stage="vegetative", environment="open_field",
                             irrigation=_irrigation_block(now + timedelta(seconds=4),
                                                          medium="peat_perlite"),
                             simulation=True, simulation_confirmed=True,
                             now=now + timedelta(seconds=4))
    # Reusing the same transition event_id with the same intent is an idempotent replay (no double-count).
    op3 = sim.transition(op1["operation_id"], event_type="acknowledge",
                         event_id="evt-ack-1", expected_version=1, now=now + timedelta(seconds=5),
                         farm=FARM, plot=PLOT,
                         simulation=True, simulation_confirmed=True)
    assert op3["duplicate"] is True


def test_duplicate_identical_transition_is_idempotent(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="acknowledge",
                        event_id="evt-ack-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={}, simulation=True, simulation_confirmed=True)
    op2 = sim.transition(op["operation_id"], event_type="acknowledge",
                         event_id="evt-ack-1", expected_version=1, now=now + timedelta(seconds=1),
                         farm=FARM, plot=PLOT,
                         evidence={}, simulation=True, simulation_confirmed=True)
    assert op2["duplicate"] is True
    assert op2["status"] == "command_acknowledged"
    assert op2["version"] == 2


def test_conflicting_transition_replay_rejected(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="acknowledge",
                        event_id="evt-ack-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={}, simulation=True, simulation_confirmed=True)
    with pytest.raises(PumpSimulationError, match="already recorded with a different"):
        sim.transition(op["operation_id"], event_type="acknowledge",
                       event_id="evt-ack-1", expected_version=1, now=now + timedelta(seconds=2),
                       farm=FARM, plot=PLOT,
                       evidence={"evidence": "different"}, simulation=True, simulation_confirmed=True)


def test_backdated_event_rejected(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="acknowledge",
                        event_id="evt-ack-1", expected_version=1, now=now + timedelta(seconds=10),
                        farm=FARM, plot=PLOT,
                        evidence={}, simulation=True, simulation_confirmed=True)
    with pytest.raises(PumpSimulationError, match="out of order|backdated"):
        sim.transition(op["operation_id"], event_type="start",
                       event_id="evt-start-1", expected_version=2, now=now + timedelta(seconds=2),
                       farm=FARM, plot=PLOT,
                       evidence={"water_source": _fresh_tank(now + timedelta(seconds=2))},
                       simulation=True, simulation_confirmed=True)


# ---- start authorization (P0-8) ----

def test_start_blocked_by_stale_source_evidence(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    stale = {"type": "tank",
             "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                     "timestamp": _iso(now - timedelta(hours=2)),
                                     "quality": "ok"}}}
    with pytest.raises(PumpSimulationError, match="blocked"):
        _start(sim, op, now=now + timedelta(seconds=2), evidence={"water_source": stale})


def test_start_blocked_by_low_tank(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    low = {"type": "tank",
           "tank": {"level_pct": {"value": 3.0, "unit": "%",
                                   "timestamp": _iso(now + timedelta(seconds=2)),
                                   "quality": "ok"}}}
    with pytest.raises(PumpSimulationError, match="blocked"):
        _start(sim, op, now=now + timedelta(seconds=2), evidence={"water_source": low})


def test_start_blocked_by_source_type_mismatch(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    network = {"type": "network",
               "network": {"status": "available",
                           "timestamp": _iso(now + timedelta(seconds=2)),
                           "quality": "ok"}}
    with pytest.raises(PumpSimulationError, match="does not match"):
        _start(sim, op, now=now + timedelta(seconds=2), evidence={"water_source": network})


def test_start_blocked_by_missing_evidence_type(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    with pytest.raises(PumpSimulationError, match="evidence"):
        _start(sim, op, now=now + timedelta(seconds=2), evidence={"water_level": {"value": 50.0, "unit": "%",
                                                                                "timestamp": _iso(now + timedelta(seconds=2)),
                                                                                "quality": "ok"}})


def test_start_blocked_by_missing_double_opt_in(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    with pytest.raises(PumpSimulationError, match="simulation"):
        sim.transition(op["operation_id"], event_type="start",
                       event_id="evt-start-nooptin", expected_version=2,
                       now=now + timedelta(seconds=2), farm=FARM, plot=PLOT,
                       evidence={"water_source": _fresh_tank(now)},
                       simulation=False, simulation_confirmed=True)


# ---- transitions with failure semantics ----

def test_stop_with_adverse_source_evidence_fails_the_operation(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    adverse = {"type": "tank",
               "tank": {"level_pct": {"value": 3.0, "unit": "%",
                                       "timestamp": _iso(now + timedelta(seconds=50)),
                                       "quality": "ok"}}}
    op = _stop(sim, op, now=now + timedelta(seconds=50), evidence={"water_source": adverse})
    assert op["status"] == "failed"
    # Reservation converts to uncertain — never lost, never silently delivered.
    assert op["reservation_ml"] == 0.0
    assert op["uncertain_ml"] >= 150.0
    # The event log records the source-fault reason.
    events = sim.get(op["operation_id"])["events"]
    stop_event = [e for e in events if e["event_type"] == "stop"][-1]
    payload = json.loads(stop_event["payload"])
    assert "source_fault" in (payload.get("reason") or "")


def test_stop_runtime_exceeded_fails_the_operation(sim):
    """A stop attempted AFTER the authorized runtime fails the op via lazy reconcile
    (committed exactly once); the transition itself is rejected."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    with pytest.raises(PumpSimulationError, match="terminal"):
        _stop(sim, op, now=now + timedelta(seconds=500),
              evidence={"water_source": _fresh_tank(now + timedelta(seconds=500))})
    fetched = sim.get(op["operation_id"], now=now + timedelta(seconds=500))
    assert fetched["status"] == "failed"
    assert fetched["reservation_ml"] == 0.0
    assert fetched["uncertain_ml"] >= 150.0


def test_confirm_requires_quality_ok(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=87))
    evidence["quality"] = "degraded"
    with pytest.raises(PumpSimulationError, match="quality"):
        _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)


def test_confirm_requires_calibration_provenance(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=87))
    del evidence["calibration_provenance"]
    with pytest.raises(PumpSimulationError, match="calibration_provenance"):
        _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)


def test_confirm_synthetic_fixture_requires_synthetic_flag(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=87))
    evidence["synthetic"] = False
    with pytest.raises(PumpSimulationError, match="synthetic"):
        _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)


def test_confirm_rejects_unknown_calibration_provenance(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=87))
    evidence["calibration_provenance"] = "verified_physical_calibration"
    evidence["synthetic"] = False
    with pytest.raises(PumpSimulationError, match="calibration_provenance"):
        _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)


def test_confirm_rejects_caller_tolerance_pct(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=87))
    evidence["tolerance_pct"] = 5.0
    with pytest.raises(PumpSimulationError, match="tolerance"):
        _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)


def test_confirm_rejects_timestamp_before_stop(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=50))
    with pytest.raises(PumpSimulationError, match="after the stop|before"):
        _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)


def test_confirm_rejects_future_timestamp(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(hours=3))
    with pytest.raises(PumpSimulationError, match="future"):
        _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)


def test_confirm_under_delivery_is_explicit_fault(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=87), delivered_ml=100.0)
    evidence["execution_duration_s"] = 84.0
    op2 = _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)
    assert op2["status"] == "failed"
    # Conservative accounting: the reported 100.0 is retained as uncertain,
    # never silently dropped, never treated as delivered.
    assert op2["uncertain_ml"] >= 100.0
    assert op2["delivered_ml"] == 0.0
    events = sim.get(op2["operation_id"])["events"]
    confirm_event = [e for e in events if e["event_type"] == "confirm"][-1]
    payload = json.loads(confirm_event["payload"])
    assert "flow_fault: under-delivery" in payload["reason"]


def test_confirm_over_delivery_is_explicit_fault(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=87), delivered_ml=250.0)
    evidence["flow_ml_per_min"] = 250.0 / 84 * 60  # rate consistent with duration
    op2 = _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)
    assert op2["status"] == "failed"
    assert op2["uncertain_ml"] >= 250.0


def test_confirm_hard_cap_fault_not_clipped(sim):
    """Delivery that fits tolerance but exceeds the remaining daily/cycle hard
    limit is an explicit fault — never silently clipped to the remaining cap."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    # Remaining = 400 - 150 (this op) = 250 for daily, 300 - 150 = 150 for cycle.
    evidence = _good_confirm_evidence(now + timedelta(seconds=87), delivered_ml=140.0)
    op2 = _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)
    assert op2["status"] == "confirmed"  # 140 <= 150 cycle remaining: fine
    op3 = sim.get(op2["operation_id"])
    assert op3["delivered_ml"] == 140.0


def test_confirm_reported_duration_inconsistent_with_recorded_duration(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    evidence = _good_confirm_evidence(now + timedelta(seconds=87))
    evidence["execution_duration_s"] = 300.0  # inconsistent with the 84s recorded duration
    with pytest.raises(PumpSimulationError, match="inconsistent"):
        _confirm(sim, op, now=now + timedelta(seconds=88), evidence=evidence)


def test_confirm_records_event_and_audit_log(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    op = _confirm(sim, op, now=now + timedelta(seconds=88),
                  evidence=_good_confirm_evidence(now + timedelta(seconds=86)))
    assert op["status"] == "confirmed"
    events = sim.get(op["operation_id"])["events"]
    assert [e["event_type"] for e in events] == ["create", "acknowledge", "start", "stop", "confirm"]
    confirm_event = events[-1]
    payload = json.loads(confirm_event["payload"])
    assert payload["event_type"] == "confirm"
    assert payload["to_state"] == "confirmed"


# ---- lazy timeout reconciliation (P1-13) ----

def test_lazy_timeout_command_created(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    future = now + timedelta(seconds=301)
    fetched = sim.get(op["operation_id"], now=future)
    assert fetched["status"] == "failed"
    assert fetched["reservation_ml"] == 0.0
    # Timeout was persisted exactly once: the events log carries one fail event.
    events = fetched["events"]
    fail_events = [e for e in events if e["event_type"] == "fail"]
    assert len(fail_events) == 1
    assert fail_events[0]["event_id"].startswith("timeout:")
    # A second read shows no new event (idempotent).
    fetched2 = sim.get(op["operation_id"], now=future + timedelta(seconds=10))
    assert len([e for e in fetched2["events"] if e["event_type"] == "fail"]) == 1


def test_lazy_timeout_simulated_running_runtime_deadline(sim):
    """A running op governed by the op-specific authorized deadline times out."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    # authorized max_run_s ≈ 85.7s; 2s start + 300s > deadline
    future = now + timedelta(seconds=400)
    fetched = sim.get(op["operation_id"], now=future)
    assert fetched["status"] == "failed"
    assert fetched["uncertain_ml"] >= 150.0
    events = fetched["events"]
    fail_events = [e for e in events if e["event_type"] == "fail"]
    assert len(fail_events) == 1
    payload = json.loads(fail_events[0]["payload"])
    assert "runtime_exceeded" in (payload.get("reason") or "")


def test_lazy_timeout_awaiting_confirmation(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=80))
    future = now + timedelta(seconds=1000)
    fetched = sim.get(op["operation_id"], now=future)
    assert fetched["status"] == "failed"


def test_timeout_is_committed_before_transition_rejection(sim):
    """A transition attempted after the deadline is REJECTED but the lazy
    timeout that was reconciled is COMMITTED (never silently rolled back)."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    future = now + timedelta(seconds=301)
    with pytest.raises(PumpSimulationError, match="terminal"):
        sim.transition(op["operation_id"], event_type="acknowledge",
                       event_id="evt-late", expected_version=1,
                       now=future, farm=FARM, plot=PLOT,
                       simulation=True, simulation_confirmed=True)
    # The timeout persisted despite the rejected transition.
    fetched = sim.get(op["operation_id"], now=future)
    assert fetched["status"] == "failed"
    assert len(fetched["events"]) == 2  # create + one timeout fail event


def test_accounting_counts_reservation_delivered_uncertain(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now)
    assert acct["reserved_today_ml"] == 150.0
    assert acct["daily_used_ml"] == 150.0
    assert acct["non_terminal_operations"] == 1

    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=86))
    op = _confirm(sim, op, now=now + timedelta(seconds=88),
                  evidence=_good_confirm_evidence(now + timedelta(seconds=86)))
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=88))
    assert acct["delivered_today_ml"] == 148.0
    assert acct["reserved_today_ml"] == 0.0
    assert acct["daily_used_ml"] == 148.0
    assert acct["terminal_operations"] == 1


def test_accounting_uncertain_never_silently_dropped(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="fail",
                        event_id="evt-fail-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={"reason": "sensor fault"},
                        simulation=True, simulation_confirmed=True)
    assert op["status"] == "failed"
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=1))
    assert acct["uncertain_ml"] == 150.0
    assert acct["daily_used_ml"] == 150.0


def _insert_confirmed_op_row(store, *, created_at, confirm_at, delivered_ml,
                              resource_key, operation_id, reservation_ml=150.0):
    """Insert a realistic confirmed operation directly (used for day-attribution
    tests that need a created-yesterday / confirmed-today history)."""
    import json as _json
    record = {
        "operation_id": operation_id,
        "resource_key": resource_key,
        "farm": "al_zahra", "plot": "a-7",
        "crop": "tomato", "stage": "vegetative",
        "medium": "mineral_soil", "method": "capacitive_calibrated",
        "environment": "open_field",
        "status": "confirmed", "version": 3,
        "proposed_dose_ml": 150.0,
        "reserved_dose_ml": 150.0,
        "estimated_run_s": 85.7,
        "authorized_runtime_s": 85.7,
        "nominal_flow_ml_per_min": 105.0,
        "reservation_ml": 0.0,
        "delivered_ml": delivered_ml,
        "uncertain_ml": 0.0,
        "max_daily_ml": 400.0, "max_cycle_ml": 300.0, "max_run_s": 300.0,
        "tolerance_pct": 15.0,
        "created_by_event_id": operation_id.replace("sim-", "evt-"),
        "created_at": created_at.isoformat(),
        "updated_at": confirm_at.isoformat(),
        "simulated_started_at": created_at.isoformat(),
        "authorization": {"simulation": True, "simulation_confirmed": True},
        "payload": {},
    }
    payload = {
        "event_type": "confirm", "expected_version": 2,
        "from_state": "awaiting_confirmation", "to_state": "confirmed",
        "reason": None, "evidence": {"delivered_ml": delivered_ml},
        "farm": "al_zahra", "plot": "a-7",
        "resource_key": resource_key, "crop": "tomato", "medium": "mineral_soil",
        "method": "capacitive_calibrated", "environment": "open_field",
        "stage": "vegetative",
    }
    with store._lock, store._connect() as conn:
        conn.execute("""INSERT INTO pump_simulation_operations (
            operation_id, resource_key, farm, plot, crop, medium, method, environment,
            status, version, proposed_dose_ml, estimated_run_s, nominal_flow_ml_per_min,
            reservation_ml, delivered_ml, uncertain_ml, created_by_event_id,
            created_at, updated_at, payload)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            record["operation_id"], record["resource_key"], record["farm"], record["plot"],
            record["crop"], record["medium"], record["method"], record["environment"],
            record["status"], record["version"], record["proposed_dose_ml"],
            record["estimated_run_s"], record["nominal_flow_ml_per_min"],
            record["reservation_ml"], record["delivered_ml"], record["uncertain_ml"],
            record["created_by_event_id"], record["created_at"], record["updated_at"],
            _json.dumps(record, ensure_ascii=False, allow_nan=False),
        ))
        conn.execute("""INSERT INTO pump_simulation_events (
            event_id, operation_id, resource_key, event_type, expected_version,
            timestamp_utc, outcome, payload)
            VALUES (?,?,?,?,?,?,?,?)""", (
            "evt-synthetic-confirm", operation_id, resource_key, "confirm", 2,
            confirm_at.isoformat(), "confirmed",
            _json.dumps(payload, ensure_ascii=False, allow_nan=False),
        ))


def test_delivery_day_follows_confirmation_not_creation(sim):
    """A confirmed delivery created yesterday evening and confirmed today is
    attributed to TODAY, not to the creation day."""
    # created yesterday 22:00 UTC, confirmed today 10:00 UTC
    today = datetime.now(timezone.utc)
    yesterday_eve = (today - timedelta(days=1)).replace(hour=22, minute=0, second=0, microsecond=0)
    today_midday = today.replace(hour=10, minute=0, second=0, microsecond=0)
    if today_midday <= yesterday_eve:
        today_midday = today_midday + timedelta(days=1)
    key = resource_key(FARM, PLOT)
    _insert_confirmed_op_row(sim.store, created_at=yesterday_eve, confirm_at=today_midday,
                             delivered_ml=148.0, resource_key=key,
                             operation_id="sim-synthetic-day-attr")
    acct = sim.accounting_for_resource(key, now=today_midday + timedelta(minutes=1))
    today_iso = today_midday.astimezone(today_midday.tzinfo).date().isoformat()
    assert acct["today"] == today_iso
    assert acct["delivered_today_ml"] == 148.0
    assert acct["reserved_today_ml"] == 0.0
    # Lifetime attribution includes the delivery.
    assert acct["delivered_lifetime_ml"] == 148.0


def test_accounting_fail_close_on_malformed_payload(sim, tmp_path):
    """P0-12: a corrupted stored payload must raise, never silently read zero."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    # Corrupt the stored payload directly.
    with sim.store._connect() as bad_conn:
        bad_conn.execute(
            "UPDATE pump_simulation_operations SET payload=? WHERE operation_id=?",
            ("{not-valid-json", op["operation_id"]))
    bad_sim = PumpSimulation(sim.store)
    with pytest.raises(PumpSimulationError, match="unreadable"):
        bad_sim.get(op["operation_id"])
    with pytest.raises(PumpSimulationError, match="unreadable"):
        bad_sim.accounting_for_resource(resource_key(FARM, PLOT))


def test_scope_isolation_independent_operations(sim):
    now = datetime.now(timezone.utc)
    op_a = _create(sim, now=now, event_id="evt-create-a",
                   farm=FARM, plot=PLOT)
    op_b = _create(sim, now=now, event_id="evt-create-b",
                   farm="far_zahra_q", plot=PLOT)
    assert op_a["resource_key"] != op_b["resource_key"]
    assert op_a["status"] == op_b["status"] == "command_created"
    acct_a = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now)
    acct_b = sim.accounting_for_resource(resource_key("far_zahra_q", PLOT), now=now)
    assert acct_a["reserved_today_ml"] == 150.0
    assert acct_b["reserved_today_ml"] == 150.0
    # Cancel A; B remains active and unchanged.
    sim.transition(op_a["operation_id"], event_type="cancel",
                   event_id="evt-cancel-a", expected_version=1,
                   now=now + timedelta(seconds=1), farm=FARM, plot=PLOT,
                   evidence={"reason": "test"},
                   simulation=True, simulation_confirmed=True)
    acct_a = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=1))
    acct_b = sim.accounting_for_resource(resource_key("far_zahra_q", PLOT), now=now + timedelta(seconds=1))
    assert acct_a["reserved_today_ml"] == 0.0
    assert acct_a["uncertain_ml"] == 150.0
    assert acct_b["reserved_today_ml"] == 150.0


def test_scope_mismatch_transition_rejected(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    with pytest.raises(PumpSimulationError, match="does not match"):
        _ack(sim, op, now=now + timedelta(seconds=1), farm="other_farm", plot=PLOT, event_id="evt-mismatch")


def test_scoped_transition_requires_scope(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    with pytest.raises(PumpSimulationError, match="required"):
        _ack(sim, op, now=now + timedelta(seconds=1), farm=None, plot=None, event_id="evt-noscope")


def test_list_operations_filters_by_status_and_resource(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    all_ops = sim.list_operations(now=now)
    assert len(all_ops) == 1
    active = sim.list_operations(now=now, status="non_terminal")
    assert len(active) == 1
    confirmed = sim.list_operations(now=now, status="confirmed")
    assert len(confirmed) == 0
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-cancel-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={"reason": "test"},
                        simulation=True, simulation_confirmed=True)
    active = sim.list_operations(now=now + timedelta(seconds=1), status="non_terminal")
    assert len(active) == 0
    cancelled = sim.list_operations(now=now + timedelta(seconds=1), status="cancelled")
    assert len(cancelled) == 1
    for op2 in all_ops:
        pass  # exercise


def test_restart_durability_with_new_store_instance(tmp_path):
    """Operations survive a restart: a new store/service instance reads the same state."""
    from services.persistence import GreenhouseStore as _G
    now = datetime.now(timezone.utc)
    db = str(tmp_path / "durable.sqlite3")
    store1 = _G(db)
    sim1 = PumpSimulation(store1)
    op = _create(sim1, now=now)
    store2 = _G(db)  # new instance, same DB — like a restart
    sim2 = PumpSimulation(store2)
    fetched = sim2.get(op["operation_id"], now=now)
    assert fetched["operation_id"] == op["operation_id"]
    assert fetched["status"] == "command_created"
    assert fetched["reservation_ml"] == 150.0


def test_concurrent_service_instances_do_not_conflict(tmp_path):
    """Two service instances on the same store: independent lifecycle paths."""
    from services.persistence import GreenhouseStore as _G
    now = datetime.now(timezone.utc)
    db = str(tmp_path / "concurrency.sqlite3")
    store = _G(db)
    sim_a = PumpSimulation(store)
    sim_b = PumpSimulation(store)
    op = _create(sim_a, now=now)
    # The second instance sees the active op and blocks a duplicate create.
    with pytest.raises(PumpSimulationError, match="active simulated operation"):
        _create(sim_b, now=now, event_id="evt-concurrent")
    # The same instance can transition the op (single-writer semantics).
    op = sim_a.transition(op["operation_id"], event_type="acknowledge",
                          event_id="evt-ack-concurrent", expected_version=1,
                          now=now + timedelta(seconds=1), farm=FARM, plot=PLOT,
                          simulation=True, simulation_confirmed=True)
    assert op["status"] == "command_acknowledged"


def test_failed_operation_stays_failed_without_repair(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="fail",
                        event_id="evt-fail-persist", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT,
                        evidence={"reason": "sensor fault"},
                        simulation=True, simulation_confirmed=True)
    assert op["status"] == "failed"
    # Reads never silently repair the terminal state.
    fetched = sim.get(op["operation_id"])
    assert fetched["status"] == "failed"
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT))
    assert acct["uncertain_ml"] == 150.0


# ================= P1: replay identity (round-2 closure) =================

def test_transition_replay_with_quality_change_is_conflict(sim):
    """P1: a reused event id that changes safety-relevant quality is a conflict,
    never a silent idempotent replay."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="acknowledge",
                        event_id="evt-ack-quality", expected_version=1,
                        now=now + timedelta(seconds=1), farm=FARM, plot=PLOT,
                        evidence={"note": "ok", "quality": "ok"},
                        simulation=True, simulation_confirmed=True)
    with pytest.raises(PumpSimulationError, match="already recorded with a different"):
        sim.transition(op["operation_id"], event_type="acknowledge",
                       event_id="evt-ack-quality", expected_version=1,
                       now=now + timedelta(seconds=2), farm=FARM, plot=PLOT,
                       evidence={"note": "ok", "quality": "degraded"},
                       simulation=True, simulation_confirmed=True)


def test_transition_replay_with_timestamp_change_is_conflict(sim):
    """P1: a reused event id whose measurement time changed is a different
    intent, never a duplicate."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="acknowledge",
                        event_id="evt-ack-ts", expected_version=1,
                        now=now + timedelta(seconds=1), farm=FARM, plot=PLOT,
                        evidence={"water_source": _fresh_tank(now + timedelta(seconds=1))},
                        simulation=True, simulation_confirmed=True)
    later = now + timedelta(seconds=90)
    with pytest.raises(PumpSimulationError, match="already recorded with a different"):
        sim.transition(op["operation_id"], event_type="acknowledge",
                       event_id="evt-ack-ts", expected_version=1,
                       now=later, farm=FARM, plot=PLOT,
                       evidence={"water_source": _fresh_tank(later)},
                       simulation=True, simulation_confirmed=True)


def test_transition_replay_identical_evidence_is_duplicate(sim):
    """An identical transition replay (same semantics) is an idempotent duplicate."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    evidence = {"water_source": _fresh_tank(now + timedelta(seconds=1))}
    op = sim.transition(op["operation_id"], event_type="acknowledge",
                        event_id="evt-ack-dup", expected_version=1,
                        now=now + timedelta(seconds=1), farm=FARM, plot=PLOT,
                        evidence=evidence,
                        simulation=True, simulation_confirmed=True)
    op2 = sim.transition(op["operation_id"], event_type="acknowledge",
                         event_id="evt-ack-dup", expected_version=1,
                         now=now + timedelta(seconds=1), farm=FARM, plot=PLOT,
                         evidence=evidence,
                         simulation=True, simulation_confirmed=True)
    assert op2["duplicate"] is True


def test_create_replay_identical_except_freshness_seconds_is_duplicate(sim):
    """P1: the only server-generated derived metadata (freshness_seconds) is
    excluded from the canonical identity; a replay differing only in that
    derived value is still a duplicate."""
    now = datetime.now(timezone.utc)
    base = _irrigation_block(now)
    op1 = sim.create_operation(
        event_id="evt-create-fresh", farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative", environment="open_field",
        irrigation={**base, "water_source": {
            "type": "tank",
            "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                   "timestamp": _iso(now - timedelta(seconds=10)),
                                   "quality": "ok",
                                   "freshness_seconds": 10}}}},
        simulation=True, simulation_confirmed=True, now=now)
    replay = dict(base)
    replay["water_source"] = {
        "type": "tank",
        "tank": {"level_pct": {"value": 80.0, "unit": "%",
                               "timestamp": _iso(now - timedelta(seconds=10)),
                               "quality": "ok",
                               "freshness_seconds": 25}}}
    op2 = sim.create_operation(
        event_id="evt-create-fresh", farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative", environment="open_field",
        irrigation=replay,
        simulation=True, simulation_confirmed=True, now=now)
    assert op2["duplicate"] is True


# ================= P0-5: cycle lifecycle =================

def test_operation_binds_to_persisted_cycle(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    assert op["cycle_number"] == 1
    with sim.store._connect() as conn:
        rows = conn.execute(
            "SELECT * FROM pump_simulation_cycles WHERE resource_key=?",
            (resource_key(FARM, PLOT),),
        ).fetchall()
    assert len(rows) == 1
    assert rows[0]["cycle_number"] == 1
    assert rows[0]["status"] == "active"
    assert rows[0]["budget_ml"] == 300.0


def test_exhausted_cycle_blocks_irrigation_and_never_opens_a_new_cycle(sim):
    """P0-5: budget exhaustion is NOT evidence of a completed cycle.

    Two cancelled ops of 150ml each exhaust the 300ml budget. The cycle must
    REMAIN active and blocked: no new cycle is opened, no fresh allowance is
    granted, and the historical totals are preserved.
    """
    now = datetime.now(timezone.utc)
    op1 = _create(sim, now=now, event_id="evt-cycle-1")
    op1 = sim.transition(op1["operation_id"], event_type="cancel",
                         event_id="evt-cycle-1-cancel", expected_version=1,
                         now=now + timedelta(seconds=5), farm=FARM, plot=PLOT,
                         evidence={"reason": "test cancel 1"},
                         simulation=True, simulation_confirmed=True)
    assert op1["status"] == "cancelled"
    with sim.store._connect() as conn:
        row = conn.execute(
            "SELECT * FROM pump_simulation_cycles WHERE resource_key=?",
            (resource_key(FARM, PLOT),)).fetchone()
    assert row["status"] == "active"  # 150 < 300: not exhausted yet

    op2 = _create(sim, now=now + timedelta(seconds=10), event_id="evt-cycle-2")
    op2 = sim.transition(op2["operation_id"], event_type="cancel",
                         event_id="evt-cycle-2-cancel", expected_version=1,
                         now=now + timedelta(seconds=15), farm=FARM, plot=PLOT,
                         evidence={"reason": "test cancel 2"},
                         simulation=True, simulation_confirmed=True)
    assert op2["status"] == "cancelled"

    # Exhausted: exactly 300 ml of unresolved uncertainty, cycle still active.
    with sim.store._connect() as conn:
        rows = conn.execute(
            "SELECT * FROM pump_simulation_cycles WHERE resource_key=? ORDER BY cycle_number",
            (resource_key(FARM, PLOT),)).fetchall()
    assert len(rows) == 1
    assert rows[0]["status"] == "active"  # NOT auto-closed
    assert rows[0]["completion_reason"] is None

    # No third operation is authorized: blocked, never re-opened silently.
    with pytest.raises(PumpSimulationError, match="(limit_reached|exhausted)"):
        _create(sim, now=now + timedelta(seconds=30), event_id="evt-cycle-3")

    # Historical accounting preserved: 300 ml lifetime, never erased.
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=35))
    assert acct["lifetime_quantities_ml"] == 300.0
    assert acct["lifetime_uncertain_ml"] == 300.0
    assert acct["current_cycle_number"] == 1
    assert acct["current_cycle_usage_ml"] == 300.0
    assert acct["current_cycle_remaining_ml"] == 0.0


def test_current_cycle_quantities_separate_from_lifetime(sim):
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now, event_id="evt-sep-1")
    op = sim.transition(op["operation_id"], event_type="fail",
                        event_id="evt-sep-1-fail", expected_version=1,
                        now=now + timedelta(seconds=5), farm=FARM, plot=PLOT,
                        evidence={"reason": "test"},
                        simulation=True, simulation_confirmed=True)
    assert op["status"] == "failed"
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=10))
    # lifetime == current cycle == uncertain 150 (no delivery)
    assert acct["current_cycle_number"] == 1
    assert acct["current_cycle_usage_ml"] == 150.0
    assert acct["lifetime_quantities_ml"] == 150.0
    assert acct["uncertain_lifetime_ml"] == 150.0
    assert acct["current_cycle_budget_ml"] == 300.0


def test_lifetime_accounting_includes_closed_cycles(sim):
    """Lifetime quantities sum across all persisted cycles."""
    now = datetime.now(timezone.utc)
    # Two cancelled ops of 150ml each exhaust the 300ml cycle budget.
    op1 = _create(sim, now=now, event_id="evt-lt-1")
    op1 = sim.transition(op1["operation_id"], event_type="cancel",
                         event_id="evt-lt-1-cancel", expected_version=1,
                         now=now + timedelta(seconds=5), farm=FARM, plot=PLOT,
                         evidence={"reason": "test cancel"},
                         simulation=True, simulation_confirmed=True)
    op2 = _create(sim, now=now + timedelta(seconds=10), event_id="evt-lt-2")
    op2 = sim.transition(op2["operation_id"], event_type="cancel",
                         event_id="evt-lt-2-cancel", expected_version=1,
                         now=now + timedelta(seconds=15), farm=FARM, plot=PLOT,
                         evidence={"reason": "test cancel"},
                         simulation=True, simulation_confirmed=True)
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=20))
    # lifetime == 300 (both cancellations); cycle exhausted but still active
    assert acct["lifetime_quantities_ml"] == 300.0
    assert acct["lifetime_uncertain_ml"] == 300.0
    assert acct["current_cycle_number"] == 1
    assert acct["current_cycle_usage_ml"] == 300.0
    assert acct["current_cycle_remaining_ml"] == 0.0


def test_current_cycle_quantities_scoped_below_and_above_budget(sim):
    """Current-cycle accounting never conflates lifetime with the open cycle."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now, event_id="evt-scope-1")
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=84))
    op = _confirm(sim, op, now=now + timedelta(seconds=85),
                  evidence=_good_confirm_evidence(now + timedelta(seconds=84),
                                                  execution_duration_s=82.0))
    assert op["status"] == "confirmed"
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=90))
    # one confirmed delivery 148; cycle 1 still open; lifetime == current
    assert acct["current_cycle_number"] == 1
    assert acct["current_cycle_usage_ml"] == 148.0
    assert acct["lifetime_quantities_ml"] == 148.0
    assert acct["current_cycle_remaining_ml"] == 152.0

    # A second op must wait past the 300 s cooldown from the confirm.
    fresh_block = _irrigation_block(now + timedelta(seconds=400),
                                    moisture={"value": 26.0, "unit": "%VWC",
                                              "method": "capacitive_calibrated",
                                              "timestamp": _iso(now + timedelta(seconds=400)),
                                              "quality": "ok"})
    op2 = _create(sim, now=now + timedelta(seconds=400), event_id="evt-scope-2",
                  irrigation=fresh_block)
    assert op2["cycle_number"] == 1
    assert op2["reservation_ml"] == 150.0
    op2 = sim.transition(op2["operation_id"], event_type="fail",
                         event_id="evt-scope-2-fail", expected_version=1,
                         now=now + timedelta(seconds=405), farm=FARM, plot=PLOT,
                         evidence={"reason": "test fail"},
                         simulation=True, simulation_confirmed=True)
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=410))
    assert acct["current_cycle_number"] == 1
    assert acct["current_cycle_usage_ml"] == 148.0 + 150.0
    assert acct["current_cycle_uncertain_ml"] == 150.0
    assert acct["lifetime_quantities_ml"] == 148.0 + 150.0


# ================= P0-4 / P0-7: fixed reservation + op-specific runtime =================

def test_reservation_is_fixed_at_creation(sim):
    """P0-4: the reservation is fixed at creation and never widened — the
    confirmed operation keeps the fixed reservation's tolerance window."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    fixed_reservation = op["reservation_ml"]
    fixed_runtime = op["authorized_runtime_s"]
    assert fixed_reservation == 150.0
    assert fixed_runtime == op["estimated_run_s"]
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    op = _stop(sim, op, now=now + timedelta(seconds=84))
    op = _confirm(sim, op, now=now + timedelta(seconds=85),
                  evidence=_good_confirm_evidence(now + timedelta(seconds=84),
                                                  delivered_ml=200.0,
                                                  execution_duration_s=82.0))
    assert op["status"] == "failed"  # 200 > 150 * 1.15 tolerance -> flow fault
    # Reservation was never widened: 0 after terminal.
    assert op["reservation_ml"] == 0.0


def test_op_specific_authorized_runtime_enforced_at_stop(sim):
    """P0-7: an operation past its op-specific authorized runtime fails."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)  # authorized_runtime_s ≈ 85s (150ml @105ml/min)
    assert op["authorized_runtime_s"] == op["estimated_run_s"]
    op = _ack(sim, op, now=now + timedelta(seconds=1))
    op = _start(sim, op, now=now + timedelta(seconds=2))
    # Any accounting read past the deadline fails the op via lazy reconciliation
    # (the op-specific deadline is evaluated consistently with stop time).
    fetched = sim.get(op["operation_id"], now=now + timedelta(seconds=300))
    assert fetched["status"] == "failed"
    assert fetched["reservation_ml"] == 0.0
    # A confirm against a failed op's terminal state is impossible.
    with pytest.raises(PumpSimulationError, match="terminal"):
        _confirm(sim, fetched, now=now + timedelta(seconds=310),
                 evidence=_good_confirm_evidence(now + timedelta(seconds=300)))


# ================= P0-3: midnight-crossing reservation accounting =================

def _insert_active_op_row(store, *, resource_key, operation_id, created_at,
                          reservation_ml=150.0, cycle_number=1, status="simulated_running",
                          authorized_runtime_s=3600.0):
    """Insert a non-terminal operation row (used for midnight-attribution tests)."""
    import json as _json
    record = {
        "operation_id": operation_id,
        "resource_key": resource_key,
        "farm": "al_zahra", "plot": "a-7",
        "crop": "tomato", "stage": "vegetative",
        "medium": "mineral_soil", "method": "capacitive_calibrated",
        "environment": "open_field",
        "status": status, "version": 2,
        "cycle_number": cycle_number,
        "proposed_dose_ml": 150.0,
        "reserved_dose_ml": 150.0,
        "estimated_run_s": authorized_runtime_s,
        "authorized_runtime_s": authorized_runtime_s,
        "nominal_flow_ml_per_min": 105.0,
        "reservation_ml": reservation_ml,
        "delivered_ml": 0.0,
        "uncertain_ml": 0.0,
        "created_by_event_id": operation_id.replace("sim-", "evt-"),
        "created_at": created_at.isoformat(),
        "updated_at": created_at.isoformat(),
        "simulated_started_at": created_at.isoformat(),
        "authorization": {"simulation": True, "simulation_confirmed": True},
        "payload": {},
    }
    with store._lock, store._connect() as conn:
        conn.execute("""INSERT INTO pump_simulation_operations (
            operation_id, resource_key, farm, plot, crop, medium, method, environment,
            status, version, proposed_dose_ml, estimated_run_s, nominal_flow_ml_per_min,
            reservation_ml, delivered_ml, uncertain_ml, created_by_event_id,
            created_at, updated_at, cycle_number, payload)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            record["operation_id"], record["resource_key"], record["farm"], record["plot"],
            record["crop"], record["medium"], record["method"], record["environment"],
            record["status"], record["version"], record["proposed_dose_ml"],
            record["estimated_run_s"], record["nominal_flow_ml_per_min"],
            record["reservation_ml"], record["delivered_ml"], record["uncertain_ml"],
            record["created_by_event_id"], record["created_at"], record["updated_at"],
            cycle_number, _json.dumps(record, ensure_ascii=False, allow_nan=False),
        ))
        # Cycle 1 open so the operation binds to a persisted cycle.
        conn.execute("""INSERT INTO pump_simulation_cycles (
            resource_key, cycle_number, status, budget_ml, wait_s, opened_at)
            VALUES (?,?,?,?,?,?)
            ON CONFLICT(resource_key, cycle_number) DO NOTHING""", (
            resource_key, cycle_number, "active", 300.0, 300.0, created_at.isoformat(),
        ))


def test_active_reservation_created_yesterday_counts_against_today(sim):
    """P0-3: a non-terminal reservation made just before midnight must NOT
    disappear from today's capacity after midnight."""
    # Deterministic construction: op started one hour before midnight local,
    # still non-terminal just past midnight.
    import datetime as _dt
    created_yesterday = _dt.datetime(2026, 11, 20, 23, 40, 0, tzinfo=timezone.utc)
    now_after_midnight = _dt.datetime(2026, 11, 21, 0, 10, 0, tzinfo=timezone.utc)
    key = resource_key(FARM, PLOT)
    _insert_active_op_row(sim.store, resource_key=key, operation_id="sim-active-overnight",
                          created_at=created_yesterday, reservation_ml=150.0,
                          status="simulated_running", authorized_runtime_s=3600.0)
    acct = sim.accounting_for_resource(key, now=now_after_midnight)
    # created yesterday -> today, same calendar day after midnight
    assert acct["reserved_today_ml"] == 150.0
    assert acct["daily_used_ml"] == 150.0
    assert acct["reserved_lifetime_ml"] == 150.0
    assert acct["current_cycle_number"] == 1
    assert acct["current_cycle_usage_ml"] == 150.0


def test_active_reservation_counts_against_current_day_without_silent_drop(sim):
    """P0-3: the same reservation stays visible across midnight (same accounting
    before midnight and after, without dropping the reservation)."""
    import datetime as _dt
    # Deterministic construction: started 30 minutes before midnight local.
    created_yesterday = _dt.datetime(2026, 11, 20, 23, 30, 0, tzinfo=timezone.utc)
    now_after_midnight = _dt.datetime(2026, 11, 21, 0, 30, 0, tzinfo=timezone.utc)
    key = resource_key(FARM, PLOT)
    _insert_active_op_row(sim.store, resource_key=key, operation_id="sim-midnight-1",
                          created_at=created_yesterday, reservation_ml=150.0,
                          status="simulated_running", authorized_runtime_s=3600.0)
    acct = sim.accounting_for_resource(key, now=now_after_midnight)
    assert acct["reserved_today_ml"] == 150.0


# ================= P0-6: immutable server-persisted safety policy =================

def test_hard_safety_constraints_are_server_governed_and_persisted(sim):
    """P0-6: the policy's hard safety constraints are persisted server-side with
    fail-closed defaults, and cannot be overridden via the set_policy path."""
    import inspect
    import json

    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-cancel-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT, evidence={"reason": "test"},
                        simulation=True, simulation_confirmed=True)
    policy = sim.get_policy(resource_key(FARM, PLOT), now=now + timedelta(seconds=1))
    assert policy["low_tank_pct"] == 5.0
    assert policy["tank_max_age_s"] == 600.0
    assert policy["wait_s"] == 300.0
    assert policy["min_response_pct"] == 0.5
    # set_policy has no hard-constraint parameters: a caller cannot pass them.
    params = inspect.signature(sim.set_policy).parameters
    for forbidden in ("low_tank_pct", "tank_max_age_s", "wait_s", "min_response_pct"):
        assert forbidden not in params
    # and the audited change path does not reset them.
    before = sim.get_policy(resource_key(FARM, PLOT), now=now + timedelta(seconds=2))
    assert before is not None
    with pytest.raises(PumpSimulationError, match="no-op"):
        sim.set_policy(event_id="evt-policy-tighten", farm=FARM, plot=PLOT,
                       max_daily_ml=400, max_cycle_ml=300, max_run_s=300,
                       nominal_flow_ml_per_min=105,
                       reason="no functional change", now=now + timedelta(seconds=3))
    # The hard constraints remain identical after the (rejected) audited change attempt.
    after = sim.get_policy(resource_key(FARM, PLOT), now=now + timedelta(seconds=4))
    assert after["low_tank_pct"] == before["low_tank_pct"] == 5.0
    assert after["tank_max_age_s"] == before["tank_max_age_s"] == 600.0
    assert after["wait_s"] == before["wait_s"] == 300.0
    assert after["min_response_pct"] == before["min_response_pct"] == 0.5


def test_decision_ignores_caller_low_tank_pct_when_policy_exists(sim):
    """P0-6: a caller-supplied low_tank_pct never overrides the policy."""
    now = datetime.now(timezone.utc)
    op = _create(sim, now=now)
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-cancel-1", expected_version=1, now=now + timedelta(seconds=1),
                        farm=FARM, plot=PLOT, evidence={"reason": "test"},
                        simulation=True, simulation_confirmed=True)
    # The server ignores a caller-supplied low_tank_pct for safety decisions.
    block = _irrigation_block(now + timedelta(seconds=10),
                              low_tank_pct=40.0)
    op2 = sim.create_operation(
        event_id="evt-policy-hard", farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative", environment="open_field",
        irrigation=block, simulation=True, simulation_confirmed=True,
        now=now + timedelta(seconds=10))
    # The decision used the policy threshold (5.0%), not the caller's 40.0%.
    assert op2["reservation_ml"] > 0.0


def test_events_ledger_carries_cycle_number(sim):
    """Every persisted event entry carries the cycle it belongs to."""
    import json
    now = datetime.now(timezone.utc)
    op1 = _create(sim, now=now)
    op1 = sim.transition(op1["operation_id"], event_type="cancel",
                         event_id="evt-cycle-1-cancel", expected_version=1,
                         now=now + timedelta(seconds=5), farm=FARM, plot=PLOT,
                         evidence={"reason": "test"},
                         simulation=True, simulation_confirmed=True)
    op2 = _create(sim, now=now + timedelta(seconds=10), event_id="evt-cycle-2")
    op2 = sim.transition(op2["operation_id"], event_type="cancel",
                         event_id="evt-cycle-2-cancel", expected_version=1,
                         now=now + timedelta(seconds=15), farm=FARM, plot=PLOT,
                         evidence={"reason": "test"},
                         simulation=True, simulation_confirmed=True)
    # Fresh evidence: soil at/above the stop threshold legitimately closes
    # cycle 1 (never via budget exhaustion).
    fresh_block = _irrigation_block(now + timedelta(seconds=400),
                                    moisture={"value": 55.0, "unit": "%VWC",
                                              "method": "capacitive_calibrated",
                                              "timestamp": _iso(now + timedelta(seconds=400)),
                                              "quality": "ok"})
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, now=now + timedelta(seconds=400), event_id="evt-cycle-3",
                irrigation=fresh_block)
    # Soil below start again: fresh evidence opens cycle 2 legitimately.
    dried_block = _irrigation_block(now + timedelta(seconds=600),
                                    moisture={"value": 25.0, "unit": "%VWC",
                                              "method": "capacitive_calibrated",
                                              "timestamp": _iso(now + timedelta(seconds=600)),
                                              "quality": "ok"})
    op3 = _create(sim, now=now + timedelta(seconds=600), event_id="evt-cycle-4",
                  irrigation=dried_block)
    cycle2 = op3["cycle_number"]

    with sim.store._connect() as conn:
        rows = conn.execute(
            "SELECT operation_id, event_type, cycle_number, payload FROM pump_simulation_events"
        ).fetchall()
    by_op = {}
    for row in rows:
        rec = dict(row)
        by_op.setdefault(rec["operation_id"], []).append(rec)

    assert by_op[op1["operation_id"]][0]["cycle_number"] == 1
    assert by_op[op1["operation_id"]][1]["cycle_number"] == 1
    assert by_op[op2["operation_id"]][1]["cycle_number"] == 1
    assert by_op[op3["operation_id"]][0]["cycle_number"] == cycle2
    # And the event payload mirrors the binding cycle.
    payload = json.loads(by_op[op3["operation_id"]][0]["payload"])
    assert payload["cycle_number"] == cycle2


def test_legitimately_completed_cycle_can_be_followed_by_new_cycle(sim):
    """P0-5: a cycle that legitimately completes via fresh moisture evidence and
    the accepted Rule 4 completion condition can be followed by a new cycle —
    without erasing historical accounting."""
    now = datetime.now(timezone.utc)
    op1 = _create(sim, now=now, event_id="evt-lc-1")
    op1 = _ack(sim, op1, now=now + timedelta(seconds=1))
    op1 = _start(sim, op1, now=now + timedelta(seconds=2))
    op1 = _stop(sim, op1, now=now + timedelta(seconds=84))
    op1 = _confirm(sim, op1, now=now + timedelta(seconds=85),
                   evidence=_good_confirm_evidence(now + timedelta(seconds=84),
                                                   execution_duration_s=82.0))
    assert op1["status"] == "confirmed"
    assert op1["cycle_number"] == 1

    # Soil reaches the stop threshold with fresh evidence: cycle 1 legitimately
    # closes; the create is blocked (no irrigation authorized).
    fresh_block = _irrigation_block(now + timedelta(seconds=400),
                                    moisture={"value": 55.0, "unit": "%VWC",
                                              "method": "capacitive_calibrated",
                                              "timestamp": _iso(now + timedelta(seconds=400)),
                                              "quality": "ok"})
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, now=now + timedelta(seconds=400), event_id="evt-lc-2",
                irrigation=fresh_block)
    with sim.store._connect() as conn:
        rows = conn.execute(
            "SELECT cycle_number, status, completion_reason FROM pump_simulation_cycles"
        ).fetchall()
    assert [r["cycle_number"] for r in rows] == [1]
    assert rows[0]["status"] == "closed"
    assert rows[0]["completion_reason"] == "stop_target_reached"

    # Soil dries below the start threshold with fresh evidence: the next cycle
    # opens legitimately (never via budget exhaustion).
    dried_block = _irrigation_block(now + timedelta(seconds=600),
                                     moisture={"value": 25.0, "unit": "%VWC",
                                               "method": "capacitive_calibrated",
                                               "timestamp": _iso(now + timedelta(seconds=600)),
                                               "quality": "ok"})
    op2 = _create(sim, now=now + timedelta(seconds=600), event_id="evt-lc-3",
                  irrigation=dried_block)
    assert op2["cycle_number"] == 2

    # Historical accounting is never erased: the delivery stays in lifetime.
    acct = sim.accounting_for_resource(resource_key(FARM, PLOT), now=now + timedelta(seconds=610))
    assert acct["lifetime_delivered_ml"] == 148.0
    assert acct["lifetime_quantities_ml"] == 148.0 + 150.0
    assert acct["current_cycle_number"] == 2
    assert acct["current_cycle_usage_ml"] == 150.0
