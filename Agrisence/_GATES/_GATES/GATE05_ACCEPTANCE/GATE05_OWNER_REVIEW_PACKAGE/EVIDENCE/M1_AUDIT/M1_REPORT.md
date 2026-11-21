# M1 remediation report — final acceptance blockers closed (P0-1 read-only / P0-2 trusted-adapter boundary / P1-1 provisional-vs-verified split + P1-3 evidence refresh)

Branch `arena/38ada4cb-agrisence`. Software-only evaluation; no live network calls; no production deployment.
Evidence captured at final HEAD `d2f229f9b6b1fec99e7f05c811198e677f814fac` (code commit `d2f229f`).

## Scope
This round closes the M1 acceptance blockers, **including the two final data-integrity corrections**:
- **P0-1** — a read or future-dated query can never rewrite authoritative irrigation state
- **P0-2** — untrusted callers can never reset authoritative consumption (closed write, not merely logged)
- **P1-1** — provisional legacy weather is never represented as verified current suitability evidence **and it never moves the primary score path**
- **Blocker 2** — confirmed delivery requires a trusted adapter; missing/wrong auth never writes SQLite
- M1-G — evidence bundle refreshed at the final HEAD

Preserved (unchanged): the P0-1/P0-2/P1-1/P1-2 timezone/location/unit-conversion/fixture fixes from the previous checkpoint. The legacy builtin `rules/rule2_crop_suitability.py` is byte-identical to the pinned trusted artifact `2b8db1ca…` (verified by SHA-256 in `source_integrity.txt`) and is not edited. The registry-selected active plugin is the reviewed comprehensive Rule 2 (`components/team_rule2/rule2_comprehensive_v2/rule2_comprehensive_v2.py` shim over `rules/rule2_comprehensive.py`); `rules/rule2_comprehensive.py` is updated and its SHA-256 recorded in `source_integrity.txt`.

## Blocker 1 — provisional weather excluded from the scored subset
- `rules/rule2_comprehensive.py`: the provisional criterion (raw, timestamp-less legacy payload) is **excluded from the authoritative evaluated subset entirely**: it never contributes to `final_index`, `partial_score`, coverage, completeness, `score` (null while weather is missing), `status`, `rank`, `actual_crop_recommendations`, or the eligibility it drives. It is still present in `criteria` as an explanation and is treated as unverified/missing for primary-score completeness and coverage — never silently suitable.
- Fresh, unit-verified, provenance-identified weather continues scoring normally: it contributes to the evaluated subset, sets `weather_scored=true`, and sets `score` when all applicable criteria are evaluated.
- Counterfactual evidence (`counterfactual_rule2_before_after.json`):
  - **BEFORE** (d517ecb): varying the raw timestamp-less weather value from 18→60°C moved `target.final_index` (90.0↔100.0), flipped `status` (suitable_per_available↔needs_adjustment), changed the discovery top-3 and recommendation set.
  - **AFTER** (d2f229f): varying the raw value from 18→60°C is **invariant** (final_index 80.0, status `partial_assessment`, score null, identical rank order and recommendation set) at every raw value.
- Tests: direct Rule2 counterfactual tests (`test_p1_1_provisional_weather.py::test_provisional_weather_is_excluded_from_authoritative_scoring`, `test_provisional_weather_values_cannot_move_final_index_or_ranking`, `test_fresh_verified_weather_scores_normally_over_provisional`) and public-API counterfactual tests (`test_api_workflow_provisional_weather_values_cannot_change_primary_ranking`, `test_api_workflow_provisional_weather_never_looks_scored_or_complete`).

## Blocker 2 — confirmed delivery requires a trusted adapter
- `app.py::record_confirmed_irrigation` (POST `/api/v1/irrigation/confirmed-dose`) now presents the same genuinely trusted adapter boundary as the PUT state-replacement path: `AGRISENCE_TRUSTED_ADAPTER_TOKEN` configured + `x-agrisence-trusted-adapter-token` header must match (constant-time compare). Missing/wrong/unavailable token → 403; **no SQLite events or state are written** (verified by `confirmed_dose_auth_boundary` evidence: 403 for untrusted, 403 for wrong token, exactly 1 event row after the trusted attempt + idempotent replay).
- Farm/plot scope is an explicit persistence partition, **not** authentication; a scoped caller without the trusted token is still untrusted (`test_scoped_caller_without_token_is_still_untrusted`).
- Valid trusted delivery requests retain existing guarantees: event idempotency (`duplicate`), scope isolation (`shared-evt` across scopes → 422), out-of-order handling (never rolls back daily/last-dose), concurrency safety (store-level `_lock` + BEGIN IMMEDIATE), timezone handling (P0-1 trusted per-farm timezone).
- Simulation recommendations are never recorded here (`test_simulation_recommendation_still_never_becomes_confirmed_delivery`); hardware actuation stays `actuation_enabled=false`.
- `tests/test_api_persistence.py`, `tests/test_m1_scope_contract.py`, `tests/test_p0_cross_endpoint_integration.py` and `scripts/capture_six_journey_evidence.py` updated to present the trusted adapter (explicit fixture token) for the trusted path. New dedicated test file `tests/test_confirmed_dose_trusted_adapter.py` (9 tests).

