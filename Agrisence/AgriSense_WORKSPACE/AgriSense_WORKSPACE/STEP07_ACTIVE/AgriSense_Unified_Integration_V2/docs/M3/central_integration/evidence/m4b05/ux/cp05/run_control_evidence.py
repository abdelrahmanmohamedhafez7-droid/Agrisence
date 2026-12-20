"""UX-CP05-C live evidence: the real backend, driven in the BFF's own call order.

Run with the project interpreter from the backend root:

    PYTHONPATH=. python docs/M3/central_integration/evidence/m4b05/ux/cp05/run_control_evidence.py

It binds a private G01 allocation and a disposable application store (the same helpers the
qualification suites use), so no owner database is touched. Every value written to the
results file is a real response from api.app.
"""
from __future__ import annotations

import json
import pathlib
from datetime import datetime, timezone

import api.app as api_module
from tests.g01_test_support import authenticated_client, isolated_app_state

HERE = pathlib.Path(__file__).resolve().parent
FARM, PLOT = "farm-a", "plot-1"
results: dict[str, object] = {"generated_at_utc": datetime.now(timezone.utc).isoformat(),
                              "farm": FARM, "plot": PLOT, "steps": {}}


def record(name, response, pick=None):
    body = response.json() if response.content else None
    entry = {"status_code": response.status_code}
    if isinstance(body, dict) and response.status_code != 200:
        entry["body"] = body       # a refusal keeps the farm's own sentence
    elif isinstance(body, dict) and pick:
        entry["body"] = {key: body.get(key) for key in pick}
    else:
        entry["body"] = body
    results["steps"][name] = entry
    return body


