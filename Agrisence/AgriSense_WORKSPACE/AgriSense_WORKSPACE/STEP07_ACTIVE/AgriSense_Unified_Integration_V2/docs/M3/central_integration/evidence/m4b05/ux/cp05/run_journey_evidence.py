"""UX-CP05-D live evidence: the six canonical journeys against the real backend.

    PYTHONPATH=. python docs/M3/central_integration/evidence/m4b05/ux/cp05/run_journey_evidence.py

Each journey is declared exactly as the notebook declares it (the same bodies the browser
builds), against a private G01 allocation and a disposable store. The projection recorded here
is the same shape `/api/bff/journeys` hands the page, so what this file proves is what a grower
would see. Two labelled variants then supply the optional irrigation block and a climate cycle
so the Rule 4 and ventilation branches are exercised with real values too.
"""
from __future__ import annotations

import json
import pathlib
from datetime import datetime, timezone

import api.app as api_module
from tests.g01_test_support import authenticated_client, isolated_app_state

HERE = pathlib.Path(__file__).resolve().parent
FARM, PLOT = "farm-a", "plot-1"

GH = {"ventilation_type": "ridge", "ventilation_capacity_m3_h": 12000, "window_area_sqm": 40,
      "heat_load_kw": 18, "wind_shield_installed": True, "roof_coverage_percent": 90,
      "roof_insulation_installed": False, "ventilation_controls_present": True}
SOIL = {"ph": 6.5, "nitrogen": 45, "phosphorus": 30, "potassium": 180, "organic_matter": 2.5}

results: dict[str, object] = {"generated_at_utc": datetime.now(timezone.utc).isoformat(),
                              "farm": FARM, "plot": PLOT, "journeys": {}, "variants": {}}


def text(value):
    return value if isinstance(value, str) and value.strip() else None


def strings(value, limit=12):
    return [entry for entry in value if isinstance(entry, str)][:limit] if isinstance(value, list) else []


def project(body: dict) -> dict:
    """The same projection `journeyAnswer` builds in the bridge, kept in step by hand."""
    rules = []
    pre = (body.get("pre_planting") or {}).get("results") or {}
    for key in ("rule1", "rule2"):
        entry = pre.get(key)
        if isinstance(entry, dict):
            rules.append({"rule": text(entry.get("rule")) or key,
                          "status": text(entry.get("status")) or "",
                          "missing": strings(entry.get("missing")),
                          "reasons": strings(entry.get("limitations"))})
    rule4 = body.get("rule4_independent")
    if isinstance(rule4, dict):
        details = rule4.get("details") if isinstance(rule4.get("details"), dict) else {}
        rules.append({"rule": "rule4_irrigation",
                      "status": text(details.get("decision")) or text(rule4.get("status")) or "",
                      "missing": strings(details.get("missing") or rule4.get("missing")),
                      "reasons": strings(details.get("reasons") or rule4.get("reasons"))})
    ventilation = body.get("ventilation")
    if isinstance(ventilation, dict):
        decision = ventilation.get("decision") if isinstance(ventilation.get("decision"), dict) else {}
        rules.append({"rule": "rule3_ventilation",
                      "status": text(decision.get("rule3_status")) or text(decision.get("status"))
                                or text(ventilation.get("status")) or "",
                      "missing": strings(decision.get("missing")),
                      "reasons": strings(decision.get("reasons"))})
    models = []
    for source, key in (("disease_model", "disease_monitoring"),
                        ("soil_sensor", "soil_monitoring"),
                        ("climate_model", "environment_monitoring"),
                        ("nutrition", "nutrition_assessment"),
                        ("soil_texture", "soil_texture"),
                        ("supplementary_observations", "supplementary_observations")):
        block = body.get(key)
        if isinstance(block, dict):
            models.append({"source": source, "status": text(block.get("status")) or ""})
    limits = [entry for entry in (
        body.get("recommendation_limit"),
        (body.get("recommendation_contract") or {}).get("note"),
        (body.get("pre_planting") or {}).get("context", {}).get("observation_policy"),
        (body.get("weather_advisory") or {}).get("reason"),
        (body.get("ventilation") or {}).get("reason") if isinstance(body.get("ventilation"), dict) else None,
    ) if isinstance(entry, str) and entry.strip()]
    return {
        "status": text(body.get("status")),
        "environment": text(body.get("environment")),
        "scenario": text(body.get("scenario")),
        "executed": strings(body.get("executed_components")),
        "skipped": strings(body.get("skipped_components")),
        "rules": rules,
        "models": models,
        "limits": limits,
        "recommendations": [
            {"crop": entry.get("crop"), "score": entry.get("score")}
            for entry in (body.get("actual_crop_recommendations") or [])
            if isinstance(entry, dict)][:5],
        "irrigation": None if not isinstance(rule4, dict) else {
            "evaluated": rule4.get("evaluated"),
            "decision": text((rule4.get("details") or {}).get("decision")),
            "missing": strings((rule4.get("details") or {}).get("missing")),
            "pump_command_sent": rule4.get("pump_command_sent"),
            "dose_ml": (rule4.get("details") or {}).get("dose_ml"),
            "estimated_run_s": (rule4.get("details") or {}).get("estimated_run_s"),
            "thresholds_pct_vwc": (rule4.get("details") or {}).get("thresholds_pct_vwc"),
            "threshold_status": text((rule4.get("details") or {}).get("threshold_status")),
            "profile_id": text((rule4.get("details") or {}).get("simulation_threshold_profile_id")),
            "requires_interlocks": (rule4.get("details") or {}).get(
                "requires_external_safety_interlocks"),
        },
        "ventilation": None if not isinstance(ventilation, dict) else {
            "status": text(ventilation.get("status")),
            "rule3_status": text((ventilation.get("decision") or {}).get("rule3_status")),
            "windows": sorted((ventilation.get("windows") or {}).keys()),
            "physical_vent_command": ventilation.get("physical_vent_command"),
            "simulated": ventilation.get("simulation_only"),
        },
        "safety": body.get("safety"),
    }


