# M2-A Audit — Dynamic Rule2 Engine: Current State, Gaps, and Requirements

Date: 2026-11-21
Scope: pre-planting Rule1 (soil) → Rule2 (crop suitability) path, Open Field + Greenhouse, six workflows.
Evidence: code inspection (rules/, services/, api/, config/), M1 evidence bundle, full test suite (640 passed at HEAD b4c6914).

## 1. Architecture summary (as audited)
- Rule1 (`rules/rule1_soil_analysis.py`): parses/normalizes soil payloads (measurements or raw Modbus registers), validates ranges (moisture 0–100%VWC, temp −40–80°C, EC 0–20000 µS/cm, pH 3–9, NPK 0–2999 mg/kg, salinity/tds unbounded), tag-quality timestamp staleness (default max_age 1800 s), and reports `completeness` complete/partial and `npk_interpretation` (ec_derived_placeholder vs device_reported_unverified vs independent_sensor vs lab_tested). 2019 ZTS-3002 register map (0x0000–0x0008) applied for raw registers. `soil_type`/`growing_medium` never inferred; `npk_mode` not fabricated.
- Rule2 (`rules/rule2_comprehensive.py`): per-crop suitability scoring. OPEN_FIELD_WEIGHTS {ph:.30, ec:.22, soil_moisture:.20, soil_temperature:.08, weather_temperature:.20}; GREENHOUSE_WEIGHTS {ph:.22, ec:.20, soil_moisture:.13, soil_temperature:.05, air_temperature:.22, air_humidity:.05, co2_ppm:.08, dli_mol:.07}. Binary status map {suitable_per_available:1.0, needs_adjustment:0.5}. Coverage-adjusted weighted mean `final_index`; `score` only when no applicable criterion missing; `partial_score` = mean across evaluated.
- Pre-planting orchestration (`services/preplanting_service.py`): environment validation → soil build → medium validation vs enabled crops' allowed_media → weather resolution (injected wins w/ provenance; raw legacy raw → provisional; neither → unavailable; only open_field passes weather to Rule2) → greenhouse observation validation (OBSERVATION_BOUNDS keys only, validate_observation_payload, _validate_greenhouse_selectors) → evaluate_crops (target_crop / all crops). Returns api_version/workflow/environment/results/context/scope/actual_crop_recommendations/weather_*/profile_validation/safety.
- Weather (`services/weather_provider.py`): resolve_weather() precedence = explicit injected > request weather_source > app config > honest missing. Freshness checked (default 24h), future-dated rejected, units validated (°C), temperature range −50..65°C, provenance reported {source, provider, fetched_at, freshness_s, units, origin}. `weather_scoring_eligible` = the single eligibility contract (M1-A): fresh+unit-verified+provenance+in-range+finite. Provisional raw legacy (no timestamp/status) → eligible=True, provisional=True — never verified.
- Outdoor screening (`services/outdoor_weather_screening.py`): qualitative risk flags only, not scored; never planting clearance.
- Profiles (`config/profiles_dynamic_draft.json`, schema 2.0.0): 18 crops (see below), 40 reference entries; crops carry metadata (display_name, scientific_name, category, lifecycle, planting_season, enabled, data_status, supported_environments) + environments → allowed_media + measurements (ph/ec/soil_moisture/soil_temperature with methods/status/interpretations/reference_ids) + weather.temperature_c {optimal, stress_min, stress_max, source_ids} (open_field) + environmental_requirements (greenhouse: air by stage/period + co2_ppm/dli_mol). No season/region scoring logic exists anywhere in the engine or profiles (metadata only).
- Six workflows: pre-planting (recommend_crop / plant_selected_crop) via Rule1+Rule2; monitoring (monitor_existing_crop) via greenhouse Rule3/4 climate cycle + Rule4 irrigation simulation (software-only) + optional disease inference. M1 security/scope guarantees: trusted irrigation auth, read-only state, per-farm timezone, scope isolation, approval gates.

## 2. 18-crop catalog (as audited)
cucumber, tomato, wheat, maize, potato, pepper, eggplant, lettuce, onion, faba_bean, strawberry, melon, watermelon, grapes, citrus, mango, guava, date_palm.
- Categories: vegetables 9 (cucumber, tomato, potato, pepper, eggplant, lettuce, onion, faba_bean-legume, strawberry-fruit, melon-fruit, watermelon-fruit, grapes-fruit, citrus-fruit, mango-fruit, guava-fruit, date_palm-fruit) — 2 cereals (wheat, maize) dominate agricultural output context: wheat & maize = Egypt's largest field crops.
- wheat: 1 environment (open_field), no greenhouse; maize: open_field only, no greenhouse, no environmental_requirements.
- Greenhouse-supported (open+greenhouse): cucumber, tomato, pepper, eggplant, lettuce, onion, strawberry, melon, watermelon. open_field-only: wheat, maize, potato, faba_bean, grapes, citrus, mango, guava, date_palm (9 crops).
- ALL reference_ids point at 40 registry entries, ALL crops use "legacy_profile_text"/placeholder-source ids for many measurements (e.g. tomato open_field ph/ec reference "tomato.open_field.ph.legacy_source" / "tomato.open_field.ec.legacy_source"). 36 of 40 registry entries are `verified: false` / `legacy_profile_text`. ZERO entries carry a real URL verification today except the screening file's urls (not included in registry).
- Wheat/maize/faba_bean have no greenhouse suitability data; potato/faba_bean/grapes/citrus/mango/guava/date_palm similarly open_field only.

