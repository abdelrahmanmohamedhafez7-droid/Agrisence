# M2 Remediation Evidence — Rule 2 B1–B7

**Date:** 2026-11-20 | **Branch:** `arena/38ada4cb-agrisence` | **Target:** PR #1
**Verified against (closeout):** implementation-commit `5124748` (“M2 final: surface humidity advisory in caller exposure record”; 735 tests passing at final tested SHA, raw log in `M2_verification/`). Closeout chain: `851eb25` (733) → `9e4ca4f` (734, RH/heat relabel) → `efa2d81` (runner honesty) → `5124748` (735, caller-record advisory). Runner tooling commit: `efa2d81` (engine untouched).
**Status:** Remediation applied to the M2 line — not a new feature branch; advisory-only throughout.

This file documents the **honest gaps remaining** in the M2 remediation of the
independent review findings (B1–B7). Every claim is bounded to what was
implemented and verified in this branch. No crop is agronomically verified; no
planting clearance is authorized; no actuation is executed.

---

## B1 — Single-policy never says "scored" without evidence (IMPLEMENTED)

- Per-field applicability classifies `ph`, `ec`, `soil_moisture`, `soil_temperature`,
  `salinity`, `tds`, `nitrogen`, `phosphorus`, `potassium`, `growing_medium`,
  `soil_type`, `completeness`, `stage`, `period`, `season`, `region`,
  `season_region_eligibility`, and every weather sub-field individually
  (`air_temperature_c`, `relative_humidity_pct`, `precipitation_mm`,
  `wind_speed_kmh`, `hourly_forecast`, `forecast_exposure`).
- `scored` is only assigned when the corresponding criterion status ∈ the
  scored-set **AND** `criterion_score is not None` **AND** the field is in the
  engine's evaluated-set. Any other state is reported as
  `required_missing` / `invalid_or_stale` / `research_unsupported` /
  `optional_missing`, never as `scored`.
- Unstructured scalar readings (raw float / missing keys) are classified as
  `invalid_or_stale`, never silently scored.
