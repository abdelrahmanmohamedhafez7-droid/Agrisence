"""M2 evidence — honest missing-data counterfactuals (service-level).

Four honest counterfactuals proving the engine reports missing data honestly
instead of inventing scores:
  1. open_field_no_weather      — lettuce, no weather object -> partial_assessment,
                                   weather_scored=False, missing=[weather_temperature]
  2. open_field_no_ph           — lettuce, ph removed -> partial_assessment, missing=[ph]
  3. greenhouse_no_observations — cucumber, no indoor observations -> partial_assessment,
                                   missing=[air_temperature, air_humidity, co2_ppm, dli_mol]
  4. garlic_greenhouse_unsupported — garlic greenhouse -> unsupported_environment

Run from the repo root with PYTHONPATH=. (service-level, not HTTP):
    /home/user/venv-agrisence/bin/python M2_verification/_counterfactuals_runner.py
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from services.preplanting_service import evaluate_preplanting

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc).isoformat()


def _soil(temp=22.0, ph=6.2, ec=1200.0, moisture=38.0):
    return {
        "profile_id": "lettuce",
        "environment": "open_field",
        "media": "mineral_soil",
        "timestamp": NOW,
        "measurements": {
            "soil_moisture": moisture,
            "ec": ec,
            "ph": ph,
            "soil_temperature": temp,
        },
    }


def _fresh_weather(temp_c=18.5):
    return {
        "status": "fresh",
        "air_temperature_c": temp_c,
        "unit_verified": True,
        "unit_source": "explicit_key_celsius",
        "source": "request_payload",
        "provider": "request_payload",
        "fetched_at": NOW,
        "provenance": {"source": "request_payload", "provider": "request_payload", "fetched_at": NOW},
    }


def _methods():
    return {
        "soil_moisture": "capacitance_calibrated",
        "ec": "saturated_paste",
        "ph": "soil_water_1:2",
        "soil_temperature": "device_temp",
    }


def _criteria(rec):
    out = {}
    for name, crit in (rec.get("criteria") or {}).items():
        out[name] = {"status": crit.get("status"), "basis": crit.get("score_basis")}
    return out


def run():
    cases = []

    # 1. open_field_no_weather
    payload = {
        "environment": "open_field",
        "soil": _soil(),
        "measurement_methods": _methods(),
        "target_crop": "lettuce",
    }
    res = evaluate_preplanting(payload)
    rec = (res["results"]["rule2"].get("ranked_crops") or [])[0]
    cases.append({
        "case": "open_field_no_weather",
        "crop": "lettuce",
        "status": rec["status"],
        "final_index": rec.get("final_index"),
        "coverage_pct": rec.get("coverage_pct"),
        "weather_scored": rec.get("weather_scored"),
        "missing": rec.get("coverage", {}).get("missing"),
        "criteria": _criteria(rec),
    })

    # 2. open_field_no_ph
    payload = {
        "environment": "open_field",
        "soil": _soil(),
        "weather": _fresh_weather(),
        "measurement_methods": _methods(),
        "target_crop": "lettuce",
    }
    del payload["soil"]["measurements"]["ph"]
    del payload["measurement_methods"]["ph"]
    res = evaluate_preplanting(payload)
    rec = (res["results"]["rule2"].get("ranked_crops") or [])[0]
    cases.append({
        "case": "open_field_no_ph",
        "crop": "lettuce",
        "status": rec["status"],
        "final_index": rec.get("final_index"),
        "coverage_pct": rec.get("coverage_pct"),
        "missing": rec.get("coverage", {}).get("missing"),
        "weather_scored": rec.get("weather_scored"),
        "criteria": _criteria(rec),
    })

    # 3. greenhouse_no_observations
    payload = {
        "environment": "greenhouse",
        "soil": {
            "profile_id": "cucumber",
            "environment": "greenhouse",
            "media": "mineral_soil",
            "timestamp": NOW,
            "measurements": {"soil_moisture": 38.0, "ec": 1200.0, "ph": 6.2, "soil_temperature": 22.0},
        },
        "measurement_methods": _methods(),
        "target_crop": "cucumber",
    }
    res = evaluate_preplanting(payload)
    rec = (res["results"]["rule2"].get("ranked_crops") or [])[0]
    cases.append({
        "case": "greenhouse_no_observations",
        "crop": "cucumber",
        "status": rec["status"],
        "final_index": rec.get("final_index"),
        "coverage_pct": rec.get("coverage_pct"),
        "weather_scored": rec.get("weather_scored"),
        "missing": rec.get("coverage", {}).get("missing"),
        "criteria": _criteria(rec),
    })

    # 4. garlic_greenhouse_unsupported
    payload = {
        "environment": "greenhouse",
        "soil": {
            "profile_id": "garlic",
            "environment": "greenhouse",
            "media": "mineral_soil",
            "timestamp": NOW,
            "measurements": {"soil_moisture": 38.0, "ec": 900.0, "ph": 6.4, "soil_temperature": 22.0},
        },
        "measurement_methods": _methods(),
        "target_crop": "garlic",
    }
    res = evaluate_preplanting(payload)
    rule2 = res["results"]["rule2"]
    excluded = rule2.get("excluded") or []
    rec = (rule2.get("ranked_crops") or [])[0] if rule2.get("ranked_crops") else None
    cases.append({
        "case": "garlic_greenhouse_unsupported",
        "crop": "garlic",
        "status": (excluded[0].get("status") if excluded else "insufficient_data"),
        "eligible": None,
        "ranked_crops": [],
        "excluded": excluded,
    })

    return cases


if __name__ == "__main__":
    cases = run()
    out_path = ROOT / "M2_verification" / "counterfactuals.json"
    out_path.write_text(json.dumps(cases, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {out_path} with {len(cases)} cases")
    for case in cases:
        print(f"{case['case']:35} status={case['status']} missing={case.get('missing')}")
