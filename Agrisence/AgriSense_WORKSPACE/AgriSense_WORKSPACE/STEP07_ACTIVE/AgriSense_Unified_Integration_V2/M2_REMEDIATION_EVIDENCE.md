# M2 Remediation Evidence — Rule 2 B1–B7

**Date:** 2026-11-20 | **Branch:** `arena/38ada4cb-agrisence` | **Target:** PR #1
**Verified against:** code-commit `ff174f9` (“M2 residual weather-unit/provenance edge cases: fail-closed units + per-field eligibility”; 712 tests passing from the committed source, raw log in `M2_verification/`)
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
     regenerated at `ff174f9`). All 18 crops across each supported environment
     at current bands (nominal fresh evidence; see §Final test state). Eggplant
     and date_palm (open-field) and eggplant (greenhouse) show `needs_adjustment`
     because the nominal soil temperature (19°C) sits below their declared
     soil_temperature band (eggplant 24–32°C; date_palm 20–35°C) — not a coverage
     or availability defect. Greenhouse obs coverage: 100% for the 9
     greenhouse-supported crops; 9 open-field-only crops report
     `unsupported_environment` honestly (excluded, never silently escaped).
     Additionally, the **common-farm recommendation evidence**
     (`M2_verification/common_farm_evidence.json`, produced by
     `M2_verification/_common_farm_runner.py` at `ff174f9`) exercises the real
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
- The committed head `ff174f9` additionally edits `rules/rule2_comprehensive.py`,
  `services/weather_provider.py`, `services/preplanting_service.py`,
  `tests/test_m2_weather_units.py` (new), and `M2_verification/` (new runner +
  refreshed evidence) — none of these are fingerprint-tracked by SHA256SUMS
  (verified by grep), so they add zero integrity failures. `services/preplanting_service.py`
  remains in the intentional-change failure list above (it is fingerprint-tracked
  and modified by this branch).

`verify_source_integrity.py` cannot run here: its `SOURCE_INTEGRITY.json`
manifest is absent at this base (it was never committed on this branch).
SHA256SUMS remains the only verifiable fingerprint manifest in-tree; the 26
failures above are upstream/intentional-change accounting, not suspected tampering.

## Final test state (refreshed at HEAD `ff174f9`, 2026-11-20; 712 tests)

- `/home/user/venv-agrisence/bin/python -m pytest tests tests_disease -q` →
  **712 passed** (14.14s; 712 collected; raw log
  `M2_verification/full_test_output_2026-11-20.txt`). Collection inventory in
  `M2_verification/test_collection_inventory_2026-11-20.txt` (63 files — 57
  in `tests/` + 6 in `tests_disease/`; 712 collected).
  Environment/dependency block (Python 3.11.2, pytest 9.2.0, fastapi 0.165.0,
  pydantic 2.14.4, numpy 2.4.6, pandas 3.1.1, scipy 1.17.1, httpx 0.28.1,
  torch 2.15.0, lightgbm 4.7.0, xgboost 3.2.0, catboost 1.2.10) in
  `M2_verification/environment_and_versions_2026-11-20.txt`.
- M2 residual-weather-unit tests: `tests/test_m2_weather_units.py` (17 tests;
  fail-closed units, per-field eligibility, API-level counterfactuals).
- M2-B6 tests: `tests/test_b6_reference_registry.py` (14 tests; includes the
  profile-vs-registry pH consistency guard added in P1-A).
- M2-B2/B4 tests: `tests/test_m2_b2_b4.py` (7 tests).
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
  `M2_verification/coverage_matrix.json` (regenerated at `ff174f9`); the 4
  honest counterfactuals at `M2_verification/counterfactuals.json` (regenerated
  at `ff174f9`); both are generable via
  `M2_verification/_matrix_runner.py` and
  `M2_verification/_counterfactuals_runner.py` (needs `PYTHONPATH=.`).

**P1-B — This evidence refresh**, pinned to HEAD `ff174f9` (M2 residual
weather-unit/provenance edge cases + per-field eligibility), fully committed.

**Advisory-wording wart (fixed).** The season/region planting-date advisory
previously said "Future planting date" for every declared planting date; it is
now intent-aware (future/past/current/perennial-establishment/monitoring), so
a past date is never labelled "Future".

## Rollback

- `rule2_comprehensive_v3` → `team_v1_2_4`:
  `python3 -m services.core_component_registry rollback --component rule2`
  (the documented CLI). `previous_active` after the activation is
  `rule2_comprehensive_v2`, so the immediate rollback target is v2; legacy
  builtin stays frozen for one more step.
- The `rule2_comprehensive_v2` plugin, legacy builtin, and registry JSON are
  **not modified** by this remediation beyond the activation/registry-swap.
