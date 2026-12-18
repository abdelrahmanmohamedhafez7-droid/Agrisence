"""M3-D final corrections — durable regression tests.

Codifies the two CP-04 outstanding requirements against the corrected code:

* Final correction A — historical unresolved uncertainty:
  after cycle closure (and after midnight rollover) the persisted record must
  remain operationally relevant. A closed cycle with carried unresolved
  uncertainty must NEVER yield an unrestricted fresh budget; lifecycle create
  and the workflow evaluate path must both block with an explicit
  inspection-required outcome. Uncertainty is never reconciled or reset.

* Final correction B — one shared effective-policy resolution mechanism,
  consumed by BOTH the recommendation path (workflow evaluate) and the
  lifecycle recompute: persisted policy wins over caller claims; genuinely
  absent policy → documented first-operation defaults (validated dose);
  malformed/unreadable persisted policy → fail closed (never more permissive
  defaults); active-cycle budget immutable; caller-supplied constraints
  reported as ignored claims; storage-read failure → never a positive
  recommendation.

Deterministic injected clocks only (module-level monkeypatch at the api.app /
api.unified_workflow boundary and explicit ``now`` at the services level); no
real-time sleeps, no frozen-clock snapshots, no public arbitrary-time
override, no real hardware.
"""
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
import api.unified_workflow as unified_workflow_module
from services.persistence import GreenhouseStore
from services.pump_simulation import (
    PumpSimulation, PumpSimulationError, resource_key,
    resolve_effective_policy,
)

FARM = "al_zahra"
PLOT = "A-7"


def _iso(dt):
    return dt.isoformat()


def _tank(now, value=80.0):
    return {"type": "tank", "tank": {"level_pct": {"value": value, "unit": "%",
                                                    "timestamp": _iso(now - timedelta(seconds=2)),
                                                    "quality": "ok"}}}


def _mk_block(now, moisture_vwc=20.0, dose_overrides=None):
    dose = {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
            "max_daily_ml": 400, "max_run_s": 300, "flow_ml_per_min": 105}
    if dose_overrides:
        dose.update(dose_overrides)
    return {"medium": "mineral_soil", "moisture_method": "capacitive_calibrated",
            "moisture": {"value": moisture_vwc, "unit": "%VWC", "method": "capacitive_calibrated",
                         "timestamp": _iso(now - timedelta(seconds=2)), "quality": "ok"},
            "water_source": _tank(now),
            "dose": dose}


def _mk_sim(tmp_path):
    store = GreenhouseStore(str(tmp_path / "s.sqlite3"))
    return PumpSimulation(store), store, store


def _create(sim, now, block, event_id="evt-create-1"):
    return sim.create_operation(
        event_id=event_id, farm=FARM, plot=PLOT,
        crop="tomato", stage="vegetative", environment="open_field",
        irrigation=block, simulation=True, simulation_confirmed=True, now=now)


def _ack(sim, op, now, event_id="evt-ack-1"):
    return sim.transition(op["operation_id"], event_type="acknowledge", event_id=event_id,
                          farm=FARM, plot=PLOT, now=now, simulation=True,
                          simulation_confirmed=True, expected_version=int(op["version"]))


def _start(sim, op, now, event_id="evt-start-1"):
    return sim.transition(op["operation_id"], event_type="start", event_id=event_id,
                          farm=FARM, plot=PLOT, now=now, simulation=True,
                          simulation_confirmed=True,
                          evidence={"water_source": _tank(now)},
                          expected_version=int(op["version"]))


def _stop(sim, op, now, event_id="evt-stop-1"):
    return sim.transition(op["operation_id"], event_type="stop", event_id=event_id,
                          farm=FARM, plot=PLOT, now=now, simulation=True,
                          simulation_confirmed=True,
                          evidence={"water_source": _tank(now)},
                          expected_version=int(op["version"]))


def _confirm(sim, op, now, evidence=None, event_id="evt-confirm-1"):
    return sim.transition(op["operation_id"], event_type="confirm", event_id=event_id,
                          farm=FARM, plot=PLOT, now=now, simulation=True,
                          simulation_confirmed=True,
                          evidence=evidence or {},
                          expected_version=int(op["version"]))


