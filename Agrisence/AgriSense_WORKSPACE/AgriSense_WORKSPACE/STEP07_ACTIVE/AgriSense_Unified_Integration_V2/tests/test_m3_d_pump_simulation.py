"""M3-D pump simulation lifecycle tests.

No physical pump, actuator or GPIO path is involved. Every transition is an
explicit, idempotent, scoped, auditable event. Failure, cancellation, timeout
and replay behavior are all pinned here.
"""
from datetime import datetime, timezone, timedelta
import math
import os
import tempfile
import pytest

from services.persistence import GreenhouseStore
from services.pump_simulation import (
    PumpSimulation, PumpSimulationError, resource_key, TERMINAL_STATES,
)

def _temp_store(tmp_path):
    return GreenhouseStore(str(tmp_path / "test.sqlite3"))


def _create(sim, now=None, **overrides):
    kwargs = dict(
        event_id="evt-create-1",
        farm="al_zahra", plot="A-7",
        crop="tomato", medium="mineral_soil",
        method="capacitive_calibrated",
        environment="open_field",
        proposed_dose_ml=150,
        estimated_run_s=85.7,
        nominal_flow_ml_per_min=105,
        max_daily_ml=400,
        max_cycle_ml=300,
        max_run_s=300,
        now=now or datetime.now(timezone.utc),
    )
    kwargs.update(overrides)
    return sim.create_operation(**kwargs)


@pytest.fixture
def tmp_store(tmp_path):
    return _temp_store(tmp_path)


@pytest.fixture
def sim(tmp_store):
    return PumpSimulation(tmp_store)



# ---- resource identity ----

def test_resource_key_stable_across_descriptive_metadata():
    key_a = resource_key("Al_Zahra", "A-7", "Tomato", "Mineral_Soil", "Capacitive_Calibrated", "open_field")
    key_b = resource_key(" al_zahra ", "a-7", "tomato", "mineral_soil", "capacitive_calibrated", "open_field")
    assert key_a == key_b


def test_resource_key_scopes_isolate():
    a = resource_key("al_zahra", "A-7", "tomato", "mineral_soil", "capacitive_calibrated", "open_field")
    b = resource_key("al_zahra", "A-8", "tomato", "mineral_soil", "capacitive_calibrated", "open_field")
    c = resource_key("al_zahra", "A-7", "tomato", "mineral_soil", "capacitive_calibrated", "greenhouse")
    assert a != b != c


def test_resource_key_rejects_bad_environment():
    with pytest.raises(PumpSimulationError):
        resource_key("f", "p", "t", "m", "m", "indoor")


# ---- create validation ----

def test_create_happy_path(sim):
    op = _create(sim)
    assert op["operation_id"] == "sim-evt-create-1"
    assert op["status"] == "command_created"
    assert op["version"] == 1
    assert op["reservation_ml"] == 150.0
    assert op["simulated_pump_running"] is False
    assert op["physical_pump_command"] is False
    assert op["simulated"] is True


def test_create_rejects_non_finite_values(sim):
    for bad in (float("nan"), float("inf"), True, "150"):
        with pytest.raises(PumpSimulationError):
            _create(sim, event_id=f"evt-bad-{type(bad).__name__}-{id(bad)}", proposed_dose_ml=bad)


def test_create_rejects_zero_and_negative(sim):
    with pytest.raises(PumpSimulationError):
        _create(sim, event_id="evt-z", proposed_dose_ml=0)
    with pytest.raises(PumpSimulationError):
        _create(sim, event_id="evt-neg", proposed_dose_ml=-1)


def test_create_rejects_zero_limits(sim):
    with pytest.raises(PumpSimulationError):
        _create(sim, event_id="evt-lim", max_daily_ml=0)
    with pytest.raises(PumpSimulationError):
        _create(sim, event_id="evt-lim2", max_cycle_ml=0)