JOURNEYS = {
    "open_field:plant_selected_crop": {
        "environment": "open_field", "scenario": "plant_selected_crop", "crop": "tomato",
        "stage": "vegetative", "soil": SOIL, "farm": FARM, "plot": PLOT},
    "open_field:recommend_crop": {
        "environment": "open_field", "scenario": "recommend_crop", "stage": "vegetative",
        "soil": SOIL, "farm": FARM, "plot": PLOT},
    "open_field:monitor_existing_crop": {
        "environment": "open_field", "scenario": "monitor_existing_crop", "crop": "tomato",
        "stage": "vegetative", "farm": FARM, "plot": PLOT},
    "greenhouse:plant_selected_crop": {
        "environment": "greenhouse", "scenario": "plant_selected_crop", "crop": "tomato",
        "stage": "vegetative", "soil": SOIL, "farm": FARM, "plot": PLOT,
        "greenhouse_capability": GH},
    "greenhouse:recommend_crop": {
        "environment": "greenhouse", "scenario": "recommend_crop", "stage": "vegetative",
        "soil": SOIL, "farm": FARM, "plot": PLOT, "greenhouse_capability": GH},
    "greenhouse:monitor_existing_crop": {
        "environment": "greenhouse", "scenario": "monitor_existing_crop", "crop": "tomato",
        "stage": "vegetative", "farm": FARM, "plot": PLOT, "greenhouse_capability": GH,
        "greenhouse_observations": {"air_temperature_c": 31.5,
                                    "relative_humidity_pct": 68.0, "stage": "vegetative"}},
}