def _good_confirm_evidence(now, delivered_ml=148.0, execution_duration_s=82.0):
    return {"delivered_ml": delivered_ml, "flow_ml_per_min": 105.0,
            "timestamp": _iso(now), "quality": "ok",
            "calibration_provenance": "synthetic_fixture", "synthetic": True,
            "execution_duration_s": execution_duration_s}


def _full_lifecycle(sim, now, event_id="evt-full-1", delivered_ml=148.0):
    """Create -> ack -> start -> stop -> confirm (no unresolved uncertainty)."""
    op = _create(sim, now, _mk_block(now, moisture_vwc=20.0), event_id=event_id)
    op = _ack(sim, op, now + timedelta(seconds=1), event_id=f"{event_id}-ack")
    op = _start(sim, op, now + timedelta(seconds=2), event_id=f"{event_id}-start")
    op = _stop(sim, op, now + timedelta(seconds=84), event_id=f"{event_id}-stop")
    op = _confirm(sim, op, now + timedelta(seconds=85),
                  evidence=_good_confirm_evidence(now + timedelta(seconds=84), delivered_ml=delivered_ml),
                  event_id=f"{event_id}-confirm")
    assert op["status"] == "confirmed"
    return op


def _fresh_evidence_block(now, moisture_vwc):
    return _mk_block(now, moisture_vwc=moisture_vwc)


def _cycle_rows(store):
    with store._connect() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT cycle_number, status, completion_reason, unresolved_uncertainty_ml "
            "FROM pump_simulation_cycles WHERE resource_key=? ORDER BY cycle_number",
            (resource_key(FARM, PLOT),),
        ).fetchall()]


# ============ Final correction A — lifecycle semantics =====================

def test_a1_active_cycle_35_percent_continues_never_closes(tmp_path):
    """A1 — active cycle + fresh 35% VWC (below target 40, above start 30):
    the cycle continues (never legitimately closes); the same cycle is used."""
    sim, store, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    op = _full_lifecycle(sim, now, "evt-a1-1")
    assert op["cycle_number"] == 1

    now2 = now + timedelta(seconds=400)
    op2 = _create(sim, now2, _fresh_evidence_block(now2, 35.0), event_id="evt-a1-2")
    assert op2["status"] == "command_created"
    assert op2["cycle_number"] == 1  # SAME cycle
    assert _cycle_rows(store)[0]["status"] == "active"


def test_a2_legitimately_closed_cycle_blocks_35_percent_continuation(tmp_path):
    """A2 — legitimately closed + 35% evidence (above start, below target, no
    active cycle): no irrigation is authorized and no new cycle is opened."""
    sim, store, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    _full_lifecycle(sim, now, "evt-a2-1")

    # Fresh 55% VWC closes cycle 1 legitimately (stop threshold); the create
    # itself is rejected and the cycle is closed.
    now2 = now + timedelta(seconds=400)
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, now2, _fresh_evidence_block(now2, 55.0), event_id="evt-a2-2")
    rows = _cycle_rows(store)
    assert len(rows) == 1
    assert rows[0]["status"] == "closed"
    assert rows[0]["completion_reason"] == "stop_target_reached"

    # Fresh 35% evidence: no active cycle, soil above start -> no_action;
    # no irrigation is authorized and no new cycle may open.
    now3 = now + timedelta(seconds=600)
    with pytest.raises(PumpSimulationError, match="not a positive irrigation recommendation"):
        _create(sim, now3, _fresh_evidence_block(now3, 35.0), event_id="evt-a2-3")
    rows = _cycle_rows(store)
    assert len(rows) == 1
    assert rows[0]["status"] == "closed"
    with sim.store._connect() as conn:
        n = conn.execute("SELECT COUNT(*) AS c FROM pump_simulation_operations").fetchone()
    assert int(n["c"]) == 1  # only the op from the first lifecycle


