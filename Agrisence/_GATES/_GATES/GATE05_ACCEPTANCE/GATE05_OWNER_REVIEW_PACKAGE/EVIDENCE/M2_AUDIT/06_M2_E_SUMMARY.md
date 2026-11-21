# M2 — Research + Profile-Data + Engine Corrections: Evidence Summary

Date: 2026-11-21
Branch: arena/38ada4cb-agrisence (code base d2f229f, M1 evidence bundle at b4c6914).
Software-only; no live network calls; no production deployment; no agronomic certification.

## Summary
- **M2-A (audit)** — see `01_M2_A_AUDIT.md`. Gaps confirmed: 18-crop catalog (cereals-dominated; wheat/maize archived-legacy policy not implemented), no season/region active factors, no piecewise-continuous scoring, optional aux fields (salinity/tds) unused by Rule2, Rule1 completeness forced "partial" on optional fields, EC semantics not carried, no M2 tests.
- **M2-B (research)** — `config/profiles_dynamic_draft.json` rebuilt to schema 2.1.0 from published research (URL-bearing `reference_registry` with 30 entries, ALL `verified: false`). 18 active crops (vegetables/fruits/others — wheat/maize archived legacy) + 2 archived crops; per-crop open_field + greenhouse ranges (pH/EC/moisture/temp/air/CO2/DLI) + weather optimal/stress anchors; metadata with preferred_months/supported_regions/planting_season/frost_sensitive/data_status. See `02_M2_B_RESEARCH.md`.
- **M2-C (engine)** — `rules/rule2_comprehensive.py` + `services/preplanting_service.py` (shared, unpinned module code; engine = active-plugin dependency via `rule2_comprehensive_v2`). Piecewise-continuous weather scoring between declared optimal/stress anchors; binary base map for soil/greenhouse criteria; EC yield-loss-onset semantics carried into the criterion; per-field provenance classifications (scored / contextual_modifier / optional_missing / required_missing / invalid_or_stale / redundant_correlated / not_applicable / research_unsupported); season/region advisory factors (contextual, never scored); service-level completeness semantics (required core fields vs optional aux fields, never force partial) and `context.season_region` block. See `03_M2_C_ENGINE.md`.
- **M2-D (tests)** — `tests/test_p2_profile_data_and_engine.py` (13 tests) + full suite 640 → **653 passed**. See `04_M2_D_TESTS.md`.
- **M2-E (evidence)** — `05_m2_evidence.json` (machine capture: source_integrity SHA-256 of pinned artifacts vs changed files; profile validator output; counterfactual weather-score ladder (5°C/15°C/25°C/36°C); archived-crop exclusion; out-of-season/out-of-region garlic); `raw_pytest_output.txt` (653 passed).

## Honest limits
- No crop, reference, or threshold is marked `verified: true`; every agronomic range remains a research estimate pending local lab validation. Profile validator: `valid: true`, `production_ready: false` (51 warnings: 30 reference_unverified + 20 unverified_crop + 1 threshold_unverified; 0 errors).
- Rule1 completeness semantics are surfaced in the service layer (`context.completeness`), because the pinned Rule1 artifact (`rules/rule1_soil_analysis.py`, sha256 ca8d32c6…) is byte-identical to the reviewed builtin (registry rule1=team_v1_2_4) — changing the pinned artifact would require a new human-reviewed plugin registration + activation, an explicit human action; the service-level detail is honest about this.
- Season/region context is available through the direct engine path (evaluate_crops(context={month, farm_region})) and through the service `context.season_region` block; per-crop engine output via the active plugin path reports season `not_declared` until the plugin is re-registered to pass context through — this is the honest contract, never silent.
- Greenhouse EC (coco/peat/rockwool substrates) reports insufficient_data (media restriction — only mineral_soil EC is scored) — honest, not a failure.
- Archived crops (wheat/maize) are excluded from every scoring path; legacy identifiers are preserved for API compatibility; they are not scored and are never silently eligible.
- Rule 3/4/5 are not invoked during pre-planting; Rule3/4 monitoring contracts preserved; no physical actuation; no planting clearance; no agronomic certification; advisory only.

## Evidence captured (M2-E)
`05_m2_evidence.json` — captured_at 2026-11-21; HEAD b4c6914 (code d2f229f); environment (linux test sandbox, offline); source_integrity (pinned artifacts verified byte-identical, engine/service/profile files recorded by SHA-256); profile_validation (valid=true, production_ready=false, 0 errors, 51 warnings); counterfactual ladder (tomato weather 5°C→0.0/80.0; 15°C→0.5/90.0; 25°C→1.0/100.0; 36°C→0.0/80.0; each 1:1 to criterion_score); archived exclusion (wheat/maize: crop_disabled); garlic out-of-season/out-of-region advisories.
