# AgriSense AI — Phase 1–6 Final Report (2026-11-20)

Branch: `arena/38ada4cb-agrisence` · HEAD: `42678cf` (see git log for details)
Verdict: Gate05 NOT approved. No Gate06/07 started.

## Phase 1 — Audit

Audit complete (see `docs_unified/04_KNOWN_LIMITATIONS_AND_GATES_AR.md` for the
original baseline). All 6 journeys wired: open_field & greenhouse ×
plant_selected_crop / recommend_crop / monitor_existing_crop.

## Phase 2 — Comprehensive crop catalog

18 crops in `config/profiles_dynamic_draft.json` (tomato, cucumber + 16
research-backed): wheat, maize, potato, pepper, eggplant, lettuce, onion,
faba_bean, strawberry, melon, watermelon, grapes, citrus, mango, guava,
date_palm.

- 2 shipped crops preserved verbatim (metadata/weather/soil criteria added)
- 16 new (1 open-field-only each; 5 also greenhouse)
- reference_registry: 40 entries, all unverified
- Validator: valid=True, errors=0, warnings=59, production_ready=False

## Phase 3 — Rule 2 rebuild

Comprehensive engine `rules/rule2_comprehensive.py`, registered as plugin
`rule2_comprehensive_v2` (`rule2-comprehensive-v2.0.0`).

- Soil: ph (range), ec (maximum_threshold), soil_moisture (range), soil_temperature (range)
- Greenhouse: air_temperature/air_humidity (stage×period), co2_ppm, dli_mol
- Open field: weather_temperature (optimal/stress bands)
- Weights: open_field ph 0.30 / ec 0.22 / moisture 0.20 / temp 0.08 / weather 0.20
- Weights: greenhouse ph 0.22 / ec 0.20 / moisture 0.13 / temp 0.05 / air 0.22 / RH 0.05 / CO2 0.08 / DLI 0.07
- Score semantics: complete only when all criteria evaluated; partial otherwise
- `final_index` = coverage-adjusted weighted mean (0..100)
- Actual recommendations: top-5 suitable/needs_adjustment crops (advisory)

## Phase 4 — Rule 3 / Rule 4 / Rule 5

- Rule 3 (greenhouse): unchanged, lux_series → ppfd via light_conversion (spectrum-dependent, estimated)
- Rule 4 (irrigation): unverified peat_perlite/capacitive_calibrated threshold kept
  blocked; dose config documented (runtime-only, `irrigation.dose_policy`)
- Rule 5 (disease): unchanged; no files modified

## Phase 5 — Modularity contracts

- ESP32 telemetry contract: `iot/contracts.py` (schema_version 1.0)
- ESP32 adapters: disabled (production) + simulated (test); never actuate
- Controllers: `controllers/base.py` — IrrigationController / VentilationController (recommendation-only V1)
- Flutter/Dart handoff: `docs_disease/FLUTTER_HANDOFF.md`
- Rule 2 lifecycle: pinned artifact + plugin registration per `services/core_component_registry.py`

## Phase 6 — Verification

- `394 passed, 1 warning in 8.84s` (308 in tests/ + 86 in tests_disease/)
- Stale expectations were updated honestly; no threshold or weight was
  adjusted to silence a failing test.

## Gate05 review package

See `_GATES/_GATES/GATE05_ACCEPTANCE/GATE05_OWNER_REVIEW_PACKAGE/`

## Final notes

No agronomist sign-off, no production-readiness, no verification of local
thresholds, no physical actuation, no multi-day weather forecast — by design.