- NPK: independent measurement (`independent_measurement=true`) →
  `contextual_modifier` ("Indicative only; never fertilizer-dosing
  guidance"). EC-derived / unverified device registers → `not_applicable`
  with an explicit unsupported-method reason.
- Raw salinity/TDS without EC → `research_unsupported` (no calibrated mapping).
- **Verified:** `tests/test_m2_b2_b4.py`, `tests/test_p2_profile_data_and_engine.py`
  (`test_field_provenance_classified_per_field`).
- **Honest limit:** The classification is semantic, not an agronomic
  approval. "scored" means the criterion was evaluated and produced a
  transparent 0..1-ish score, not that the crop is suitable.

## B2 — Provider-resolved weather reaches Rule 2 (IMPLEMENTED)

- `services/preplanting_service.py` now forwards provider-resolved weather
  (`weather_source=fixture|http`) to Rule 2 **even when no explicit request-level
  weather object is supplied** — previously this silently dropped fixture-based
  scoring.
- Open-field weather is scored against crop-specific optimal/stress bands
  (`piecewise_linear_declared_band`). Greenhouse outdoor weather is forwarded
  as **advisory context only** (`contextual_modifier`), never scored, never
  used as an indoor substitute.
- `hourly_forecast` / `forecast_exposure` are advisory-only derived features
  (24h max/min/mean temp, frost/heat proxy hours, precipitation hours, max
  wind) — NEVER suitability scores.
- Legacy raw numeric weather (no timestamp/status) is passed through unchanged
  and remains `provisional_unverified` (never a verified score).
- **Verified:** `test_open_field_provider_weather_is_scored_not_dropped`,
  `test_greenhouse_provider_weather_is_advisory_never_scored`.
- **Honest limit:** The fixture provider is a deterministic local test
  provider, not a credentialed live-data provider. Live HTTP providers remain
  untested (no sandbox credentials). For `http` source, a failed/absent
  provider resolution reports the honest failure — it does not fabricate a
  reading.

## B3 — Critical-stress honesty (IMPLEMENTED)

- Dynamic criterion scoring from profile-declared anchors (not binary bands).
  Critical stress (criterion at declared stress boundary) caps the
  `final_index` at **50.0** (`raw_final_index` preserved) and sets
  `status=critical_stress_advisory`.
- Per-criterion `critical` flag + `critical_criteria` list propagated to the
  result.
- Scoring only from profile-declared anchors; no invented thresholds.
- **Verified:** tomato at 5°C → `critical_stress_advisory`,
  `final_index=50.0`, `critical_criteria=["weather_temperature"]`; healthy
  25°C → 100.0; 36°C (above stress_max) → 50.0 critical.
- **Honest limit:** The 50.0 cap is a deterministic design choice documented
  in the engine, not an agronomic threshold. The critical-stress cap applies
  to the final index only; per-criterion scores remain visible.

## B4 — Season/region ACTIVE integration (IMPLEMENTED)

- Engine-side `_season_region_integration` applies a **conservative
  feasibility gate**:
  - `region_unsupported` (declared supported_regions exist and farm region is
    not among them) → `feasible=False`, `recommendation_feasibility=
    "not_recommended_region"`, **excluded from `actual_recommendations`**.
  - Annual outside declared preferred months → `not_recommended_season`,
    excluded from recommendations.
  - Perennial out-of-season → `feasible=True` with honest advisory warning.
  - `not_declared` → no gate (honest unverifiable).
- B4 root constraint: the pinned plugin `rule2_comprehensive_v2` exposed no
  `context` kwarg. **The v2 plugin is not re-registered.** Instead a NEW,
  review-trusted local plugin `rule2_comprehensive_v3` was registered via the
  documented component-swap procedure — NOT a silent re-registration of the
  pinned artifact. `team_v1_2_4` (legacy) and `rule2_comprehensive_v2` (prior
  comprehensive plugin) remain registered for rollback; both preflight green.
- Service propagation: `_resolve_season_context` prefers **trusted farm
  config** (timezone → local month; region) over arbitrary unverified user
  text. Request-declared month/region is used as a fallback and honestly
  labeled `caller_declared_unverified`.
- `season_region` block now exposes `month_source`, `farm_region_source`,
  `farm_region_trusted` provenance.
- **Verified:** `test_out_of_season_annual_crop_excluded_from_recommendations`,
  `test_unsupported_region_excluded_from_recommendations`,
  `test_perennial_out_of_season_remains_feasible_with_advisory`,
  `test_season_region_provenance_is_exposed`.
- **Honest limit:** Trusted farm location (`config/farm_locations.json`) ships
  with a smaller set of farms than the 18 supported crops. Where the farm is
  not in the trusted config, month/region are caller-declared and honestly
  labeled unverified — no silent "trusted" elevation.

## B5 — Package honesty (IMPLEMENTED)

- `NPK` context: independent (`independent_measurement=true`) →
  `contextual_modifier` labeled "Indicative only; never fertilizer-dosing
  guidance". EC-derived placeholder / unverified device registers →
  `not_applicable`.
- Salinity/TDS without EC → `research_unsupported` (no calibrated mapping).
- Weather sub-fields are classified as advisory context, never scored.
- **Verified:** `test_field_provenance_classified_per_field` plus B2/B4 sets.
- **Honest limit:** No NPK/EC calibrated mapping exists in this branch; any
  NPK value reported is explicitly indicative, not a dosing prescription.

## B6 — Research-verify registry (IMPLEMENTED)

- Every reference in `reference_registry` re-verified against the page it
  claims to cite. Each registry entry is honestly marked `verified=False`
  (no crop is agronomically verified). Corrections applied:
  - Onion entries now cite **UMN Extension (onion-specific)** for pH 6.0–7.0 and
    **OSU Extension** for germination 50–95°F (10–35°C) — formerly an allium/
    garlic blog and a dead ACES URL respectively.
  - Pepper + eggplant temp entries now cite **OSU Extension** (the actual
    table) — formerly a dead ACES URL.
  - Strawberry entry now notes that the greenhouse blog is **advisory-only**
    (not an agronomic certification, not an open-field citation).
  - Grapes now cites **UMass Amherst Extension** (labrusca pH 5.5 / vinifera
    6.5) — formerly a generic blog.
  - Citrus source replaced with **UFl/UF IFAS Extension** — formerly a market
    blog.
  - Date palm now cites a **Wiley/Land Degradation & Development review** and
    the pH is stated as 8–10 (not 8–11).
  - Date palm profile pH band corrected 8.0–11.0 -> 8.0–10.0 and watermelon
    corrected 6.0–6.8 -> 6.0–6.6 so that no profile pH band exceeds the range
    its cited source claims (P1-A; `test_profile_pH_band_never_exceeds_cited_source_range`).
  - Sweet potato now cites **Hawai'i Extension** — formerly a blog.
  - Faba bean now cites the **NRCS Fava Bean Plant Guide** (germination
    60–65°F, growth 65–85°F) with a broader pH note.
  - Mango + guava sources confirmed to match their descriptions.
  - Lettuce sources confirmed to match (UMN 6.0–6.8; NCSU vegetative 60–65°F,
    pH 6.0–6.7).
- `tests/test_b6_reference_registry.py` pins the structural validity of every
  entry, that no entry is marked `verified=True`, the corrected URLs/publishers,
  and that every `reference_ids` entry used by any profile exists in the
  registry.
- **Honest limit:** Several credible extension pages are **bot-protected** and
  could not be fetched during this remediation (e.g., Ontario Ministry of
  Agriculture for tomato/pepper, Clemson HGIC, Oregon State cucumber). Those
  references are retained from the prior M1/M2 audit with `verified=False`
  and their original review_note; they are NOT re-verified in this session.

## B7 — Evidence refresh + honest limitations visible (THIS PHASE)

- Refreshed test report below; PR #1 body re-written with the honest gaps.
- **Explicit limitations remaining** (bounded, no compensating claims):

  1. **18-crop × environment matrix — RUN** (`M2_verification/coverage_matrix.json`,
     regenerated at `5124748`). All 18 crops across each supported environment
     at current bands (nominal fresh evidence; see §Final test state). Eggplant
     and date_palm (open-field) and eggplant (greenhouse) show `needs_adjustment`
     because the nominal soil temperature (19°C) sits below their declared
     soil_temperature band (eggplant 24–32°C; date_palm 20–35°C) — not a coverage
     or availability defect. Greenhouse obs coverage: 100% for the 9
     greenhouse-supported crops; 9 open-field-only crops report
     `unsupported_environment` honestly (excluded, never silently escaped).
     Additionally, the **common-farm recommendation evidence**
     (`M2_verification/common_farm_evidence.json`, produced by
     `M2_verification/_common_farm_runner.py` at `5124748`) exercises the real
     `/api/v1/workflow/evaluate` journey with one common honest input set across
     every crop: open-field top-5 = cucumber, faba_bean, grapes, onion, pepper
     (all 100.0); greenhouse top-5 = cucumber, pepper, tomato (100.0), eggplant
     (98.8, needs_adjustment), strawberry (91.2, needs_adjustment); wheat/maize
     excluded as `crop_disabled`. Seven counterfactuals — five informational-only
     (external RH, incompatible-unit precip, unitless generic wind, independent
     NPK, greenhouse structural context) all verified **unchanged**; two
     decision-input (soil moisture out of band, greenhouse RH out of band) all
     verified **CHANGED** — pass the hard acceptance check (SystemExit on
     failure). Excludes the same 9 greenhouse-unsupported crops
     (`unsupported_environment`) honestly.
  2. **Live HTTP provider** — untested. Credentialed live-weather endpoints
     are not exercised in this sandbox. The `http` provider path is exercised
     only with a controlled failure (returns honest failure, never a
     fabricated reading).
  3. **No agronomic verification** — all 18 crops remain `provisional_unverified`.
     No crop is certified, and no planting clearance is authorized.
  4. **No NPK calibration** — NPK values are indicative-only context, never
     dosing guidance.
  5. **EC is not ECe** — direct device EC is not automatically ECe saturated
     paste; Rule 2 refuses comparison when method doesn't match.
  6. **Season/region trusted-farm set is small** — trusted farm locations
     for the 18 crops are not all present (only generic defaults). Untrusted
     farms fall back to honest caller-declared provenance.
  7. **Greenhouse internal readings remain authoritative** — outdoor weather
     is advisory context only.
  8. **Legacy pinned artifacts (`rule1_soil_analysis.py`,
     `rule2_crop_suitability.py`, `rule2_comprehensive_v2` plugin, registry)
     are kept pinned and byte-identical** except for the `core_component_registry.json`
     (component-swap activation) and, by design, the new v3 plugin. v2 is
     retained for rollback and is NOT silently re-registered.

---

### Source integrity (M1/M2 lineage, honest accounting)

`sha256sum -c SHA256SUMS.txt` on this working tree yields 26 failures out of
~200 entries; all 26 are accounted for and NOT defects of this working tree:
- 8 entries fail on the branch base commit `d80f903` itself (pre-existing
  mismatch against the original ZIP manifest — not introduced by this branch):
  `data_collection/api_manager.py`, `docs_disease/RULE5_EVIDENCE_MATRIX_V1_4.csv`,
  `models/tomato/v1/class_names.json`, `models/tomato/v1/original_streamlit_app.py`,
  `rules/common.py`, `rules/rule4_dynamic.py`, `tests/test_api_controller_routing.py`,
  `tests/test_common.py`.
- 18 entries fail because of intentional, reviewed modifications on this branch
  (M2 remediation commits `e24b4e9` and earlier M1/P0 commits, plus the current
  working-tree P0/P1 deltas): `api/app.py`, `api/unified_workflow.py`,
  `config/core_component_registry.json`, `config/outdoor_weather_screening.json`,
  `config/profiles_dynamic_draft.json`, `config/workflow_graph.json`,
  `rules/profile_validator.py`, `services/outdoor_weather_screening.py`,
  `services/persistence.py`, `services/preplanting_service.py`,
  `services/workflow_graph.py`, `tests/test_api_persistence.py`,
  `tests/test_core_lifecycle_unified.py`, `tests/test_dynamic_profile_reload.py`,
  `tests/test_outdoor_weather_screening_unified.py`,
  `tests/test_regression_v123_fixes.py`,
  `tests/test_unified_workflow_phase3.py`,
  `tests/test_unified_workflow_v2.py`.
- The committed final implementation head `5124748` additionally edits `rules/rule2_comprehensive.py`,
  `services/greenhouse_structural_context.py`, `services/weather_provider.py`,
  `services/preplanting_service.py`, `tests/test_m2_b2_b4.py`,
  `tests/test_m2_scientific_decision_coverage.py`, `tests/test_m2_weather_units.py`,
  and `M2_verification/` (runner + refreshed evidence) — none of these are
  fingerprint-tracked by SHA256SUMS (verified by grep; runners and engine-changes are
  not in-manifest), so they add zero integrity failures. `services/preplanting_service.py`
  remains in the intentional-change failure list above (it is fingerprint-tracked
  and modified by this branch).

`verify_source_integrity.py` cannot run here: its `SOURCE_INTEGRITY.json`
manifest is absent at this base (it was never committed on this branch).
SHA256SUMS remains the only verifiable fingerprint manifest in-tree; the 26
failures above are upstream/intentional-change accounting, not suspected tampering.

## Final test state (refreshed at HEAD `5124748`, 2026-11-20; 735 tests)

- `/home/user/venv-agrisence/bin/python -m pytest tests tests_disease -q` →
  **735 passed** (~13.4s; 735 collected; raw log
  `M2_verification/full_test_output_2026-11-20.txt`). Collection inventory in
  `M2_verification/test_collection_inventory_2026-11-20.txt` (735 collected).
  Environment/dependency block (Python 3.11.2, pytest 9.2.0, fastapi 0.165.0,
  pydantic 2.14.4, numpy 2.4.6, pandas 3.1.1, scipy 1.17.1, httpx 0.28.1,
  torch 2.15.0, lightgbm 4.7.0, xgboost 3.2.0, catboost 1.2.10) in
  `M2_verification/environment_and_versions_2026-11-20.txt` (pinned to `5124748`).
- M2 residual-weather-unit tests: `tests/test_m2_weather_units.py` (25 tests;
  fail-closed units, per-field eligibility, API-level counterfactuals).
- M2-B6 tests: `tests/test_b6_reference_registry.py` (14 tests; includes the
  profile-vs-registry pH consistency guard added in P1-A).
- M2-B2/B4 tests: `tests/test_m2_b2_b4.py` (11 tests).
- M2 scientific-decision-coverage tests: `tests/test_m2_scientific_decision_coverage.py` (15).
- P2 engine tests: `tests/test_p2_profile_data_and_engine.py` (13 tests, including
  structured EC/method fixtures).
- P1-1 provisional-weather tests: `tests/test_p1_1_provisional_weather.py` (15).
- Six-journey contract tests: `tests/test_six_journey_contracts.py` (8).

### P0/P1 engine hardening (post-B7, this working tree)

**P0-A — Engine-level verification (EC / pH / greenhouse air temp).**
Fresh, unit-verified, provenance-identifiable weather is scored; stale
timestamps are never scored. pH/EC/greenhouse air criteria verified against
the profile bands with documented anchors.

**P0-B — Outdoor weather exposure screen.** `weather_exposure` derived from
the fresh, unit-verified weather object only (never from provisional legacy
payloads). Thresholds documented: frost <=2C moderate / <=0C critical; heat
>=35C / >=40C; wind >=40 / >=60 km/h; rain >=10 mm / >=25 mm; forecast derived
via `_forecast_exposure_features`; worst flag wins; `advisory_only=True`;
cap 50.0 on critical exposure; never a planting clearance. Open-field
critical exposure caps the final index and sets
`status=weather_exposure_risk_advisory`; greenhouse outdoor exposure is
**advisory-only context** (no status change, no cap, no `weather_scored`
claim). Provisional legacy payloads are never screened.

**P0-C — Service/engine/API wiring.** Provider-resolved weather forwarded
from service to engine; API payloads validated per environment
(`measurement_methods` honoured; greenhouse observations isolated to
greenhouse).

**P0-D — EC method-compatibility contract.** VERIFIED comparable:
saturated_paste (ECe), pH soil_water_1:2/1:1/saturated_paste, thermistor,
device_temp, capacitance_calibrated, gravimetric. PROVISIONAL
non-comparable: soil_water_1:2/1:1 EC dilution, substrate_pour_through,
capacitance_generic, tensiometer (screened honestly, never comparable to ECe
thresholds, excluded from the authoritative evaluated subset). Undeclared
method: provisional screening only, never silently treated as comparable.
An accepted-but-unverifiable method: `insufficient_data`
(`measurement_method_not_comparable`).

**P1-A — Profile/registry consistency (band corrections, this working tree).**
- Date palm profile pH 8.0–11.0 -> 8.0–10.0 (Wiley/Land Degradation & Development
  review cites 8–10) and watermelon pH 6.0–6.8 -> 6.0–6.6 (cited NCSU/psu source
  claims 5.8–6.6). `test_profile_pH_band_never_exceeds_cited_source_range` guards
  this.
- **Open-field temperature-band corrections (optimal bands narrowed to the
  cited source's band; engineering air-screening bands are explicitly labeled):**
    - lettuce: 15–22 -> 15.5–18.3 (NCSU vegetative optimal 60–65°F)
    - mango: 20–30 -> 24–27 (agri optimum 24–27°C)
    - citrus: 18–32 -> 25–30 (UF/UF IFAS ideal 25–30°C)
    - strawberry: 18–25 -> 20–24 (day 20–24°C)
    - potato: 15–22 -> 16–22 (tuberization 16–22°C)
    - faba_bean: 15–25 -> 18–24 (NRCS best growth 65–85°F)
    - tomato: 20–28 -> 18–25 (Map My Crop optimum daily mean 18–25°C; Ontario ref
      kept for the >35°C stress boundary only)
    - watermelon: lower bound 18.0 -> 18.3 (best-average 65–95°F; within the cited
      psu source's range)
- All 18 open-field `temperature_c` blocks now carry a `review_note` stating
  explicitly whether the optimal band is source-matched (lettuce, mango, citrus,
  strawberry, potato, faba_bean, tomato, watermelon — 8 crops) or an engineering
  screening-only assumption (cucumber, pepper, eggplant, melon, grapes, guava,
  onion, sweet_potato, garlic, date_palm — 10 crops, whose cited source provides
  no optimal air band; these blocks additionally carry a
  source_ids-only confirmation of what the cited source actually says). These
  bands are never presented as biological yield-loss thresholds; they gate an
  advisory screen only.
- Full 18-crop matrix (open_field + greenhouse) at corrected bands is saved at
  `M2_verification/coverage_matrix.json` (regenerated at `5124748`); the 4
  honest counterfactuals at `M2_verification/counterfactuals.json` (regenerated
  at `5124748`); both are generable via
  `M2_verification/_matrix_runner.py` and
  `M2_verification/_counterfactuals_runner.py` (needs `PYTHONPATH=.`).

**P1-B — This evidence refresh**, pinned to HEAD `5124748` (M2 final integrity
weather-unit/provenance edge cases + per-field eligibility), fully committed.

**Advisory-wording wart (fixed).** The season/region planting-date advisory
previously said "Future planting date" for every declared planting date; it is
now intent-aware (future/past/current/perennial-establishment/monitoring), so
a past date is never labelled "Future".

## M2 Narrow Closeout (Fix 1 wind-unit conflict + Fix 2 decision-coverage)

**Status:** IMPLEMENTED and verified at implementation-commit `851eb25823439a7898d1de2e89f1a9b65c03bf72` — 733 tests passing from committed source (raw log: `M2_verification/full_test_output_2026-11-20.txt`). This section is the focused closeout delta on the two remaining acceptance gaps; all prior B1–B7/P0/P1 evidence stands. (Superseded by the **M2 Final Scientific Integrity and Evidence Reconciliation** section below: RH universal cap removed; heat relabelled; evidence re-generated at `5124748`.)

### Fix 1 — wind-unit conflict (fail-closed)

**Defect (reproduced at `ff174f9`):** the dispatcher accepted `wind_speed_kmh=15` with `wind_speed_unit=m/s` + `wind_unit=knots` (named key wins, contradictory declaration silently ignored); `wind_speed_kmh=65` with `wind_unit=knots` passed through as 65 km/h; the direct engine path validated the raw km/h sub-field regardless of declaration; and hourly-forecast entries were recorded with `wind_unit_unsupported` drops anyway.

**Fix (`services/weather_provider.py::_wind_field_resolution`):** one central policy, used by all three wind sites —
- Documented named keys (`wind_speed_kmh`, `wind_speed_ms`) document their unit; a declaration that disagrees is contradictory and fails closed. A declaration that agrees is accepted (value unchanged); an absent declaration stays valid via the key-name convention.
- Generic keys (`wind_speed`, `wind_speed_10m`) document nothing — an explicit declared unit is required.
- ALL declaration keys (`wind_unit`, `wind_speed_unit`, `wind_speed_kmh_unit`, `wind_speed_ms_unit`, `wind_speed_10m_unit`) are inspected: all must be strings, non-blank, supported (km/h or m/s families), and agree on family.
- Fail-closed machine-readable reasons (`wind_unit_missing`, `wind_unit_blank`, `wind_unit_unsupported`, `wind_unit_contradictory`, `wind_not_numeric`, `wind_out_of_range`).
- Preserved: valid named km/h, m/s conversion (×3.6), generic keys with explicit unit (converted), named-key + agreeing declaration acceptance.

**Regression:** `tests/test_m2_weather_units.py` (25 tests; 8 new fail-closed regression tests: named-km/h with contradictory m/s/knots declarations; named-m/s with km/h declaration; conflicting declaration pairs; blank/non-string declarations; generic-key unit-requirement; engine/API outcome-invariance vs contradictory declaration). Verified numerically: `wind_speed_kmh=65 + wind_unit=knots` is now rejected (`wind_unit_unsupported`); engine and Unified API outcomes (final index/recommendation index/status) are invariant under a contradictory declaration.

### Fix 2 — Scientific decision coverage for three informational-only groups

**(1) External open-field relative humidity — implemented as ADVISORY risk context only (never a decision input).**
- Criterion (documented, crop-agnostic proxy, NOT crop-specific biology): >=70% moderate, >=85% critical. Anchored to published extension guidance (UKY PPFS-GH-1: disease-favoring environments include high RH ~90%+ / free moisture / warm temperature — a multi-factor scenario, not a single RH threshold; UMN tomato leaf mold: RH > 85% favors severe epidemics but disease can occur below 85%; UMN tree/shrub leaf spots: infection needs ~12–24 h of prolonged very-high humidity or free moisture).
- Required method/unit/provenance: fresh outdoor %RH, unit-verified, provenance-identifiable reading, validated via the central trust contract.
- Implementation: `weather_subfields_validated` sub-field (`relative_humidity_pct`) + `_weather_exposure_risk` humidity flag (advisory only — NEVER aggregated into the status computation, NEVER a 50.0 cap, NEVER a `weather_exposure_risk_advisory` status) + a humidity advisory note visible in `weather_exposure["humidity_advisory"]` + `key_reasons`. Classified `informational_only` in every environment (visible to the caller, never a numerical suitability criterion).
- No fabricated leaf-wetness duration, disease presence, infection probability, or crop/stage-specific thresholds; duration/leaf-wetness evidence is not available in this prototype.
- Greenhouse: outdoor RH remains informational-only (never an indoor substitute; indoor RH is the scored stage x period profile criterion).
- Counterfactuals: `external_rh_below_threshold_added` (60%) — outcome unchanged; `external_rh_out_of_band` (90%) — outcome unchanged (humidity flag becomes critical, visible only; final_index/status/ranking/recommendations do not move).

**(2) Independently measured N/P/K — LEFT informational-only (not implemented).**
- Criterion: none exists — no profile-declared nutrient-sufficiency band, no soil-test-method contract (Mehlich-3/Bray-1/Olsen) in this prototype. Published extension literature (OSU, Nebraska EC155, Michigan, Cornell/Ohio, Oklahoma State) shows N/P/K sufficiency is crop/stage/method-specific and is used for fertilizer recommendation, not crop-suitability screening.
- Required method/unit/provenance: independent soil-test NPK + explicit soil-test-method contract + a crop/stage band.
- Implementation: `_classify_fields` — independent reads → `informational_only` with the explicit reason above; never scored, never fertilizer-dosing guidance.
- Missing evidence: crop/stage-specific sufficiency bands + a validated soil-test-method contract. Until those are declared, no defensible threshold can be added without fabrication.
- Counterfactual: `independent_npk_added` — outcome unchanged; classification `informational_only` with provenance `independent=true`.

**(3) Outdoor weather + declared greenhouse structural/capability context — implemented (advisory-only risk context).**
- Decision bucket: risk + advisory-only structural context; never a suitability input.
- Criterion (ENGINEERING SCREENING HEURISTIC — NOT a verified critical outside-air threshold, NOT a crop limit): <30 °C nominal; 30–32 °C elevated; >=32 °C critical. The 30–32 °C figure is the general greenhouse temperature-management reference from ASAE EP406.4 (Heating, Ventilating and Cooling Greenhouses, JAN2003 R2008 — WITHDRAWN, not an active standard); it is never an assertion of indoor heat stress or equipment inadequacy. Indoor observations remain authoritative.
- Required method/unit/provenance: fresh outdoor air temperature (°C) + caller-declared structural/capability evidence (ventilation type, heat load, wind shield, roof coverage, insulation, controls). Indoor/outdoor differential NOT available in this prototype (structural context requires indoor sensors for insulation/vent feasibility — NOT assumed).
- Implementation: `services/greenhouse_structural_context.greenhouse_outdoor_heat_context` (`status: nominal|elevated|critical|unavailable`, flags, declared capability fields, notes carrying the honest non-claim about equipment performance) + the preserved `greenhouse_structural_context_block` (advisory, items ventilation/heat_load/wind/rainfall, `required_evidence_dependency` strings).
- Wiring: `services/preplanting_service.py` (`context.greenhouse_heat_context`; `context.greenhouse_structural_context` unchanged) + `api/unified_workflow.py` (recommend-crop journey top-level `greenhouse_heat_context`; monitoring advisory surface `weather_advisory.greenhouse_heat_context`).
- Suitability outcome: intentionally unchanged by outdoor heat (indoor observations remain authoritative); the advisory block shifts honestly with the outdoor reading.
- Counterfactuals: `structural_context_removed_greenhouse` — suitability unchanged; `greenhouse_outdoor_heat_out_of_band` (38 °C) — heat block critical; final_index/status/recommendations unchanged (indoor-authoritative).

**Evidence files:** `M2_verification/m2_scientific_decision_coverage.json` (table for the three groups; implementation SHA explicit-validated; evidence head at generation recorded separately), `M2_verification/common_farm_evidence.json` (regenerated at `5124748` — counterfactuals `external_rh_below_threshold_added`, `external_rh_out_of_band`, `independent_npk_added`, `structural_context_removed_greenhouse`, `greenhouse_outdoor_heat_out_of_band`, `greenhouse_rh_out_of_band`, `soil_moisture_out_of_band`, `incompatible_precip_unit_dropped`, `generic_wind_unitless_or_unsupported_dropped`), `M2_verification/full_test_output_2026-11-20.txt` (735 passed at `5124748`), `M2_verification/source_integrity_reconciliation_2026-11-20.json` (refreshed at `5124748`: same 26 failing entries — 8 inherited base failures, 18 intentional branch changes; 18 untracked final-range files).

**Not implemented / not claimed:** crop-specific humidity (it is a crop-agnostic proxy, by design); NPK decision participation (no defensible criterion absent declared bands/method contract); structural/equipment performance (no validated equipment ratings; never assumed); humidity/rain/heat forecast-based exposure features beyond the existing frost/heat/wind/rain flags.

## M2 Final Scientific Integrity and Evidence Reconciliation (5124748)

**Status:** IMPLEMENTED and verified at implementation-commit `5124748` (“M2 final: surface humidity advisory in caller exposure record”; 735 tests passing at final tested SHA, raw log in `M2_verification/`). Evidence tooling commits: `9e4ca4f` (RH/heat integrity) and `efa2d81` (runner honesty) — engine change in `5124748` (no behavioural change to prior decisions). PR #1 remains open/unmerged.

This section records the narrow final acceptance corrections for the three issues.

### Issue 1 — Open-field RH: advisory risk context only (no universal 50.0 cap)

**Defect (reproduced at `851eb25`):** a single outdoor RH ≥85% produced a crop-wide
`final_index` cap at 50.0 with `weather_exposure_risk_advisory` status for every crop.

**Fix (`rules/rule2_comprehensive.py`):**
- The humidity flag remains visible in the exposure block (`flags.humidity`), but it is **NOT** aggregated into the exposure status computation (frost/heat/wind/rain/forecast flags only), and it is **NOT** a trigger for the 50.0 cap or the `weather_exposure_risk_advisory` status.
- A dedicated `humidity_advisory` note is emitted in the exposure block (`advisory risk context only`, never a numerical suitability criterion / disease probability / crop-specific threshold; duration/leaf-wetness evidence not available).
- RH provenance now classified `informational_only` in **every** environment (visible key reason for the caller; never a numeric criterion; never a recommendation-status change). Provenance reason text discloses the advisory-only nature; notes never fabricate duration/disease/infection probabilities or crop/stage-specific thresholds.
- Greenhouse outdoor RH remains informational-only (unchanged).
- Regression tests: `test_open_field_humidity_out_of_band_is_advisory_only_never_a_cap`, `test_open_field_humidity_provenance_is_informational_only`, `test_open_field_humidity_below_advisory_threshold_is_unchanged`, `test_single_rh_change_is_advisory_not_a_crop_wide_cap` (all ranked crops, index/status/order unchanged), and `test_open_field_humidity_advisory_surfaces_in_api_response` (final API response carries the flag + `humidity_advisory` note without a cap/status change).
- Coverage test (`test_open_field_humidity_out_of_band_is_a_decision_input` → `_advisory_only_never_a_cap`) and B2/B4 test updated to `informational_only` classification and absence of cap/advisory status.
- Reconciliation artifact: CF `external_rh_out_of_band` (90% RH) — observed `unchanged` outcomes with the humidity flag visible (`humidity_flag_visible: critical`, `humidity_advisory_visible: true`).

**No Rule5 disease-diagnosis changes; no disease-severity prediction fabricated.**

### Issue 2 — Greenhouse outdoor heat: honest engineering-screening heuristic

**Defect (reproduced at `851eb25`):** the ~30–32 °C advisory band was labeled as if it were a universally verified critical threshold for outside air, and used ASAE EP406.4 without disclosing that the standard is withdrawn.

**Fix (`services/greenhouse_structural_context.py` + `m2_scientific_decision_coverage.json`):**
- Thresholds labelled an **engineering screening heuristic** — ASAE EP406.4 (JAN2003, R2008) is **WITHDRAWN**, a general greenhouse temperature-management reference, NOT a verified critical outside-air threshold, NOT a crop-specific biology claim, NOT an equipment-performance claim.
- The block never asserts indoor heat stress or equipment inadequacy from the outdoor reading; indoor sensor evidence remains authoritative.
- `thresholds_kind` and `thresholds_basis` fields added to the block; note text discloses the withdrawn-standard reference.
- Consistent relabels across: block policy/notes, `m2_scientific_decision_coverage.json` (criterion + implementation text), `common_farm_evidence.json` (heat block reason), `M2_REMEDIATION_EVIDENCE.md`.

### Issue 3 — Evidence reconciliation at the final tested SHA

- `_scientific_decision_coverage_runner.py`: implementation SHA is **explicit and validated** (`--implementation-sha` / `M2_IMPLEMENTATION_SHA`, validated via `git rev-parse --verify`); the runner **refuses to run without it** and never infers the SHA from `HEAD~1`. Evidence HEAD is recorded separately as `evidence_head_at_generation` (HEAD at generation time); the evidence commit itself is never self-asserted (it does not exist before it is committed) — its SHA is recorded in PR #1 and the acceptance report.
- `_common_farm_runner.py`: acceptance logic now uses an explicit `expected_outcome` field per counterfactual (no fragile string matching); humidity flag is excluded from the outcome-equality check (advisory only) while every other flag remains strict.
- Evidence files refreshed at `5124748`: `full_test_output_2026-11-20.txt` (735 passed), `test_collection_inventory_2026-11-20.txt` (735 collected), `environment_and_versions_2026-11-20.txt` (Python 3.11.2, pytest 9.2.0, fastapi 0.165.0; pinned to `5124748`), `m2_scientific_decision_coverage.json` (implementation SHA explicit/validated), `common_farm_evidence.json` (all counterfactuals recorded at `5124748`), `source_integrity_reconciliation_2026-11-20.json` (26 failing entries — 8 inherited base + 18 intentional; `new_in_5124748_not_fingerprint_tracked` recomputed).
- `coverage_matrix.json` and `counterfactuals.json` regenerated at `5124748`.

### Issue 1/2/3 acceptance gates (engine-independent checks)

- Full suite: **735 passed** at `5124748` (`pytest tests tests_disease -q`; raw log `M2_verification/full_test_output_2026-11-20.txt`).
- Wind-unit fail-closed: unchanged — `tests/test_m2_weather_units.py` (25 tests) pass.
- Invalid weather cannot change authoritative suitability: fail-closed sub-field eligibility is unchanged (humidity excluded from status/cap; frost/heat/wind/rain behaviour unchanged).
- RH advisories visible: `weather_exposure["humidity_advisory"]` (caller exposure record) + key reason + flag, without a crop-wide cap.
- Greenhouse outdoor heat independent of indoor suitability: `greenhouse_outdoor_heat_out_of_band` counterfactual — advisory block CHANGED (status nominal→critical), suitability unchanged.
- Independent NPK informational-only: `independent_npk_added` — unchanged; classified `informational_only`.
- All 18 crops available for supported environments; full six-journey workflow unaffected.
- **No Rule5 disease-diagnosis or disease-severity changes. No agronomic certification claims. No actuation. PR #1 remains open/unmerged.**

## Rollback

- `rule2_comprehensive_v3` → `team_v1_2_4`:
  `python3 -m services.core_component_registry rollback --component rule2`
  (the documented CLI). `previous_active` after the activation is
  `rule2_comprehensive_v2`, so the immediate rollback target is v2; legacy
  builtin stays frozen for one more step.
- The `rule2_comprehensive_v2` plugin, legacy builtin, and registry JSON are
  **not modified** by this remediation beyond the activation/registry-swap.
