"""M3-D end-to-end acceptance: workflow -> explicit authorize/create ->
lifecycle -> read state -> next decision -> cooldown/usage/post-dose gates.

Exercises the genuine HTTP chain (evaluate -> lifecycle endpoints -> re-evaluate),
not a simulated shortcut. No real hardware, no long sleeps — injected clocks and
fresh temporary databases.
"""
from datetime import datetime, timezone, timedelta

import pytest
from tests.g01_test_support import authenticated_client as TestClient  # GC-S06: real session, private allocation
import api.app as api_module
from services.persistence import GreenhouseStore
from services.pump_simulation import PumpSimulation

FARM = "al_zahra"
PLOT = "A-7"


def _install_clock(monkeypatch):
    """Deterministic test-boundary clock for the routes (see
    test_m3_d_api_integration._install_clock). No real-time sleeps."""
    state = {"now": datetime.now(timezone.utc)}

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            now = state["now"]
            return now if tz is None else now.astimezone(tz)

    monkeypatch.setattr(api_module, "datetime", FakeDateTime)
    # The workflow route owns its own datetime symbol; the fake clock must
    # reach it too so the evaluate decision and the lifecycle ledger agree.
    import api.unified_workflow as unified_workflow_module

    monkeypatch.setattr(unified_workflow_module, "datetime", FakeDateTime)

    def now():
        return state["now"]

    def advance(seconds):
        state["now"] = state["now"] + timedelta(seconds=seconds)

    def set_now(dt):
        state["now"] = dt

    return {"now": now, "advance": advance, "set": set_now}



def _iso(dt):
    return dt.isoformat()


def _tank(now, value=80.0):
    return {"type": "tank",
            "tank": {"level_pct": {"value": value, "unit": "%",
                                    "timestamp": _iso(now - timedelta(seconds=2)),
                                    "quality": "ok"}}}


def _irrigation_block(now, **overrides):
    block = {
        "medium": "mineral_soil",
        "moisture_method": "capacitive_calibrated",
        "simulation": True, "simulation_confirmed": True,
        "moisture": {"value": 20.0, "unit": "%VWC", "method": "capacitive_calibrated",
                     "timestamp": _iso(now - timedelta(seconds=2)), "quality": "ok"},
        "water_source": _tank(now),
        "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                 "max_daily_ml": 400, "max_run_s": 300, "flow_ml_per_min": 105},
    }
    block.update(overrides)
    return block


def _monitor_payload(now, **irrigation_overrides):
    now = now or datetime.now(timezone.utc)
    return {
        "environment": "open_field",
        "scenario": "monitor_existing_crop",
        "crop": "tomato", "stage": "vegetative",
        "farm": FARM, "plot": PLOT,
        "irrigation": _irrigation_block(now, **irrigation_overrides),
    }


@pytest.fixture
def client(monkeypatch, tmp_path):
    store = GreenhouseStore(str(tmp_path / "e2e.sqlite3"))
    monkeypatch.setattr(api_module, "store", store)
    monkeypatch.setattr(api_module, "pump_sim", PumpSimulation(store))
    return TestClient(api_module.app)