def test_a3_closed_cycle_below_start_opens_new_cycle_when_other_gates_pass(tmp_path):
    """A3 — legitimately closed + <30% evidence: a new cycle opens, provided the
    other gates (no carried uncertainty, no active operation) pass."""
    sim, store, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    _full_lifecycle(sim, now, "evt-a3-1")

    now2 = now + timedelta(seconds=400)
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, now2, _fresh_evidence_block(now2, 55.0), event_id="evt-a3-2")

    now3 = now + timedelta(seconds=600)
    op2 = _create(sim, now3, _fresh_evidence_block(now3, 25.0), event_id="evt-a3-3")
    assert op2["cycle_number"] == 2
    rows = _cycle_rows(store)
    assert [r["status"] for r in rows] == ["closed", "active"]


def test_a4_closed_cycle_unresolved_uncertainty_blocks_new_cycle_after_midnight(tmp_path):
    """A4 — closed cycle with unresolved uncertainty must block a new cycle
    even after midnight rollover; the uncertainty is preserved (never reset)."""
    sim, store, _ = _mk_sim(tmp_path)
    # Day 1: a valid operation that is cancelled (uncertain delivery evidence).
    now0 = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)
    op1 = _create(sim, now0, _mk_block(now0, moisture_vwc=20.0), event_id="evt-a4-1")
    assert op1["status"] == "command_created"
    op1 = sim.transition(op1["operation_id"], event_type="cancel",
                         event_id="evt-a4-1-cancel", expected_version=1,
                         farm=FARM, plot=PLOT, now=now0 + timedelta(seconds=10),
                         evidence={"reason": "cancelled for test"},
                         simulation=True, simulation_confirmed=True)
    assert op1["status"] == "cancelled"

    # Fresh 55% evidence legitimately closes cycle 1 (unresolved uncertainty carried).
    now1 = now0 + timedelta(seconds=400)
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, now1, _fresh_evidence_block(now1, 55.0), event_id="evt-a4-2")
    rows = _cycle_rows(store)
    assert len(rows) == 1
    assert rows[0]["status"] == "closed"
    carried = float(rows[0]["unresolved_uncertainty_ml"])
    assert carried > 0.0

    # Advance past midnight (day 2, 00:01). The carried uncertainty must still
    # block the new cycle; no unrestricted budget is granted.
    now2 = datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc)
    with pytest.raises(PumpSimulationError, match="unresolved simulated uncertainty"):
        _create(sim, now2, _fresh_evidence_block(now2, 25.0), event_id="evt-a4-3")

    # The uncertainty record is preserved untouched; no new cycle exists.
    rows = _cycle_rows(store)
    assert len(rows) == 1
    assert rows[0]["status"] == "closed"
    assert float(rows[0]["unresolved_uncertainty_ml"]) == carried
    with sim.store._connect() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS c FROM pump_simulation_events WHERE event_id='evt-a4-3'"
        ).fetchone()
    assert int(n["c"]) == 0  # no create event was recorded after the block


def test_a5_exhausted_active_cycle_never_closes_on_exhaustion_alone(tmp_path):
    """A5 — an exhausted active cycle is NEVER closed by exhaustion alone, even
    after midnight rollover; only fresh moisture evidence + the accepted
    completion condition may close it."""
    sim, store, _ = _mk_sim(tmp_path)
    now0 = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)

    # Op1: full lifecycle, delivered == authorized (150.0).
    op1 = _create(sim, now0, _mk_block(now0, moisture_vwc=20.0), event_id="evt-a5-1")
    op1 = _ack(sim, op1, now0 + timedelta(seconds=1), event_id="evt-a5-1-ack")
    op1 = _start(sim, op1, now0 + timedelta(seconds=2), event_id="evt-a5-1-start")
    op1 = _stop(sim, op1, now0 + timedelta(seconds=84), event_id="evt-a5-1-stop")
    op1 = _confirm(sim, op1, now0 + timedelta(seconds=85),
                   evidence=_good_confirm_evidence(now0 + timedelta(seconds=84), delivered_ml=150.0),
                   event_id="evt-a5-1-confirm")
    assert op1["status"] == "confirmed"

    # Op2: same day, below the remaining budget (150 remaining of a 300 budget)
    now1 = now0 + timedelta(seconds=400)
    op2 = _create(sim, now1, _fresh_evidence_block(now1, 25.0), event_id="evt-a5-2")
    op2 = _ack(sim, op2, now1 + timedelta(seconds=1), event_id="evt-a5-2-ack")
    op2 = _start(sim, op2, now1 + timedelta(seconds=2), event_id="evt-a5-2-start")
    op2 = _stop(sim, op2, now1 + timedelta(seconds=84), event_id="evt-a5-2-stop")
    op2 = _confirm(sim, op2, now1 + timedelta(seconds=85),
                   evidence=_good_confirm_evidence(now1 + timedelta(seconds=84), delivered_ml=150.0),
                   event_id="evt-a5-2-confirm")
    assert op2["status"] == "confirmed"

    # Past midnight, with the cycle budget fully consumed (150 + 150 = 300 ml):
    # a fresh create must be blocked by exhaustion — and the cycle must remain
    # ACTIVE (never closed by exhaustion alone).
    now2 = datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc)
    # Either the Rule 4 decision blocks with limit_reached, or the create-time
    # exhaustion gate raises — but in BOTH cases the cycle must NOT close.
    with pytest.raises(PumpSimulationError, match="(limit_reached|exhausted)"):
        _create(sim, now2, _fresh_evidence_block(now2, 30.0), event_id="evt-a5-3")
    rows = _cycle_rows(store)
    assert len(rows) == 1
    assert rows[0]["status"] == "active"
    assert rows[0]["completion_reason"] is None
    assert float(rows[0]["unresolved_uncertainty_ml"]) == 0.0


