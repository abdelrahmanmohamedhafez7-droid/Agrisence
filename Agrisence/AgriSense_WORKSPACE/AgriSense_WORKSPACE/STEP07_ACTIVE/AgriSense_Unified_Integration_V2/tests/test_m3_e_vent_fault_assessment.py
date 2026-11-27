"""CP04B-2: read-only fault assessment from real lifecycle records."""
from datetime import timedelta

import pytest

from services.vent_fault_assessment import assess_vent_faults
from services.vent_simulation import (ACK_DEADLINE_S, MOVEMENT_START_DEADLINE_S,
                                      MOVEMENT_DEADLINE_S, RESULT_DEADLINE_S, VentSimulationError)
from test_m3_e_vent_dual_window import (
    FARM, PLOT, NOW, AGE_OPEN, _setup, _init, _create, _tr, _start_evidence,
    _lifecycle, _fixture,
)

T = NOW + timedelta(seconds=AGE_OPEN)


def _operation(stage="moving", *, window="a"):
    store, sim = _setup()
    _init(sim, window=window, event_id="fault-init")
    op = _create(sim, T, window=window, event_id="fault-create")
    oid = op["operation_id"]
    if stage != "awaiting_ack":
        _tr(sim, oid, "fault-ack", "acknowledge", 1, window=window, now=T)
    if stage in ("moving", "result_pending"):
        _tr(sim, oid, "fault-start", "movement_start", 2, window=window, now=T,
            **_start_evidence(T))
    if stage == "result_pending":
        _tr(sim, oid, "fault-pending", "result_pending", 3, window=window, now=T)
    return store, sim, op


def _assess(sim, at=T, window="a"):
    return assess_vent_faults(sim, farm=FARM, plot=PLOT, window=window, now=at)


