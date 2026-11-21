# M1 remediation report — weather reputation/usability, event ordering, canonical scope, six-journey config

Branch `arena/38ada4cb-agrisence`. Software-only evaluation; no live network calls; no production deployment.
Evidence captured at HEAD `6d6fd883a75d924f55d0be40d28e5fac9a70deed`.

## Scope
This round closes the six M1 acceptance gaps:
- M1-A: timestamp freshness is separate from verified usability
- M1-B: confirmed-irrigation event ordering, idempotency and replay safety
- M1-C: one canonical farm/plot identity per request/response
- M1-D: the six journeys consume the same config/location contract
- M1-E: sweep of the remaining unverified/inconsistent consumers
- M1-F: regression coverage (59 new tests) + full-suite verification
- M1-G: evidence bundle + this report

## M1-A — weather usability contract (implemented, verified)
- `weather_scoring_eligible()` is the single source of truth in `services/weather_provider.py`;
  all return paths of `resolve_weather` carry `usable_for_scoring`.
- A fresh timestamp is NEVER sufficient: ambiguous-key, unverified-unit, stale, future-dated,
  invalid, missing and provider-failure readings are not scored. Explicit-Celsius legacy payloads
  are marked provisional, not verified.
- `rule2_comprehensive._weather_criterion` gates on eligibility; `services/preplanting_service.py`
  and `api/unified_workflow.py` consume `usable_for_scoring` (screen requires fresh AND usable).
- Evidence: `m1_evidence.json` captures show `fresh` timestamp + ambiguous key → not scored
  (screen `insufficient_data`), while fresh explicit-Celsius → scored and screened.

## M1-B — confirmed-irrigation ordering (implemented, verified)
- Policy documented in `services/persistence.py` module docstring.
- Same-id + same scope + identical payload → idempotent duplicate (zero mutation).
- Same-id with any payload/scope mismatch → PersistenceError (never silent overwrite).
- Chronological events: rollover toward newer local day only, accrue daily/cycle,
  advance last_dose_*. Out-of-order events: recorded immutably, same-day daily accumulation,
  cycle always accumulates, last_dose_* never regresses, irrigating untouched.
- `get_irrigation_state` never resets an older requested date; older requested date returns
  the authoritative state flagged `requested_date_before_authoritative`.
- Evidence: `m1_evidence.json` captures `m1b_first_event` / `m1b_exact_duplicate` /
  `m1b_conflict_rejected`.

## M1-C — canonical scope contract (implemented, verified)
- `WorkflowRequest` carries top-level `farm`/`plot`. Effective scope = request top-level >
  single component scope > unscoped (legacy). Conflicting scopes across components (climate
  vs irrigation vs request) are rejected with 422, never silently mixed.
- `scope` in the response is the effective scope; climate_context can no longer override crop,
  environment or scope.
- `services/persistence.py` light samples/irrigation state remain scoped per (farm, plot).
- Evidence: `m1c_component_scope_conflict` capture returns 422 with a clear scope-conflict message.

## M1-D — six journeys share the same config/location contract (implemented, verified)
- All six journeys route through the shared `resolve_weather` path (pre-planting via
  `evaluate_preplanting`, monitoring via the shared monitor branch).
- `services/weather_config.py` is the documented, validated config layer
  (AGRISENCE_WEATHER_PROVIDER/REGION/LATITUDE/LONGITUDE/TIMEOUT_S/FIXTURES,
  AGRISENCE_FARM_LOCATIONS). No silent default city.
- Trusted farm location always beats request-explicit coordinates (conflict reported as
  `location_conflict`, never silently preferred). Request region beats config coordinates.
- `services/outdoor_weather_screening.py` itself refuses to screen any payload that carries
  eligibility markers and is NOT fresh+usable (defense in depth).
- `config/farm_locations.json` shipped, empty by default (trusted farm entries only).
- Evidence: `m1d_trusted_config_beats_request_coords` capture shows a fixture+trusted_farm
  request with conflicting request coordinates → `location_conflict`, screen `insufficient_data`.

## M1-E — sweep
- No remaining silent default-city/location fallback found: the HTTP provider's named-region
  lookup (giza/cairo/alexandria) is explicit and refuses anything else; the default is honest
  `missing`.