## P0-1 — trusted per-farm timezone + read-only contract
- Calendar-day boundaries come ONLY from the trusted per-farm timezone (constructor default / env `AGRISENCE_IRRIGATION_TZ` / per-scope trusted farm config).
- `get_irrigation_state()` is a **pure read**: no `save_irrigation_state` call, no rollover mutation. Older requested days are flagged (`requested_date_before_authoritative`), never moved backward; newer requested days return a read-only derived view (`rollover_pending`, `state_basis=read_only_derived`) with `daily_used_ml=0.0` — never persisted.
- `run_cycle`'s empty baseline is **in-memory only** (`state_basis=empty_baseline_uninitialized`); it is never written to the authoritative store, and `safety.irrigation_state_persisted` is honest about it.
- The public GET `/api/v1/irrigation/state` rejects a future-dated `local_datetime` selector with 422; a read is read-only.
- Coverage: `tests/test_p0_1_trusted_timezone.py` (15), `tests/test_p0_2_trusted_adapter.py` (future selector + read-only). Evidence: `p0_1_cairo_day_boundary`, `p0_1_store_default_utc_contrast`, `p0_1_trusted_farm_conflict_reported`, `p0_1_future_selector_rejected`.

## P0-2 — trusted-adapter boundary (state-replacement endpoint)
- `PUT /api/v1/irrigation/state` is fail-closed: no `AGRISENCE_TRUSTED_ADAPTER_TOKEN` configured → 403 for every external caller; missing/wrong header → 403; only the exact configured shared secret → 200.
- Farm/plot scope is an explicit persistence partition, **not** an authentication boundary.
- Coverage: `tests/test_p0_2_trusted_adapter.py` (6). New captures: `p0_2_trusted_adapter_boundary`, `p0_2_invalid_coordinates_never_fall_back`.

## P1-1 — provisional vs verified weather split (preserved)
- Direct engine: `_weather_criterion()` reports a raw legacy payload with `provisional=true`, a provisional limitation, `weather_scored=false`, `weather_provisional=true`. Fresh verified readings are `weather_scored=true`, `weather_provisional=false`, no provisional label. Stale/unverified/invalid/failed readings are never scored and never provisional.
- Public contracts: timestamped payloads are normalized and passed as verified evidence; raw legacy payloads pass through to Rule 2 so the provisional path applies — the response carries `weather_provisional=true`, `context.weather_assessment.status="provisional_unverified"`, `recommendation_contract.weather_provisional=true`, `weather_usable_for_scoring=false`.
- Fixture freshness is time-stable: `config/weather_fixtures.json` declares `age_seconds: 5` per region anchored to the caller's effective now.
- Coverage: `tests/test_p1_1_provisional_weather.py` (15), `tests/test_p1_1_weather.py` (10). Evidence: `p1_1_provisional_vs_verified_split`, `p1_1_fixture_path_injected`, `p1_1_effective_location_reported`, `p1_1_wind_m_s_converted_to_kmh`.

## M1-A/B/C/D/F — preserved blocks (re-verified live at final HEAD)
- **M1-A**: fresh timestamp is NEVER sufficient; ambiguous-key, unverified-unit, stale, future-dated, invalid, missing and provider-failure readings are not scored. Explicit-Celsius legacy payloads are marked provisional, not verified. (`m1a_freshness_separate_from_usability`, `m1a_fresh_explicit_celsius`.)
- **M1-B**: confirmed-irrigation event ordering/idempotency. Same-id+identical → idempotent duplicate; same-id different payload → 422; older requested dates never reset usage. (`m1b_first_event`, `m1b_exact_duplicate`, `m1b_conflict_rejected`.)
- **M1-C**: one canonical farm/plot identity per request/response. Cross-component scope conflict → 422. (`m1c_component_scope_conflict`.)
- **M1-D**: trusted farm config always beats request-explicit coordinates; conflict is reported (`location_conflict`), never silently preferred. (`m1d_trusted_config_beats_request_coords`.)
- **M1-F**: full-suite verification — see `raw_pytest_output.txt` (**640 passed, 1 warning** at final HEAD).

## P1-3 — evidence bundle refresh
- `m1_evidence.json` (20 captures, re-captured live at final HEAD `d2f229f`), `m1_audit_matrix.json` (12 rows), `M1_REPORT.md`, `raw_pytest_output.txt`, `tests_inventory.txt`, `environment_versions.txt`, `source_integrity.txt`, `counterfactual_rule2_before_after.json` all refreshed at final HEAD `d2f229f`. No capture is hand-edited or copied; all runs through the actual API/provider/registry, offline, with SQLite in a temporary directory.
- Raw pytest output: **640 passed, 1 warning in 14.52s** (tests + tests_disease).

## Remaining issues (out of M1 scope, by design)
| Sev | Issue | Owner |
|-----|-------|-------|
| HIGH | Live Open-Meteo HTTP path NOT verified (no live network in this sandbox) | Owner |
| HIGH | Real disease inference NOT verified (weights not vendored) | Owner |
| MEDIUM | `config/weather_fixtures.json` is fixture-sourced — not a live forecast | Owner |
| MEDIUM | Six-journey greenhouse cycle path still needs scoped-buffer-enabled verification on a live deployment | Owner |
| LOW | `config/farm_locations.json` ships empty by design; trusted entries must be added per deployment | Owner/agronomy |

## Explicitly NOT done (by design)
- No merge to main; PR #1 stays open; Gate05 is not closed.
- No actuator/hardware/pump commands; no simulation-recommendation-as-delivery.
- No agronomic approval beyond software-only contract verification.
