"""CP-04 durable regression tests — final safety contract consistency.

Each test codifies a confirmed defect from Checkpoint 04 and the narrow
regression for it:

* A.1 legacy water_level evidence: the effective (persisted, server-governed)
  low-tank threshold and freshness window must govern the start check.
* A.2 water-source identity binding: the start evidence must be the SAME
  source the operation was authorized with — alternative name, mode and
  float-switch polarity are identity, never freshness.
* A.3 stop evidence: adverse or unrelated-source evidence while running fails
  the operation (source fault), never an unwitting awaiting_confirmation.
* B.1 workflow-vs-lifecycle policy consistency: the evaluate path must use
  the same effective server-governed policy for hard safety constraints
  (wait_s / min_response_pct / tank_max_age_s / low_tank_pct) as the lifecycle
  recompute — caller-supplied values are reported as ignored claims, never
  used to widen cooldown.
* B.2 cycle hysteresis: a fresh post-dose reading that is below the target
  must continue the cycle, never legitimately close it.

Deterministic clocks only; no real-time sleeps; no public-clock override.
"""
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
import api.unified_workflow as unified_workflow_module
from services.persistence import GreenhouseStore
from services.pump_simulation import (
    PumpSimulation, PumpSimulationError, resource_key,
)

FARM = "al_zahra"
PLOT = "A-7"


def _iso(dt):
    return dt.isoformat()


def _tank(now, value=80.0):
    return {"type": "tank", "tank": {"level_pct": {"value": value, "unit": "%",
                                                    "timestamp": _iso(now - timedelta(seconds=2)),
                                                    "quality": "ok"}}}


def _tank_float(now, state="closed", polarity="closed_when_sufficient"):
    return {"type": "tank", "tank": {"float_switch": {"state": state, "polarity": polarity,
                                                      "timestamp": _iso(now - timedelta(seconds=2)),
                                                      "quality": "ok"}}}


def _alt(now, name="well"):
    return {"type": "alternative", "alternative": {"name": name, "availability": "available",
                                                   "timestamp": _iso(now - timedelta(seconds=2)),
                                                   "quality": "ok"}}


def _network(now, availability="available"):
    return {"type": "network", "network": {"availability": availability,
                                           "timestamp": _iso(now - timedelta(seconds=2)),
                                           "quality": "ok"}}


def _legacy(now, value=80.0):
    return {"value": value, "unit": "%",
            "timestamp": _iso(now - timedelta(seconds=2)), "quality": "ok"}


def _mk_block(now, water_source=None, water_level=None, moisture_vwc=20.0,
              dose_overrides=None):
    dose = {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
            "max_daily_ml": 400, "max_run_s": 300, "flow_ml_per_min": 105}
    if dose_overrides:
        dose.update(dose_overrides)
    block = {"medium": "mineral_soil", "moisture_method": "capacitive_calibrated",
             "moisture": {"value": moisture_vwc, "unit": "%VWC", "method": "capacitive_calibrated",
                          "timestamp": _iso(now - timedelta(seconds=2)), "quality": "ok"},
             "dose": dose}
    if water_source is not None:
        block["water_source"] = water_source
    if water_level is not None:
        block["water_level"] = water_level
    return block


def _mk_sim(tmp_path):
    store = GreenhouseStore(str(tmp_path / "s.sqlite3"))
    return PumpSimulation(store), store, store


def _create(sim, now, block, event_id="evt-create-1"):
    return sim.create_operation(
        event_id=event_id, farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative", environment="open_field",
        irrigation=block, simulation=True, simulation_confirmed=True, now=now)


def _ack(sim, op, now):
    return sim.transition(op["operation_id"], event_type="acknowledge", event_id="evt-ack-1",
                          farm=FARM, plot=PLOT, now=now, simulation=True,
                          simulation_confirmed=True, expected_version=int(op["version"]))


def _start(sim, op, now, evidence, event_id="evt-start-1"):
    return sim.transition(op["operation_id"], event_type="start", event_id=event_id,
                          farm=FARM, plot=PLOT, now=now, simulation=True,
                          simulation_confirmed=True, evidence=evidence,
                          expected_version=int(op["version"]))