def test_create_reserves_only_remaining_capacity(sim):
    # First op reserves 150 and is confirmed; max_cycle=300 → the second op is
    # capped at the remaining 150 (never re-reserved).
    op1 = _create(sim, event_id="evt-a")
    now = datetime.now(timezone.utc)
    op1 = _start_running(sim, op1, now=now)
    op1 = sim.transition(op1["operation_id"], event_type="stop", event_id="evt-stop",
                         expected_version=op1["version"], now=now)
    op1 = sim.transition(op1["operation_id"], event_type="confirm", event_id="evt-conf",
                         expected_version=op1["version"], now=now,
                         evidence={"delivered_ml": 145.0, "timestamp": now.isoformat(),
                                    "calibration_provenance": "synthetic_fixture", "synthetic": True})
    assert op1["status"] == "confirmed"
    op2 = _create(sim, event_id="evt-b", proposed_dose_ml=200,
                  now=now)
    assert op2["reservation_ml"] == 155.0


def test_create_never_exceeds_max_run_s(sim):
    # max_run_s=60 with flow=105 → max dose = 105 * 60/60 = 105 ml
    op = _create(sim, event_id="evt-cap", proposed_dose_ml=300, max_run_s=60)
    assert op["reservation_ml"] <= 105.0


def test_create_idempotent_replay_same_event(sim):
    op1 = _create(sim, event_id="evt-replay")
    op2 = _create(sim, event_id="evt-replay")
    assert op2.get("duplicate") is True
    assert op2["operation_id"] == op1["operation_id"]


def test_create_conflicting_event_id_rejected(sim):
    op1 = _create(sim, event_id="evt-conflict", proposed_dose_ml=150)
    with pytest.raises(PumpSimulationError) as exc:
        _create(sim, event_id="evt-conflict", proposed_dose_ml=250)
    assert "different create payload" in str(exc.value)


def test_create_rejects_second_active_operation_same_resource(sim):
    op1 = _create(sim, event_id="evt-one")
    with pytest.raises(PumpSimulationError) as exc:
        _create(sim, event_id="evt-two")
    assert "active simulated operation" in str(exc.value)


def test_create_allows_new_operation_after_terminal_operation(sim):
    op1 = _create(sim, event_id="evt-term")
    sim.transition(op1["operation_id"], event_type="fail",
                  event_id="evt-term-fail", expected_version=1,
                  evidence={"reason": "synthetic failure"}, now=datetime.now(timezone.utc))
    op2 = _create(sim, event_id="evt-term-2", proposed_dose_ml=100)
    assert op2["status"] == "command_created"


# ---- transitions ----

def _start_running(sim, op, now=None):
    now = now or datetime.now(timezone.utc)
    op = sim.transition(op["operation_id"], event_type="acknowledge",
                        event_id="evt-ack", expected_version=op["version"], now=now)
    op = sim.transition(op["operation_id"], event_type="start",
                        event_id="evt-start", expected_version=op["version"], now=now)
    return op


def test_happy_path_lifecycle(sim):
    op = _create(sim)
    op = _start_running(sim, op)
    assert op["status"] == "simulated_running"
    assert op["simulated_pump_running"] is True

    op = sim.transition(op["operation_id"], event_type="stop", event_id="evt-stop",
                        expected_version=op["version"], now=datetime.now(timezone.utc))
    assert op["status"] == "awaiting_confirmation"
    assert op["simulated_pump_running"] is False

    evidence = {"delivered_ml": 145.0, "timestamp": datetime.now(timezone.utc).isoformat(),
                "calibration_provenance": "synthetic_fixture", "synthetic": True}
    op = sim.transition(op["operation_id"], event_type="confirm", event_id="evt-confirm",
                        expected_version=op["version"], now=datetime.now(timezone.utc), evidence=evidence)
    assert op["status"] == "confirmed"
    assert op["delivered_ml"] == 145.0
    assert op["reservation_ml"] == 0.0


def test_invalid_transition_rejected(sim):
    op = _create(sim)
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="confirm",
                       event_id="evt-bad", expected_version=op["version"], now=datetime.now(timezone.utc))
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="stop",
                       event_id="evt-bad2", expected_version=op["version"], now=datetime.now(timezone.utc))


def test_stale_expected_version_rejected(sim):
    op = _create(sim)
    with pytest.raises(PumpSimulationError) as exc:
        sim.transition(op["operation_id"], event_type="acknowledge",
                       event_id="evt-ver", expected_version=99, now=datetime.now(timezone.utc))
    assert "expected_version" in str(exc.value)


def test_replay_of_identical_event_is_idempotent(sim):
    op = _create(sim)
    op = _start_running(sim, op)
    # re-run the acknowledge event with the same id/payload
    op_replay = sim.transition(op["operation_id"], event_type="acknowledge",
                               event_id="evt-ack", expected_version=1, now=datetime.now(timezone.utc))
    assert op_replay.get("duplicate") is True