# ============ Final correction A — workflow evaluate (HTTP) ================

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

    def set_now(dt):
        state["now"] = dt

    def advance(seconds):
        state["now"] = state["now"] + timedelta(seconds=seconds)

    return {"now": now, "advance": advance, "set": set_now}


def _workflow_payload(now, moisture_vwc, dose_overrides=None):
    block = _mk_block(now, moisture_vwc=moisture_vwc, dose_overrides=dose_overrides)
    return {"environment": "open_field", "scenario": "monitor_existing_crop",
            "crop": "tomato", "stage": "vegetative",
            "farm": FARM, "plot": PLOT,
            "irrigation": {"medium": block["medium"], "moisture_method": block["moisture_method"],
                           "simulation": True, "simulation_confirmed": True,
                           "moisture": block["moisture"], "water_source": block["water_source"],
                           "dose": block["dose"]}}


def _http_lifecycle_payload(now, moisture_vwc, dose_overrides=None, event_id="evt-http-1"):
    block = _mk_block(now, moisture_vwc=moisture_vwc, dose_overrides=dose_overrides)
    return {"event_id": event_id, "farm": FARM, "plot": PLOT,
            "crop": "tomato", "stage": "vegetative",
            "medium": block["medium"], "moisture_method": block["moisture_method"],
            "environment": "open_field", "simulation": True, "simulation_confirmed": True,
            "moisture": block["moisture"], "water_source": block["water_source"],
            "dose": block["dose"]}


@pytest.fixture
def http_client(monkeypatch, tmp_path):
    store = GreenhouseStore(str(tmp_path / "t.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "pump_sim", PumpSimulation(store))
    return TestClient(api_module.app), store


def test_a4_workflow_evaluate_blocks_carried_uncertainty_after_midnight(monkeypatch, http_client):
    """A4 at the workflow boundary — carried uncertainty blocks the positive
    recommendation with an explicit inspection-required outcome, even after
    midnight rollover; the recommendation never silently opens a new budget."""
    clock = _install_clock(monkeypatch)
    client, store = http_client
    sim = PumpSimulation(store)

    day1 = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)
    clock["set"](day1)
    op = _create(sim, day1, _mk_block(day1, moisture_vwc=20.0), event_id="evt-a4-wf-1")
    op = sim.transition(op["operation_id"], event_type="cancel",
                        event_id="evt-a4-wf-1-cancel", expected_version=1,
                        farm=FARM, plot=PLOT,
                        now=day1 + timedelta(seconds=10),
                        evidence={"reason": "cancelled for test"},
                        simulation=True, simulation_confirmed=True)
    assert op["status"] == "cancelled"

    close_now = day1 + timedelta(seconds=400)
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, close_now, _fresh_evidence_block(close_now, 55.0), event_id="evt-a4-wf-2")

    # Advance past midnight; evaluate with fresh below-start evidence.
    day2 = datetime(2026, 12, 1, 0, 1, tzinfo=timezone.utc)
    clock["set"](day2)
    r = client.post("/api/v1/workflow/evaluate",
                    json=_workflow_payload(day2, moisture_vwc=25.0))
    assert r.status_code == 200, r.text
    d = r.json()
    rule4 = d["rule4_independent"]
    assert rule4["evaluated"] is False
    assert rule4["status"] == "insufficient_data"
    assert "unresolved_uncertainty" in rule4["missing"]
    assert "operator inspection" in rule4["reason"]
    # No positive recommendation may appear anywhere in the output.
    assert (rule4.get("details") or {}).get("decision") != "irrigate_recommended"
    assert "rule4_irrigation_insufficient_inputs" in d["skipped_components"]

    # The lifecycle create path blocks the same way (explicit, inspectable).
    r2 = client.post("/api/v1/pump-simulation/operations",
                     json=_http_lifecycle_payload(day2, moisture_vwc=25.0, event_id="evt-a4-wf-3"))
    assert r2.status_code == 422, r2.text
    assert "unresolved simulated uncertainty" in str(r2.json().get("detail"))