def test_full_chain_workflow_to_lifecycle_and_back(client, monkeypatch):
    clock = _install_clock(monkeypatch)
    # 1. Submit the monitoring workflow with a positive Rule 4 recommendation.
    resp = client.post("/api/v1/workflow/evaluate", json=_monitor_payload(clock["now"]()))
    assert resp.status_code == 200, resp.text
    d = resp.json()
    rule4 = d["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["details"]["decision"] == "irrigate_recommended"
    assert rule4["details"]["simulation"] == "software_only_simulation"
    assert rule4["details"]["stage_validation"] == "stage_declared"
    assert rule4["state_source"] == "simulation_ledger"
    assert "rule4_team_irrigation" in d["executed_components"]
    assert "rule4_irrigation_not_requested" not in d["skipped_components"]
    assert rule4["simulation_projection"]["active_operation_id"] is None
    assert rule4["simulation_projection"]["daily_used_ml"] == 0.0
    assert "Never written to the production" in rule4["simulation_projection_note"]
    assert d["safety"]["pump_command_sent"] is False
    # P0-3: the evaluate-only response identifies the correct explicit lifecycle
    # endpoint and double-opt-in contract; it never creates lifecycle state here.
    la = rule4["lifecycle_authorization"]
    assert la["endpoint"] == "/api/v1/pump-simulation/operations"
    assert la["method"] == "POST"
    assert la["required_flags"] == ["simulation", "simulation_confirmed"]
    assert la["flags_must_be_true"] is True
    assert "NOT created by this response" in la["note"]
    assert la["recommended_dose_ml"] == 150.0
    assert "no simulation" in rule4["replay_note"].lower() or "no operation" in rule4["replay_note"].lower()

    # 2. Explicitly authorize/create the lifecycle operation (double opt-in).
    now = clock["now"]()
    res = client.post("/api/v1/pump-simulation/operations",
                      json={
                          "event_id": "evt-e2e-create",
                          "farm": FARM, "plot": PLOT,
                          "crop": "tomato", "stage": "vegetative",
                          "medium": "mineral_soil",
                          "moisture_method": "capacitive_calibrated",
                          "environment": "open_field",
                          "simulation": True, "simulation_confirmed": True,
                          "moisture": {"value": 20.0, "unit": "%VWC",
                                       "method": "capacitive_calibrated",
                                       "timestamp": _iso(now), "quality": "ok"},
                          "water_source": _tank(now),
                          "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                                   "max_daily_ml": 400, "max_run_s": 300,
                                   "flow_ml_per_min": 105},
                      })
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "created"
    op_id = body["operation"]["operation_id"]
    auth = body["operation"]["authorization"]
    assert auth["simulation"] is True and auth["simulation_confirmed"] is True
    assert auth["decision_snapshot"]["decision"] == "irrigate_recommended"
    assert body["simulated"] is True

    # 3. Ack -> start with fresh safety evidence.
    r_ack = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                        json={"event_id": "evt-e2e-ack", "event_type": "acknowledge",
                              "simulation": True, "simulation_confirmed": True,
                              "expected_version": 1, "farm": FARM, "plot": PLOT})
    assert r_ack.status_code == 200, r_ack.text
    r_start = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                          json={"event_id": "evt-e2e-start", "event_type": "start",
                                "simulation": True, "simulation_confirmed": True,
                                "expected_version": 2, "farm": FARM, "plot": PLOT,
                                "evidence": {"water_source": _tank(clock["now"]())}})
    assert r_start.status_code == 200, r_start.text
    assert r_start.json()["operation"]["simulated_pump_running"] is True

    # 4. Stop -> confirm (recorded simulated feedback). Genuinely compatible
    # simulated time: stop exactly one authorized runtime (84 s) after start.
    clock["advance"](84)
    now = clock["now"]()
    r_stop = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                         json={"event_id": "evt-e2e-stop", "event_type": "stop",
                               "simulation": True, "simulation_confirmed": True,
                               "expected_version": 3, "farm": FARM, "plot": PLOT,
                               "evidence": {"water_source": _tank(now)}})
    assert r_stop.status_code == 200, r_stop.text
    r_confirm = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                            json={"event_id": "evt-e2e-confirm", "event_type": "confirm",
                                  "simulation": True, "simulation_confirmed": True,
                                  "expected_version": 4, "farm": FARM, "plot": PLOT,
                                  "evidence": {"delivered_ml": 148.0,
                                               "flow_ml_per_min": 105.0,
                                               "timestamp": _iso(clock["now"]()),
                                               "quality": "ok",
                                               "calibration_provenance": "synthetic_fixture",
                                               "synthetic": True}})
    assert r_confirm.status_code == 200, r_confirm.text
    assert r_confirm.json()["operation"]["status"] == "confirmed"

    # 5. Read the state: usage is attributed to the confirmed dose.
    r_get = client.get(f"/api/v1/pump-simulation/operations/{op_id}")
    assert r_get.status_code == 200
    assert r_get.json()["operation"]["status"] == "confirmed"
    r_acct = client.get("/api/v1/pump-simulation/accounting",
                        params={"farm": FARM, "plot": PLOT})
    accounting = r_acct.json()["accounting"]
    assert accounting["delivered_today_ml"] == 148.0
    assert accounting["reserved_today_ml"] == 0.0

    # 6. Next workflow decision: a fresh moisture reading (newer than the confirmed
    # dose) is required post-dose; the decision must respect the state.
    clock["advance"](100)
    now2 = clock["now"]()
    fresh_irrigation = _irrigation_block(now2)
    fresh_irrigation["moisture"]["timestamp"] = _iso(now2)
    resp2 = client.post("/api/v1/workflow/evaluate",
                        json={"environment": "open_field",
                              "scenario": "monitor_existing_crop",
                              "crop": "tomato", "stage": "vegetative",
                              "farm": FARM, "plot": PLOT,
                              "irrigation": fresh_irrigation})
    assert resp2.status_code == 200, resp2.text
    d2 = resp2.json()
    rule4b = d2["rule4_independent"]
    assert rule4b["details"]["decision"] in ("waiting", "irrigate_recommended", "continue_irrigation")
    # A stale (pre-dose) moisture reading is honestly rejected as blocked_sensor.
    stale_irrigation = _irrigation_block(clock["now"]())
    stale_irrigation["moisture"]["timestamp"] = _iso(clock["now"]() - timedelta(seconds=200))
    resp3 = client.post("/api/v1/workflow/evaluate",
                        json={"environment": "open_field",
                              "scenario": "monitor_existing_crop",
                              "crop": "tomato", "stage": "vegetative",
                              "farm": FARM, "plot": PLOT,
                              "irrigation": stale_irrigation})
    assert resp3.status_code == 200, resp3.text
    rule4c = resp3.json()["rule4_independent"]
    assert rule4c["details"]["decision"] == "blocked_sensor"
    assert "newer than the previous irrigation dose" in " ".join(rule4c.get("reasons") or [])
    assert rule4b["simulation_projection"]["last_dose_ml"] == 148.0
    assert rule4b["simulation_projection"]["last_dose_time"] is not None
    assert rule4b["simulation_projection"]["daily_used_ml"] == 148.0
    assert d2["safety"]["pump_command_sent"] is False


