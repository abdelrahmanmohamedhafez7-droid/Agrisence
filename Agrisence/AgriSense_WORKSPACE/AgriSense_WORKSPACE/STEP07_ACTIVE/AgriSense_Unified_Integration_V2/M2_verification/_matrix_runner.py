"""Task 2E coverage-matrix runner (fresh evidence vs current profiles/bands).

Re-computed after the P1-A band corrections so the saved artifact reflects the
current source-matched bands. Uses nominal fresh evidence only; not a verified
management set. Not committed as part of the snapshot -- kept for re-generation.
"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

from services.preplanting_service import evaluate_preplanting

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PATH = ROOT / "config" / "profiles_dynamic_draft.json"
now = datetime.now(timezone.utc).isoformat()

PROFILE = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))


def _fresh_weather(temp_c):
    return {
        "status": "fresh",
        "air_temperature_c": temp_c,
        "unit_verified": True,
        "unit_source": "explicit_key_celsius",
        "source": "request_payload",
        "provider": "request_payload",
        "fetched_at": now,
        "provenance": {"source": "request_payload", "provider": "request_payload", "fetched_at": now},
    }


def _criteria_summary(crop_result):
    out = {}
    for name, crit in (crop_result.get("criteria") or {}).items():
        out[name] = {
            "status": crit.get("status"),
            "score": crit.get("criterion_score"),
            "basis": crit.get("score_basis"),
            "critical": crit.get("critical"),
        }
    return out


def _open_field_payload(crop_id, profile):
    env = profile["environments"]["open_field"]
    ph_min = env["measurements"]["ph"]["min"]
    ph_max = env["measurements"]["ph"]["max"]
    temp_band = env["weather"]["temperature_c"]["optimal"]
    optimal = temp_band  # [lo, hi]
    weather_temp = round((optimal[0] + optimal[1]) / 2, 2)
    day_temp_band = 19.0  # fixed fresh soil temp; within every open-field soil_temperature band
    mid_ph = round((ph_min + ph_max) / 2, 2)
    payload = {
        "environment": "open_field",
        "soil": {
            "profile_id": crop_id,
            "environment": "open_field",
            "media": "mineral_soil",
            "timestamp": now,
            "measurements": {
                "soil_moisture": 42.0,
                "ec": 1200.0,  # 1.2 mS/cm, within every declared threshold
                "ph": mid_ph,
                "soil_temperature": day_temp_band,
            },
        },
        "weather": _fresh_weather(weather_temp),
        "measurement_methods": {
            "soil_moisture": "capacitance_calibrated",
            "ec": "saturated_paste",
            "ph": "soil_water_1:2",
            "soil_temperature": "device_temp",
        },
        "target_crop": crop_id,
    }
    return payload, {"weather_temp": weather_temp, "ph": mid_ph}


def _greenhouse_payload(crop_id, profile):
    env = profile["environments"]["greenhouse"]
    req = env.get("environmental_requirements", {})
    stages = req.get("air", {})
    veg = stages.get("vegetative", {})
    day = veg.get("day", {})
    night = veg.get("night", {})
    day_t = day.get("t", [20, 28])
    day_rh = day.get("rh", [50, 75])
    co2 = req.get("co2_ppm", {})
    dli = req.get("dli_mol", {})
    air_t = round((day_t[0] + day_t[1]) / 2, 2)
    air_rh = round((day_rh[0] + day_rh[1]) / 2, 2)
    co2_val = round((co2["min"] + co2["max"]) / 2, 2)
    dli_val = round((dli["min"] + dli["max"]) / 2, 2)
    payload = {
        "environment": "greenhouse",
        "soil": {
            "profile_id": crop_id,
            "environment": "greenhouse",
            "media": "mineral_soil",
            "timestamp": now,
            "measurements": {
                "soil_moisture": 42.0,
                "ec": 900.0,
                "ph": round((env["measurements"]["ph"]["min"] + env["measurements"]["ph"]["max"]) / 2, 2),
                "soil_temperature": 19.0,
            },
        },
        "greenhouse_observations": {
            "air_temperature": air_t,
            "air_humidity": air_rh,
            "co2_ppm": co2_val,
            "dli_mol": dli_val,
            "stage": "vegetative",
            "period": "day",
        },
        "measurement_methods": {
            "soil_moisture": "capacitance_calibrated",
            "ec": "saturated_paste",
            "ph": "soil_water_1:2",
            "soil_temperature": "device_temp",
        },
        "target_crop": crop_id,
    }
    return payload, {"air_t": air_t, "air_rh": air_rh, "co2": co2_val, "dli": dli_val, "ph": round((env["measurements"]["ph"]["min"] + env["measurements"]["ph"]["max"]) / 2, 2)}


def run():
    matrix = []
    for crop_id, crop in PROFILE["crops"].items():
        if not crop.get("metadata", {}).get("enabled", True):
            continue
        entry = {
            "crop": crop_id,
            "display_name": crop.get("metadata", {}).get("display_name"),
            "lifecycle": crop.get("metadata", {}).get("lifecycle"),
            "category": crop.get("metadata", {}).get("category"),
            "supported_environments": crop.get("supported_environments", []),
            "environments": {},
        }
        # open-field
        if "open_field" in entry["supported_environments"]:
            payload, vals = _open_field_payload(crop_id, crop)
            result = evaluate_preplanting(payload)
            rule2 = result["results"]["rule2"]
            rec = rule2.get("ranked_crops", [])
            crop_result = rec[0] if rec else None
            if crop_result:
                env_entry = {
                    "supported": True,
                    "status": crop_result.get("status"),
                    "eligible": crop_result.get("eligible"),
                    "final_index": crop_result.get("final_index"),
                    "final_index_raw": crop_result.get("final_index_raw"),
                    "coverage_pct": crop_result.get("coverage_pct"),
                    "evaluated": crop_result.get("coverage", {}).get("evaluated"),
                    "applicable": crop_result.get("coverage", {}).get("applicable"),
                    "missing": crop_result.get("coverage", {}).get("missing"),
                    "weather_scored": crop_result.get("weather_scored"),
                    "weather_provisional": crop_result.get("weather_provisional"),
                    "weather_exposure_status": (crop_result.get("weather_exposure") or {}).get("status"),
                    "season_region_feasible": (crop_result.get("season_region_eligibility") or {}).get("feasible", True),
                    "season_region_intent": (crop_result.get("season_region_eligibility") or {}).get("recommendation_feasibility", "feasible"),
                    "nominal_inputs": vals,
                    "criteria": _criteria_summary(crop_result),
                }
            else:
                env_entry = {"supported": True, "status": "insufficient_data", "eligible": False, "final_index": None,
                             "final_index_raw": None, "coverage_pct": 0.0, "evaluated": 0, "applicable": 0, "missing": [],
                             "weather_scored": False, "weather_provisional": False, "weather_exposure_status": "none",
                             "season_region_feasible": True, "season_region_intent": "not_assessed", "criteria": {}}
            entry["environments"]["open_field"] = env_entry
        # greenhouse
        if "greenhouse" in entry["supported_environments"]:
            payload, vals = _greenhouse_payload(crop_id, crop)
            result = evaluate_preplanting(payload)
            rule2 = result["results"]["rule2"]
            rec = rule2.get("ranked_crops", [])
            crop_result = rec[0] if rec else None
            if crop_result:
                env_entry = {
                    "supported": True,
                    "status": crop_result.get("status"),
                    "eligible": crop_result.get("eligible"),
                    "final_index": crop_result.get("final_index"),
                    "final_index_raw": crop_result.get("final_index_raw"),
                    "coverage_pct": crop_result.get("coverage_pct"),
                    "evaluated": crop_result.get("coverage", {}).get("evaluated"),
                    "applicable": crop_result.get("coverage", {}).get("applicable"),
                    "missing": crop_result.get("coverage", {}).get("missing"),
                    "weather_scored": crop_result.get("weather_scored"),
                    "weather_provisional": crop_result.get("weather_provisional"),
                    "weather_exposure_status": (crop_result.get("weather_exposure") or {}).get("status"),
                    "season_region_feasible": (crop_result.get("season_region_eligibility") or {}).get("feasible", True),
                    "season_region_intent": (crop_result.get("season_region_eligibility") or {}).get("recommendation_feasibility", "feasible"),
                    "nominal_inputs": vals,
                    "criteria": _criteria_summary(crop_result),
                }
            else:
                env_entry = {"supported": True, "status": "insufficient_data", "eligible": False, "final_index": None,
                             "final_index_raw": None, "coverage_pct": 0.0, "evaluated": 0, "applicable": 0, "missing": [],
                             "weather_scored": False, "weather_provisional": False, "weather_exposure_status": "none",
                             "season_region_feasible": True, "season_region_intent": "not_assessed", "criteria": {}}
            entry["environments"]["greenhouse"] = env_entry
        # unsupported environment marker
        for unsupported in ("open_field", "greenhouse"):
            if unsupported not in entry["environments"]:
                entry["environments"][unsupported] = {"supported": False, "status": "unsupported_environment",
                                                      "eligible": False, "final_index": None, "final_index_raw": None,
                                                      "coverage_pct": None, "evaluated": None, "applicable": None,
                                                      "missing": [], "weather_scored": None, "weather_provisional": None,
                                                      "weather_exposure_status": None, "season_region_feasible": None,
                                                      "season_region_intent": None, "criteria": {}}
        matrix.append(entry)
    return matrix


if __name__ == "__main__":
    matrix = run()
    out_path = ROOT / "M2_verification" / "coverage_matrix.json"
    out_path.write_text(json.dumps(matrix, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out_path} with {len(matrix)} crops")
    for crop in matrix:
        for env_name, env in crop["environments"].items():
            print(f"{crop['crop']:15} {env_name:12} supported={env['supported']} status={env['status']} cov={env['coverage_pct']} final={env['final_index']} wx={env['weather_scored']}")
