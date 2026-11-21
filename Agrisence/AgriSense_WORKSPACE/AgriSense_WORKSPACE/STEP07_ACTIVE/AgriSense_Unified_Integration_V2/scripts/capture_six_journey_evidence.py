#!/usr/bin/env python3
"""Capture six-journey request/response evidence for Gate05.

Fully offline: TestClient + in-memory temp SQLite store. Every journey is
labelled as offline/fixture/TestClient evidence, NEVER live HTTP and NEVER
real-model inference. Nothing here talks to the network.

Usage: <python> scripts/capture_six_journey_evidence.py [out_path]
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import api.app as api_module
from api.app import app
from services.persistence import GreenhouseStore
from fastapi.testclient import TestClient

NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()
FARM = "al_zahra"
PLOT = "A-7"


def _soil(moisture=45):
    return {
        "timestamp": FRESH,
        "measurements": {"ph": 6.2, "ec": 1200, "soil_moisture": moisture,
                         "soil_temperature": 23.5},
        "npk_mode": "device_reported_unverified",
        "source": "simulation",
    }


def _weather():
    return {"air_temperature_c": 25.0, "timestamp": FRESH, "unit": "°C"}


def _greenhouse_obs():
    return {"stage": "vegetative", "period": "day", "air_temperature": 28.0,
            "air_humidity": 72.0, "co2_ppm": 750, "dli_mol": 18.0}


def _irrigation_block(farm=FARM, plot=PLOT, **over):
    block = {
        "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "farm": farm,
        "plot": plot,
        "moisture": {"value": 33.0, "unit": "%VWC", "timestamp": FRESH,
                     "method": "capacitive_calibrated"},
        "water_level": {"value": 80.0, "unit": "%", "timestamp": FRESH},
        "dose": {"dose_ml": 150, "wait_s": 10, "max_cycle_ml": 500,
                 "max_daily_ml": 500, "max_run_s": 600, "flow_ml_per_min": 20},
    }
    block.update(over)
    return block


def _req(environment, scenario, crop=None, with_irrigation=False, weather=None):
    req = {
        "environment": environment,
        "scenario": scenario,
        "crop": crop,
        "soil": _soil(),
        "soil_type": "sandy",
        "growing_medium": "mineral_soil",
        "weather": weather if weather is not None else _weather(),
    }
    if environment == "greenhouse":
        req["greenhouse_observations"] = _greenhouse_obs()
    if with_irrigation:
        req["irrigation"] = _irrigation_block()
    return req


def _journey_client(tmp, index):
    """Fresh store + fresh TestClient per journey: no shared state."""
    api_module.store = GreenhouseStore(tmp / f"journey-{index}.sqlite3")
    return TestClient(app)


def _capture_scenarios():
    # The confirmed-dose path is a genuinely trusted adapter: configure the
    # shared token for this offline capture and present it on trusted posts.
    import os
    os.environ.setdefault("AGRISENCE_TRUSTED_ADAPTER_TOKEN", "offline-capture-token")
    trusted_headers = {"x-agrisence-trusted-adapter-token": os.environ["AGRISENCE_TRUSTED_ADAPTER_TOKEN"]}
    tmp = Path(tempfile.mkdtemp(prefix="journey_capture_"))
    journeys = []
    counter = {"i": 0}

    def _fresh_client():
        counter["i"] += 1
        return _journey_client(tmp, counter["i"])

    def post(client, path, payload):
        headers = trusted_headers if path == "/api/v1/irrigation/confirmed-dose" else None
        res = client.post(path, json=payload, headers=headers)
        return res.status_code, res.json()

    # --- Journey 1: Open field — plant selected crop ---
    client = _fresh_client()
    req = _req("open_field", "plant_selected_crop", crop="tomato")
    code, body = post(client, "/api/v1/workflow/evaluate", req)
    journeys.append({"id": "open_field.plant_selected_crop", "environment": "open_field",
                     "scenario": "plant_selected_crop", "name": "Open Field — plant selected crop",
                     "capture_mode": "offline_testclient_fixture", "request": req,
                     "status_code": code, "response": body})

    # --- Journey 2: Open field — recommend crop ---
    client = _fresh_client()
    req = _req("open_field", "recommend_crop")
    code, body = post(client, "/api/v1/workflow/evaluate", req)
    journeys.append({"id": "open_field.recommend_crop", "environment": "open_field",
                     "scenario": "recommend_crop", "name": "Open Field — recommend crop",
                     "capture_mode": "offline_testclient_fixture", "request": req,
                     "status_code": code, "response": body})

    # --- Journey 3: Open field — monitor existing crop ---
    # Step A: trusted layer confirms a delivery for the exact scope.
    client = _fresh_client()
    dose_req = {
        "farm": FARM, "plot": PLOT,
        "crop": "tomato", "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "event_id": "journey3-open-field-evt",
        "timestamp": (NOW - timedelta(seconds=20)).isoformat(),
        "delivered_ml": 380.0, "moisture_vwc_pct": 32.0,
    }
    dose_code, dose_body = post(client, "/api/v1/irrigation/confirmed-dose", dose_req)
    # Step B: read the persisted state back for the exact farm/plot scope.
    state_code, state_body = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "farm": FARM, "plot": PLOT,
        "local_datetime": NOW.isoformat(),
    }).status_code, None
    state_res = client.get("/api/v1/irrigation/state", params={
        "crop": "tomato", "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "farm": FARM, "plot": PLOT,
        "local_datetime": NOW.isoformat(),
    })
    state_code, state_body = state_res.status_code, state_res.json()
    # Step C: open-field monitor journey (no irrigation block — independent
    # irrigation evaluation is a greenhouse-only path in this workflow).
    req = _req("open_field", "monitor_existing_crop", crop="tomato",
               weather=_weather())
    code, body = post(client, "/api/v1/workflow/evaluate", req)
    journeys.append({
        "id": "open_field.monitor_existing_crop",
        "environment": "open_field", "scenario": "monitor_existing_crop",
        "name": "Open Field — monitor existing crop",
        "capture_mode": "offline_testclient_fixture",
        "independent_irrigation_note": "Open-field monitoring in this workflow has no independent irrigation evaluation path (independent irrigation is greenhouse-only); the confirmed dose and persisted state above demonstrate the farm/plot-scoped store end-to-end instead.",
        "integration_step_a": {"description": "confirmed-dose registration (trusted layer)",
                                "request": dose_req, "status_code": dose_code,
                                "response": dose_body},
        "integration_step_b": {"description": "persisted-state read-back for the exact farm/plot scope",
                                "request": {"method": "GET",
                                             "path": "/api/v1/irrigation/state",
                                             "params": {"crop": "tomato",
                                                         "medium": "peat_perlite",
                                                         "moisture_method": "capacitive_calibrated",
                                                         "farm": FARM, "plot": PLOT,
                                                         "local_datetime": NOW.isoformat()}},
                                "status_code": state_code,
                                "response": state_body},
        "request": req, "status_code": code, "response": body})

    # --- Journey 4: Greenhouse — plant selected crop ---
    client = _fresh_client()
    req = _req("greenhouse", "plant_selected_crop", crop="cucumber")
    code, body = post(client, "/api/v1/workflow/evaluate", req)
    journeys.append({"id": "greenhouse.plant_selected_crop", "environment": "greenhouse",
                     "scenario": "plant_selected_crop", "name": "Greenhouse — plant selected crop",
                     "capture_mode": "offline_testclient_fixture", "request": req,
                     "status_code": code, "response": body})

    # --- Journey 5: Greenhouse — recommend crop ---
    client = _fresh_client()
    req = _req("greenhouse", "recommend_crop")
    code, body = post(client, "/api/v1/workflow/evaluate", req)
    journeys.append({"id": "greenhouse.recommend_crop", "environment": "greenhouse",
                     "scenario": "recommend_crop", "name": "Greenhouse — recommend crop",
                     "capture_mode": "offline_testclient_fixture", "request": req,
                     "status_code": code, "response": body})

    # --- Journey 6: Greenhouse — monitor existing crop ---
    # Step A: trusted layer confirms a delivery for the exact scope.
    client = _fresh_client()
    dose_req = {
        "farm": FARM, "plot": PLOT,
        "crop": "tomato", "medium": "peat_perlite",
        "moisture_method": "capacitive_calibrated",
        "event_id": "journey6-greenhouse-evt",
        "timestamp": (NOW - timedelta(seconds=20)).isoformat(),
        "delivered_ml": 420.0, "moisture_vwc_pct": 31.0,
    }
    dose_code, dose_body = post(client, "/api/v1/irrigation/confirmed-dose", dose_req)
    # Step B: full greenhouse monitor journey with independent Rule 4 + simulation.
    block = _irrigation_block(
        simulation=True, simulation_confirmed=True,
        moisture={"value": 33.0, "unit": "%VWC",
                  "timestamp": (NOW - timedelta(seconds=5)).isoformat(),
                  "method": "capacitive_calibrated"})
    req = _req("greenhouse", "monitor_existing_crop", crop="tomato")
    req["irrigation"] = block
    code, body = post(client, "/api/v1/workflow/evaluate", req)
    journeys.append({
        "id": "greenhouse.monitor_existing_crop",
        "environment": "greenhouse", "scenario": "monitor_existing_crop",
        "name": "Greenhouse — monitor existing crop",
        "capture_mode": "offline_testclient_fixture",
        "integration_step_a": {"description": "confirmed-dose registration (trusted layer)",
                                "request": dose_req, "status_code": dose_code,
                                "response": dose_body},
        "request": req, "status_code": code, "response": body})

    return {
        "generated_at_utc": NOW.isoformat(),
        "capture_mode": "offline_testclient_fixture",
        "capture_mode_note": "All captures are offline, synthetic, fixture-backed TestClient responses. They are NOT live HTTP calls and NOT real-model inference. Transport semantics and response contracts are verified; model/provider behaviour is NOT verified.",
        "journeys": journeys,
    }


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("journey_captures.json")
    payload = _capture_scenarios()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {out} ({len(payload['journeys'])} journeys)")
    for j in payload["journeys"]:
        print(f"  {j['name']}: status {j['status_code']}")


if __name__ == "__main__":
    main()