with isolated_app_state():
    client = authenticated_client(api_module.app)

    profiles = record("profiles", client.get("/api/v1/irrigation/simulation-profiles"),
                      pick=["mode", "verified", "production_actuation_enabled", "profiles"])
    profile = next(row for row in profiles["profiles"] if row["media"] == "mineral_soil")
    method, medium = profile["method"], profile["media"]

    # The plot is described through the farm's own onboarding routes first: an
    # undescribed farm has no environment/crop, and the pages must not invent one.
    record("describe_farm", client.put(f"/api/v1/g01/farms/{FARM}",
           json={"label": "North field", "timezone_name": "Africa/Cairo"}),
           pick=["farm", "label", "timezone", "revision", "described"])
    record("describe_plot", client.put(f"/api/v1/g01/farms/{FARM}/plots/{PLOT}",
           json={"label": "House 1", "environment": "greenhouse",
                 "characteristics": {"ventilation_type": "ridge"}}),
           pick=["farm", "plot", "environment", "revision"])
    # A crop session needs an authoritative membership on the plot. The owner enrolls the
    # plot's operator through the farm's own enrolment route (the CP05-A surface), which is
    # what makes farm-a/plot-1 an authoritative resource in this fresh allocation.
    record("enrol_plot_operator", client.post("/api/v1/g01/users", json={
        "username": "plot-operator", "password": "cp05c-evidence-operator",
        "role": "OPERATOR", "farm": FARM, "plot": PLOT}), pick=["user_id", "role", "farm", "plot"])
    record("team", client.get("/api/v1/g01/users", params={"farm": FARM, "plot": PLOT}),
           pick=["count", "scope"])
    record("start_crop", client.post("/api/v1/g01/crops/sessions",
           json={"farm": FARM, "plot": PLOT, "crop": "tomato"}),
           pick=["crop_session_id", "farm", "plot", "crop", "status"])

    farms = client.get("/api/v1/g01/farms").json()
    plot = next(p for f in farms["farms"] if f["farm"] == FARM
                for p in f.get("plots", []) if p["plot"] == PLOT)
    sessions = client.get("/api/v1/g01/crops/sessions").json()["crop_sessions"]
    crop = next(row["crop"] for row in sessions
                if row["farm"] == FARM and row["plot"] == PLOT and row["status"] == "ACTIVE")

    profile_body = client.get(f"/api/v1/profiles/crops/{crop}").json()
    crop_env = profile_body["environments"][plot["environment"]]
    record("crop_profile", client.get(f"/api/v1/profiles/crops/{crop}"), pick=["metadata"])
    results["plot_record"] = {"environment": plot["environment"], "crop": crop,
                              "allowed_media": crop_env["allowed_media"],
                              "moisture": crop_env["measurements"]["soil_moisture"]["methods"]}

    now = datetime.now(timezone.utc)
    moisture = profile["start"] - 5
    stamp = now.isoformat()
    irrigation = {
        "medium": medium, "moisture_method": method,
        "simulation": True, "simulation_confirmed": True,
        "moisture": {"value": moisture, "unit": "%VWC", "method": method,
                     "timestamp": stamp, "quality": "ok"},
        "water_source": {"type": "tank", "tank": {"level_pct": {
            "value": 80.0, "unit": "%", "timestamp": stamp, "quality": "ok"}}},
        "dose": {"dose_ml": 150, "wait_s": 300, "max_daily_ml": 400, "max_cycle_ml": 300,
                 "max_run_s": 300, "flow_ml_per_min": 105},
    }

    advice = record("rule4", client.post("/api/v1/workflow/evaluate", json={
        "environment": plot["environment"], "scenario": "monitor_existing_crop",
        "crop": crop, "stage": "vegetative", "farm": FARM, "plot": PLOT,
        "irrigation": irrigation,
    }), pick=["status", "executed_components", "skipped_components", "safety",
              "rule4_independent"])

    created = record("pump_create", client.post("/api/v1/pump-simulation/operations", json={
        "event_id": "cp05c-evidence-create", "farm": FARM, "plot": PLOT, "crop": crop,
        "stage": "vegetative", "environment": plot["environment"],
        "medium": medium, "moisture_method": method,
        "simulation": True, "simulation_confirmed": True,
        "moisture": irrigation["moisture"], "water_source": irrigation["water_source"],
        "dose": irrigation["dose"],
    }), pick=["status", "simulated", "physical_pump_command", "actuation_enabled"])
    operation = (client.get(f"/api/v1/pump-simulation/operations/{created['operation']['operation_id']}",
                            params={"farm": FARM, "plot": PLOT}).json())["operation"]
    op_id = operation["operation_id"]

    ack = record("pump_acknowledge", client.post(
        f"/api/v1/pump-simulation/operations/{op_id}/transitions",
        json={"event_id": "cp05c-evidence-ack", "event_type": "acknowledge",
              "expected_version": operation["version"], "farm": FARM, "plot": PLOT,
              "simulation": True, "simulation_confirmed": True}),
        pick=["status", "simulated", "physical_pump_command"])
    record("pump_start", client.post(
        f"/api/v1/pump-simulation/operations/{op_id}/transitions",
        json={"event_id": "cp05c-evidence-start", "event_type": "start",
              "expected_version": ack["operation"]["version"], "farm": FARM, "plot": PLOT,
              "simulation": True, "simulation_confirmed": True,
              "evidence": {"water_source": irrigation["water_source"]}}),
        pick=["status", "simulated", "physical_pump_command"])
    record("pump_stop", client.post(
        f"/api/v1/pump-simulation/operations/{op_id}/transitions",
        json={"event_id": "cp05c-evidence-stop", "event_type": "stop",
              "expected_version": 3, "farm": FARM, "plot": PLOT,
              "simulation": True, "simulation_confirmed": True,
              "evidence": {"water_source": irrigation["water_source"]}}),
        pick=["status", "simulated", "physical_pump_command"])
    record("pump_confirm", client.post(
        f"/api/v1/pump-simulation/operations/{op_id}/transitions",
        json={"event_id": "cp05c-evidence-confirm", "event_type": "confirm",
              "expected_version": 4, "farm": FARM, "plot": PLOT,
              "simulation": True, "simulation_confirmed": True,
              "evidence": {"delivered_ml": 148.0, "flow_ml_per_min": 105.0, "quality": "ok",
                            "timestamp": stamp,
                            "calibration_provenance": "synthetic_fixture", "synthetic": True}}),
        pick=["status", "simulated", "physical_pump_command"])
    record("accounting", client.get("/api/v1/pump-simulation/accounting",
                                    params={"farm": FARM, "plot": PLOT}),
           pick=["accounting", "simulated", "physical_pump_command", "actuation_enabled"])
    record("history", client.get("/api/v1/pump-simulation/operations",
                                 params={"farm": FARM, "plot": PLOT}),
           pick=["count", "simulated", "physical_pump_command"])

    # Ventilation: window A only, in the order the page drives it.
    readings = lambda value, unit: {"value": value, "unit": unit, "timestamp": stamp,
                                    "quality": "ok", "source": "notebook_simulation"}
    weather = {"provenance": "notebook_simulation", "hazard_state": "clear", "quality": "ok",
               "timestamp": stamp, "scope": {"farm": FARM, "plot": PLOT},
               "wind_speed_m_s": 2.0, "rain_mm": 0.0}
    record("vent_initialize_a", client.post("/api/v1/vent-simulation/initialize", json={
        "event_id": "cp05c-evidence-init-a", "farm": FARM, "plot": PLOT, "window": "a",
        "state": "closed", "quality": "ok",
        "initialization_evidence": {"provenance": "notebook_simulation", "synthetic": True},
        "simulation": True, "simulation_confirmed": True}),
        pick=["status", "state", "simulated", "physical_vent_command"])
    evaluation = record("vent_evaluate_a", client.post("/api/v1/vent-simulation/evaluate", json={
        "farm": FARM, "plot": PLOT, "window": "a", "crop": crop, "stage": "vegetative",
        "environment": plot["environment"],
        "air_t": readings(30.5, "°C"), "air_rh": readings(70.0, "%RH"),
        "outside_t": readings(25.0, "°C"), "outside_rh": readings(55.0, "%RH"),
        "weather_safety": weather}),
        pick=["status", "decision", "fault_assessment", "simulated", "physical_vent_command"])
    record("vent_state_b", client.get("/api/v1/vent-simulation/state",
                                      params={"farm": FARM, "plot": PLOT, "window": "b"}),
           pick=["state", "simulated", "physical_vent_command"])

