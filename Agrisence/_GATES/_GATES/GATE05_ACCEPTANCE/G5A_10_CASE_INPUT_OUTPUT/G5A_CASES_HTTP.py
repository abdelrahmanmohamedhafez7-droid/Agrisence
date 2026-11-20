"""G5A actual 10-case HTTP run: raw request/response + explanatory artifact.

Executes within user's authenticated local Windows development environment using
FastAPI TestClient. Weather is an explicitly INJECTED provider-shaped fixture;
no public network or real Weather claim is made. No images or climate model are
executed in G5A. Does NOT modify the project source.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone, timedelta
import html
import json
import os
from pathlib import Path
import sys
import traceback

SCENARIOS = {"plant_selected_crop", "recommend_crop", "monitor_existing_crop"}
ENVIRONMENTS = {"open_field", "greenhouse"}
CROPS = {"cucumber", "tomato"}
REQUIRED = {
    (env, "recommend_crop", "discovery") for env in ENVIRONMENTS
} | {
    (env, scenario, crop)
    for env in ENVIRONMENTS
    for scenario in ("plant_selected_crop", "monitor_existing_crop")
    for crop in CROPS
}
ROOT = Path(os.environ.get("AGRISENSE_PROJECT_ROOT", "")).resolve()


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def rule_status(out, rule):
    value = (out.get("rules") or {}).get(rule)
    if value is None:
        return "not_run"
    if not isinstance(value, dict):
        return "invalid"
    return str(value.get("status", "present_no_status"))


def make_fixture(lat, lon, provided):
    # Intentionally mimics the real provider's validated shape so P2B's
    # existing guard can be exercised. Recorded as a fixture, NOT a live call.
    now = datetime.now(timezone.utc)
    start = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    hours = [
        {"timestamp_utc": (start + timedelta(hours=i)).isoformat(),
         "air_temperature_c": 25.0, "relative_humidity_pct": 62.0,
         "precipitation_mm": 0.0, "wind_speed_kmh": 11.0}
        for i in range(24)
    ]
    return {
        "status": "completed", "source": "open_meteo",
        "location": {"latitude": lat, "longitude": lon},
        "weather": {"air_temperature_c": 25.0, "air_temperature": 25.0,
                    "relative_humidity_pct": 62.0, "air_humidity": 62.0,
                    "precipitation_mm": 0.0, "wind_speed_kmh": 11.0},
        "hourly_forecast": hours,
        "forecast_available": True,
        "observed_at_utc": now.isoformat(),
        "retrieved_at_utc": now.isoformat(),
        "missing_current_fields": [],
        "units": {"air_temperature_c": "°C", "relative_humidity_pct": "%",
                  "precipitation_mm": "mm", "wind_speed_kmh": "km/h"},
        "weather_scored": False,
        "note": "G5A injected deterministic weather fixture (NOT live Open-Meteo)",
    }


def make_input(source_item, number, now):
    base = copy.deepcopy(source_item["request"])
    diffs = []
    assert base["environment"] in ENVIRONMENTS
    assert base["scenario"] in SCENARIOS
    crop = base["crop"] if base["scenario"] != "recommend_crop" else "discovery"
    assert crop == "discovery" or crop in CROPS
    if "weather" in base:
        del base["weather"]
        diffs.append("Removed legacy request.weather so route receives controlled provider-shaped fixture")
    base["latitude"] = 30.0444
    base["longitude"] = 31.2357
    diffs.append("Added public Cairo demonstration coordinates (not user's location)")
    if isinstance(base.get("soil"), dict):
        base["soil"]["timestamp"] = now
        diffs.append("Added synthetic, timezone-aware soil timestamp; sensor values retain legacy example values")
    # Explicitly verify M11A scoped route rather than V1 unscoped example.
    payload = {
        "scope": {"farm_id": "demoFarmG5", "plot_id": "demoPlotG5",
                  "crop_id": crop, "device_id": "simDeviceG5",
                  "session_id": f"g5aCase{number:02d}"},
        "workflow": base,
        "include_scoped_climate": False,
    }
    diffs.append("Wrapped original V1 example in M11A scoped request; greenhouse climate opt-in=false")
    return payload, diffs


def summarizes(out):
    p = out.get("v1_policy") or {}
    screen = out.get("sensor_research_screening")
    rule2 = (out.get("rules") or {}).get("rule2") or {}
    ranked = rule2.get("ranked_crops") or []
    return {
        "bundle_status": out.get("status"),
        "weather_status": out.get("weather_status"),
        "weather_evaluated_for_planting": out.get("weather_evaluated_for_planting"),
        "rules": {k: rule_status(out, k) for k in ("rule1", "rule2", "rule3", "rule4", "rule5")},
        "rule2_legacy_crop_results": [{"crop": r.get("crop_id"), "status": r.get("status"),
                                        "partial_score": r.get("partial_score"),
                                        "coverage_pct": r.get("coverage_pct")}
                                       for r in ranked if isinstance(r, dict)],
        "p2b_research": ({"status": screen.get("status"),
                          "candidate_count": screen.get("research_candidate_count"),
                          "research_candidates": [r.get("crop_id") for r in screen.get("research_candidates_by_overlap_for_review_only", [])],
                          "actual_crop_recommendations": screen.get("actual_crop_recommendations")}
                         if isinstance(screen, dict) else None),
        "missing": out.get("missing"),
        "issues_count": len(out.get("issues") or []),
        "conflicts_count": len(out.get("conflicts") or []),
        "v1_summary_status": p.get("summary_status"),
        "safety": out.get("safety"),
        "disease_inference_performed": out.get("disease_model_inference_reused") is True,
        "scoped_climate_status": out.get("scoped_climate_status"),
    }


def check(case, actual, status):
    inp = case["input"]
    w = inp["workflow"]
    scenario, env = w["scenario"], w["environment"]
    crop = w["crop"]
    checks = {
        "http_200": status == 200,
        "scope_is_exact": actual.get("scope") == inp["scope"],
        "environment_exact": actual.get("environment") == env,
        "scenario_exact": actual.get("scenario") == scenario,
        "crop_exact": actual.get("crop") == crop,
        "weather_context_completed_fixture": actual.get("weather_status") == "completed",
        "weather_not_scored": actual.get("weather_evaluated_for_planting") is False,
        "non_authoritative_status": actual.get("status") in ("completed_with_limits", "blocked"),
        "all_safety_flags_false": (isinstance(actual.get("safety"), dict) and
                                   all(v is False for v in actual["safety"].values())),
        "no_auto_disease_inference": actual.get("disease_model_inference_reused") is not True,
        "no_auto_scoped_climate": actual.get("scoped_climate_status") == "not_requested",
    }
    rules = actual.get("rules") or {}
    if scenario == "monitor_existing_crop":
        checks["no_preplant_rule2"] = rules.get("rule2") is None
        checks["no_image_means_no_rule5"] = rules.get("rule5") is None
    else:
        checks["preplant_rule1_present"] = isinstance(rules.get("rule1"), dict)
        checks["preplant_rule2_present"] = isinstance(rules.get("rule2"), dict)
        checks["no_greenhouse_actuation"] = rules.get("rule3") is None and rules.get("rule4") is None
    if scenario == "recommend_crop":
        p = actual.get("sensor_research_screening") or {}
        checks["p2b_research_panel_present"] = p.get("research_candidate_count") == (8 if env == "open_field" else 3)
        checks["p2b_zero_actual_recommendations"] = p.get("actual_crop_recommendations") == []
        checks["p2b_candidates_not_activated"] = all(x.get("can_recommend") is False and
                                                        x.get("rule2_activated") is False for x in
                                                        p.get("research_candidates_by_overlap_for_review_only", []))
    else:
        checks["p2b_absent_non_recommendation"] = "sensor_research_screening" not in actual
    return checks


def write_view(output, cases):
    rows = []
    md = ["# AgriSense Gate05 — G5A Inputs & Outputs for 10 baseline cases", "",
          "**هذه نتائج API فعلية على Windows عبر TestClient وبمدخلات محاكاة، مع Weather fixture مُعلَنة.**",
          "", "- عدد الحالات: 10 (البيئتان، حالتا الترشيح، 4 حالات اختيار، 4 حالات متابعة).",
          "- تم استدعاء الـ API لكل حالة فعلًا؛ ليست مخرجات متوقعة أو مكتوبة يدويًا.",
          "- بيانات التربة في الملف المرجعي أمثلة محاكاة، والتوقيت أضيف للاختبار.",
          "- حالة الطقس `completed` جاءت من **fixture** تحاكي Response شكل Open-Meteo؛ لا يوجد اتصال طقس حي في G5A. P1B هو اختبار الاتصال الحي السابق.",
          "- `Rule3/Rule4` و `Rule5` لم يُطلبوا في الحالات العشر الأساسية؛ مخرجات تشغيلهم الفعلية ستُعرض في G5B.",
          "- تجارب P2B ذات الـ8 والـ3 محاصيل بحثية فقط، وليست ترشيحًا معتمدًا.",
          "- لا توجد أجهزة أو تحكم فعلي، ولا إقرار زراعي ميداني.",
          "", "## جدول النتائج", "",
          "| # | البيئة | السيناريو | المحصول | HTTP | Bundle status | Rule1 | Rule2 | Rule3 | Rule4 | Rule5 | Result |",
          "|---|---|---|---|---:|---|---|---|---|---|---|---|" ]
    for c in cases:
        su = c.get("summary") or {}; rules = su.get("rules") or {}
        fields = [str(c["number"]), c["environment"], c["scenario"], c["crop"],
                  str(c.get("http_status")), str(su.get("bundle_status")),
                  *[rules.get(r, "-") for r in ("rule1", "rule2", "rule3", "rule4", "rule5")],
                  "PASS" if c.get("passed") else "FAIL"]
        md.append("| " + " | ".join(str(x).replace("|", "/").replace("\n", " ") for x in fields) + " |")
        rows.append("<tr>" + "".join("<td>" + html.escape(str(x)) + "</td>" for x in fields) + "</tr>")
    md.extend(["", "## حالات مفصلة", ""])
    details = []
    for c in cases:
        no = c["number"]
        title = f"{no:02d}. {c['environment']} / {c['scenario']} / {c['crop']}"
        mods = "; ".join(c["input_transformations"])
        filebase = c["file_base"]
        md.extend([f"### {title}", "", f"- HTTP: `{c.get('http_status')}` — {'PASS' if c.get('passed') else 'FAIL'}", 
                   f"- Source: `{c['source_reference_id']}`",
                   f"- Input transformations: {mods}",
                   f"- Exact request: `CASES/{filebase}_INPUT.json`",
                   f"- Exact returned response: `CASES/{filebase}_OUTPUT.json`",
                   f"- Interpretation: `CASES/{filebase}_SUMMARY.json`",
                   f"- Missing: `{', '.join((c.get('summary') or {}).get('missing') or [])}`", ""])
        raw_input = json.dumps(c["input"], ensure_ascii=False, indent=2)
        raw_output = json.dumps(c["output"], ensure_ascii=False, indent=2)
        raw_summary = json.dumps(c.get("summary"), ensure_ascii=False, indent=2)
        details.append("<details><summary>" + html.escape(title) +
                       (" — PASS" if c.get("passed") else " — FAIL") + "</summary>" +
                       "<p><strong>Input transformations:</strong> " + html.escape(mods) + "</p>"+
                       "<h4>Actual HTTP request</h4><pre>" + html.escape(raw_input) + "</pre>"+
                       "<h4>Actual HTTP response</h4><pre>" + html.escape(raw_output) + "</pre>"+
                       "<h4>Rule summary / limits</h4><pre>" + html.escape(raw_summary) + "</pre>"+
                       "</details>")
    md.extend(["## الحدود والمتابعة", "", "**G5A اختبار للـ 10 حالات الأساسية بدون صور أو Climate Cycle.** G5B سيختبر موديلات الأمراض الحقيقية وScoped Climate، وG5C حالات الفشل والتعارض والمحاكاة، ثم مراجعة نهائية يوافق عليها المستخدم قبل أي Gate06.", ""])
    (output / "G5A_10_CASES_REPORT_AR.md").write_text("\n".join(md), encoding="utf-8")
    head = """<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'><title>AgriSense Gate05 — 10 cases</title>
