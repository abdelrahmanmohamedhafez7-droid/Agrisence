"""M2 Task 2 — True common-farm recommendation evidence.

Runs the ACTUAL /api/v1/workflow/evaluate recommend_crop journey (open_field and
greenhouse) with ONE common set of soil/weather/season/region/environment
inputs for ALL crop candidates. No per-crop idealization: the same honest
measurements are used for every candidate, and out-of-band results are
reported as-is.

Counterfactual matrix: every independent input that can change the outcome
is exercised alone (response-level deltas recorded vs the baseline). An input
that is informational-only must never move final_index, status, ranking or
recommendations; a decision input must change them.

Usage:
    /home/user/venv-agrisence/bin/python M2_verification/_common_farm_runner.py
"""
from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

import sys
ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import api.app as api_module

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime.now(timezone.utc)
FRESH = (NOW - timedelta(seconds=5)).isoformat()
HORIZON_1H = (NOW + timedelta(hours=1)).isoformat()
HORIZON_2H = (NOW + timedelta(hours=5)).isoformat()

COMMON_SOIL = {
    "timestamp": FRESH,
    "measurements": {
        "ph": 6.2,
        "ec": 1800,          # µS/cm (= 1.8 mS/cm)
        "soil_moisture": 38,  # %VWC
        "soil_temperature": 22,
    },
}

A_WIND_KMH = 12.0


def common_soil():
    return deepcopy(COMMON_SOIL)


def common_weather():
    """One common outdoor reading — also used for the greenhouse journey as advisory-only context."""
    return {
        "status": "fresh",
        "air_temperature_c": 24.0,
        "unit_verified": True,
        "unit_source": "explicit_key_celsius",
        "source": "request_payload",
        "provider": "request_payload",
        "fetched_at": FRESH,
        "provenance": {"source": "request_payload", "provider": "request_payload", "fetched_at": FRESH},
        "wind_speed_kmh": A_WIND_KMH,
        "hourly_forecast": [
            {"time": HORIZON_1H, "temperature_2m": 24.0, "precipitation_mm": 0.5, "wind_speed_kmh": 10.0},
            {"time": HORIZON_2H, "temperature_2m": 26.0, "precipitation_mm": 1.5, "wind_speed_kmh": 12.0},
        ],
    }


def common_observations():
    """One common indoor set for every greenhouse-supported candidate (vegetative/day)."""
    return {
        "air_temperature": 26.5,
        "air_humidity": 70.0,
        "co2_ppm": 900.0,
        "dli_mol": 17.0,
        "stage": "vegetative",
        "period": "day",
    }


def common_capability():
    return {"ventilation_type": "ridge_vent", "heat_load_kw": 12.5, "wind_shield_installed": True}


def common_measurement_methods():
    return {
        "soil_moisture": "capacitance_calibrated",
        "ec": "saturated_paste",
        "ph": "soil_water_1:2",
        "soil_temperature": "device_temp",
    }


def common_season_region():
    """One common season/region set — caller-declared (honest), not trusted config."""
    return {
        "month": 11,
        "farm_region": "nile_delta",
        "planting_intent": "current_planting",
    }


def build_payload(environment, **overrides):
    soil = common_soil()
    payload = {
        "environment": environment,
        "scenario": "recommend_crop",
        "soil": soil,
        "growing_medium": "mineral_soil",
        "measurement_methods": common_measurement_methods(),
        "weather": common_weather(),
    }
    payload.update(common_season_region())
    if environment == "greenhouse":
        payload["greenhouse_observations"] = common_observations()
        payload["greenhouse_capability"] = common_capability()
    payload.update(overrides)
    return payload


