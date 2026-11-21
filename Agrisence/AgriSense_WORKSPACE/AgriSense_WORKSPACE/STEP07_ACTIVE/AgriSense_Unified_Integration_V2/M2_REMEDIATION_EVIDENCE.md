# M2 Remediation Evidence — Rule 2 B1–B7

**Date:** 2026-11-20 | **Branch:** `arena/38ada4cb-agrisence` | **Target:** PR #1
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

  1. **18-crop × lifecycle matrix** — not run. Only individual crops
     (garlic, cucumber, tomato, strawberry) are exercised by the M2 tests.
     A full 18-crop × stage × medium × environment matrix is not produced.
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

## Final test state

- `python3 -m pytest tests tests_disease -q` → **673 passed** (13.25s).
- New M2-B6 tests: `tests/test_b6_reference_registry.py` (13 tests).
- New M2-B2/B4 tests: `tests/test_m2_b2_b4.py` (7 tests).

## Rollback

- `rule2_comprehensive_v3` → `team_v1_2_4`:
  `python3 -m services.core_component_registry rollback --component rule2`
  (the documented CLI). `previous_active` after the activation is
  `rule2_comprehensive_v2`, so the immediate rollback target is v2; legacy
  builtin stays frozen for one more step.
- The `rule2_comprehensive_v2` plugin, legacy builtin, and registry JSON are
  **not modified** by this remediation beyond the activation/registry-swap.
