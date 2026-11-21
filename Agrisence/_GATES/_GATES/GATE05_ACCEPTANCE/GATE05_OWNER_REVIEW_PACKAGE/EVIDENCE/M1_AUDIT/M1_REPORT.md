# M1 remediation report — final acceptance blockers closed (P0-1 read-only / P0-2 trusted-adapter boundary / P1-1 provisional-vs-verified split)

Branch `arena/38ada4cb-agrisence`. Software-only evaluation; no live network calls; no production deployment.
Evidence captured at HEAD `d517ecb6efc2f1b3b4b94eb132433493fb23e648`.

## Scope
This round closes the M1 acceptance blockers that remain after the P0/P1 checkpoint:
- **P0-1** — a read or future-dated query can never rewrite authoritative irrigation state
- **P0-2** — untrusted callers can never reset authoritative consumption (closed write, not merely logged)
- **P1-1** — provisional legacy weather is never represented as verified current suitability evidence
- M1-G — evidence bundle refreshed at the final HEAD

Preserved (unchanged): the P0-1/P0-2/P1-1/P1-2 timezone/location/unit-conversion/fixture fixes from the previous checkpoint. The legacy builtin `rules/rule2_crop_suitability.py` is byte-identical to the pinned trusted artifact `2b8db1ca…` (verified by SHA-256 in `source_integrity.txt`) and is not edited.

## P0-1 — trusted per-farm timezone + read-only contract
- Calendar-day boundaries come ONLY from the trusted per-farm timezone (constructor default / env `AGRISENCE_IRRIGATION_TZ` / per-scope trusted farm config).
- `get_irrigation_state()` is a **pure read**: no `save_irrigation_state` call, no rollover mutation. Older requested days are flagged (`requested_date_before_authoritative`), never moved backward; newer requested days return a read-only derived view (`rollover_pending`, `state_basis=read_only_derived`) with `daily_used_ml=0.0` — never persisted.
- `run_cycle`'s empty baseline is **in-memory only** (`state_basis=empty_baseline_uninitialized`); it is never written to the authoritative store, and `safety.irrigation_state_persisted` is honest about it.
- The public GET `/api/v1/irrigation/state` rejects a future-dated `local_datetime` selector with 422; a read is read-only.
- Coverage: `tests/test_p0_1_trusted_timezone.py` (15), `tests/test_p0_2_trusted_adapter.py` (future selector + read-only). Evidence: `p0_1_cairo_day_boundary`, `p0_1_store_default_utc_contrast`, `p0_1_trusted_farm_conflict_reported`, `p0_1_future_selector_rejected`.

## P0-2 — trusted-adapter boundary for the state-replacement endpoint
- `PUT /api/v1/irrigation/state` is fail-closed:
  - no `AGRISENCE_TRUSTED_ADAPTER_TOKEN` configured → 403 for every external caller (fail closed);
  - missing/wrong header → 403;
  - only the exact configured shared secret in `x-agrisence-trusted-adapter-token` → 200.
- Farm/plot scope is an explicit persistence partition, **not** an authentication boundary; a scoped caller without the trusted token is still untrusted. No authentication is claimed because farm/plot scope exists.
- An untrusted caller can never lower `daily_used_ml`/`cycle_used_ml`, change cooldown history, or forge last-dose information — the record is unchanged (proven by `p0_2_trusted_adapter_boundary` and the tests).
- Coverage: `tests/test_p0_2_trusted_adapter.py` (6). New captures: `p0_2_trusted_adapter_boundary`, `p0_2_invalid_coordinates_never_fall_back`.
- `tests/test_api_persistence.py` and `tests/test_p0_c_scope_identity.py` re-scoped to the trusted boundary (header spelling aligned to the app).

## P1-1 — provisional vs verified weather split
- Direct engine (`rules/rule2_comprehensive.py`): `_weather_criterion()` evaluates a raw legacy payload only via `weather_scoring_eligible()`'s documented legacy-explicit-Celsius path and reports it with `provisional=true` in the criterion, a provisional limitation, `weather_scored=false` per-crop and top-level, and `weather_provisional=true`. A fresh verified reading is `weather_scored=true`, `weather_provisional=false`, and no provisional label. Stale/unverified/invalid/failed readings are never scored and never provisional.
- Public contracts (`services/preplanting_service.py`, `api/unified_workflow.py`): timestamped payloads are normalized and passed as verified evidence; raw legacy payloads (no timestamp/status) pass through to Rule 2 so the provisional path applies — the response carries `weather_provisional=true`, `context.weather_assessment.status="provisional_unverified"`, `recommendation_contract.weather_provisional=true`, and `weather_usable_for_scoring=false`. Fresh verified readings carry `status="scored"`, `weather_provisional=false`.
- Fixture freshness is time-stable: `config/weather_fixtures.json` declares `age_seconds: 5` per region anchored to the caller's effective now (no static `fetched_at` that ages out of the freshness window); static `fetched_at` remains as a compatibility fallback.
- Coverage: `tests/test_p1_1_provisional_weather.py` (10 new), `tests/test_p1_1_weather.py` (10). Evidence: `p1_1_provisional_vs_verified_split`, `p1_1_fixture_path_injected`, `p1_1_effective_location_reported`, `p1_1_wind_m_s_converted_to_kmh`.

## M1-A/B/C/D/F — preserved blocks (re-verified live at final HEAD)
- **M1-A**: fresh timestamp is NEVER sufficient; ambiguous-key, unverified-unit, stale, future-dated, invalid, missing and provider-failure readings are not scored. Explicit-Celsius legacy payloads are marked provisional, not verified. (`m1a_freshness_separate_from_usability`, `m1a_fresh_explicit_celsius`.)
- **M1-B**: confirmed-irrigation event ordering/idempotency. Same-id+identical → idempotent duplicate; same-id different payload → 422; older requested dates never reset usage. (`m1b_first_event`, `m1b_exact_duplicate`, `m1b_conflict_rejected`.)
- **M1-C**: one canonical farm/plot identity per request/response. Cross-component scope conflict → 422. (`m1c_component_scope_conflict`.)
- **M1-D**: trusted farm config always beats request-explicit coordinates; conflict is reported (`location_conflict`), never silently preferred. (`m1d_trusted_config_beats_request_coords`.)
- **M1-F**: full-suite verification — see `raw_pytest_output.txt` (**626 passed, 1 warning** at final HEAD).

## P1-3 — evidence bundle refresh
- `m1_evidence.json` (18 captures, re-captured live at final HEAD), `m1_audit_matrix.json`, `M1_REPORT.md`, `raw_pytest_output.txt`, `tests_inventory.txt`, `environment_versions.txt`, `source_integrity.txt` all refreshed at final HEAD `d517ecb`. No capture is hand-edited or copied; all runs through the actual API/provider/registry, offline, with SQLite in a temporary directory.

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