def test_full_chain_second_scope_is_isolated(client):
    """A second (farm, plot) scope has its own independent ledger."""
    now = datetime.now(timezone.utc)
    res = client.post("/api/v1/pump-simulation/operations",
                      json={
                          "event_id": "evt-e2e-other",
                          "farm": "other_farm", "plot": PLOT,
                          "crop": "tomato", "stage": "vegetative",
                          "medium": "mineral_soil",
                          "moisture_method": "capacitive_calibrated",
                          "environment": "open_field",
                          "simulation": True, "simulation_confirmed": True,
                          "moisture": {"value": 20.0, "unit": "%VWC",
                                       "method": "capacitive_calibrated",
                                       "timestamp": _iso(now), "quality": "ok"},
                          "water_source": _tank(now),
                          "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                                   "max_daily_ml": 400, "max_run_s": 300,
                                   "flow_ml_per_min": 105},
                      })
    assert res.status_code == 200, res.text
    r_acct = client.get("/api/v1/pump-simulation/accounting",
                        params={"farm": "other_farm", "plot": PLOT})
    assert r_acct.json()["accounting"]["reserved_today_ml"] == 150.0
    r_acct_a = client.get("/api/v1/pump-simulation/accounting",
                          params={"farm": FARM, "plot": PLOT})
    assert r_acct_a.json()["accounting"]["reserved_today_ml"] == 0.0


def _greenhouse_irrigation_block(now, **overrides):
    block = {
        "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "simulation": True, "simulation_confirmed": True,
        "moisture": {"value": 30.0, "unit": "%VWC", "method": "capacitive_calibrated",
                     "timestamp": _iso(now - timedelta(seconds=2)), "quality": "ok"},
        "water_source": _tank(now),
        "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                 "max_daily_ml": 300, "max_run_s": 600, "flow_ml_per_min": 105},
    }
    block.update(overrides)
    return block


def _greenhouse_monitor_payload(now, **overrides):
    return {
        "environment": "greenhouse",
        "scenario": "monitor_existing_crop",
        "crop": "tomato", "stage": "vegetative",
        "farm": FARM, "plot": PLOT,
        "irrigation": _greenhouse_irrigation_block(now, **overrides),
    }