with isolated_app_state():
    client = authenticated_client(api_module.app)
    client.put(f"/api/v1/g01/farms/{FARM}",
               json={"label": "North field", "timezone_name": "Africa/Cairo"})
    client.put(f"/api/v1/g01/farms/{FARM}/plots/{PLOT}",
               json={"label": "House 1", "environment": "greenhouse", "characteristics": GH})
    client.post("/api/v1/g01/users", json={"username": "plot-operator",
                                          "password": "cp05d-evidence-operator-2026",
                                          "role": "OPERATOR", "farm": FARM, "plot": PLOT})

    for key, body in JOURNEYS.items():
        response = client.post("/api/v1/workflow/evaluate", json=body)
        payload = response.json() if response.content else {}
        results["journeys"][key] = {"status_code": response.status_code,
                                    "body": payload, "projection": project(payload)
                                    if response.status_code == 200 else None}

    # Variant 1: the greenhouse monitoring journey with the optional irrigation block, so Rule 4
    # is a real evaluation rather than "not requested".
    stamp = datetime.now(timezone.utc).isoformat()
    irrigation_variant = dict(JOURNEYS["greenhouse:monitor_existing_crop"])
    irrigation_variant["irrigation"] = {
        "medium": "mineral_soil", "moisture_method": "capacitive_calibrated",
        "simulation": True, "simulation_confirmed": True,
        "moisture": {"value": 25.0, "unit": "%VWC", "method": "capacitive_calibrated",
                     "timestamp": stamp, "quality": "ok"},
        "water_source": {"type": "tank",
                         "tank": {"level_pct": {"value": 80.0, "unit": "%",
                                                "timestamp": stamp, "quality": "ok"}}},
        "dose": {"dose_ml": 150, "wait_s": 300, "max_daily_ml": 400, "max_cycle_ml": 300,
                 "max_run_s": 300, "flow_ml_per_min": 105},
    }
    variant = client.post("/api/v1/workflow/evaluate", json=irrigation_variant)
    payload = variant.json() if variant.content else {}
    results["variants"]["greenhouse_monitoring_with_irrigation"] = {
        "status_code": variant.status_code, "body": payload,
        "projection": project(payload) if variant.status_code == 200 else None}

    # Variant 2: the same journey asking for the climate cycle. With no cadenced readings in
    # the buffer, the farm says it is waiting — and the page must show that, not a prediction.
    climate_variant = dict(JOURNEYS["greenhouse:monitor_existing_crop"])
    climate_variant["run_climate_cycle"] = True
    variant = client.post("/api/v1/workflow/evaluate", json=climate_variant)
    payload = variant.json() if variant.content else {}
    results["variants"]["greenhouse_monitoring_with_climate_cycle"] = {
        "status_code": variant.status_code, "body": payload,
        "projection": project(payload) if variant.status_code == 200 else None,
        "climate_status": (payload.get("environment_monitoring") or {}).get("status")}

# What the six journeys are allowed to claim, checked rather than asserted in prose.
checks = {}
for key, entry in results["journeys"].items():
    projection = entry["projection"] or {}
    safety = projection.get("safety") or {}
    irrigation = projection.get("irrigation") or {}
    ventilation = projection.get("ventilation") or {}
    checks[key] = {
        "answered": entry["status_code"] == 200,
        "status": projection.get("status"),
        "rules_reported": [rule["rule"] for rule in projection.get("rules", [])],
        "models_reported": [model["source"] for model in projection.get("models", [])],
        "limits_reported": len(projection.get("limits", [])),
        "actuator_execution_performed": safety.get("actuator_execution_performed"),
        "pump_command_sent": safety.get("pump_command_sent"),
        "rule4_decision": irrigation.get("decision"),
        "rule3_status": ventilation.get("rule3_status"),
        "physical_vent_command": ventilation.get("physical_vent_command"),
    }
results["checks"] = checks

status_words = sorted({
    rule["status"] for entry in results["journeys"].values()
    for rule in ((entry["projection"] or {}).get("rules") or []) if rule["status"]
} | {
    model["status"] for entry in results["journeys"].values()
    for model in ((entry["projection"] or {}).get("models") or []) if model["status"]
} | {
    (entry["projection"] or {}).get("status") for entry in results["journeys"].values()
    if (entry["projection"] or {}).get("status")
} | {
    (entry["projection"] or {}).get("rule3_status") for entry in results["journeys"].values()
    if False
})
results["status_words"] = status_words

(HERE / "journey-evidence.json").write_text(json.dumps(results, indent=2) + "\n",
                                            encoding="utf-8")
print(json.dumps({"checks": checks, "status_words": status_words}, indent=1))