def test_conflicting_replay_rejected(sim):
    op = _create(sim)
    _start_running(sim, op)
    with pytest.raises(PumpSimulationError) as exc:
        sim.transition(op["operation_id"], event_type="start", event_id="evt-start",
                       expected_version=2, now=datetime.now(timezone.utc),
                       evidence={"tampered": True})
    assert "different payload" in str(exc.value)


def test_terminal_operation_rejects_further_transitions(sim):
    op = _create(sim)
    op = _start_running(sim, op)
    op = sim.transition(op["operation_id"], event_type="fail", event_id="evt-fail",
                        expected_version=op["version"], now=datetime.now(timezone.utc),
                        evidence={"reason": "simulated pump fault"})
    assert op["status"] == "failed"
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="confirm",
                       event_id="evt-late", expected_version=op["version"], now=datetime.now(timezone.utc),
                       evidence={"delivered_ml": 100, "timestamp": datetime.now(timezone.utc).isoformat(),
                                 "calibration_provenance": "synthetic_fixture", "synthetic": True})


def test_fail_requires_reason(sim):
    op = _create(sim)
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="fail", event_id="evt-fail-no-reason",
                       expected_version=op["version"], now=datetime.now(timezone.utc), evidence={})
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="fail", event_id="evt-fail-blank",
                       expected_version=op["version"], now=datetime.now(timezone.utc), evidence={"reason": "  "})


def test_cancel_releases_reservation_but_keeps_uncertain(sim):
    op = _create(sim)
    op = sim.transition(op["operation_id"], event_type="cancel", event_id="evt-cancel",
                        expected_version=op["version"], now=datetime.now(timezone.utc),
                        evidence={"reason": "operator cancelled"})
    assert op["status"] == "cancelled"
    assert op["reservation_ml"] == 0.0
    assert op["uncertain_ml"] == 150.0


def test_confirm_evidence_requires_calibration_provenance(sim):
    op = _create(sim)
    op = _start_running(sim, op)
    op = sim.transition(op["operation_id"], event_type="stop", event_id="evt-stop",
                        expected_version=op["version"], now=datetime.now(timezone.utc))
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="confirm", event_id="evt-conf",
                       expected_version=op["version"], now=datetime.now(timezone.utc),
                       evidence={"delivered_ml": 100.0, "timestamp": datetime.now(timezone.utc).isoformat()})


def test_confirm_evidence_requires_synthetic_flag_for_synthetic_fixture(sim):
    op = _create(sim)
    op = _start_running(sim, op)
    op = sim.transition(op["operation_id"], event_type="stop", event_id="evt-stop",
                        expected_version=op["version"], now=datetime.now(timezone.utc))
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="confirm", event_id="evt-conf",
                       expected_version=op["version"], now=datetime.now(timezone.utc),
                       evidence={"delivered_ml": 100.0, "timestamp": datetime.now(timezone.utc).isoformat(),
                                 "calibration_provenance": "synthetic_fixture"})


def test_confirm_evidence_timestamp_before_stop_rejected(sim):
    op = _create(sim)
    op = _start_running(sim, op)
    op = sim.transition(op["operation_id"], event_type="stop", event_id="evt-stop",
                        expected_version=op["version"], now=datetime.now(timezone.utc))
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="confirm", event_id="evt-conf",
                       expected_version=op["version"], now=datetime.now(timezone.utc),
                       evidence={"delivered_ml": 100.0, "timestamp": old_ts,
                                 "calibration_provenance": "synthetic_fixture",
                                 "synthetic": True})


def test_confirm_evidence_timestamp_in_future_rejected(sim):
    op = _create(sim)
    op = _start_running(sim, op)
    op = sim.transition(op["operation_id"], event_type="stop", event_id="evt-stop",
                        expected_version=op["version"], now=datetime.now(timezone.utc))
    future_ts = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="confirm", event_id="evt-conf",
                       expected_version=op["version"], now=datetime.now(timezone.utc),
                       evidence={"delivered_ml": 100.0, "timestamp": future_ts,
                                 "calibration_provenance": "synthetic_fixture",
                                 "synthetic": True})