## 3. Gaps (AC-1..AC-10 mapping)
- AC-1: wheat/maize-heavy; no vegetables/fruits swap despite Egypt's major vegetable/fruit output (tomato >6.5 MT, onions ~3.2 MT, potatoes ~5.5 MT, cucumbers, eggplant ~1.8 MT, peppers ~1.0 MT, strawberries ~0.7 MT, melons, watermelons); cereals archived-or-justified policy not implemented. Legacy identifiers wheat/maize exist but no aliases/archived-profile policy.
- AC-2: all active scored criteria have registry reference_ids, but 36/40 are `legacy_profile_text`/unverified placeholders; no URL/method/page traceability; no test detecting unsupported active scoring criteria in the engine.
- AC-3: Rule2 uses received_but_unused? No — engine never reads TDS/Salinity at all; salinity/tds register values in Rule1 are produced but unused by Rule2 (closed: ac-3 says Rule2 uses available Rule1 measurements — not currently satisfied for salinity/tds; npk values also unused by Rule2 by design).
- AC-4: TDS/Salinity absent never blocks/penalizes — currently satisfied trivially (not read at all), but "method-aware" and EC-derived dedupe/never-double-counted is NOT implemented; four presence combos not tested.
- AC-5: current+forecast weather contributes to decisions — only current snapshot (open_field temperature) is scored (advisory). Forecast usage is explicitly out (not fabricated); but season/region is not an active factor anywhere; open-field weather is temperature-only. Greenhouse: external weather = advisory/not internal (enforced).
- AC-6: greenhouse indoor temp/RH/CO2/DLI integrated — YES in Rule2 (air_temperature/air_humidity/co2_ppm/dli_mol criteria), but requires stage/period; `_air_criterion` stage unknown → insufficient_data; no Iglob→PPFD/DLI conversion in pre-planting path (good); no explicit Iglob field handling in greenhouse observations (only OBSERVATION_BOUNDS keys; i.e., dli_mol is accepted as-is — that is NOT a conversion, fine). But: Stage/period required for air metrics; observations missing → every air criterion insufficient (good, honest).
- AC-7: crop-specific visitation ranges exist per profile (ph/ec/moisture/temp band; air t/rh/co2/dli); NOT piecewise-linear/continuous — binary suitable/needs_adjustment only; no season/region active factors; no region logic at all.
- AC-8: counterfactual tests exist (M1) but not per-criterion/per-input; no season/region/TDS-Salinity counterfactuals.
- AC-9: six workflows preserved + M1 invariants — confirmed at HEAD (640 tests pass); changes must not break this.
- AC-10: no M2 defects fixed yet; evidence not pushed.

## 4. Input-to-decision traceability (current state)
| Input | Rule1 | Rule2 scoring | Rule2 context | Report output |
|---|---|---|---|---|
| ph | validated (3–9) | ph criterion (range + methods + media) | soil_context | criteria.ph |
| ec | validated (0–20000 µS/cm) | ec criterion (max threshold + methods) | — | criteria.ec |
| soil_moisture | validated (0–100 %VWC) | soil_moisture criterion (range + methods) | — | criteria.soil_moisture |
| soil_temperature | validated (−40–80 °C) | soil_temperature criterion (range) | — | criteria.soil_temperature |
| salinity (raw) | validated (unbounded, sensor_unit) | NOT READ (ignored) | — | NOT in report (gap) |
| tds (raw) | validated (unbounded, sensor_unit) | NOT READ (ignored) | — | NOT in report (gap) |
| NPK (raw/ec_derived_placeholder) | read + labeled low confidence | NOT READ (by design) | npk_interpretation | rule1.npk_interpretation |
| weather (current snapshot) | — | open_field temperature criterion (advisory, provisional if legacy) | weather_assessment | context.weather_assessment |
| greenhouse observations (air_temperature/air_humidity/co2_ppm/dli_mol) | — | air/co2/dli criteria (stage/period aware) | weather_assessment advisory | criteria; context.greenhouse_observations |
| season/region | — | NOT READ | NOT READ | NOT in report (gap) |
| soil_type | passed through; no rules | NOT READ | context.soil_type | profile_validation |
| growing_medium | validated vs allowed_media | medium check in criteria | context.growing_medium | profile_validation |
| measurement_methods | — | method provenance per criterion | — | criteria.*.method |
| target_crop | — | filters candidates | — | actual_crop_recommendations |

## 5. Key design decisions made for M2 (must preserve)
- M1 invariants, trusted irrigation auth, read-only state, per-farm timezone, scope isolation, weather freshness/unit validation, Rule4 simulation-only, Rule5 disease contracts, component provenance/integrity — all preserved.
- Rule3/Rule4/Rule5 monitoring independence maintained (monitoring journeys must NOT trigger pre-planting recommendation; pre-planting must not invoke Rule4/Rule3).
- Cereals (wheat/maize): deprecated from active scoring; archived as legacy with compatibility alias; NOT silently erased; disease/climate model support remains limited to cucumber/tomato.
- No physical actuation; no planting clearance; no agronomic certification.

## 6. Rule1 completeness edge case
- `completeness` is "partial" when any of {moisture, temp, ec, ph, nitrogen, phosphorus, potassium, salinity, tds} is missing — salinity/tds missing make completeness "partial" even though they are optional for Rule2. This is misleading (gap): presence of optional fields should not force partial completeness. M2-C must redefine Rule1 completeness conservatively (required sensor fields vs optional auxiliary fields).
