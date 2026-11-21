# M2-B — Researched profile data (18 active crops + 2 archived)

Date: 2026-11-21
Scope: rebuilt `config/profiles_dynamic_draft.json` to schema 2.1.0 from published research (URL-bearing registry), after audit M2-A.
Evidence captured directly from the profile file (19 active crops are NOT verified; 0 `verified: true` entries).

## Structure
- **20 crops** = 18 active + 2 archived (wheat, maize — `metadata.archived_legacy: true`, `metadata.enabled: false`, legacy ids `wheat.legacy` / `maize.legacy` preserved, no measurements/weather; engine excludes them at `crop_disabled`).
- **30 reference entries** in `reference_registry` (URL-bearing), all `verified: false`, `source_type: literature_reference`.
- Each active crop carries `metadata` (display_name, scientific_name, category, lifecycle, planting_season, preferred_months, supported_regions, frost_sensitive, data_status: `research_supported_unverified`, enabled: true, aliases) + `supported_environments` + `environments` → `allowed_media` + `measurements` (ph/ec/soil_moisture/soil_temperature with methods/interpretation/units/reference_ids) + open_field `weather.temperature_c` (optimal/stress_min/stress_max/unit/source_ids) + greenhouse `environmental_requirements` (air by stage/period, co2_ppm, dli_mol).
- wheat/maize: `supported_environments: ["open_field"]`, empty `measurements`; metadata states "archived legacy"; data_status remains `research_supported_unverified`.
- Open-field-only active crops: garlic, sweet_potato, potato, faba_bean, grapes, citrus, mango, guava, date_palm (9).
- Greenhouse-supported active crops (open_field + greenhouse): cucumber, tomato, pepper, eggplant, lettuce, onion, strawberry, melon, watermelon (9).

## Crop-specific ranges (open_field; values are research estimates, not agronomically verified)
| crop | pH | EC (mS/cm) | moisture %VWC | soil temp °C | weather optimal °C (stress_min/max) |
|---|---|---|---|---|---|
| cucumber | 6.0–6.5 | ≤ 2.5 | 30–50 | 18–28 | [20,28] (10/36) |
| tomato | 6.0–6.5 | ≤ 2.5 | 30–45 | 18–26 | [20,28] (10/35) |
| garlic | 6.0–6.8 | ≤ 2.0 | 35–50 | 10–30 | [15,24] (5/32) |
| sweet_potato | 5.8–6.5 | ≤ 2.0 | 35–50 | 18–28 | [20,30] (12/38) |
| potato | 5.5–6.5 | ≤ 2.0 | 35–45 | 16–22 | [15,22] (8/30) |
| pepper | 6.0–6.5 | ≤ 2.5 | 35–50 | 18–30 | [18,28] (10/35) |
| eggplant | 6.0–6.8 | ≤ 2.5 | 35–50 | 24–32 | [20,30] (10/37) |
| lettuce | 6.0–6.8 | ≤ 1.5 | 40–60 | 4–26 | [15,22] (5/30) |
| onion | 6.0–6.8 | ≤ 2.0 | 35–50 | 10–30 | [15,25] (5/35) |
| faba_bean | 6.0–6.5 | ≤ 2.0 | 35–50 | 12–22 | [15,25] (5/35) |
| strawberry | 5.5–6.5 | ≤ 1.5 | 35–50 | 15–24 | [18,25] (8/30) |
| melon | 6.0–6.8 | ≤ 2.5 | 35–50 | 18–30 | [18,32] (10/38) |
| watermelon | 6.0–6.8 | ≤ 2.5 | 35–50 | 18–32 | [18,32] (10/38) |
| grapes | 6.0–7.0 | ≤ 2.0 | 30–45 | 15–28 | [18,30] (5/38) |
| citrus | 6.0–7.5 | ≤ 2.0 | 30–45 | 12–25 | [18,32] (10/38) |
| mango | 5.5–7.5 | ≤ 2.5 | 30–45 | 18–27 | [20,30] (10/37) |
| guava | 6.5–8.2 | ≤ 2.5 | 25–45 | 18–32 | [20,35] (10/46) |
| date_palm | 8.0–11.0 | ≤ 5.0 (conservative; tolerance ~12 dS/m) | 20–40 | 20–35 | [21,40] (7/45) |

Per-crop pH/EC method lists per crop are recorded in the profile; methods are method-aware (declared vs unverified_method provisional).

## Verification status (honest)
- Profile validator: `valid: true`, `production_ready: false`, errors: `[]`, warnings: 51 (30 `reference_unverified` + 20 `unverified_crop` + 1 `threshold_unverified`).
- **No crop or reference is marked `verified: true`.** Every range is a research estimate pending local lab validation; the validator reports production_ready=false exactly as designed.
- Moisture %VWC and soil temperature ranges are research estimates (flagged `note: "Research estimate; verify against local field capacity"` in the profile).

## EC threshold semantics (design decision, carried into M2-C)
EC thresholds are **yield-loss onset** values (ECe-style), NOT binary failure boundaries. Every EC spec carries `interpretation: "maximum_threshold"`, `review_status: "threshold_semantics_reviewed_unverified"`, `review_note` (e.g. "ECe threshold = yield-loss onset"); the engine surfaces these fields in the criterion.

## References (30, URL-bearing; ALL `verified: false`)
cucumber/tomato (pH/EC/moisture/temp): UF/IFAS extension summaries, Clemson HGIC, FAO ETc/reference tables.
garlic/sweet_potato/lettuce/potato/peppers/eggplant/onion/faba_bean/strawberry/melon/watermelon/grapes/citrus/mango/guava/date_palm: published extension and research sources (see registry entries `<crop>.open_field.<criterion>.<source>`).
Wheat/maize: archived legacy — no new measurements; legacy ids preserved for API compatibility.