def _stop(sim, op, now, evidence, event_id="evt-stop-1"):
    return sim.transition(op["operation_id"], event_type="stop", event_id=event_id,
                          farm=FARM, plot=PLOT, now=now, simulation=True,
                          simulation_confirmed=True, evidence=evidence,
                          expected_version=int(op["version"]))


# ---- A.1: legacy water_level start evidence is policy-governed -------------

def test_legacy_start_blocked_when_reading_below_effective_low_tank_pct(tmp_path):
    """Authorization of a 80% legacy reading must not admit a fresh 0% reading."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_level=_legacy(now, 80.0)))
    assert op["status"] == "command_created"
    op = _ack(sim, op, now + timedelta(seconds=1))
    with pytest.raises(PumpSimulationError, match="fresh legacy water_level"):
        _start(sim, op, now + timedelta(seconds=2),
               {"water_level": _legacy(now + timedelta(seconds=2), 0.0)})


def test_legacy_start_blocked_when_reading_is_stale(tmp_path):
    """Freshness must be governed by the persisted policy, not a hardcoded window."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_level=_legacy(now, 80.0)))
    op = _ack(sim, op, now + timedelta(seconds=1))
    stale_ts = now + timedelta(seconds=2) - timedelta(seconds=700)  # 700s old > 600s default window
    stale = {"value": 80.0, "unit": "%", "timestamp": _iso(stale_ts), "quality": "ok"}
    with pytest.raises(PumpSimulationError, match="fresh legacy water_level"):
        _start(sim, op, now + timedelta(seconds=2), {"water_level": stale})


# ---- A.2: water-source identity binding at start ---------------------------

def test_start_rejects_alternative_evidence_for_different_alternative(tmp_path):
    """Authorized 'well' must not be started with 'pond' evidence."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_alt(now, "well")))
    op = _ack(sim, op, now + timedelta(seconds=1))
    with pytest.raises(PumpSimulationError, match="does not match the authorized alternative"):
        _start(sim, op, now + timedelta(seconds=2),
               {"water_source": _alt(now + timedelta(seconds=2), "pond")})


def test_start_rejects_mode_substitution_continuous_to_float_switch(tmp_path):
    """Authorized continuous_pct must not be started with float_switch evidence."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank(now, 80.0)))
    op = _ack(sim, op, now + timedelta(seconds=1))
    with pytest.raises(PumpSimulationError, match="does not match the authorized source mode"):
        _start(sim, op, now + timedelta(seconds=2),
               {"water_source": _tank_float(now + timedelta(seconds=2), "closed", "closed_when_sufficient")})


def test_start_rejects_float_switch_polarity_reversal(tmp_path):
    """Authorized closed_when_sufficient must not be started with inverted polarity."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank_float(now, "closed", "closed_when_sufficient")))
    op = _ack(sim, op, now + timedelta(seconds=1))
    with pytest.raises(PumpSimulationError, match="does not match the authorized polarity"):
        _start(sim, op, now + timedelta(seconds=2),
               {"water_source": _tank_float(now + timedelta(seconds=2), "closed", "closed_when_low")})


def test_start_rejects_float_switch_polarity_reversal_that_declares_sufficient(tmp_path):
    """Even when the reversed evidence DECLARES the tank sufficient, the start
    is refused — polarity is identity, not just availability state."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank_float(now, "closed", "closed_when_sufficient")))
    op = _ack(sim, op, now + timedelta(seconds=1))
    with pytest.raises(PumpSimulationError, match="does not match the authorized polarity"):
        _start(sim, op, now + timedelta(seconds=2),
               {"water_source": _tank_float(now + timedelta(seconds=2), "open", "closed_when_low")})


# ---- A.3: stop evidence is identity-bound and adverse evidence fails -------

