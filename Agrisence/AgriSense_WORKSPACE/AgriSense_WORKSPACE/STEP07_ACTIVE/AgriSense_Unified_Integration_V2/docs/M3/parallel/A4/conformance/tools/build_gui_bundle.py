#!/usr/bin/env python3
"""A4-04 GUI prototype fixture-bundle builder — offline, stdlib-only, deterministic.

Generates `gui-prototype/fixtures/bundle.js` (assigns `window.A4_GUI_BUNDLE`)
and `gui-prototype/fixtures/bundle-manifest.json` SOLELY from lane-local
canonical fixtures and read-only baseline references:

  - packages/flutter/fixtures/{positive,negative,documented,mocks}/*.json
  - packages/flutter/fixtures/EXPECTED_OUTCOMES.json
  - packages/flutter/journey-map.json
  - packages/flutter/state-mapping.json
  - packages/flutter/endpoints/flutter-endpoint-inventory.json
  - packages/embedded/resource-ids.json
  - packages/embedded/contract-coverage.json (non-equivalence caveats)
  - interface-inventory.json (planned/blocked entries for alerts/registry views)
  - contracts/f01/vectors/v2/vectors.json (compact id/version/outcome summary)

Determinism: no timestamps, sorted keys, fixed separators — re-running with
unchanged inputs produces byte-identical output (the conformance checker
relies on this). The bundle is DATA ONLY; app.js renders it. Nothing here
calls a network, and no fixture is hand-copied into the GUI sources.

Run:  python3 build_gui_bundle.py <a4_dir> <backend_root>
Exit: 0 on success, 1 on any missing source/reference (never silently skips).
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

SOURCE_INPUTS: list[str] = [
    "packages/flutter/fixtures/EXPECTED_OUTCOMES.json",
    "packages/flutter/journey-map.json",
    "packages/flutter/state-mapping.json",
    "packages/flutter/endpoints/flutter-endpoint-inventory.json",
    "packages/embedded/resource-ids.json",
    "packages/embedded/contract-coverage.json",
    "interface-inventory.json",
]
FIXTURE_DIRS = ("positive", "negative", "documented", "mocks")

# ---- view registry: the 12 required A4-04 views (handoff doc A4-04 list) ----
VIEWS = {
    "onboarding": {
        "title": "Device / Sensor Onboarding",
        "handoff_ref": "A4-04 views: device/sensor onboarding",
        "summary": "Device identity, scopes, bindings and boot/session context as accepted by F01 (reference only). No enrollment endpoint exists at R12; this view previews identity fields and limits.",
        "fixture_ids": ["mock-health", "mock-integration-status"],
        "endpoint_paths": ["/api/v1/health", "/api/v1/integration/status", "/api/v1/sensors/registry", "/api/v1/sensors/mapping"],
        "state_mapping_refs": [],
        "resource_refs": ["pump_a", "pump_b", "vent_a", "vent_b"],
        "vector_kinds": ["telemetry", "heartbeat"],
        "planned_refs": ["M3-G01 users/roles/membership/tenant authentication & authorization"],
        "semantic_caveats": [
            "farm/plot are scope partition keys, NOT authentication (M3-G01 PLANNED)",
            "identity/scopes/bindings/boot/session reuse the accepted F01 reference (REFERENCE_OFFLINE_ONLY)",
            "no device enrollment/credential endpoint exists at R12",
        ],
    },
    "quality-freshness": {
        "title": "Sensor Quality / Freshness",
        "handoff_ref": "A4-04 views: quality/freshness",
        "summary": "Reading quality labels, freshness window (MAX_INPUT_AGE_SECONDS=600) and buffer readiness (6 readings). Stale or incomplete input is rejected, never screened as current.",
        "fixture_ids": ["pos-readings-batch-6", "neg-cycle-stale-buffer", "neg-readings-batch-empty", "mock-readings-batch-202-restart"],
        "endpoint_paths": ["/api/v1/readings/batch", "/api/v1/cycle"],
        "state_mapping_refs": ["workflow_status_vocabulary"],
        "resource_refs": [],
        "vector_kinds": ["telemetry"],
        "planned_refs": [],
        "semantic_caveats": [
            "quality is a data-quality label, not a calibration certificate",
            "stale readings (>600 s) or buffer <6 readings => 409, not silent defaulting",
            "lux != PPFD; MQ-135 != CO2; no tank percentage from float readings",
        ],
    },
    "history": {
        "title": "Readings History",
        "handoff_ref": "A4-04 views: history",
        "summary": "Batch ingestion (1..100 readings), 202-restart semantics and history endpoints. Historical rows stay attributable to their exact source/baseline.",
        "fixture_ids": ["pos-readings-batch-6", "mock-readings-batch-202-restart", "neg-readings-batch-empty"],
        "endpoint_paths": ["/api/v1/readings", "/api/v1/readings/batch"],
        "state_mapping_refs": [],
        "resource_refs": [],
        "vector_kinds": [],
        "planned_refs": [],
        "semantic_caveats": [
            "202 means accepted-for-processing/restart, not durable confirmation",
            "no client-side unit scaling; units are rendered as delivered",
        ],
    },
    "journeys": {
        "title": "Six Journeys (J1–J6)",
        "handoff_ref": "A4-04 views: six journeys",
        "summary": "J1–J6 workflow presets from the accepted journey map: open-field/greenhouse × plant-selected/recommend/monitor. Missing optional branches do not erase valid branches.",
        "fixture_ids": [
            "pos-j1-open-field-plant-selected-tomato", "pos-j2-open-field-recommend",
            "pos-j3-open-field-monitor-cucumber", "pos-j4-greenhouse-plant-selected-tomato",
            "pos-j5-greenhouse-recommend", "pos-j6-greenhouse-monitor-tomato",
            "pos-j6-irrigation-block", "pos-pre-planting-open-field",
            "mock-workflow-plan", "mock-workflow-evaluate-j2-rank",
        ],
        "endpoint_paths": ["/api/v1/workflow/evaluate", "/api/v1/workflow/monitor", "/api/v1/workflow/plan"],
        "state_mapping_refs": ["workflow_status_vocabulary"],
        "resource_refs": [],
        "vector_kinds": [],
        "planned_refs": ["M3-G06 six-journey integrated acceptance"],
        "semantic_caveats": [
            "crop models exist for tomato and cucumber only; unsupported crops never receive another crop's model",
            "workflow statuses: completed / monitoring_partial_without_image / monitoring_partial_disease_unavailable / monitoring_with_disease_result",
            "recommendation is decision support, never an executed action (recommendation != delivery)",
        ],
    },
    "soil-climate": {
        "title": "Soil / Climate",
        "handoff_ref": "A4-04 views: soil/climate",
        "summary": "Soil analysis (Rule1) and climate/light assessment branches with model-version provenance. Climate models are loaded for tomato/cucumber only at the R12 baseline.",
        "fixture_ids": [
            "pos-j1-open-field-plant-selected-tomato", "pos-j3-open-field-monitor-cucumber",
            "pos-j4-greenhouse-plant-selected-tomato", "pos-j6-greenhouse-monitor-tomato",
            "mock-workflow-monitor-disease-unavailable",
        ],
        "endpoint_paths": ["/api/v1/workflow/evaluate", "/api/v1/workflow/monitor", "/api/v1/models/crops"],
        "state_mapping_refs": [],
        "resource_refs": [],
        "vector_kinds": ["telemetry"],
        "planned_refs": [],
        "semantic_caveats": [
            "lux != PPFD (no generic conversion may claim photosynthetic flux)",
            "DLI requires the accepted trapezoid/coverage integration policy; incomplete days are never marked complete",
            "no invented scientific inputs, calibration values or thresholds",
        ],
    },
    "irrigation-advice": {
        "title": "Irrigation Advice",
        "handoff_ref": "A4-04 views: irrigation advice",
        "summary": "Rule4 dynamic irrigation advice (simulation) with blocking semantics. Advice is advisory: it never becomes a command from this GUI.",
        "fixture_ids": ["pos-j6-irrigation-block", "mock-irrigation-state-get", "neg-irrigation-state-missing-token", "neg-cycle-stale-buffer"],
        "endpoint_paths": ["/api/v1/workflow/monitor", "/api/v1/cycle", "/api/v1/irrigation/state"],
        "state_mapping_refs": ["workflow_status_vocabulary"],
        "resource_refs": ["pump_a", "pump_b"],
        "vector_kinds": [],
        "planned_refs": ["F03 command ledger / transactional outbox / ACK-result-expiry endpoints"],
        "semantic_caveats": [
            "tank-percentage policy stays BLOCKED/unavailable with discrete float-only evidence",
            "pump command != delivered volume; advice != delivery",
            "missing trusted-adapter token => 403 fail-closed (auth denial is not retryable by re-sending)",
        ],
    },
    "irrigation-accounting": {
        "title": "Irrigation Accounting (Pump A/B)",
        "handoff_ref": "A4-04 views: irrigation accounting",
        "summary": "Pump operation lifecycle (create/transition/acknowledge), confirmed dose and water accounting for the logical A/B pump resources — simulation only.",
        "fixture_ids": [
            "pos-pump-create", "pos-pump-transition-acknowledge", "pos-confirmed-dose",
            "mock-pump-create-created-envelope", "neg-pump-create-simulation-string",
            "neg-pump-create-both-water-sources", "neg-pump-create-missing-dose",
            "neg-pump-transition-bad-event-type", "neg-pump-transition-bool-version",
            "neg-confirmed-dose-zero-volume", "neg-confirmed-dose-invalid-token",
        ],
        "endpoint_paths": ["/api/v1/pump-simulation/operations", "/api/v1/pump-simulation/operations/{operation_id}/transitions", "/api/v1/pump-simulation/accounting", "/api/v1/irrigation/confirmed-dose"],
        "state_mapping_refs": ["pump_simulation_lifecycle", "water_accounting"],
        "resource_refs": ["pump_a", "pump_b"],
        "vector_kinds": ["command_pump", "result", "result_pump", "ack"],
        "planned_refs": [],
        "semantic_caveats": [
            "every pump envelope carries simulated:true, physical_pump_command:false, actuation_enabled:false",
            "flow volume != flow rate; V_ml = 1000N/K needs an explicit integration window and calibrated K",
            "ack/result are contract-level acknowledgments, not physical completion",
        ],
    },
    "windows-ab": {
        "title": "Ventilation Windows A/B",
        "handoff_ref": "A4-04 views: windows A/B",
        "summary": "Two independent ventilation windows (A/B) with initialize/transition/measurement semantics and day/night policy — simulation only, no motion authority.",
        "fixture_ids": ["pos-vent-initialize-window-a", "neg-vent-measurement-bool-value", "neg-vent-transition-unsupported-event"],
        "endpoint_paths": ["/api/v1/vent-simulation/initialize", "/api/v1/vent-simulation/operations", "/api/v1/vent-simulation/operations/{operation_id}/transitions", "/api/v1/vent-simulation/state"],
        "state_mapping_refs": ["vent_simulation_lifecycle"],
        "resource_refs": ["vent_a", "vent_b"],
        "vector_kinds": ["command_window_a", "command_window_b", "result_window_b", "ack_window_b"],
        "planned_refs": [],
        "semantic_caveats": [
            "servo command != achieved position (no closed-loop feedback at R12)",
            "windows A and B are independent logical resources; one never satisfies the other's results",
            "missing commissioned feedback cannot enable motion (Gate D NOT_VERIFIED)",
        ],
    },
    "camera-disease": {
        "title": "Camera Receipt / Disease Inference / Rule5",
        "handoff_ref": "A4-04 views: camera receipt/disease inference/Rule5",
        "summary": "JPEG upload receipt vs inference status distinction, Rule5 guidance, and the synchronous disease pipeline limits (tomato/cucumber only, 15 MiB image bound).",
        "fixture_ids": [
            "neg-disease-predict-unsupported-crop", "neg-disease-predict-bad-mime",
            "mock-workflow-monitor-with-disease", "mock-workflow-monitor-disease-unavailable",
            "mock-workflow-monitor-no-image", "neg-monitor-unsupported-crop-bad-mime",
            "neg-monitor-wrong-scenario", "neg-internal-disease-sanitized-503",
        ],
        "endpoint_paths": ["/api/v1/disease/predict", "/api/v1/workflow/monitor", "/api/v1/models", "/api/v1/rules/5/evaluate", "/api/v1/image-guidance/{crop_type}"],
        "state_mapping_refs": ["disease_pipeline"],
        "resource_refs": [],
        "vector_kinds": ["image_upload", "image_receipt", "capture_request", "capture_status"],
        "planned_refs": ["M3-G03 camera capture scheduling/durable storage/inference jobs"],
        "semantic_caveats": [
            "JPEG receipt != inference; a receipt proves durable storage only",
            "disease inference is synchronous at R12 (G03 async pipeline PLANNED)",
            "unsupported crop/model mismatch is rejected, never substituted with another crop's model",
            "no automatic disease treatment or physical actuation from advice",
        ],
    },
    "alerts": {
        "title": "Alerts",
        "handoff_ref": "A4-04 views: alerts",
        "summary": "Alerting has NO R12 endpoint: notification delivery is M3-G04 PLANNED. This view shows the planned surface, the Rule4 `alert` flag as the only R12-adjacent signal, and failure-vs-unavailable semantics.",
        "fixture_ids": ["neg-internal-cycle-500", "neg-internal-workflow-irrigation-500", "neg-internal-disease-sanitized-503", "mock-health"],
        "endpoint_paths": [],
        "state_mapping_refs": [],
        "resource_refs": [],
        "vector_kinds": [],
        "planned_refs": ["M3-G04 faults/alerts/notification delivery"],
        "semantic_caveats": [
            "unexpected internal/storage failures must not be disguised as ordinary unavailability",
            "no alert provider, scheduler or notification delivery exists at R12 (G04 PLANNED)",
        ],
    },
    "registry-lifecycle": {
        "title": "Component Registry / Lifecycle",
        "handoff_ref": "A4-04 views: component registry/lifecycle",
        "summary": "Registry inspection previews (components, model registry, crops) with lifecycle semantics. PREVIEW ONLY: no component upload, activation, replacement or rollback is performed here.",
        "fixture_ids": ["mock-components", "mock-integration-status", "mock-health"],
        "endpoint_paths": ["/api/v1/components", "/api/v1/models/registry", "/api/v1/models/crops", "/api/v1/models/reload"],
        "state_mapping_refs": [],
        "resource_refs": [],
        "vector_kinds": [],
        "planned_refs": ["M3-G05 component lifecycle hardening MOD-01..12"],
        "semantic_caveats": [
            "component management is preview only; no untrusted code upload or activation",
            "legacy rules 1-4 are archived compatibility, not used by the unified workflow",
            "full replacement/rollback executable acceptance is G05 PLANNED",
        ],
    },
    "system-health": {
        "title": "System Health",
        "handoff_ref": "A4-04 views: system health",
        "summary": "Service health, integration status and actuation-disabled posture as delivered by the R12 mocks: actuation_enabled=false, esp32_connected=false, models_loaded reflects the fixture state.",
        "fixture_ids": ["mock-health", "mock-integration-status", "mock-components"],
        "endpoint_paths": ["/api/v1/health", "/api/v1/integration/status", "/api/v1/components"],
        "state_mapping_refs": [],
        "resource_refs": [],
        "vector_kinds": [],
        "planned_refs": ["M5 release/deployment readiness"],
        "semantic_caveats": [
            "hardware_actuation_enabled=false and scientific_diagnosis_certified=false are fixture truths, not UI choices",
            "health 'ok' means process liveness only — no calibration or safety certification",
        ],
    },
}

# ---- scenario runner: J1–J6 presets + fault scenarios (fixture-driven) ----
SCENARIOS = {
    "J1": {"label": "J1 open-field, selected crop (plant)", "fixture_ids": ["pos-j1-open-field-plant-selected-tomato", "mock-workflow-plan"], "views": ["journeys", "soil-climate"]},
    "J2": {"label": "J2 open-field, recommend", "fixture_ids": ["pos-j2-open-field-recommend", "mock-workflow-evaluate-j2-rank"], "views": ["journeys"]},
    "J3": {"label": "J3 open-field, existing crop (monitor)", "fixture_ids": ["pos-j3-open-field-monitor-cucumber", "mock-workflow-monitor-no-image"], "views": ["journeys", "quality-freshness", "history"]},
    "J4": {"label": "J4 greenhouse, selected crop (plant)", "fixture_ids": ["pos-j4-greenhouse-plant-selected-tomato"], "views": ["journeys", "soil-climate"]},
    "J5": {"label": "J5 greenhouse, recommend", "fixture_ids": ["pos-j5-greenhouse-recommend"], "views": ["journeys"]},
    "J6": {"label": "J6 greenhouse, existing crop (monitor + irrigation)", "fixture_ids": ["pos-j6-greenhouse-monitor-tomato", "pos-j6-irrigation-block", "mock-workflow-monitor-with-disease"], "views": ["journeys", "irrigation-advice", "camera-disease"]},
    "fault-stale": {"label": "Fault: stale buffer / old readings (409)", "fixture_ids": ["neg-cycle-stale-buffer"], "views": ["quality-freshness", "irrigation-advice"]},
    "fault-unavailable": {"label": "Fault: disease branch unavailable (partial monitoring)", "fixture_ids": ["mock-workflow-monitor-disease-unavailable", "mock-workflow-monitor-no-image"], "views": ["camera-disease", "journeys"]},
    "fault-auth-denied": {"label": "Fault: missing/invalid trusted-adapter token (403)", "fixture_ids": ["neg-irrigation-state-missing-token", "neg-confirmed-dose-invalid-token"], "views": ["irrigation-accounting", "irrigation-advice"]},
    "fault-scope-mismatch": {"label": "Fault: cross-scope / blank scope conflict", "fixture_ids": ["neg-workflow-scope-conflict", "neg-workflow-blank-farm-scope"], "views": ["journeys"]},
    "fault-internal": {"label": "Fault: documented internal failure (500/503, not disguised)", "fixture_ids": ["neg-internal-cycle-500", "neg-internal-workflow-irrigation-500", "neg-internal-disease-sanitized-503"], "views": ["alerts"]},
    "fault-unsupported": {"label": "Fault: unsupported crop / bad MIME (rejected, never substituted)", "fixture_ids": ["neg-disease-predict-unsupported-crop", "neg-disease-predict-bad-mime", "neg-cycle-unregistered-crop"], "views": ["camera-disease", "journeys"]},
    "fault-invalid-boolean": {"label": "Fault: literal-boolean / type violations (rejected, no coercion)", "fixture_ids": ["neg-pump-create-simulation-string", "neg-vent-measurement-bool-value", "neg-pump-transition-bool-version", "neg-workflow-month-boolean"], "views": ["irrigation-accounting", "windows-ab", "journeys"]},
}

VECTOR_KIND_NOTE = "Compact summary of accepted F01 v3 vectors (contracts/f01/vectors/v2/vectors.json, read-only). Wire bytes live in the baseline; this GUI never re-canonicalizes."

# Logical presentation order (handoff-doc A4-04 order); bundle stores it explicitly
# because JSON key sorting is alphabetical, not semantic.
VIEW_ORDER = [
    "onboarding", "quality-freshness", "history", "journeys", "soil-climate",
    "irrigation-advice", "irrigation-accounting", "windows-ab", "camera-disease",
    "alerts", "registry-lifecycle", "system-health",
]


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def main(argv):
    if len(argv) not in (3, 4):
        print(__doc__, file=sys.stderr)
        return 2
    a4 = Path(argv[1]).resolve()
    backend = Path(argv[2]).resolve()
    # optional --out-dir=<dir> lets the conformance checker regenerate into a
    # temp dir and byte-compare WITHOUT touching committed artifacts.
    out_dir = a4 / "gui-prototype" / "fixtures"
    for extra in argv[3:]:
        if extra.startswith("--out-dir="):
            out_dir = Path(extra.split("=", 1)[1]).resolve()
    gui = a4 / "gui-prototype"
    out_dir.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []
    sources: dict[str, dict] = {}

    def note_source(rel: str):
        p = (backend / rel) if not rel.startswith("packages/") and not rel.startswith("interface-") else (a4 / rel)
        if not p.is_file():
            errors.append(f"missing source: {rel}")
            return None
        sources[rel] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}
        return p

    # ---- load lane-local canonical fixtures ----
    fixtures: dict[str, dict] = {}
    for d in FIXTURE_DIRS:
        dirp = a4 / "packages" / "flutter" / "fixtures" / d
        if not dirp.is_dir():
            errors.append(f"missing fixture dir: {dirp}")
            continue
        for f in sorted(dirp.glob("*.json")):
            rel = f"packages/flutter/fixtures/{d}/{f.name}"
            p = note_source(rel)
            if p is None:
                continue
            obj = load_json(p)
            fid = obj.get("fixture_id")
            if not fid:
                errors.append(f"fixture without fixture_id: {rel}")
                continue
            if fid in fixtures:
                errors.append(f"duplicate fixture_id: {fid}")
            if obj.get("classification") != "FIXTURE_ONLY":
                errors.append(f"fixture not FIXTURE_ONLY: {rel}")
            fixtures[fid] = obj

    expected_outcomes = None
    journey_map = state_mapping = endpoint_inventory = None
    for rel in SOURCE_INPUTS:
        p = note_source(rel)
        if p is None:
            continue
        obj = load_json(p)
        if rel.endswith("EXPECTED_OUTCOMES.json"):
            expected_outcomes = obj.get("outcomes", {})
        elif rel.endswith("journey-map.json"):
            journey_map = obj.get("journeys", {})
        elif rel.endswith("state-mapping.json"):
            state_mapping = obj.get("subsystems", {})
        elif rel.endswith("flutter-endpoint-inventory.json"):
            endpoint_inventory = obj.get("endpoints", [])
        elif rel.endswith("resource-ids.json"):
            resources = obj.get("resources", {})
        elif rel.endswith("contract-coverage.json"):
            coverage = obj
        elif rel == "interface-inventory.json":
            inv = obj

    # F01 vector summary (read-only baseline)
    vec_rel = "contracts/f01/vectors/v2/vectors.json"
    vec_p = backend / vec_rel
    if not vec_p.is_file():
        errors.append(f"missing source: {vec_rel}")
        vector_summary = {}
    else:
        sources[vec_rel] = {"sha256": sha256_file(vec_p), "bytes": vec_p.stat().st_size}
        vdata = load_json(vec_p)
        vector_summary = {
            v["id"]: {"selected_version": v["selected_version"],
                      "expected_outcome": v["expected_outcome"],
                      "rejection_category": v.get("rejection_category")}
            for v in vdata["vectors"]
        }

    if errors:
        print("BUILD FAILED:", file=sys.stderr)
        for e in errors:
            print(" -", e, file=sys.stderr)
        return 1

    # ---- validate view/scenario references ----
    view_errors: list[str] = []
    endpoint_paths = {e["path"] for e in endpoint_inventory}
    planned_names = {pl["name"] for pl in inv["planned_interfaces_no_r12_endpoint"]}
    for vid, v in VIEWS.items():
        for fid in v["fixture_ids"]:
            if fid not in fixtures:
                view_errors.append(f"view {vid}: unknown fixture {fid}")
        for ep in v["endpoint_paths"]:
            if ep not in endpoint_paths:
                view_errors.append(f"view {vid}: endpoint not in R12 inventory: {ep}")
        for sm in v["state_mapping_refs"]:
            if sm not in state_mapping:
                view_errors.append(f"view {vid}: unknown state-mapping subsystem {sm}")
        for rk in v["resource_refs"]:
            if rk not in resources:
                view_errors.append(f"view {vid}: unknown resource {rk}")
        for vk in v["vector_kinds"]:
            if vk not in vector_summary:
                view_errors.append(f"view {vid}: unknown F01 vector kind {vk}")
        for pr in v["planned_refs"]:
            if pr not in planned_names:
                view_errors.append(f"view {vid}: planned ref not in inventory (exact match required): {pr}")
        for fid in v["fixture_ids"]:
            if fid not in expected_outcomes:
                view_errors.append(f"view {vid}: fixture missing EXPECTED_OUTCOMES entry: {fid}")
    for sid, sc in SCENARIOS.items():
        for fid in sc["fixture_ids"]:
            if fid not in fixtures:
                view_errors.append(f"scenario {sid}: unknown fixture {fid}")
        for vid in sc["views"]:
            if vid not in VIEWS:
                view_errors.append(f"scenario {sid}: unknown view {vid}")
    if view_errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for e in view_errors:
            print(" -", e, file=sys.stderr)
        return 1
    if sorted(VIEW_ORDER) != sorted(VIEWS.keys()):
        print("VALIDATION FAILED: VIEW_ORDER does not match VIEWS keys", file=sys.stderr)
        return 1

    # ---- assemble deterministic bundle ----
    bundle = {
        "manifest": {
            "artifact": "gui-prototype/fixtures/bundle.js",
            "lane": "A4",
            "generator": "conformance/tools/build_gui_bundle.py",
            "baseline": "d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d",
            "deterministic": True,
            "classification": "FIXTURE_ONLY",
            "data_authority": "lane-local canonical fixtures only; nothing is hand-copied into GUI sources",
            "vector_note": VECTOR_KIND_NOTE,
        },
        "views": VIEWS,
        "view_order": VIEW_ORDER,
        "scenario_order": list(SCENARIOS.keys()),
        "scenarios": SCENARIOS,
        "fixtures": fixtures,
        "expected_outcomes": expected_outcomes,
        "journeys": journey_map,
        "state_mapping": state_mapping,
        "endpoint_inventory": endpoint_inventory,
        "resources": resources,
        "f01_vector_summary": vector_summary,
        "planned_interfaces": inv["planned_interfaces_no_r12_endpoint"],
        "blocked_capabilities": inv["blocked_capabilities"],
        "non_equivalences": next(
            (t["non_equivalences_enforced"] for t in coverage["topics"]
             if t["topic"] == "sensor_quantity_unit_quality_mapping_science_limits"), []),
    }
    bundle_js = "window.A4_GUI_BUNDLE = " + json.dumps(bundle, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + ";\n"
    (out_dir / "bundle.js").write_text(bundle_js, encoding="utf-8")

    man = {
        "artifact": "bundle-manifest.json",
        "generator": "conformance/tools/build_gui_bundle.py",
        "deterministic": True,
        "baseline": bundle["manifest"]["baseline"],
        "inputs": dict(sorted(sources.items())),
        "outputs": {
            "fixtures/bundle.js": {"sha256": hashlib.sha256(bundle_js.encode()).hexdigest(),
                                   "bytes": len(bundle_js.encode())},
        },
        "counts": {
            "views": len(VIEWS), "scenarios": len(SCENARIOS), "fixtures": len(fixtures),
            "endpoints": len(endpoint_inventory), "f01_vectors": len(vector_summary),
        },
    }
    (out_dir / "bundle-manifest.json").write_text(
        json.dumps(man, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK bundle views={len(VIEWS)} scenarios={len(SCENARIOS)} fixtures={len(fixtures)} "
          f"endpoints={len(endpoint_inventory)} vectors={len(vector_summary)} sources={len(sources)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