def evaluate(payload):
    client = TestClient(api_module.app)
    response = client.post("/api/v1/workflow/evaluate", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def outcome_fingerprint(data):
    """The outcomes that must stay mutually consistent across the matrix."""
    rule2 = (data.get("pre_planting") or {}).get("results", {}).get("rule2", {})
    ranked = rule2.get("ranked_crops") or []
    return {
        "status": data.get("status"),
        "weather_scored": data.get("weather_scored"),
        "weather_provisional": data.get("weather_provisional"),
        "ranked_order": [r.get("crop_id") for r in ranked],
        "final_indexes": {r.get("crop_id"): r.get("final_index") for r in ranked},
        "recommendations": [(r.get("crop_id"), r.get("score"), r.get("final_index"), r.get("status"))
                             for r in (data.get("actual_crop_recommendations") or [])],
        "excluded_reasons": [(r.get("crop_id"), r.get("excluded_reason")) for r in (rule2.get("excluded") or [])],
        "exposure_status": (data.get("weather_exposure") or {}).get("status"),
        "exposure_flags": (data.get("weather_exposure") or {}).get("flags"),
        "exposure_derived": (data.get("weather_exposure") or {}).get("derived"),
    }


def field_to_decision_trace(data):
    """Per-field trace of the top-ranked crop: every scored criterion + every active modifier."""
    rule2 = (data.get("pre_planting") or {}).get("results", {}).get("rule2", {})
    ranked = rule2.get("ranked_crops") or []
    if not ranked:
        return None
    top = ranked[0]
    criteria = []
    for name, crit in (top.get("criteria") or {}).items():
        criteria.append({
            "field": name,
            "status": crit.get("status"),
            "score": crit.get("criterion_score"),
            "basis": crit.get("score_basis"),
            "critical": crit.get("critical"),
            "value": crit.get("value"),
            "unit": crit.get("unit"),
            "method": crit.get("method"),
            "method_compatibility": crit.get("method_compatibility"),
            "provisional_method": crit.get("provisional_method"),
        })
    modifiers = []
    exposure = top.get("weather_exposure") if isinstance(top.get("weather_exposure"), dict) else None
    if isinstance(exposure, dict):
        modifiers.append({
            "name": "weather_exposure",
            "status": exposure.get("status"),
            "flags": exposure.get("flags"),
            "reason": exposure.get("basis"),
            "subfield_eligibility": {k: {"eligible": bool(v.get("eligible")), "reason": v.get("reason")}
                                      for k, v in (exposure.get("subfield_eligibility") or {}).items()},
            "forecast_hours_considered": (exposure.get("forecast") or {}).get("hours_considered"),
            "forecast_completeness": (exposure.get("forecast") or {}).get("completeness"),
        })
    season = top.get("season_region") if isinstance(top.get("season_region"), dict) else None
    if isinstance(season, dict):
        _season_detail = season.get("season") if isinstance(season.get("season"), dict) else {}
        _region_detail = season.get("region") if isinstance(season.get("region"), dict) else {}
        modifiers.append({
            "name": "season_region",
            "month": _season_detail.get("month") if _season_detail else season.get("season_month"),
            "month_source": season.get("month_source"),
            "season_status": _season_detail.get("status"),
            "farm_region": season.get("farm_region"),
            "farm_region_source": season.get("farm_region_source"),
            "farm_region_trusted": season.get("farm_region_trusted"),
            "region_status": _region_detail.get("status"),
            "advisories": season.get("advisories"),
        })
    sr_integ = top.get("season_region_eligibility") if isinstance(top.get("season_region_eligibility"), dict) else None
    if isinstance(sr_integ, dict):
        modifiers.append({
            "name": "season_region_eligibility",
            "feasible": sr_integ.get("feasible"),
            "recommendation_feasibility": sr_integ.get("recommendation_feasibility"),
            "reason": sr_integ.get("reason"),
        })
    screen = data.get("outdoor_weather_risk_screen") if isinstance(data.get("outdoor_weather_risk_screen"), dict) else None
    if isinstance(screen, dict):
        modifiers.append({
            "name": "outdoor_weather_risk_screen",
            "status": screen.get("status"),
            "reason": screen.get("reason"),
        })
    return {
        "crop": top.get("crop_id"),
        "display_name": top.get("display_name"),
        "rank": top.get("rank"),
        "final_index": top.get("final_index"),
        "score": top.get("score"),
        "partial_score": top.get("partial_score"),
        "status": top.get("status"),
        "coverage_pct": top.get("coverage_pct"),
        "weather_scored": top.get("weather_scored"),
        "weather_provisional": top.get("weather_provisional"),
        "key_reasons": top.get("key_reasons"),
        "criteria": criteria,
        "modifiers": modifiers,
    }


def per_crop_rows(data):
    rule2 = (data.get("pre_planting") or {}).get("results", {}).get("rule2", {})
    rows = []
    for r in (rule2.get("ranked_crops") or []):
        rows.append({
            "crop_id": r.get("crop_id"),
            "display_name": r.get("display_name"),
            "rank": r.get("rank"),
            "status": r.get("status"),
            "score": r.get("score"),
            "final_index": r.get("final_index"),
            "coverage_pct": r.get("coverage_pct"),
            "weather_scored": r.get("weather_scored"),
            "weather_provisional": r.get("weather_provisional"),
            "season_region_feasibility": (r.get("season_region_eligibility") or {}).get("recommendation_feasibility"),
            "key_reasons": (r.get("key_reasons") or [])[:3],
        })
    return rows


def per_crop_excluded_rows(data):
    rule2 = (data.get("pre_planting") or {}).get("results", {}).get("rule2", {})
    return [{
        "crop_id": r.get("crop_id"),
        "status": r.get("status"),
        "excluded_reason": r.get("excluded_reason"),
    } for r in (rule2.get("excluded") or [])]


def field_provenance_view(data):
    rule2 = (data.get("pre_planting") or {}).get("results", {}).get("rule2", {})
    ranked = rule2.get("ranked_crops") or []
    if not ranked:
        return None
    top = ranked[0]
    prov = top.get("field_provenance") if isinstance(top.get("field_provenance"), dict) else {}
    view = {}
    for fname, entry in prov.items():
        if isinstance(entry, dict):
            view[fname] = {
                "presence": entry.get("presence"),
                "applicability": entry.get("applicability"),
                "reason": entry.get("reason"),
            }
    exposure_block = (data.get("pre_planting") or {}).get("context", {}).get("weather_assessment", {}).get("weather_exposure")
    if isinstance(exposure_block, dict):
        view["_exposure_record"] = {
            "derived": exposure_block.get("derived"),
            "status": exposure_block.get("status"),
            "per_field": exposure_block.get("per_field"),
            "excluded_fields": exposure_block.get("excluded_fields"),
        }
    return view


def run_scenarios():
    """Baseline + the counterfactual matrix. Returns the full evidence object."""
    scenarios = {}
    # --- open-field baseline + matrix ---
    open_payload = build_payload("open_field")
    green_payload = build_payload("greenhouse")

    base_open = evaluate(open_payload)
    base_green = evaluate(green_payload)

    open_base_sig = outcome_fingerprint(base_open)
    green_base_sig = outcome_fingerprint(base_green)

    counterfactuals = []

    # Counterfactual 1a: external RH BELOW every proxy threshold (advisory-only boundary;
    # the exposure screen is unchanged -> outcome fingerprint identical).
    rh_low_payload = build_payload("open_field", weather={**common_weather(), "relative_humidity_pct": 60.0})
    rh_low_data = evaluate(rh_low_payload)
    rh_low_sig = outcome_fingerprint(rh_low_data)
    counterfactuals.append({
        "id": "external_rh_below_threshold_added",
        "expected_outcome": "unchanged",
        "environment": "open_field",
        "changed": "weather.relative_humidity_pct  -> 60% (below every exposure-screen proxy)",
        "expected_effect": "none (RH below the moderate proxy is advisory-only; outcomes must not move)",
        "observed_effect": "unchanged" if _same_fingerprint(rh_low_sig, open_base_sig) else "CHANGED",
        "recommendation_count": len(rh_low_data.get("actual_crop_recommendations") or []),
        "per_field": (rh_low_data.get("weather_exposure") or {}).get("per_field"),
    })

    # Counterfactual 1b: external RH pushed OUT of the moderate/critical bands.
    # Humidity is advisory risk context only — the humidity flag becomes critical
    # and must be VISIBLE, but it must never move final_index, status, ranking
    # or recommendations.
    rh_payload = build_payload("open_field", weather={**common_weather(), "relative_humidity_pct": 90.0})
    rh_data = evaluate(rh_payload)
    rh_sig = outcome_fingerprint(rh_data)
    rh_flags = (rh_data.get("weather_exposure") or {}).get("flags") or {}
    counterfactuals.append({
        "id": "external_rh_out_of_band",
        "expected_outcome": "unchanged",
        "environment": "open_field",
        "changed": "weather.relative_humidity_pct  -> 90% (above the moderate/critical proxies)",
        "expected_effect": "unchanged (RH is advisory risk context only; final_index/status/ranking/recommendations must not move; the humidity flag stays visible)",
        "observed_effect": "unchanged" if _same_fingerprint(rh_sig, open_base_sig) else "CHANGED",
        "humidity_flag_visible": rh_flags.get("humidity"),
        "humidity_advisory_visible": bool((rh_data.get("weather_exposure") or {}).get("humidity_advisory")),
        "recommendation_count": len(rh_data.get("actual_crop_recommendations") or []),
        "per_field": (rh_data.get("weather_exposure") or {}).get("per_field"),
        "final_index_top": (rh_data.get("pre_planting", {}).get("results", {}).get("rule2", {})
                               .get("ranked_crops", [{}])[0] or {}).get("final_index"),
        "status_top": (rh_data.get("pre_planting", {}).get("results", {}).get("rule2", {})
                             .get("ranked_crops", [{}])[0] or {}).get("status"),
    })

    # Counterfactual 2: precipitation with an incompatible declared unit (must drop)
    precip_payload = build_payload("open_field",
                                   weather={**common_weather(), "precipitation_mm": 4.0, "precipitation_unit": "inch"})
    precip_data = evaluate(precip_payload)
    precip_sig = outcome_fingerprint(precip_data)
    counterfactuals.append({
        "id": "incompatible_precip_unit_dropped",
        "expected_outcome": "unchanged",
        "environment": "open_field",
        "changed": "weather.precipitation_mm=4.0 + precipitation_unit='inch' (incompatible declared unit)",
        "expected_effect": "none (incompatible declared unit fails closed; field never relabeled mm)",
        "observed_effect": "unchanged" if _same_fingerprint(precip_sig, open_base_sig) else "CHANGED",
        "per_field": (precip_data.get("weather_exposure") or {}).get("per_field"),
    })

    # Counterfactual 3: generic wind unitless + unsupported unit (must drop)
    wind_payload = build_payload("open_field",
                                 weather={**common_weather(), "wind_speed": 5.0, "wind_unit": "knots"})
    wind_data = evaluate(wind_payload)
    wind_sig = outcome_fingerprint(wind_data)
    counterfactuals.append({
        "id": "generic_wind_unitless_or_unsupported_dropped",
        "expected_outcome": "unchanged",
        "environment": "open_field",
        "changed": "weather.wind_speed=5.0 + wind_unit='knots' (ambiguous generic key)",
        "expected_effect": "none (ambiguous generic keys fail closed; never defaulted to m/s)",
        "observed_effect": "unchanged" if _same_fingerprint(wind_sig, open_base_sig) else "CHANGED",
        "per_field": (wind_data.get("weather_exposure") or {}).get("per_field"),
    })

    # Counterfactual 4: independent NPK (informational-only; must not move anything)
    npk_payload = build_payload("open_field",
                                soil={**common_soil(), "measurements": {**common_soil()["measurements"],
                                                                        "nitrogen": 20.0,
                                                                        "phosphorus": 10.0,
                                                                        "potassium": 20.0},
                                                          "npk_mode": "lab_tested"})
    npk_data = evaluate(npk_payload)
    npk_sig = outcome_fingerprint(npk_data)
    npk_top_prov = (npk_data.get("pre_planting", {}).get("results", {}).get("rule2", {})
                        .get("ranked_crops", [{}])[0] or {}).get("field_provenance") or {}
    counterfactuals.append({
        "id": "independent_npk_added",
        "expected_outcome": "unchanged",
        "environment": "open_field",
        "changed": "soil measurements nitrogen/phosphorus/potassium + npk_mode='lab_tested' (independent)",
        "expected_effect": "none (independent NPK has no profile-declared criterion; informational-only)",
        "observed_effect": "unchanged" if _same_fingerprint(npk_sig, open_base_sig) else "CHANGED",
        "field_classifications": {
            fname: {
                "presence": (npk_top_prov.get(fname) or {}).get("presence"),
                "applicability": (npk_top_prov.get(fname) or {}).get("applicability"),
                "reason": (npk_top_prov.get(fname) or {}).get("reason"),
            }
            for fname in ("nitrogen", "phosphorus", "potassium")
        },
        "note": "must be classified informational_only with independent=true",
    })

    # Counterfactual 5: soil moisture pushed OUT of the common band (decision input; must change)
    soil_payload = build_payload("open_field",
                                 soil={**common_soil(), "measurements": {**common_soil()["measurements"],
                                                                         "soil_moisture": 48.0}})
    soil_data = evaluate(soil_payload)
    soil_sig = outcome_fingerprint(soil_data)
    counterfactuals.append({
        "id": "soil_moisture_out_of_band",
        "expected_outcome": "changed",
        "environment": "open_field",
        "changed": "soil.measurements.soil_moisture 38 -> 48 (%VWC); exceeds every top-ranked crop band (30-45)",
        "expected_effect": "changed (soil moisture is a decision input; status/final_index and the top-five recommendations must move)",
        "observed_effect": "unchanged" if _same_fingerprint(soil_sig, open_base_sig) else "CHANGED",
    })

    # Counterfactual 7a (renamed): greenhouse structural context REMOVED from the baseline
    # (advisory-only; must not move outcomes). The baseline carries it.
    gh_ctx_payload = build_payload("greenhouse", greenhouse_capability=None)
    gh_ctx_data = evaluate(gh_ctx_payload)
    gh_ctx_sig = outcome_fingerprint(gh_ctx_data)
    counterfactuals.append({
        "id": "structural_context_removed_greenhouse",
        "expected_outcome": "unchanged",
        "environment": "greenhouse",
        "changed": "greenhouse_capability removed entirely (baseline carries it)",
        "expected_effect": "none (structural context is advisory-only; never an equipment assumption or indoor proxy)",
        "observed_effect": "unchanged" if _same_fingerprint(gh_ctx_sig, green_base_sig) else "CHANGED",
        "structural_context_block_baseline_only": True,
    })

    # Counterfactual 8: greenhouse outdoor heat pushed OUT of the documented ceiling band.
    # The advisory outdoor-heat context block must shift (nominal -> critical) while the
    # greenhouse suitability is intentionally unchanged (indoor readings authoritative).
    gh_heat_payload = build_payload("greenhouse",
                                    weather={**common_weather(), "air_temperature_c": 38.0})
    gh_heat_data = evaluate(gh_heat_payload)
    gh_heat_sig = outcome_fingerprint(gh_heat_data)
    heat_context = (gh_heat_data.get("greenhouse_heat_context") or {})
    base_heat_context = (base_green.get("greenhouse_heat_context") or {})
    counterfactuals.append({
        "id": "greenhouse_outdoor_heat_out_of_band",
        "expected_outcome": "changed",
        "environment": "greenhouse",
        "changed": "outdoor.air_temperature_c 24 -> 38 °C (above the documented 30–32 °C ceiling), capability unchanged (ridge_vent, no cooling capacity declared)",
        "expected_effect": "changed (advisory exposure status + greenhouse heat-context block shift; suitability/recommendations intentionally unchanged)",
        "observed_effect": "unchanged" if _same_fingerprint(gh_heat_sig, green_base_sig) else "CHANGED",
        "heat_context_status_baseline": base_heat_context.get("status"),
        "heat_context_status_counterfactual": heat_context.get("status"),
        "heat_context_flags_counterfactual": heat_context.get("flags"),
        "final_index_top": (gh_heat_data.get("pre_planting", {}).get("results", {}).get("rule2", {})
                               .get("ranked_crops", [{}])[0] or {}).get("final_index"),
        "status_top": (gh_heat_data.get("pre_planting", {}).get("results", {}).get("rule2", {})
                                .get("ranked_crops", [{}])[0] or {}).get("status"),
    })

    # Counterfactual 7: greenhouse indoor humidity changed OUT of all vegetative/day bands (must change)
    gh_obs_payload = build_payload("greenhouse",
                                   greenhouse_observations={**common_observations(), "air_humidity": 95.0})
    gh_obs_data = evaluate(gh_obs_payload)
    gh_obs_sig = outcome_fingerprint(gh_obs_data)
    counterfactuals.append({
        "id": "greenhouse_rh_out_of_band",
        "expected_outcome": "changed",
        "environment": "greenhouse",
        "changed": "greenhouse_observations.air_humidity 70 -> 95% (outside every vegetative/day band 60-80%)",
        "expected_effect": "changed (indoor air humidity is a scored criterion in greenhouse profiles)",
        "observed_effect": "unchanged" if _same_fingerprint(gh_obs_sig, green_base_sig) else "CHANGED",
    })

    return base_open, base_green, counterfactuals, open_base_sig, green_base_sig


def _same_fingerprint(a, b):
    """Two fingerprints are the same when the outcomes that must not move are
    identical. Humidity is advisory risk context only — its flag difference is
    ignored here; every other flag/status/outcome remains strict."""
    def _flags_without_humidity(v):
        if not isinstance(v, dict):
            return v
        return {k: val for k, val in v.items() if k != "humidity"}
    return (a.get("status") == b.get("status")
            and a.get("weather_scored") == b.get("weather_scored")
            and a.get("weather_provisional") == b.get("weather_provisional")
            and a.get("ranked_order") == b.get("ranked_order")
            and a.get("final_indexes") == b.get("final_indexes")
            and a.get("recommendations") == b.get("recommendations")
            and a.get("excluded_reasons") == b.get("excluded_reasons")
            and a.get("exposure_status") == b.get("exposure_status")
            and a.get("exposure_derived") == b.get("exposure_derived")
            and _flags_without_humidity(a.get("exposure_flags")) == _flags_without_humidity(b.get("exposure_flags")))


def serialize(data):
    return json.loads(json.dumps(data, default=str))


def main():
    base_open, base_green, counterfactuals, open_base_sig, green_base_sig = run_scenarios()

    evidence = {
        "generated_at": NOW.isoformat(),
        "source": "/api/v1/workflow/evaluate recommend_crop journey (Unified API, TestClient) — full run",
        "common_inputs": {
            "open_field": {
                "soil": serialize(COMMON_SOIL),
                "weather": {k: v for k, v in common_weather().items() if k != "hourly_forecast"},
                "weather_hourly_entries": serialize(common_weather().get("hourly_forecast") or []),
                "measurement_methods": common_measurement_methods(),
                "season_region": common_season_region(),
                "growing_medium": "mineral_soil",
            },
            "greenhouse": {
                "soil": serialize(COMMON_SOIL),
                "outdoor_weather": {k: v for k, v in common_weather().items() if k != "hourly_forecast"},
                "greenhouse_observations": common_observations(),
                "greenhouse_capability": common_capability(),
                "measurement_methods": common_measurement_methods(),
                "season_region": common_season_region(),
                "growing_medium": "mineral_soil",
            },
            "note": "One common set — never crop-specific. Not idealized per crop.",
        },
        "open_field": {
            "ranked_crops": per_crop_rows(base_open),
            "excluded": per_crop_excluded_rows(base_open),
            "top_five_recommendations": serialize(base_open.get("actual_crop_recommendations") or []),
            "trace_top_crop": field_to_decision_trace(base_open),
            "field_provenance_top_crop": field_provenance_view(base_open),
            "weather_exposure": serialize(base_open.get("weather_exposure") or {}),
            "season_region": serialize(base_open.get("season_region") or {}),
            "effective_season": serialize(base_open.get("effective_season") or {}),
            "effective_region": serialize(base_open.get("effective_region") or {}),
            "outdoor_weather_risk_screen": serialize(base_open.get("outdoor_weather_risk_screen") or {}),
            "combined_advisory_ranking": serialize(base_open.get("combined_advisory_ranking") or {}),
            "recommendation_limit": base_open.get("recommendation_limit"),
        },
        "greenhouse": {
            "ranked_crops": per_crop_rows(base_green),
            "excluded": per_crop_excluded_rows(base_green),
            "top_five_recommendations": serialize(base_green.get("actual_crop_recommendations") or []),
            "trace_top_crop": field_to_decision_trace(base_green),
            "field_provenance_top_crop": field_provenance_view(base_green),
            "weather_exposure": serialize(base_green.get("weather_exposure") or {}),
            "greenhouse_structural_context": serialize(base_green.get("greenhouse_structural_context") or {}),
            "greenhouse_heat_context": serialize(base_green.get("greenhouse_heat_context") or {}),
            "greenhouse_observations": serialize(base_green.get("greenhouse_observations") or {}),
            "season_region": serialize(base_green.get("season_region") or {}),
            "effective_region": serialize(base_green.get("effective_region") or {}),
        },
        "counterfactuals": counterfactuals,
        "counterfactual_gaps_note": (
            "informational-only/advisory inputs (RH below threshold, external RH out-of-band [advisory flag visible only; outcomes unchanged], "
            "incompatible-unit precip, generic wind without unit, independent NPK, greenhouse structural context removed) must show observed_effect='unchanged'; "
            "decision inputs (soil moisture band, indoor RH band, greenhouse outdoor heat out-of-band) must show observed_effect='CHANGED'."
        ),
        "unsupported_and_informational_only": {
            "external_relative_humidity_pct": {
                "status": "advisory risk context only (visible humidity flag); never a decision input; informational-only (greenhouse)",
                "implemented": True,
                "reason": ("Open-field external RH feeds the outdoor exposure screen's humidity flag (>=70% moderate, >=85% critical — "
                           "crop-agnostic engineering screening proxies informed by UKY PPFS-GH-1 / UMN tomato-leaf-mold and tree/shrub leaf-spot guidance; "
                           "NOT a crop/stage-specific criterion, not a disease/infection probability, never a final-index cap). "
                           "In greenhouse it is advisory-only outdoor context; the indoor RH criterion is scored from "
                           "greenhouse_observations (stage x period profile bands), never from outdoor RH."),
            },
            "independent_npk": {
                "status": "informational_only",
                "implemented": False,
                "reason": ("Published extension literature (OSU, Nebraska, Michigan, Cornell/Ohio, Oklahoma State) "
                           "shows N/P/K sufficiency criteria are crop-, stage-, and soil-test-method-specific "
                           "(Mehlich-3, Bray-1, Olsen) and are used for fertilizer recommendation, NOT for crop-suitability "
                           "screening. The project declares no profile nutrient-sufficiency band and no soil-test-method "
                           "contract; independent NPK is never scored, never a dosing prescription, and never a "
                           "decision modifier.; missing: crop/stage-specific nutrient sufficiency bands plus a validated "
                           "soil-test-method contract before any decision participation."),
            },
            "greenhouse_structural_context": {
                "status": "advisory_informational_only",
                "implemented": False,
                "reason": "Structural/ventilation/heat configuration is never an indoor suitability input here; it is carried as advisory-only context. No equipment is assumed.",
            },
            "greenhouse_outdoor_heat_context": {
                "status": "advisory_informational_only (implemented; risk context only)",
                "implemented": True,
                "reason": ("Outdoor heat context block is an engineering screening heuristic (<30 °C nominal, 30-32 °C elevated, "
                           ">=32 °C critical) built from the withdrawn ASAE EP406.4 greenhouse temperature-management reference; "
                           "the reference is not a verified outdoor-air critical threshold. It never asserts indoor heat stress or "
                           "equipment inadequacy and never feeds suitability; indoor observations remain authoritative."),
            },
            "indoor_air_humidity_greenhouse": {
                "status": "scored (decision input)",
                "implemented": True,
                "reason": "Greenhouse air humidity is a profile-declared criterion (indoor profile band); it IS scored.",
            },
            "indoor_air_temperature_greenhouse": {
                "status": "scored (decision input)",
                "implemented": True,
                "reason": "Greenhouse air temperature is a profile-declared criterion (indoor profile band); it IS scored.",
            },
            "indoor_co2_dli": {
                "status": "scored (decision input)",
                "implemented": True,
                "reason": "Greenhouse CO2/DLI are profile-declared criteria (vegetative stage bands); they ARE scored.",
            },
            "open_field_weather_temperature": {
                "status": "scored (decision input)",
                "implemented": True,
                "reason": "Fresh, unit-verified open-field weather temperature is a scored criterion against crop-specific bands.",
            },
            "season_region": {
                "status": "active contextual modifier (advisory, never a planting clearance)",
                "implemented": True,
                "reason": "Season/region feasibility gates recommendation feasibility honestly; it is never a scored input and never a planting permit.",
            },
            "weather_exposure_block": {
                "status": "active contextual modifier (open_field), informational-only (greenhouse)",
                "implemented": True,
                "reason": "Frost/heat/wind/rain advisory screen: caps the final index at 50 on critical exposure and sets the weather_exposure_risk_advisory status in open_field. Humidity is recorded as advisory risk context only (never a cap, never an indoor substitution).",
            },
            "outdoor_weather_risk_screen": {
                "status": "advisory (qualitative, uncalibrated)",
                "implemented": True,
                "reason": "Qualitative literature-screening only; not a certified score; the response is labelled as such.",
            },
            "combined_advisory_ranking": {
                "status": "advisory (provisional)",
                "implemented": True,
                "reason": "The combined ranking is provisional advisory output, never a certified score.",
            },
        },
        "decision_participating_inputs": {
            "soil": ["ph", "ec", "soil_moisture", "soil_temperature"],
            "open_field_weather_temperature": ["scored criterion"],
            "greenhouse_indoor_observations": ["air_temperature", "air_humidity", "co2_ppm", "dli_mol"],
            "soil_context": ["growing medium (validated vs crops)"],
        },
        "informational_only_inputs": ["independent NPK", "open-field external RH (advisory risk context; never a decision input)",
                                      "greenhouse structural context (advisory-only)",
                                      "greenhouse outdoor-heat context (advisory-only risk context; not a suitability input)",
                                      "outdoor weather for greenhouse (advisory context)"],
    }

    # ---- acceptance: every informational-only counterfactual must be unchanged,
    # and every decision-input counterfactual must change the outcome. ----
    failures = []
    for cf in counterfactuals:
        expected = cf.get("expected_outcome") or ("unchanged" if "none" in (cf.get("expected_effect") or "") else "changed")
        observed = cf.get("observed_effect")
        if expected == "unchanged" and observed != "unchanged":
            failures.append(cf["id"] + f": expected unchanged, got {observed}")
        elif expected == "changed" and observed != "CHANGED":
            failures.append(cf["id"] + f": expected CHANGED, got {observed}")
    if failures:
        raise SystemExit("COMMON-FARM ACCEPTANCE FAILED:\n  " + "\n  ".join(failures))

    out_path = ROOT / "M2_verification" / "common_farm_evidence.json"
    out_path.write_text(json.dumps(evidence, indent=2, default=str), encoding="utf-8")
    print("wrote", out_path)

    # Print a compact summary.
    print("\n=== OPEN-FIELD ranking (common inputs) ===")
    for row in evidence["open_field"]["ranked_crops"]:
        print(f"  {row['rank']:2d}. {row['crop_id']:16} idx={row['final_index']} status={row['status']}")
    print("  top recommendations:", [r["crop_id"] for r in evidence["open_field"]["top_five_recommendations"]])
    print("  excluded:", [r["crop_id"] + ":" + str(r["excluded_reason"]) for r in evidence["open_field"]["excluded"]])
    print("\n=== GREENHOUSE ranking (common inputs) ===")
    for row in evidence["greenhouse"]["ranked_crops"]:
        print(f"  {row['rank']:2d}. {row['crop_id']:16} idx={row['final_index']} status={row['status']}")
    print("  top recommendations:", [r["crop_id"] for r in evidence["greenhouse"]["top_five_recommendations"]])
    print("  excluded:", [r["crop_id"] + ":" + str(r["excluded_reason"]) for r in evidence["greenhouse"]["excluded"]])
    print("\n=== COUNTERFACTUALS ===")
    for cf in counterfactuals:
        print(f"  {cf['id']:44} observed={cf.get('observed_effect')}")


if __name__ == "__main__":
    main()