def test_stop_with_unrelated_source_evidence_fails_the_operation(tmp_path):
    """Stop with a different source's evidence must fail the op, never let it
    pass to awaiting_confirmation."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank(now, 80.0)))
    op = _ack(sim, op, now + timedelta(seconds=1))
    op = _start(sim, op, now + timedelta(seconds=2),
                {"water_source": _tank(now + timedelta(seconds=2), 80.0)})
    assert op["status"] == "simulated_running"
    op2 = _stop(sim, op, now + timedelta(seconds=3),
                {"water_source": _network(now + timedelta(seconds=3), "available")})
    assert op2["status"] == "failed"
    assert op2["delivered_ml"] == 0.0
    assert op2["uncertain_ml"] == float(op["reservation_ml"])


def test_stop_with_matching_evidence_proceeds_to_awaiting_confirmation(tmp_path):
    """The clean happy path still works: matching identity evidence stops normally."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank(now, 80.0)))
    op = _ack(sim, op, now + timedelta(seconds=1))
    op = _start(sim, op, now + timedelta(seconds=2),
                {"water_source": _tank(now + timedelta(seconds=2), 80.0)})
    op2 = _stop(sim, op, now + timedelta(seconds=3),
                {"water_source": _tank(now + timedelta(seconds=3), 80.0)})
    assert op2["status"] == "awaiting_confirmation"


def test_stop_with_adverse_evidence_fails_the_operation(tmp_path):
    """Stop with matching-identity but unavailable evidence fails the op."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank(now, 80.0)))
    op = _ack(sim, op, now + timedelta(seconds=1))
    op = _start(sim, op, now + timedelta(seconds=2),
                {"water_source": _tank(now + timedelta(seconds=2), 80.0)})
    # Same source identity, but the tank is now at/below the effective minimum.
    op2 = _stop(sim, op, now + timedelta(seconds=3),
                {"water_source": _tank(now + timedelta(seconds=3), 3.0)})
    assert op2["status"] == "failed"
    assert op2["delivered_ml"] == 0.0


# ---- B.2: cycle hysteresis — a fresh sub-target reading continues the cycle --

def test_post_dose_sub_target_reading_continues_cycle_not_closes(tmp_path):
    """Post-dose fresh 35% VWC (below target 40, above start 30) with cooldown
    completed must NOT legitimately close the cycle — the soil is not yet at
    the target. The create must open an operation in the SAME cycle."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank(now, 80.0), moisture_vwc=20.0), event_id="evt-b2-1")
    op = _ack(sim, op, now + timedelta(seconds=1))
    op = _start(sim, op, now + timedelta(seconds=2),
                {"water_source": _tank(now + timedelta(seconds=2), 80.0)})
    op = _stop(sim, op, now + timedelta(seconds=84),
               {"water_source": _tank(now + timedelta(seconds=84), 80.0)})
    op = _confirm(sim, op, now + timedelta(seconds=85),
                  evidence=_good_confirm_evidence(now + timedelta(seconds=84),
                                                  execution_duration_s=82.0))
    assert op["status"] == "confirmed"

    now2 = now + timedelta(seconds=400)
    block = _mk_block(now2, water_source=_tank(now2, 80.0), moisture_vwc=35.0)
    op2 = _create(sim, now2, block, event_id="evt-b2-2")
    assert op2["status"] == "command_created"
    assert op2["cycle_number"] == 1
    with sim.store._connect() as conn:
        rows = conn.execute(
            "SELECT status FROM pump_simulation_cycles WHERE resource_key=?",
            (resource_key(FARM, PLOT),)).fetchall()
    assert [r["status"] for r in rows] == ["active"]  # cycle 1 remains open


# ============ B.1/B.2: workflow-vs-lifecycle consistency (HTTP) ==============

def _install_clock(monkeypatch):
    state = {"now": datetime.now(timezone.utc)}

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            now = state["now"]
            return now if tz is None else now.astimezone(tz)

    monkeypatch.setattr(api_module, "datetime", FakeDateTime)
    monkeypatch.setattr(unified_workflow_module, "datetime", FakeDateTime)

    def now():
        return state["now"]

    def advance(seconds):
        state["now"] = state["now"] + timedelta(seconds=seconds)

    return {"now": now, "advance": advance}


def _workflow_payload(scope, block):
    return {"environment": "open_field", "scenario": "monitor_existing_crop",
            "crop": "tomato", "stage": "vegetative",
            "farm": scope[0], "plot": scope[1],
            "irrigation": {"medium": block["medium"], "moisture_method": block["moisture_method"],
                           "simulation": True, "simulation_confirmed": True,
                           "moisture": block["moisture"], "water_source": block["water_source"],
                           "dose": block["dose"]}}