- `provider_status` is now the canonical honest status everywhere; `weather_provider_state`
  reports the same (not the score/not_scored flag that previously mingled two meanings).
- No `temperature` reads remain outside the eligibility gate.

## M1-F — verification
- Full suite: **610 passed, 1 warning** (Linux, offline) — was 508 at Gate05.

## P0-1 — trusted per-farm timezone for day boundaries
- Calendar-day boundaries (`daily_date`) now come ONLY from the trusted per-farm timezone
  (constructor default / env `AGRISENCE_IRRIGATION_TZ` / per-scope trusted farm config).
  Incoming timestamp offsets and host-system-local time are never trusted.
- Coverage: `tests/test_p0_1_trusted_timezone.py` (15). Evidence: `p0_1_cairo_day_boundary`,
  `p0_1_store_default_utc_contrast`, `p0_1_trusted_farm_conflict_reported`.

## P0-2 — invalid explicit location > region/config default
- Invalid explicit request coordinates are reported `invalid_location`, never silently replaced
  by the request region or the trusted farm config. Trusted farm config always beats
  request-explicit coordinates (conflict reported). Config > region.
- Coverage: `tests/test_p0_2_location_precedence.py` (10). Evidence:
  `p0_2_invalid_coordinates_never_fall_back`, `p1_1_effective_location_reported`.

## P1-1 — weather provider validation + effective location evidence
- Fixture provider constructed with the app's configured `AGRISENCE_WEATHER_FIXTURES` path
  (never the silent shipped default); explicit non-Celsius temperature is rejected, not
  relabeled; wind declared in m/s is converted (x3.6) with provenance, other/unknown units
  are omitted honestly. Effective location reported in `weather_location` and provenance.
- Coverage: `tests/test_p1_1_weather.py` (10). Evidence: `p1_1_fixture_path_injected`,
  `p1_1_wind_m_s_converted_to_kmh`, `p1_1_effective_location_reported`.

## P1-2 — legacy rule2 builtin vs trusted comprehensive path
- Legacy builtin (`rules/rule2_crop_suitability.py`, byte-identical to pinned trusted artifact)
  is registered but NOT active; the active registry path (`rule2_comprehensive_v2`) is the
  reviewed plugin dispatching to `rules/rule2_comprehensive.py`. Legacy signature rejects
  `weather=` explicitly; no production caller imports the legacy builtin directly.
- Coverage: `tests/test_p1_2_rule2_paths.py` (8). Evidence: `p1_2_rule2_separation`.

## P1-3 — evidence bundle refresh
- `m1_evidence.json`, `m1_audit_matrix.json`, `M1_REPORT.md` re-captured at the current HEAD
  (head_sha_pinned). New captures added; M1-A..F captures kept verbatim.

- New test files: `tests/test_m1_weather_eligibility.py` (19),
  `tests/test_m1_irrigation_ordering.py` (17),
  `tests/test_m1_scope_contract.py` (14),
  `tests/test_m1_six_journey_config.py` (9) — 59 new tests.
- Manual spot verification of out-of-order + duplicates + conflicts done in the session;
  all captured in `m1_evidence.json`.

## M1-G — evidence + this report
- This file, `m1_evidence.json`, `m1_audit_matrix.json` in this folder.

## Remaining issues (out of M1 scope, by design)
| Sev | Issue | Owner |
|-----|-------|-------|
| HIGH | Live Open-Meteo HTTP path NOT verified (no live network in this sandbox) | Owner |
| HIGH | Real disease inference NOT verified (weights not vendored) | Owner |
| MEDIUM | `config/weather_fixtures.json` is fixture-sourced — not a live forecast | Owner |
| MEDIUM | Six-journey greenhouse cycle path still needs scoped-buffer-enabled verification on a live deployment | Owner |
| LOW | `config/farm_locations.json` ships empty by design; trusted entries must be added per deployment | Owner/agronomy |

## Explicitly NOT done (by design)
- No merge to main; PR #1 stays open; Gate05/M1 acceptance is software-only evaluation.
- No actuator/hardware/pump commands; no simulation-recommendation-as-delivery.
- No agronomic approval beyond software-only contract verification.