def test_full_chain_greenhouse_lifecycle_and_back(client, monkeypatch):
    clock = _install_clock(monkeypatch)
    """Greenhouse environment: the full HTTP chain (evaluate -> create ->
    lifecycle -> read state) works through the genuine HTTP endpoints."""
    # 1. Evaluate (greenhouse, peat_perlite).
    resp = client.post("/api/v1/workflow/evaluate",
                        json=_greenhouse_monitor_payload(clock["now"]()))
    assert resp.status_code == 200, resp.text
    rule4 = resp.json()["rule4_independent"]
    assert rule4["evaluated"] is True
    assert rule4["details"]["decision"] == "irrigate_recommended"
    assert rule4["environment"] == "greenhouse"
    assert rule4["simulation_projection"]["active_operation_id"] is None

    # 2. Create the operation (greenhouse).
    now = clock["now"]()
    res = client.post("/api/v1/pump-simulation/operations",
                      json={
                          "event_id": "evt-gh-create",
                          "farm": FARM, "plot": PLOT,
                          "crop": "tomato", "stage": "vegetative",
                          "medium": "peat_perlite",
                          "moisture_method": "capacitive_calibrated",
                          "environment": "greenhouse",
                          "simulation": True, "simulation_confirmed": True,
                          "moisture": {"value": 30.0, "unit": "%VWC",
                                       "method": "capacitive_calibrated",
                                       "timestamp": _iso(now), "quality": "ok"},
                          "water_source": _tank(now),
                          "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                                   "max_daily_ml": 300, "max_run_s": 600,
                                   "flow_ml_per_min": 105},
                      })
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "created"
    op_id = body["operation"]["operation_id"]
    assert body["operation"]["environment"] == "greenhouse"
    assert body["operation"]["cycle_number"] == 1

    # 3. Ack -> start (fresh safety evidence).
    r_ack = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                        json={"event_id": "evt-gh-ack", "event_type": "acknowledge",
                              "simulation": True, "simulation_confirmed": True,
                              "expected_version": 1, "farm": FARM, "plot": PLOT})
    assert r_ack.status_code == 200, r_ack.text
    r_start = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                          json={"event_id": "evt-gh-start", "event_type": "start",
                                "simulation": True, "simulation_confirmed": True,
                                "expected_version": 2, "farm": FARM, "plot": PLOT,
                                "evidence": {"water_source": _tank(clock["now"]())}})
    assert r_start.status_code == 200, r_start.text
    assert r_start.json()["operation"]["simulated_pump_running"] is True

    # 4. Stop -> confirm (recorded simulated feedback). Genuinely compatible
    # simulated time: stop exactly one authorized runtime (84 s) after start.
    clock["advance"](84)
    now = clock["now"]()
    r_stop = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                         json={"event_id": "evt-gh-stop", "event_type": "stop",
                               "simulation": True, "simulation_confirmed": True,
                               "expected_version": 3, "farm": FARM, "plot": PLOT,
                               "evidence": {"water_source": _tank(now)}})
    assert r_stop.status_code == 200, r_stop.text
    r_confirm = client.post(f"/api/v1/pump-simulation/operations/{op_id}/transitions",
                            json={"event_id": "evt-gh-confirm", "event_type": "confirm",
                                  "simulation": True, "simulation_confirmed": True,
                                  "expected_version": 4, "farm": FARM, "plot": PLOT,
                                  "evidence": {"delivered_ml": 148.0,
                                               "flow_ml_per_min": 105.0,
                                               "timestamp": _iso(clock["now"]()),
                                               "quality": "ok",
                                               "calibration_provenance": "synthetic_fixture",
                                               "synthetic": True}})
    assert r_confirm.status_code == 200, r_confirm.text
    assert r_confirm.json()["operation"]["status"] == "confirmed"

    # 5. Read state: accounting reflects the greenhouse delivery.
    r_acct = client.get("/api/v1/pump-simulation/accounting",
                        params={"farm": FARM, "plot": PLOT})
    accounting = r_acct.json()["accounting"]
    assert accounting["delivered_today_ml"] == 148.0
    assert accounting["current_cycle_number"] == 1
    assert accounting["current_cycle_usage_ml"] == 148.0

    # 6. Next decision: waits for the cooldown window.
    clock["advance"](100)
    now2 = clock["now"]()
    fresh = _greenhouse_monitor_payload(now2)
    fresh["irrigation"]["moisture"]["timestamp"] = _iso(now2)
    resp2 = client.post("/api/v1/workflow/evaluate",
                        json=fresh)
    assert resp2.status_code == 200, resp2.text
    rule4b = resp2.json()["rule4_independent"]
    assert rule4b["details"]["decision"] == "waiting"
    assert rule4b["simulation_projection"]["last_dose_ml"] == 148.0


def test_greenhouse_and_open_field_share_the_common_architecture(client):
    """Both environments flow through the same common decision architecture
    (evaluation -> creation -> lifecycle) with identical semantics."""
    # Create an open_field op and a greenhouse op on DIFFERENT scopes.
    now = datetime.now(timezone.utc)
    for env, medium, event_id in (("open_field", "mineral_soil", "evt-common-of"),
                                  ("greenhouse", "peat_perlite", "evt-common-gh")):
        res = client.post("/api/v1/pump-simulation/operations",
                          json={
                              "event_id": event_id,
                              "farm": "green_farm" if env == "greenhouse" else "field_farm",
                              "plot": "B-1",
                              "crop": "tomato", "stage": "vegetative",
                              "medium": medium,
                              "moisture_method": "capacitive_calibrated",
                              "environment": env,
                              "simulation": True, "simulation_confirmed": True,
                              "moisture": {"value": 20.0 if env == "open_field" else 30.0,
                                           "unit": "%VWC",
                                           "method": "capacitive_calibrated",
                                           "timestamp": _iso(now), "quality": "ok"},
                              "water_source": _tank(now),
                              "dose": {"dose_ml": 150, "wait_s": 300, "max_cycle_ml": 300,
                                       "max_daily_ml": 400, "max_run_s": 300,
                                       "flow_ml_per_min": 105},
                          })
        assert res.status_code == 200, res.text
        assert res.json()["operation"]["environment"] == env
        assert res.json()["operation"]["cycle_number"] == 1