def test_confirm_flow_fault_under_delivery_fails_not_confirms(sim):
    op = _create(sim, proposed_dose_ml=150)
    op = _start_running(sim, op)
    op = sim.transition(op["operation_id"], event_type="stop", event_id="evt-stop",
                        expected_version=op["version"], now=datetime.now(timezone.utc))
    op = sim.transition(op["operation_id"], event_type="confirm", event_id="evt-conf",
                        expected_version=op["version"], now=datetime.now(timezone.utc),
                        evidence={"delivered_ml": 50.0, "timestamp": datetime.now(timezone.utc).isoformat(),
                                  "calibration_provenance": "synthetic_fixture",
                                  "synthetic": True})
    # under-delivery beyond tolerance → failed, never confirmed
    assert op["status"] == "failed"
    assert op["delivered_ml"] == 0.0
    assert op["uncertain_ml"] == 150.0


def test_confirm_flow_fault_over_delivery_fails_not_confirms(sim):
    op = _create(sim, proposed_dose_ml=150)
    op = _start_running(sim, op)
    op = sim.transition(op["operation_id"], event_type="stop", event_id="evt-stop",
                        expected_version=op["version"], now=datetime.now(timezone.utc))
    op = sim.transition(op["operation_id"], event_type="confirm", event_id="evt-conf",
                        expected_version=op["version"], now=datetime.now(timezone.utc),
                        evidence={"delivered_ml": 500.0, "timestamp": datetime.now(timezone.utc).isoformat(),
                                  "calibration_provenance": "synthetic_fixture",
                                  "synthetic": True})
    assert op["status"] == "failed"


def test_confirm_evidence_recorded_event_and_audit_log(sim):
    op = _create(sim)
    op = _start_running(sim, op)
    op = sim.transition(op["operation_id"], event_type="stop", event_id="evt-stop",
                        expected_version=op["version"], now=datetime.now(timezone.utc))
    op = sim.transition(op["operation_id"], event_type="confirm", event_id="evt-conf",
                        expected_version=op["version"], now=datetime.now(timezone.utc),
                        evidence={"delivered_ml": 145.0, "timestamp": datetime.now(timezone.utc).isoformat(),
                                  "calibration_provenance": "synthetic_fixture",
                                  "synthetic": True})
    out = sim.get(op["operation_id"], now=datetime.now(timezone.utc))
    assert [e["event_type"] for e in out["events"]] == [
        "create", "acknowledge", "start", "stop", "confirm"]


# ---- timeouts ----

def test_timeout_detection_is_lazy_on_get(sim):
    op = _create(sim)
    later = datetime.now(timezone.utc) + timedelta(seconds=400)   # command_created timeout = 300s
    out = sim.get(op["operation_id"], now=later)
    assert out["status"] == "failed"
    assert out["uncertain_ml"] == 150.0
    assert any(e["event_type"] == "fail" for e in out["events"])


def test_timeout_detection_is_lazy_on_transition(sim):
    op = _create(sim)
    later = datetime.now(timezone.utc) + timedelta(seconds=301)
    with pytest.raises(PumpSimulationError):
        sim.transition(op["operation_id"], event_type="acknowledge",
                       event_id="evt-ack-late", expected_version=op["version"], now=later)


# ---- persistence across restart ----

def test_operation_survives_restart(tmp_path):
    store1 = _temp_store(tmp_path)
    sim1 = PumpSimulation(store1)
    op = _create(sim1)
    # "Restart": a new PumpSimulation instance over the same store.
    store2 = _temp_store(tmp_path)
    sim2 = PumpSimulation(store2)
    out = sim2.get(op["operation_id"], now=datetime.now(timezone.utc))
    assert out["operation_id"] == op["operation_id"]
    assert out["status"] == "command_created"
    assert out["reservation_ml"] == 150.0


def test_get_unknown_operation_raises(sim):
    with pytest.raises(PumpSimulationError):
        sim.get("sim-nonexistent", now=datetime.now(timezone.utc))


# ---- accounting ----