def _http_lifecycle_payload(scope, block, event_id):
    return {"event_id": event_id, "farm": scope[0], "plot": scope[1],
            "crop": "tomato", "stage": "vegetative",
            "medium": block["medium"], "moisture_method": block["moisture_method"],
            "environment": "open_field", "simulation": True, "simulation_confirmed": True,
            "moisture": block["moisture"], "water_source": block["water_source"],
            "dose": block["dose"]}


def _good_confirm_evidence(now, **overrides):
    ev = {"delivered_ml": 148.0,
          "flow_ml_per_min": 105.0,
          "timestamp": _iso(now),
          "quality": "ok",
          "calibration_provenance": "synthetic_fixture",
          "synthetic": True,
          "execution_duration_s": 84.0}
    ev.update(overrides)
    return ev


def _confirm(sim, op, now, evidence=None, event_id="evt-confirm-1", **overrides):
    kwargs = dict(event_type="confirm", event_id=event_id,
                  farm=op["farm"], plot=op["plot"], now=now,
                  simulation=True, simulation_confirmed=True,
                  evidence=evidence or {},
                  expected_version=int(op["version"]))
    kwargs.update(overrides)
    return sim.transition(op["operation_id"], **kwargs)


def _full_lifecycle_services(sim, clock, scope, event_id="evt-http-1"):
    block = _mk_block(clock["now"](), water_source=_tank(clock["now"](), 80.0), moisture_vwc=20.0)
    op = _create(sim, clock["now"](), block, event_id=event_id)
    op = _ack(sim, op, clock["now"]() + timedelta(seconds=1))
    clock["advance"](1)
    op = _start(sim, op, clock["now"](),
                {"water_source": _tank(clock["now"](), 80.0)},
                event_id="evt-http-start")
    clock["advance"](84)
    op = _stop(sim, op, clock["now"](),
               {"water_source": _tank(clock["now"](), 80.0)},
               event_id="evt-http-stop")
    clock["advance"](1)
    op = _confirm(sim, op, clock["now"](),
                  evidence=_good_confirm_evidence(clock["now"](), execution_duration_s=82.0))
    assert op["status"] == "confirmed"
    return op