def _snapshot(store):
    with store._connect() as conn:
        return {table: [tuple(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY rowid")]
                for table in ("vent_simulation_states", "vent_simulation_operations",
                              "vent_simulation_events", "vent_overrides", "vent_override_events")}


@pytest.mark.parametrize("stage,deadline,issue", [
    ("awaiting_ack", ACK_DEADLINE_S, "acknowledgment_timeout"),
    ("acknowledged", MOVEMENT_START_DEADLINE_S, "movement_start_timeout"),
    ("moving", MOVEMENT_DEADLINE_S, "movement_timeout"),
    ("result_pending", RESULT_DEADLINE_S, "confirmation_timeout"),
])
def test_lifecycle_deadlines_are_read_only_and_do_not_claim_cause(stage, deadline, issue):
    store, sim, op = _operation(stage)
    before = _snapshot(store)
    on_boundary = _assess(sim, T + timedelta(seconds=deadline))
    assert issue not in on_boundary["issues"]  # existing contract is strictly >
    result = _assess(sim, T + timedelta(seconds=deadline, microseconds=1))
    assert issue in result["issues"]
    assert result["awaiting_reconciliation"] is True
    assert result["active_operations"][0]["persisted_status"] == stage
    assert result["active_operations"][0]["status"] == "expired"
    assert result["confirmed_simulated_position"] is None
    assert result["physical_fault_confirmed"] is None
    assert result["communication_status"] == "unavailable"
    assert result["communication_loss_confirmed"] is None
    assert result["automatic_retry_allowed"] is False
    if stage in ("moving", "result_pending"):
        assert result["feedback_status"] == "missing_confirmation"
        assert result["movement_may_still_be_in_progress"] is True
    else:
        assert result["movement_may_still_be_in_progress"] is None
    assert result["suspected_actuator_jam"] == "unknown"
    assert _snapshot(store) == before


@pytest.mark.parametrize("stage,deadline,issue", [
    ("awaiting_ack", ACK_DEADLINE_S, "acknowledgment_timeout"),
    ("moving", MOVEMENT_DEADLINE_S, "movement_timeout"),
    ("result_pending", RESULT_DEADLINE_S, "confirmation_timeout"),
])
def test_persisted_expiry_remains_visible_without_claiming_stop(stage, deadline, issue):
    store, sim, op = _operation(stage)
    at = T + timedelta(seconds=deadline + 1)
    sim._reconcile_persisted(op["resource_key"], at)
    before = _snapshot(store)
    result = _assess(sim, at)
    assert issue in result["issues"]
    assert result["last_terminal_operation"]["status"] == "expired"
    assert result["awaiting_reconciliation"] is False
    if stage != "awaiting_ack":
        assert result["movement_may_still_be_in_progress"] is True
        assert result["confirmed_simulated_position"] is None
        assert result["historical_reported_position"] == "closed"
        assert "obtain independent position and movement evidence" in result["recovery_requirements"]
    else:
        assert result["confirmed_simulated_position"] == "closed"
        assert result["movement_may_still_be_in_progress"] is None
    assert _snapshot(store) == before


@pytest.mark.parametrize("reported,quality,evidence_at,provenance,issue,feedback,jam", [
    ("closed", "ok", T, "synthetic_fixture", "simulated_position_mismatch", "mismatch", "possible_not_confirmed"),
    ("closed", "uncertain", T, "synthetic_fixture", "invalid_feedback", "invalid", "unknown"),
    ("open", "uncertain", T, "synthetic_fixture", "invalid_feedback", "invalid", "unknown"),
    ("closed", "ok", T - timedelta(seconds=1), "synthetic_fixture", "invalid_feedback", "stale_or_out_of_sequence", "unknown"),
    ("closed", "ok", T + timedelta(seconds=1), "synthetic_fixture", "invalid_feedback", "invalid", "unknown"),
    ("closed", "ok", T, "untrusted", "invalid_feedback", "invalid", "unknown"),
])
def test_mismatch_and_invalid_feedback_do_not_claim_physical_cause(
        reported, quality, evidence_at, provenance, issue, feedback, jam):
    store, sim, op = _operation("result_pending")
    _tr(sim, op["operation_id"], "fault-confirm", "confirm", 4, window="a", now=T,
        reported_state=reported, reported_quality=quality,
        evidence_timestamp=evidence_at.isoformat(), provenance=provenance)
    before = _snapshot(store)
    result = _assess(sim)
    assert issue in result["issues"]
    assert result["feedback_status"] == feedback
    assert result["suspected_actuator_jam"] == jam
    assert result["physical_fault_confirmed"] is None
    assert result["confirmed_simulated_position"] is None
    assert result["historical_reported_position"] == "closed"
    assert result["movement_may_still_be_in_progress"] is True
    assert result["automatic_retry_allowed"] is False
    assert _snapshot(store) == before


def test_missing_and_untrusted_feedback_are_not_confirmed_position():
    _, sim = _setup()
    unknown = _assess(sim)
    assert unknown["feedback_status"] == "unavailable"
    assert unknown["confirmed_simulated_position"] is None
    assert unknown["physical_fault_confirmed"] is None
    sim.initialize_state(FARM, PLOT, window="a", state="closed", quality="uncertain",
                         initialization_evidence={"provenance": "synthetic_fixture", "synthetic": True},
                         event_id="uncertain-init", simulation=True, simulation_confirmed=True, now=NOW)
    untrusted = _assess(sim)
    assert untrusted["confirmed_simulated_position"] is None
    assert "establish a trusted current position from appropriate evidence" in untrusted["recovery_requirements"]
    assert untrusted["feedback_freshness"] == "not_established"


def test_confirmed_simulation_feedback_does_not_establish_physical_health_or_comms():
    _, sim = _setup()
    _init(sim, window="a")
    _lifecycle(sim, "a", prefix="success", to_state="open", now=T)
    result = _assess(sim)
    assert result["issues"] == []
    assert result["confirmed_simulated_position"] == "open"
    assert result["feedback_status"] == "confirmed_at_result"
    assert result["feedback_freshness"] == "not_established"
    assert result["communication_status"] == "unavailable"
    assert result["physical_fault_confirmed"] is None
    assert result["movement_may_still_be_in_progress"] is None
    assert result["automatic_retry_allowed"] is False


def test_group_keeps_partial_failure_window_and_scope_isolated():
    store, sim = _setup()
    _init(sim, window="a", event_id="a-init")
    _init(sim, window="b", event_id="b-init")
    _lifecycle(sim, "a", prefix="a-success", to_state="open", now=T)
    op = _create(sim, T, window="b", event_id="b-create")
    oid = op["operation_id"]
    _tr(sim, oid, "b-ack", "acknowledge", 1, window="b", now=T)
    _tr(sim, oid, "b-start", "movement_start", 2, window="b", now=T, **_start_evidence(T))
    _tr(sim, oid, "b-fail", "fail", 3, window="b", now=T, reason="unknown result")
    before = _snapshot(store)
    group = _assess(sim, window=None)
    assert group["group"] is True
    assert group["partial_failure"] is True
    assert group["partial_position_unavailable"] is True
    assert group["confirmed_simulated_position"] is None
    assert group["windows"]["a"]["confirmed_simulated_position"] == "open"
    assert group["windows"]["a"]["issues"] == []
    assert group["windows"]["b"]["confirmed_simulated_position"] is None
    assert "operation_failed" in group["windows"]["b"]["issues"]
    assert group["windows"]["b"]["movement_may_still_be_in_progress"] is True
    assert _assess(sim, window="a")["issues"] == []
    foreign = assess_vent_faults(sim, farm=FARM, plot="foreign", window="b", now=T)
    assert foreign["issues"] == []
    assert foreign["confirmed_simulated_position"] is None
    assert _snapshot(store) == before


def test_uninitialized_other_window_is_not_a_confirmed_partial_failure():
    _, sim = _setup()
    _init(sim, window="a")
    group = _assess(sim, window=None)
    assert group["partial_position_unavailable"] is True
    assert group["partial_failure"] is False
    assert group["windows"]["b"]["feedback_status"] == "unavailable"


def test_legacy_pending_reconciliation_is_read_only(tmp_path):
    store, sim = _fixture("vent_legacy_v1_moving.sqlite3", tmp_path)
    # Fixture's resource identity and its authoritative reconciliation marker.
    with store._connect() as conn:
        row = conn.execute("SELECT farm, plot FROM vent_simulation_states LIMIT 1").fetchone()
    before = _snapshot(store)
    result = assess_vent_faults(sim, farm=row["farm"], plot=row["plot"], window="legacy", now=T)
    assert "legacy_reconciliation_pending" in result["issues"]
    assert result["awaiting_reconciliation"] is True
    assert result["automatic_retry_allowed"] is False
    assert "explicitly reconcile legacy operations" in result["recovery_requirements"]
    assert _snapshot(store) == before


def test_result_pending_before_deadline_is_not_a_fault():
    store, sim, _ = _operation("result_pending")
    before = _snapshot(store)
    result = _assess(sim, T + timedelta(seconds=RESULT_DEADLINE_S))
    assert result["issues"] == []
    assert result["feedback_status"] == "awaiting_confirmation"
    assert result["confirmed_simulated_position"] is None
    assert result["movement_may_still_be_in_progress"] is True
    assert result["awaiting_reconciliation"] is False
    assert _snapshot(store) == before


def test_future_lifecycle_evidence_cannot_claim_lane_or_group_position():
    store, sim = _setup()
    _init(sim, window="a", event_id="future-init-a")
    _init(sim, window="b", state="open", event_id="future-init-b")
    _lifecycle(sim, "a", prefix="future", to_state="open", now=T)
    before = _snapshot(store)
    result = _assess(sim, T - timedelta(seconds=1), window=None)
    assert "lifecycle_evidence_future_or_invalid" in result["windows"]["a"]["issues"]
    assert result["windows"]["a"]["confirmed_simulated_position"] is None
    assert result["windows"]["a"]["historical_reported_position"] is None
    assert result["windows"]["b"]["confirmed_simulated_position"] == "open"
    assert result["confirmed_simulated_position"] is None
    assert result["partial_failure"] is False  # invalid timing is not a proven failure
    assert result["partial_position_unavailable"] is True
    assert _snapshot(store) == before


def test_future_initialization_alone_is_not_confirmed_current_position():
    _, sim = _setup()
    _init(sim, window="a", now=T)
    result = _assess(sim, T - timedelta(seconds=1))
    assert "lifecycle_evidence_future_or_invalid" in result["issues"]
    assert result["confirmed_simulated_position"] is None
    assert result["historical_reported_position"] is None


def test_mismatch_suspicion_requires_matching_durable_event():
    import json

    store, sim, op = _operation("result_pending")
    _tr(sim, op["operation_id"], "invalid-feedback", "confirm", 4, window="a", now=T,
        reported_state="closed", reported_quality="ok",
        evidence_timestamp=(T - timedelta(seconds=1)).isoformat(),
        provenance="synthetic_fixture")
    # Forge only the operation's embedded event; the authoritative event row
    # still records invalid evidence, so a jam suspicion is unsupported.
    with store._connect() as conn:
        raw = conn.execute("SELECT payload FROM vent_simulation_operations WHERE operation_id=?",
                           (op["operation_id"],)).fetchone()[0]
        record = json.loads(raw)
        evidence = record["mismatch_evidence"]
        evidence["evidence_timestamp"] = T.isoformat()
        record["mismatch_reason"] = "position_mismatch"
        record["events"][-1]["outcome"] = "position_mismatch"
        record["events"][-1]["payload"]["intent"]["evidence"] = evidence
        conn.execute("UPDATE vent_simulation_operations SET payload=? WHERE operation_id=?",
                     (json.dumps(record), op["operation_id"]))
        conn.commit()
    before = _snapshot(store)
    result = _assess(sim)
    assert "simulated_position_mismatch" not in result["issues"]
    assert "invalid_feedback" in result["issues"]
    assert result["suspected_actuator_jam"] == "unknown"
    assert result["physical_fault_confirmed"] is None
    assert _snapshot(store) == before


def test_assessment_uses_one_snapshot_across_concurrent_transition(monkeypatch):
    from services.persistence import GreenhouseStore
    from services.vent_simulation import VentSimulation

    store, sim, op = _operation("awaiting_ack")
    with store._connect() as conn:
        path = conn.execute("PRAGMA database_list").fetchone()[2]
    other = VentSimulation(GreenhouseStore(path))
    original = sim._row
    transitioned = []

    def transition_then_read(conn, operation_id):
        if not transitioned:
            transitioned.append(True)
            _tr(other, op["operation_id"], "concurrent-ack", "acknowledge", 1,
                window="a", now=T)
        return original(conn, operation_id)

    monkeypatch.setattr(sim, "_row", transition_then_read)
    result = _assess(sim)
    assert transitioned
    assert result["active_operations"][0]["persisted_status"] == "awaiting_ack"
    assert _assess(other)["active_operations"][0]["persisted_status"] == "acknowledged"
    assert result["physical_fault_confirmed"] is None


def test_cp04b3b_start_rejects_future_acknowledgment():
    store, sim, op = _operation("awaiting_ack")
    _tr(sim, op["operation_id"], "future-ack", "acknowledge", 1,
        window="a", now=T + timedelta(seconds=10))
    at = T + timedelta(seconds=5)
    before = _snapshot(store)
    with pytest.raises(VentSimulationError, match="fault|reconciliation|safety"):
        _tr(sim, op["operation_id"], "early-start", "movement_start", 2,
            window="a", now=at, **_start_evidence(at))
    assert _snapshot(store) == before


def test_cp04b3b_inflight_hazard_observation_never_fakes_stop():
    store, sim, op = _operation("moving")
    before = _snapshot(store)
    evidence = _start_evidence(T)
    evidence["weather_safety"]["hazard_state"] = "adverse"
    result = sim.assess_operation_safety(operation_id=op["operation_id"], farm=FARM,
                                         plot=PLOT, window="a", now=T, **evidence)
    assert result["persisted_status"] == "moving"
    assert result["movement_may_still_be_in_progress"] is True
    assert result["confirmed_reported_position"] is None
    assert result["authorized_movement"] is None
    assert result["hazard_assessment"]["weather_state"] == "adverse"
    assert result["physical_stop_confirmed"] is None
    assert _snapshot(store) == before


def test_cp04b3b_hazard_observation_preserves_confirmation_and_recovery():
    store, sim, op = _operation("moving")
    evidence = _start_evidence(T)
    evidence["weather_safety"]["hazard_state"] = "adverse"
    observed = sim.assess_operation_safety(operation_id=op["operation_id"], farm=FARM,
                                            plot=PLOT, window="a", now=T, **evidence)
    assert observed["preferred_protective_position"] == "open"
    _tr(sim, op["operation_id"], "observed-pending", "result_pending", 3, window="a", now=T)
    confirmed = _tr(sim, op["operation_id"], "observed-confirm", "confirm", 4,
                    window="a", now=T, reported_state="open", reported_quality="ok",
                    evidence_timestamp=T.isoformat(), provenance="synthetic_fixture")
    assert confirmed["status"] == "confirmed"
    assert _assess(sim)["confirmed_simulated_position"] == "open"
    # Ordinary climate recovery can still close after the existing dwell.
    later = T + timedelta(seconds=600)
    recovery = _create(sim, later, window="a", event_id="recovery", hot=False)
    assert recovery["desired_state"] == "closed"


def test_cp04b3b_inflight_failure_blocks_only_affected_lane():
    store, sim, op = _operation("moving")
    _init(sim, window="b", event_id="other-init")
    evidence = _start_evidence(T)
    evidence["weather_safety"]["hazard_state"] = "adverse"
    sim.assess_operation_safety(operation_id=op["operation_id"], farm=FARM,
                                plot=PLOT, window="a", now=T, **evidence)
    _tr(sim, op["operation_id"], "observed-fail", "fail", 3, window="a", now=T,
        reason="result unknown")
    with pytest.raises(VentSimulationError):
        _create(sim, T + timedelta(seconds=600), window="a", event_id="blocked")
    other = _create(sim, T + timedelta(seconds=600), window="b", event_id="other")
    assert other["desired_state"] == "open"
    assert _assess(sim, T + timedelta(seconds=600))["confirmed_simulated_position"] is None


def test_cp04b3b_premovement_failure_is_not_a_permanent_fault():
    store, sim, op = _operation("awaiting_ack")
    _tr(sim, op["operation_id"], "before-motion-fail", "fail", 1, window="a", now=T,
        reason="no movement started")
    later = T + timedelta(seconds=600)
    assert "operation_failed" in _assess(sim, later)["issues"]
    retry = _create(sim, later, window="a", event_id="later-create")
    assert retry["desired_state"] == "open"


def test_cp04b3b_fault_and_controller_share_transaction_without_reevaluation(monkeypatch):
    import services.vent_fault_assessment as faults
    import services.vent_simulation as simulation
    original_fault, original_decision = faults._assess_lane, simulation.evaluate_vent_decision
    calls = []

    def fault(sim, conn, projection, now, **kwargs):
        assert conn.in_transaction
        calls.append(("fault", projection["window"], kwargs.get("exclude_operation_id")))
        return original_fault(sim, conn, projection, now, **kwargs)

    def decision(**kwargs):
        calls.append(("controller", kwargs["window"]))
        return original_decision(**kwargs)

    monkeypatch.setattr(faults, "_assess_lane", fault)
    monkeypatch.setattr(simulation, "evaluate_vent_decision", decision)
    _, sim = _setup()
    _init(sim, window="a")
    op = _create(sim, T, window="a")
    assert calls == [("controller", "a"), ("fault", "a", None)]
    _tr(sim, op["operation_id"], "ack", "acknowledge", 1, window="a", now=T)
    calls.clear()
    _tr(sim, op["operation_id"], "start", "movement_start", 2, window="a", now=T,
        **_start_evidence(T))
    assert calls == [("controller", "a"), ("fault", "a", op["operation_id"])]
    calls.clear()
    sim.assess_operation_safety(operation_id=op["operation_id"], farm=FARM,
                                plot=PLOT, window="a", now=T, **_start_evidence(T))
    assert calls == [("fault", "a", None), ("controller", "a")]


def test_cp04b3b_observation_is_scope_bound_and_timeout_is_not_stop():
    store, sim, op = _operation("moving")
    before = _snapshot(store)
    with pytest.raises(VentSimulationError, match="resource"):
        sim.assess_operation_safety(operation_id=op["operation_id"], farm=FARM,
                                    plot=PLOT, window="b", now=T, **_start_evidence(T))
    at = T + timedelta(seconds=MOVEMENT_DEADLINE_S + 1)
    result = sim.assess_operation_safety(operation_id=op["operation_id"], farm=FARM,
                                         plot=PLOT, window="a", now=at,
                                         **_start_evidence(at))
    assert result["persisted_status"] == "moving"
    assert "movement_timeout" in result["fault_assessment"]["issues"]
    assert result["fault_assessment"]["awaiting_reconciliation"] is True
    assert result["movement_may_still_be_in_progress"] is True
    assert result["physical_stop_confirmed"] is None
    assert result["confirmed_reported_position"] is None
    assert _snapshot(store) == before


def test_cp04b3b_new_conflicting_climate_during_motion_is_advisory():
    from test_m3_e_vent_dual_window import _mk_read
    store, sim, op = _operation("moving")
    before = _snapshot(store)
    evidence = _start_evidence(T)
    evidence["air_t"] = _mk_read(10.0, "°C", T)
    evidence["air_rh"] = _mk_read(95.0, "%RH", T)
    result = sim.assess_operation_safety(operation_id=op["operation_id"], farm=FARM,
                                         plot=PLOT, window="a", now=T, **evidence)
    assert result["hazard_assessment"]["conflicting_requirements"] is True
    assert result["preferred_protective_position"] is None
    assert result["authorized_movement"] is None
    assert result["confirmed_reported_position"] is None
    assert result["movement_may_still_be_in_progress"] is True
    assert _snapshot(store) == before