def test_accounting_counts_reservation_and_uncertain_conservatively(sim, tmp_path):
    op1 = _create(sim, event_id="evt-a", proposed_dose_ml=150)
    key = resource_key("al_zahra", "A-7", "tomato", "mineral_soil",
                       "capacitive_calibrated", "open_field")
    accounting = sim.accounting_for_resource(key, now=datetime.now(timezone.utc))
    assert accounting["intended_reserved_ml"] == 150.0
    assert accounting["delivered_simulated_today_ml"] == 0.0
    assert accounting["non_terminal_operations"] == 1

    # fail the operation — reservation must become uncertain, not disappear
    sim.transition(op1["operation_id"], event_type="fail",
                  event_id="evt-fail", expected_version=op1["version"], now=datetime.now(timezone.utc),
                  evidence={"reason": "synthetic failure"})
    accounting = sim.accounting_for_resource(key, now=datetime.now(timezone.utc))
    assert accounting["uncertain_ml"] == 150.0
    assert accounting["intended_reserved_ml"] == 0.0
    assert accounting["non_terminal_operations"] == 0


def test_failed_operation_does_not_free_budget(sim):
    op1 = _create(sim, event_id="evt-a", proposed_dose_ml=250)
    sim.transition(op1["operation_id"], event_type="fail",
                  event_id="evt-fail", expected_version=op1["version"],
                  now=datetime.now(timezone.utc),
                  evidence={"reason": "synthetic failure"})
    # max_cycle=300; 250 uncertain → only 50 left; the new op is capped, not raised.
    op2 = _create(sim, event_id="evt-b", proposed_dose_ml=100,
                  now=datetime.now(timezone.utc))
    assert op2["reservation_ml"] == 50.0


def test_scope_isolation_independent_operations(sim):
    op1 = sim.create_operation(
        event_id="evt-a", farm="al_zahra", plot="A-7",
        crop="tomato", medium="mineral_soil", method="capacitive_calibrated",
        environment="open_field", proposed_dose_ml=150, estimated_run_s=85.7,
        nominal_flow_ml_per_min=105, max_daily_ml=400, max_cycle_ml=300,
        max_run_s=300, now=datetime.now(timezone.utc))
    op2 = sim.create_operation(
        event_id="evt-b", farm="al_zahra", plot="A-8",
        crop="tomato", medium="mineral_soil", method="capacitive_calibrated",
        environment="open_field", proposed_dose_ml=150, estimated_run_s=85.7,
        nominal_flow_ml_per_min=105, max_daily_ml=400, max_cycle_ml=300,
        max_run_s=300, now=datetime.now(timezone.utc))
    assert op1["resource_key"] != op2["resource_key"]
    # Each gets its own budget; neither blocks the other.
    assert op2["status"] == "command_created"


def test_environment_switch_is_independent(sim):
    op1 = sim.create_operation(
        event_id="evt-a", farm="al_zahra", plot="A-7",
        crop="tomato", medium="mineral_soil", method="capacitive_calibrated",
        environment="open_field", proposed_dose_ml=150, estimated_run_s=85.7,
        nominal_flow_ml_per_min=105, max_daily_ml=400, max_cycle_ml=300,
        max_run_s=300, now=datetime.now(timezone.utc))
    op2 = sim.create_operation(
        event_id="evt-b", farm="al_zahra", plot="A-7",
        crop="tomato", medium="mineral_soil", method="capacitive_calibrated",
        environment="greenhouse", proposed_dose_ml=150, estimated_run_s=85.7,
        nominal_flow_ml_per_min=105, max_daily_ml=400, max_cycle_ml=300,
        max_run_s=300, now=datetime.now(timezone.utc))
    assert op1["resource_key"] != op2["resource_key"]


# ---- list operations ----

def test_list_operations_filters_by_resource(sim):
    _create(sim, event_id="evt-a")
    sim.create_operation(
        event_id="evt-b", farm="al_zahra", plot="A-8",
        crop="tomato", medium="mineral_soil", method="capacitive_calibrated",
        environment="open_field", proposed_dose_ml=150, estimated_run_s=85.7,
        nominal_flow_ml_per_min=105, max_daily_ml=400, max_cycle_ml=300,
        max_run_s=300, now=datetime.now(timezone.utc))
    key_a = resource_key("al_zahra", "A-7", "tomato", "mineral_soil",
                         "capacitive_calibrated", "open_field")
    out = sim.list_operations(resource_key=key_a)
    assert len(out) == 1
    assert out[0]["plot"] == "A-7"

    all_ops = sim.list_operations()
    assert len(all_ops) == 2