results["checks"] = {
    "rule4_evaluated": results["steps"]["rule4"]["body"]["rule4_independent"]["evaluated"],
    "rule4_decision": results["steps"]["rule4"]["body"]["rule4_independent"]["details"]["decision"],
    "rule4_pump_command_sent": results["steps"]["rule4"]["body"]["rule4_independent"]["pump_command_sent"],
    "rule4_profile": results["steps"]["rule4"]["body"]["rule4_independent"]["details"]["simulation_threshold_profile_id"],
    "pump_created": results["steps"]["pump_create"]["body"]["status"],
    "pump_confirm_status": results["steps"]["pump_confirm"]["status_code"],
    # On the software-only lane a declared delivery is booked as *uncertain* water: the farm
    # will not call it delivered without a trusted measurement, and the page shows both.
    "delivered_today_ml": results["steps"]["accounting"]["body"]["accounting"]["delivered_today_ml"],
    "uncertain_today_ml": results["steps"]["accounting"]["body"]["accounting"]["uncertain_today_ml"],
    "daily_used_ml": results["steps"]["accounting"]["body"]["accounting"]["daily_used_ml"],
    "physical_pump_command": results["steps"]["accounting"]["body"]["physical_pump_command"],
    "vent_rule3_status": results["steps"]["vent_evaluate_a"]["body"]["decision"]["rule3_status"],
    "vent_advisory": results["steps"]["vent_evaluate_a"]["body"]["decision"]["advisory_recommendation"],
    "window_b_state": results["steps"]["vent_state_b"]["body"]["state"]["state"],
    "window_b_position_trusted": results["steps"]["vent_state_b"]["body"]["state"]["position_trusted"],
}
(HERE / "control-evidence.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
print(json.dumps(results["checks"], indent=1))
