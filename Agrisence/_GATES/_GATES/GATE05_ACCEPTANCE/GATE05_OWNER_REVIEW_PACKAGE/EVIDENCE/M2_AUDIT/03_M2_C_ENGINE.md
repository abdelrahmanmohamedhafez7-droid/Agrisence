# M2-C — Engine changes (profile-data + code changes)

Date: 2026-11-21
Scope: Rule2 engine (`rules/rule2_comprehensive.py`, shared unpinned module code imported by the ACTIVE `rule2_comprehensive_v2` plugin) and `services/preplanting_service.py`. All changes additive; no registry artifacts re-pinned (pinned builtins and the active plugin file are byte-identical — see `05_m2_evidence.json` source_integrity).

## 1. Continuous transparent criterion scores (weather piecewise; soil/greenhouse binary + declared-band map)
- NEW `_weather_piecewise_score(value, opt_lo, opt_hi, stress_min, stress_max)`: 1.0 inside [opt_lo, opt_hi]; linear below opt_lo down to 0.0 at stress_min (or 0.5 fallback when stress_min is not declared); linear above opt_hi down to 0.0 at stress_max (or 0.5 fallback when stress_max is not declared); 0.0 outside the anchor range; None for non-finite input. Profile-declared anchors only.
- NEW `_band_criterion_score(status, value, metric)`: 1.0 for suitable_per_available, 0.5 for needs_adjustment, None otherwise (binary base; no fabricated continuous mapping for soil/greenhouse criteria whose profiles declare only a band).
- NEW score-attachment block in assess_crop: every criterion carries `score_basis` (`piecewise_linear_declared_band` | `binary_band_map`) and `criterion_score` (0..1, or None when insufficient_data); weather additionally carries `score_anchors` {opt_lo, opt_hi, stress_min, stress_max}.
- `weighted_evaluated` now uses `criterion_score` (falling back to the 0.5/1.0 status map only when `criterion_score` is None), so the weighted final_index is continuous and profile-driven. `score` (complete, coverage-adjusted) and `partial_score` semantics unchanged; insufficient/missing criteria are never silently scored.
- `_weather_piecewise_score` handles nan/non-finite gracefully (returns None) rather than collapsing to a fallback.

## 2. EC threshold semantics (yield-loss onset) — carried into the criterion
- Every EC criterion (open_field and greenhouse) carries `threshold_semantics: "yield_loss_onset"` (when `interpretation == "maximum_threshold"`), plus `review_status` and `review_note` from the profile spec; e.g. "ECe threshold = yield-loss onset". The binary `needs_adjustment` meaning is preserved, and the semantic annotation makes clear the threshold is not a binary failure boundary.
- Soil/greenhouse criteria also surface `review_status` from the profile spec (review field presence-driven, never fabricated).

## 3. Optional aux fields (salinity/TDS) — honest classification, never double-counted
- NEW per-field classification (`field_provenance`) in the crop result, plus `field_provenance_summary` (counts by applicability) in the top-level payload.
- Fields: ph/ec/soil_moisture/soil_temperature → `scored` (present) | `invalid_or_stale` (invalid or quality=stale) | `required_missing` (absent).
- salinity/tds: present with EC already scored → `redundant_correlated` (never scored, never double-counted); absent with EC present → `optional_missing`; present with EC absent → `research_unsupported` (no calibrated mapping for raw units; never scored); absent with EC absent → `optional_missing`.
- NPK (nitrogen/phosphorus/potassium): `not_applicable` (never scored; Rule1 npk_interpretation context remains).
- weather: `scored` (fresh+verified) | `contextual_modifier` (provisional legacy advisory) | `invalid_or_stale` (stale/unverified/failed) | `required_missing` (absent open-field) | `not_applicable` (greenhouse).
- Greenhouse air_temperature/air_humidity/co2_ppm/dli_mol: `scored` (observed + suitable/needs_adjustment) | `required_missing` (observations absent) | `research_unsupported` (criterion unscored, e.g. unknown stage) | `not_applicable` (open_field).
- stage/period: `contextual_modifier` (advisory).
- season/region: `contextual_modifier` when declared; `not_applicable` when not declared — always advisory, never scored.
- growing_medium: `contextual_modifier` (checked against allowed_media at eligibility time). soil_type: `not_applicable` (descriptive; no thresholds). completeness: `contextual_modifier` (echoes Rule1 completeness, never scored).
- Rule1 completeness (service layer): `completeness` is now driven by REQUIRED core fields only (ph, ec, soil_moisture, soil_temperature). Optional fields (salinity, tds, nitrogen, phosphorus, potassium) are reported as `optional_missing` and NEVER force "partial". Rule1 (pinned, unchanged) keeps its own contract; the service `context.completeness` carries the honest detail. `completeness_detail` is surfaced at the service level.

## 4. Season / region — ACTIVE contextual factors, advisory, never scored
- NEW engine `_season_region_block(meta, context)`: uses ONLY declared profile metadata (preferred_months / supported_regions) and caller-declared context (month:int, farm_region:str). Never infers from current-day weather or forecasts. Returns season.status ∈ {in_preferred_season, out_of_preferred_season, not_declared}, region.status ∈ {region_supported, region_unsupported, not_declared}, advisories (plain-English, explicit "treat as advisory, not a planting clearance"), season_month, farm_region.
- Engine payload: crop result carries `season_region` (per-crop; context=None via the active plugin path → not_declared, never silent). Service-level block (below) surfaces the payload-declared context honestly for the target/selected crops.
- `_classify_fields` → `field_provenance.season` / `field_provenance.region` (contextual_modifier/not_applicable).
- `services/preplanting_service.py`: `evaluate_preplanting(...)` now computes `context.season_region` from the payload's month/farm_region (context={"month": …, "farm_region": …}) and the enabled crops' declared metadata. Advisories are prefixed with the crop id and echoed into `context.season_region.advisories`. Returns `per_crop` with season/region status per enabled crop.
- Season/region never change final_index, partial_score, score, coverage, status, ranking, recommendations, or the score contract. They are advisory context — treated like weather: not a planting clearance.

## 5. Weather piecewise score + stale-detection robustness
- Piecewise anchors from profile `weather.temperature_c` for the target crop; the criterion now carries criterion_score + score_anchors. Value outside [stress_min, stress_max] → 0.0. Below/above optimal bands interpolate linearly between declared anchors.
- `_weather_piecewise_score` returns None (never fabricated) for nan/non-finite input.
- Fresh verified weather stays the only verified path; provisional legacy path unchanged.

## 6. Preserved (byte-identical, verified by SHA-256 in 05_m2_evidence.json)
- `rules/rule1_soil_analysis.py` (ca8d32c6…, pinned team_v1_2_4 artifact) — unchanged.
- `rules/rule2_crop_suitability.py` (2b8db1ca…, pinned legacy builtin) — unchanged, never active.
- `components/team_rule2/rule2_comprehensive_v2/rule2_comprehensive_v2.py` (480bc465…, active rule2 plugin) — unchanged.
- `config/core_component_registry.json` (ccd4e932…) — unchanged; active rule1=team_v1_2_4, rule2=rule2_comprehensive_v2, rule3/rule4=team_v1_2_4.

## 7. Preserved invariants
- Rule1/2/3/4 core contracts, integrities, weather eligibility contract, provisional-vs-verified split, six workflows, trusted irrigation auth, read-only state, per-farm timezone, scope isolation — all preserved; full suite re-run after each step (653 passed).