@pytest.fixture
def http_client(monkeypatch, tmp_path):
    store = GreenhouseStore(str(tmp_path / "t.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "pump_sim", PumpSimulation(store))
    return TestClient(api_module.app), store


def test_workflow_evaluate_uses_policy_wait_s_not_caller_value(monkeypatch, http_client):
    """B.1 — the evaluate path binds the same effective safety policy as the
    lifecycle create. A caller-supplied wait_s=0 is reported as an ignored
    claim, never widened; the decision reflects the persisted policy (the
    server default), so it agrees with the lifecycle."""
    clock = _install_clock(monkeypatch)
    client, store = http_client
    scope = (FARM, PLOT)
    sim = PumpSimulation(store)
    _full_lifecycle_services(sim, clock, scope, "evt-b1-http-1")

    clock["advance"](100)  # cooldown NOT yet elapsed (server default wait_s=300s)
    block = _mk_block(clock["now"](), water_source=_tank(clock["now"](), 80.0),
                      moisture_vwc=21.0, dose_overrides={"wait_s": 0})
    block["moisture"]["timestamp"] = _iso(clock["now"]())
    r = client.post("/api/v1/workflow/evaluate", json=_workflow_payload(scope, block))
    assert r.status_code == 200, r.text
    rule4 = r.json()["rule4_independent"]
    assert rule4["details"]["decision"] == "waiting"
    ignored = rule4["client_state_claim"]["ignored_conflicts"]
    assert any("wait_s" in item and "ignored" in item for item in ignored)

    # The lifecycle agrees — the same block cannot authorize an operation now.
    r2 = client.post("/api/v1/pump-simulation/operations",
                     json=_http_lifecycle_payload(scope, block, "evt-b1-http-create"))
    assert r2.status_code == 422
    assert "waiting" in str(r2.json().get("detail"))


def test_workflow_and_lifecycle_agree_post_dose_sub_target(monkeypatch, http_client):
    """B.2 — post-dose fresh 35% VWC (below target, cooldown elapsed): the
    evaluate path and the lifecycle both continue the cycle, never close it."""
    clock = _install_clock(monkeypatch)
    client, store = http_client
    scope = (FARM, PLOT)
    sim = PumpSimulation(store)
    _full_lifecycle_services(sim, clock, scope, "evt-b2-http-1")

    clock["advance"](400)  # cooldown elapsed
    block = _mk_block(clock["now"](), water_source=_tank(clock["now"](), 80.0), moisture_vwc=35.0)
    block["moisture"]["timestamp"] = _iso(clock["now"]())
    r = client.post("/api/v1/workflow/evaluate", json=_workflow_payload(scope, block))
    assert r.status_code == 200, r.text
    rule4 = r.json()["rule4_independent"]
    assert rule4["details"]["decision"] == "irrigate_recommended"
    assert rule4["details"]["irrigating_next"] is True

    # The lifecycle recompute agrees — the cycle is NOT legitimately closed.
    r2 = client.post("/api/v1/pump-simulation/operations",
                     json=_http_lifecycle_payload(scope, block, "evt-b2-http-create"))
    assert r2.status_code == 200, r2.text
    op2 = r2.json()["operation"]
    assert op2["status"] == "command_created"
    assert op2["cycle_number"] == 1
    with store._connect() as conn:
        rows = conn.execute(
            "SELECT status FROM pump_simulation_cycles WHERE resource_key=?",
            (resource_key(FARM, PLOT),)).fetchall()
    assert [r["status"] for r in rows] == ["active"]


# ============ CP-03 defect codification (excessive volume / short duration) ===

def test_confirm_beyond_authorized_dose_is_a_fault_not_a_clipped_success(tmp_path):
    """Codified CP-03 excessive-volume repro: delivered 165 ml vs a 150 ml
    immutable authorized dose — tolerance alone never overrides the cap.
    Expected: operation fails, delivery is recorded as zero/uncertain, and the
    over-delivery is preserved in the audit event — never clipped to success."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank(now, 80.0), moisture_vwc=20.0),
                 event_id="evt-excessive-1")
    op = _ack(sim, op, now + timedelta(seconds=1))
    op = _start(sim, op, now + timedelta(seconds=2),
                {"water_source": _tank(now + timedelta(seconds=2), 80.0)})
    op = _stop(sim, op, now + timedelta(seconds=84),
               {"water_source": _tank(now + timedelta(seconds=84), 80.0)})
    evidence = _good_confirm_evidence(now + timedelta(seconds=85),
                                      delivered_ml=165.0, execution_duration_s=82.0)
    op2 = _confirm(sim, op, now + timedelta(seconds=85), evidence=evidence)
    assert op2["status"] == "failed"
    assert op2["delivered_ml"] == 0.0
    assert op2["uncertain_ml"] == 165.0


def test_confirm_below_temporal_floor_is_insufficient_evidence(tmp_path):
    """Codified CP-03 short-duration repro: a recorded duration well below the
    declared temporal-resolution floor (5.0 s) cannot validate rate/volume —
    the explicit outcome is insufficient evidence, never apparent success."""
    sim, _, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _create(sim, now, _mk_block(now, water_source=_tank(now, 80.0), moisture_vwc=20.0),
                 event_id="evt-short-1")
    op = _ack(sim, op, now + timedelta(seconds=1))
    op = _start(sim, op, now + timedelta(seconds=2),
                {"water_source": _tank(now + timedelta(seconds=2), 80.0)})
    # Stop only 0.1s after start — far below the 5.0s temporal-resolution floor.
    op = _stop(sim, op, now + timedelta(seconds=2.1),
               {"water_source": _tank(now + timedelta(seconds=2.1), 80.0)},
               event_id="evt-short-stop")
    assert op["status"] == "awaiting_confirmation"
    evidence = _good_confirm_evidence(now + timedelta(seconds=2.2),
                                      delivered_ml=148.0, execution_duration_s=0.1)
    op2 = _confirm(sim, op, now + timedelta(seconds=2.2), evidence=evidence,
                   event_id="evt-short-confirm")
    assert op2["status"] == "failed"
    assert op2["delivered_ml"] == 0.0
    assert op2["uncertain_ml"] >= 150.0