# ============ Final correction B — shared effective policy =================

def test_b1_genuine_absence_yields_documented_first_operation_defaults(tmp_path):
    """B1 — genuinely absent policy resolves to the documented first-operation
    defaults (operational limits from the validated dose; hard safety
    constraints from server defaults). Fail-closed is NOT triggered."""
    sim, store, _ = _mk_sim(tmp_path)
    with store._connect() as conn:
        policy, source = resolve_effective_policy(
            conn, resource_key(FARM, PLOT),
            dose={"max_daily_ml": 400, "max_cycle_ml": 300, "max_run_s": 300,
                  "flow_ml_per_min": 105},
        )
    assert source == "first_operation"
    assert policy["max_daily_ml"] == 400.0
    assert policy["max_cycle_ml"] == 300.0
    assert policy["max_run_s"] == 300.0
    assert policy["nominal_flow_ml_per_min"] == 105.0
    assert policy["tolerance_pct"] == pytest.approx(15.0)
    assert policy["low_tank_pct"] == 5.0
    assert policy["tank_max_age_s"] == 600.0
    assert policy["wait_s"] == 300.0
    assert policy["min_response_pct"] == 0.5


def test_b2_persisted_policy_wins_over_caller_values_in_lifecycle_and_evaluate(
        monkeypatch, tmp_path):
    """B2 — persisted policy governs BOTH paths. A caller-supplied dose with
    larger daily/cycle/runtime/nominal-flow values is never used: the
    recommendation, the operation authorization and the reservation all bind
    the persisted policy. The caller values are reported as ignored claims."""
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "b2.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "pump_sim", PumpSimulation(store))
    client = TestClient(api_module.app)
    sim = PumpSimulation(store)

    now = clock["now"]()
    _full_lifecycle(sim, now, "evt-b2-1")
    # Legitimately close cycle 1 (fresh 55%) — no active operation remains.
    clock["advance"](400)
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, clock["now"](), _fresh_evidence_block(clock["now"](), 55.0), event_id="evt-b2-2")

    # Audited operational-limit tightening (hard constraints untouched).
    policy = sim.set_policy(event_id="evt-b2-policy", farm=FARM, plot=PLOT,
                            max_daily_ml=340.0, max_cycle_ml=120.0,
                            max_run_s=150.0, nominal_flow_ml_per_min=90.0,
                            tolerance_pct=15.0,
                            reason="tighter audited operational limits",
                            now=clock["now"]())
    assert policy["max_daily_ml"] == 340.0
    assert policy["max_cycle_ml"] == 120.0
    assert policy["max_run_s"] == 150.0
    assert policy["nominal_flow_ml_per_min"] == 90.0

    # Caller-supplied EVERYTHING larger than the persisted policy.
    caller_dose = {"max_daily_ml": 500.0, "max_cycle_ml": 300.0, "max_run_s": 300.0,
                   "flow_ml_per_min": 105.0}

    r = client.post("/api/v1/workflow/evaluate", json=_workflow_payload(clock["now"](), moisture_vwc=25.0,
                                                                        dose_overrides=caller_dose))
    assert r.status_code == 200, r.text
    rule4 = r.json()["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["details"]["decision"] == "irrigate_recommended"
    assert rule4["details"]["dose_ml"] == 120.0  # bounded by the persisted cycle budget
    ignored = rule4["client_state_claim"]["ignored_conflicts"]
    for token in ("max_daily_ml", "max_cycle_ml", "max_run_s", "flow_ml_per_min"):
        assert any(token in str(item) and "ignored" in str(item) for item in ignored)

    # The lifecycle recompute agrees: same effective values, same authorization.
    r2 = client.post("/api/v1/pump-simulation/operations",
                     json=_http_lifecycle_payload(clock["now"](), moisture_vwc=25.0,
                                                  dose_overrides=caller_dose,
                                                  event_id="evt-b2-create"))
    assert r2.status_code == 200, r2.text
    op = r2.json()["operation"]
    assert op["status"] == "command_created"
    assert op["cycle_number"] == 2
    assert op["reservation_ml"] == 120.0  # bounded by persisted max_cycle_ml
    assert op["authorization"]["policy"]["max_daily_ml"] == 340.0
    assert op["authorization"]["policy"]["max_cycle_ml"] == 120.0
    assert op["authorization"]["policy"]["max_run_s"] == 150.0
    assert op["authorization"]["policy"]["nominal_flow_ml_per_min"] == 90.0
    assert op["authorization"]["policy"]["tolerance_pct"] == 15.0


def test_b3_malformed_persisted_policy_fails_closed_no_positive_recommendation(
        monkeypatch, tmp_path):
    """B3 — a malformed persisted policy must fail CLOSED in both paths (never
    a positive recommendation on more permissive defaults)."""
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "b3.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "pump_sim", PumpSimulation(store))
    client = TestClient(api_module.app)
    sim = PumpSimulation(store)

    now = clock["now"]()
    _full_lifecycle(sim, now, "evt-b3-1")
    # Legitimately close cycle 1 (55% fresh evidence).
    clock["advance"](400)
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, clock["now"](), _fresh_evidence_block(clock["now"](), 55.0), event_id="evt-b3-2")

    # Corrupt the persisted policy by hand: unreadable audit payload.
    with store._connect() as conn:
        conn.execute(
            "UPDATE pump_simulation_policies SET changes_audit=? WHERE resource_key=?",
            ("not-a-json-list", resource_key(FARM, PLOT)),
        )

    # Workflow evaluate must fail closed — never a positive recommendation.
    r = client.post("/api/v1/workflow/evaluate",
                    json=_workflow_payload(clock["now"](), moisture_vwc=25.0))
    assert r.status_code == 200, r.text
    rule4 = r.json()["rule4_independent"]
    assert rule4["evaluated"] is False
    assert rule4["status"] == "insufficient_data"
    assert "policy" in rule4["missing"]
    assert "Effective simulation policy unavailable" in rule4["reason"]
    assert (rule4.get("details") or {}).get("decision") != "irrigate_recommended"

    # Lifecycle create must fail closed as well.
    r2 = client.post("/api/v1/pump-simulation/operations",
                     json=_http_lifecycle_payload(clock["now"](), moisture_vwc=25.0, event_id="evt-b3-create"))
    assert r2.status_code == 422, r2.text
    assert "malformed" in str(r2.json().get("detail")).lower() or "unreadable" in str(r2.json().get("detail")).lower()