<style>body{font:15px/1.7 system-ui,Segoe UI,Tahoma;max-width:1200px;margin:30px auto;padding:0 18px;color:#243044;background:#f7f9fc}h1,h2{color:#163d50} .warning{border-right:5px solid #bc7b1e;background:#fff9e9;padding:12px 16px;border-radius:6px}table{border-collapse:collapse;width:100%;font-size:12px;direction:ltr;background:white}th,td{border:1px solid #dce4eb;padding:7px}th{background:#eaf0f6}details{border:1px solid #dce4eb;margin:14px 0;background:white;padding:15px;border-radius:10px}summary{cursor:pointer;font-weight:700}pre{direction:ltr;text-align:left;white-space:pre-wrap;word-break:break-word;background:#101827;color:#e1f4ef;padding:15px;border-radius:8px;font:12px/1.5 Consolas,monospace;max-height:550px;overflow:auto}small{color:#64748b}</style></head><body><h1>AgriSense — Gate05 / G5A — 10 actual HTTP cases</h1><div class='warning'><b>حدود النتيجة:</b> القراءات أمثلة محاكاة، والطقس Provider-shaped fixture محلية (ليس اتصالاً حيًا). لم يُنفَّذ Rule5 أو Climate Models في G5A. لا توجد توصية زراعية أو أوامر أجهزة.</div><p>افتح أي حالة تحت عشان تشوف <b>الـ Input والـ Output كاملين</b> من نفس طلب الـ API.</p>"""
    columns = ["#", "Environment", "Scenario", "Crop", "HTTP", "Status", "Rule1", "Rule2", "Rule3", "Rule4", "Rule5", "Check"]
    page = (head + "<h2>الملخص</h2><table><tr>"+
            "".join("<th>" + x + "</th>" for x in columns)+"</tr>"+"".join(rows)+"</table>"+
            "<h2>كل حالة بالتفصيل</h2>" + "\n".join(details)+
            "<p><small>النسخة الكاملة Machine-readable متاحة في G5A_CASES_ALL.json وCASES/.</small></p></body></html>")
    (output / "G5A_VIEW_CASES.html").write_text(page, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if not ROOT.exists() or ROOT.name != "AgriSense_Unified_Integration_V2":
        raise ValueError("Expected original project source")
    out.mkdir(parents=True, exist_ok=False)
    (out / "CASES").mkdir()
    source_cases = json.loads((ROOT / "examples/unified_10_workflow_requests.json").read_text(encoding="utf-8"))
    if len(source_cases) != 10:
        raise ValueError("Require exactly 10 canonical examples")
    checkset = set()
    for item in source_cases:
        req = item["request"]
        key = (req["environment"], req["scenario"], req["crop"] or "discovery")
        if key in checkset: raise ValueError("Duplicate source case")
        checkset.add(key)
    if checkset != REQUIRED: raise ValueError("Canonical 10-case matrix changed")

    from fastapi.testclient import TestClient
    from api.app import app
    from services.weather_context import weather_service
    # No actual network: fixed provider-shaped data. P2B intentionally checks
    # source==open_meteo, hence explicitly mark in ALL reports as INJECTED.
    calls = []
    def stub(lat, lon, provided):
        calls.append({"latitude": lat, "longitude": lon, "provided": provided})
        return make_fixture(lat, lon, provided)
    weather_service.resolve = stub
    client = TestClient(app)
    now = datetime.now(timezone.utc).isoformat()
    results = []
    for i, entry in enumerate(source_cases, 1):
        req, changes = make_input(entry, i, now)
        w = req["workflow"]
        crop = w["crop"] or "discovery"
        fname = f"{i:02d}_{w['environment']}_{w['scenario']}_{crop}"
        call_before = len(calls)
        try:
            response = client.post("/api/v2/workflow/scoped/decision-bundle", json=req)
            status = response.status_code
            ret = response.json()
        except Exception as exc:
            status = 0
            ret = {"harness_error_type": type(exc).__name__, "message": str(exc)[:300]}
        case = {"number": i, "source_reference_id": entry["id"], "environment": w["environment"],
                "scenario": w["scenario"], "crop": crop, "file_base": fname,
                "route": "POST /api/v2/workflow/scoped/decision-bundle",
                "input_transformations": changes, "input": req, "output": ret,
                "http_status": status, "weather_fixture_injected": True,
                "weather_stub_call_count": len(calls)-call_before}
        case["summary"] = summarizes(ret) if status==200 and isinstance(ret,dict) else {}
        case["contract_checks"] = check(case,ret,status) if isinstance(ret,dict) else {"json_response":False}
        case["contract_checks"]["one_weather_resolution_per_case"] = case["weather_stub_call_count"]==1
        case["passed"] = bool(case["contract_checks"]) and all(case["contract_checks"].values())
        save_json(out / "CASES" / f"{fname}_INPUT.json", req)
        save_json(out / "CASES" / f"{fname}_OUTPUT.json", ret)
        save_json(out / "CASES" / f"{fname}_SUMMARY.json", {"status": "PASS" if case["passed"] else "FAIL",
                      "http_status": status, "interpretation": case["summary"],
                      "checks": case["contract_checks"], "weather_fixture":True})
        print(f"G5A CASE {i:02d}/10: {w['environment']}/{w['scenario']}/{crop}: HTTP {status} — {'PASS' if case['passed'] else 'FAIL'}", flush=True)
        results.append(case)
    save_json(out / "G5A_CASES_ALL.json", {"result": "PASS" if all(x["passed"] for x in results) else "FAIL",
                    "weather_fixture_not_live": True, "source_examples": "examples/unified_10_workflow_requests.json",
                    "cases": results})
    write_view(out, results)
    print(f"G5A 10 CASES: {sum(x['passed'] for x in results)}/10 PASSED", flush=True)
    return 0 if all(x["passed"] for x in results) else 1


if __name__ == "__main__":
    try:raise SystemExit(main())
    except Exception as exc:
        print("G5A CHILD ERROR:", type(exc).__name__, str(exc)[:300], file=sys.stderr, flush=True)
        raise