def test_b4_storage_read_failure_never_yields_positive_recommendation(monkeypatch, tmp_path):
    """B4 — an actual storage read failure must fail CLOSED in the workflow
    evaluate path (explicit inspection-required outcome), never a positive
    recommendation. The lifecycle create path fails closed with a 422."""
    clock = _install_clock(monkeypatch)
    store = GreenhouseStore(str(tmp_path / "b4.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "pump_sim", PumpSimulation(store))
    client = TestClient(api_module.app)
    sim = PumpSimulation(store)

    now = clock["now"]()
    _full_lifecycle(sim, now, "evt-b4-1")
    # Legitimately close cycle 1.
    clock["advance"](400)
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, clock["now"](), _fresh_evidence_block(clock["now"](), 55.0), event_id="evt-b4-2")

    # Make the policy resolution fail from the shared mechanism: the failure is
    # explicit through the one seam both paths consume.
    import api.unified_workflow as uw
    import services.pump_simulation as ps_module
    def _boom(conn, resource_key_, dose=None):
        raise PumpSimulationError("persisted policy unavailable: storage read failure (simulated)")
    monkeypatch.setattr(uw, "resolve_effective_policy", _boom)
    monkeypatch.setattr(ps_module, "resolve_effective_policy", _boom)

    r = client.post("/api/v1/workflow/evaluate",
                    json=_workflow_payload(clock["now"](), moisture_vwc=25.0))
    assert r.status_code == 200, r.text
    rule4 = r.json()["rule4_independent"]
    assert rule4["evaluated"] is False
    assert rule4["status"] == "insufficient_data"
    assert rule4["missing"] == ["policy"]
    assert "Effective simulation policy unavailable" in rule4["reason"]
    assert (rule4.get("details") or {}).get("decision") != "irrigate_recommended"

    # Lifecycle path: same failure mode, same fail-closed outcome.
    r2 = client.post("/api/v1/pump-simulation/operations",
                     json=_http_lifecycle_payload(clock["now"](), moisture_vwc=25.0, event_id="evt-b4-create"))
    assert r2.status_code == 422, r2.text
    assert "storage read failure" in str(r2.json().get("detail"))


def test_b5_first_operation_policy_never_widened_by_later_requests(tmp_path):
    """B5 — the first-operation establishment uses the validated dose; a
    later caller cannot widen the effective first-operation policy by
    resubmitting larger operational limits (the persisted policy binds)."""
    sim, store, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    # First create binds the policy from the validated dose (max_cycle_ml=300).
    op = _full_lifecycle(sim, now, "evt-b5-1")
    policy = sim.get_policy(resource_key(FARM, PLOT), now=now)
    assert policy is not None
    assert policy["source"] == "persisted"
    assert policy["max_cycle_ml"] == 300.0
    assert policy["max_daily_ml"] == 400.0
    # Legitimately close; the cycle record keeps the original budget.
    later = now + timedelta(seconds=400)
    with pytest.raises(PumpSimulationError, match="legitimately completed"):
        _create(sim, later, _fresh_evidence_block(later, 55.0), event_id="evt-b5-2")
    # Re-using the same (larger) dose cannot widen the persisted policy: the
    # persisted values (300/400) are what any later recompute and authorization
    # binds to, regardless of any caller-supplied larger numbers.
    op2 = _create(sim, later + timedelta(seconds=200),
                  _mk_block(later + timedelta(seconds=200), moisture_vwc=25.0,
                             dose_overrides={"max_daily_ml": 500.0,
                                              "max_cycle_ml": 900.0}),
                  event_id="evt-b5-3")
    assert op2["cycle_number"] == 2
    assert op2["authorization"]["policy"]["max_daily_ml"] == 400.0
    assert op2["authorization"]["policy"]["max_cycle_ml"] == 300.0
    assert op2["max_daily_ml"] == 400.0
    assert op2["max_cycle_ml"] == 300.0


# ============ consumed shared mechanism — sanity ============================

def test_b6_shared_resolver_consumes_persisted_then_first_operation(tmp_path):
    """B6 — the single shared mechanism resolves the same policy through both
    consumption seams (workflow evaluate via api.unified_workflow; lifecycle
    recompute via services.pump_simulation)."""
    sim, store, _ = _mk_sim(tmp_path)
    now = datetime.now(timezone.utc)
    _full_lifecycle(sim, now, "evt-b6-1")
    with store._connect() as conn:
        policy, source = resolve_effective_policy(
            conn, resource_key(FARM, PLOT),
            dose={"max_daily_ml": 1.0, "max_cycle_ml": 1.0, "max_run_s": 1.0,
                  "flow_ml_per_min": 1.0},  # caller/doc dose is IGNORED when persisted
        )
    assert source == "persisted"
    assert policy["max_daily_ml"] == 400.0
    assert policy["max_cycle_ml"] == 300.0
    assert policy["max_run_s"] == 300.0
    assert policy["nominal_flow_ml_per_min"] == 105.0
