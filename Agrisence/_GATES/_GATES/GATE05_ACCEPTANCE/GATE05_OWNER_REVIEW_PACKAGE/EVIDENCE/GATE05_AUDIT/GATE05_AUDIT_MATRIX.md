# Gate05 comprehensive audit matrix — human-readable

Branch `arena/38ada4cb-agrisence` (base `d80f903`, audited HEAD `8ca4fbe`). Evidence is
**software-only evaluation** — no live HTTP, no real model weights, no hardware actuation.
Machine-readable companion: `gate05_audit_matrix.json` (same rows).

Legend: **FIXED** = defect corrected and covered by new tests; **VERIFIED** = correct behavior
confirmed by existing/new tests; **PARTIAL** = partially implemented; **GAP** = unsupported or
unverified; **NOT VERIFIED** = requires owner-side acceptance (Windows + live HTTP + real inference).

| ID | Requirement | Actual code | Actual behavior | Status | Evidence | Remaining dependency |
|----|-------------|-------------|-----------------|--------|----------|----------------------|
| P0-A.1 | Greenhouse air/RH/CO2/DLI must be explicitly represented, not silently omitted | `rules/rule2_comprehensive.py` (active rule2_comprehensive_v2) | Observations absent → explicit insufficient_data per metric + coverage 1/8 + partial_assessment, no complete score | **FIXED** | `gate05_evidence.json#p0a`; `tests/test_p0_rule2_explicit_missing_air_criteria.py` (5) | Frozen legacy `rules/rule2_crop_suitability.py` not amended (registry-pinned) |
| P0-A.2 | Sensor matrix raw → normalization → Rule1 → crop criterion → Rule2 → API output | `rules/rule1_soil_analysis.py`, `rules/rule2_comprehensive.py`, `services/preplanting_service.py`, `api/app.py` | pH/EC/moisture/temp normalized + validated; N/P/K report-only (never independent criteria); salinity/TDS/texture unsupported by design; GH air/RH/CO2/DLI evaluated; external weather scored only when fresh | **VERIFIED (gaps explicit)** | tests + `gate05_evidence.json` | Salinity/TDS/texture need profile schema + 7-in-1 adapter changes |
| P0-B.1 | HTTP weather provider: current + 24h forecast, documented wind variable, units, honest failures | `services/weather_provider.py` | URL `current=temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m&hourly=…&forecast_hours=24&timezone=auto`; UTC-normalized timestamps; hourly capped at 24 | **FIXED** | 10 mocked-network tests | **NOT VERIFIED**: live HTTP in this sandbox |
| P0-B.2 | Ambiguous-°C non-verified or stale temperature must not score fresh nor reach risk screen/advisory ordering | `services/weather_provider.py`, `rules/rule2_comprehensive.py`, `api/unified_workflow.py` | Injected weather without timestamp → unverified → Rule2 criterion insufficient_data, weather_scored=false; stale → screen never built (insufficient_data, provider_status=stale); only fresh reaches screen + advisory ordering | **FIXED** | `gate05_evidence.json#p0b_stale…`; 3 regression tests | Trusted-adapter only (no production auth) |
| P0-B.3 | Configurable external-weather service for all six journeys; mocked-network + live-network instructions | `services/weather_provider.py`, `services/preplanting_service.py`, `api/unified_workflow.py` | `resolve_weather(payload, source, region, latitude, longitude, farm, plot)`; provenance always reported; hourly forecast advisory-only (`advisory_external_not_planting_clearance`) | **FIXED** | 10 mocked tests + fixture tests | Owner-side live acceptance required |
| P0-C.1 | Unify legacy/scoped climate & irrigation state; farm/plot identity; no client snapshot bootstrap | `api/app.py`, `services/persistence.py`, `api/unified_workflow.py` | CycleContext scoped (farm/plot validated); scoped six-reading buffers; light samples composite-PK migration; `/api/v1/cycle` uses server-authoritative scoped state; client claim reported ignored-conflict, never trusted | **FIXED** | `gate05_evidence.json#p0c_scoped_climate_cycle`; 6 tests | In-memory buffers are process-lifetime (by design) |
| P0-C.2 | Prevent climate-history mixing across unrelated farms/plots | `api/app.py`, `services/persistence.py` | Scoped buffer + scoped light samples + scoped irrigation state; cross-scope cycle → 409 | **FIXED** | `gate05_evidence.json#p0c_other_scope_…`; 6 tests | — |
| P0-C.3 | Confirmed-delivery handling (out-of-order, backdated, rollover, duplicates, limits, concurrency, replay, restart persistence) | `services/persistence.py`, `api/app.py` (`/api/v1/irrigation/*`) | BEGIN IMMEDIATE; global event_id idempotency; future events rejected; local-date rollover resets daily_used; fresh light_samples per farm/plot | **VERIFIED** (existing) | `tests/test_persistence.py`, `tests/test_api_persistence.py` | Local-date rollover trusts caller local date |
| P0-C.4 | Never auto-record simulated recommendations as delivered; software-only; actuation disabled | `api/unified_workflow.py` (`_independent_rule4`), `api/app.py`, `services/rule4_simulation.py` | Confirmed dose requires explicit `confirmed_delivery` event; simulation requires double opt-in; actuator fields always false; no auto-delivery | **VERIFIED** | `tests/test_p1_regression_weather_rule4_simulation.py`, `tests/test_api_persistence.py` | — |
| P1-A.1 | 18 crop profiles (season, region, lifecycle, suitability, weather) | `config/profiles_dynamic_draft.json` | 18 crops, 9 greenhouse + 18 open-field enabled; seasons explicit; `data_status=research_supported_unverified` for every crop | **VERIFIED (explicit gap)** | crop matrix below | No cross-environment validation claimed |
| P1-A.2 | 40 reference entries → criterion-level trace matrix; distinguish supported vs research vs unsupported | `config/profiles_dynamic_draft.json` | tomato/cucumber: 4 criterion-level legacy_source refs each per env; 16 crops: only generic `ref0/ref1` placeholders — no criterion-level provenance | **GAP (documented, not fabricated)** | crop matrix below | Crop-specific primary sources required |
| P1-B.1 | PPFD/DLI + modular components: real PPFD/lux → Rule3 per crop/scope; source/units/calibration/timestamps/coverage/isolation; registry integrity + rollback; Rule4 SHA evidence | `services/persistence.py`, `api/app.py` (lux_series), `rules/rule3_dynamic.py`, `services/core_component_registry.py` | lux_series ingested + persisted per farm/plot; scoped light history feeds Rule3; registry active rule2=rule2_comprehensive_v2, rule1/3/4=team_v1_2_4; preflight/activate/rollback verified; Rule4 file identical on main↔branch (`50a24cd1…`); stale SHA256SUMS entries documented | **FIXED / PARTIALLY VERIFIED** | 6 scope tests + `gate05_evidence.json` | Windows/live acceptance NOT VERIFIED |
| P1-C.1 | Documentation/delivery; stale reports; gap lists; research-vs-production distinction; tracked SQLite policy | `_GATES/_GATES/GATE05_ACCEPTANCE/*` (package) + `data/agrisense_state.sqlite3` | Runtime SQLite is gitignored (NOT tracked); docs distinguished research simulation vs production; older baseline retained | **FIXED / DOCUMENTED** | `gate05_evidence.json` | Owner decision on archive policy |
| P1-C.2 | Flutter/model-adapter/ESP32 simulation contracts stable | `iot/adapters.py`, `iot/contracts.py`, `models/model_adapters.py` | DisabledESP32Adapter never connects; contracts unchanged | **VERIFIED** | `tests/test_api_contract.py` | — |
| T.1 | Test reconciliation; owner-side Windows acceptance procedure | `tests/`, `tests_disease/` | 508 collected + passing on Linux; Windows 897 passed/2 skipped recorded separately (different environment) | **VERIFIED (Linux)** | `pytest` logs; NOT VERIFIED for Windows | Owner-side Windows acceptance |

## Rule4 `artifact_sha256` — evidence and provenance

- `rules/rule4_dynamic.py` SHA-256 = `50a24cd1af93b495da066fcc133f31f8acd23ee328840ef794729a5f871802d2` (current branch working tree and `git show main:rules/rule4_dynamic.py` — **identical**).
- Single commit `d80f903` added the file; no subsequent edit; not modified in this session.
- `SHA256SUMS.txt:159` and `UPSTREAM_TEAM_SHA256SUMS_ORIGINAL.txt:79` carry stale `3da0e7e2…` hashes (hand-written, never refreshed).
- The registry (`config/core_component_registry.json`, `services/core_component_registry.py`) is the authoritative integrity pin — actual registered hash = `50a24cd1…`. **No blind repin was made.**
- Decision: leave the stale record in place; it is upstream evidence, not blindly repinned. If the owner wants a refreshed canonical hash record, it must be generated by re-running the real verification pipeline (never by hand-editing).

## 18-crop matrix (all enabled; all `data_status=research_supported_unverified`)

| Crop | Lifecycle | Season (Egypt) | Env | Source status |
|------|-----------|----------------|-----|----------------|
| cucumber | annual | year-round | GH + OF | legacy_source refs (tomato/cucumber only) |
| tomato | annual | year-round | GH + OF | legacy_source refs (tomato/cucumber only) |
| wheat | annual | winter (Nov–Apr) | OF | generic ref0/ref1 (unsupported) |
| maize | annual | summer (Apr–Jul) | OF | generic ref0/ref1 (unsupported) |
| potato | annual | winter (Oct–Dec) | OF | generic ref0/ref1 (unsupported) |
| pepper | annual | year-round | GH + OF | generic ref0/ref1 (unsupported) |
| eggplant | annual | year-round | GH + OF | generic ref0/ref1 (unsupported) |
| lettuce | annual | winter / cool | GH + OF | generic ref0/ref1 (unsupported) |
| onion | annual | winter / dry | GH + OF | generic ref0/ref1 (unsupported) |
| faba_bean | annual | winter (Nov–Apr) | OF | generic ref0/ref1 (unsupported) |
| strawberry | perennial | winter / year-round | GH + OF | generic ref0/ref1 (unsupported) |
| melon | annual | summer | GH + OF | generic ref0/ref1 (unsupported) |
| watermelon | annual | summer | GH + OF | generic ref0/ref1 (unsupported) |
| grapes | perennial | autumn / spring harvest | OF | generic ref0/ref1 (unsupported) |
| citrus | perennial | spring / autumn harvest | OF | generic ref0/ref1 (unsupported) |
| mango | perennial | summer / autumn harvest | OF | generic ref0/ref1 (unsupported) |
| guava | perennial | summer / autumn harvest | OF | generic ref0/ref1 (unsupported) |
| date_palm | perennial | autumn / winter harvest | OF | generic ref0/ref1 (unsupported) |

> Only tomato and cucumber carry criterion-level legacy sources; all other crops carry generic
> placeholders. **Do NOT equate a 2-criterion match (ph+ec) with complete multi-criterion assessment.**

## Data policy (tracked SQLite)

- `data/agrisense_state.sqlite3` (~775KB, currently 4171 light_samples rows + 0 irrigation rows) is **gitignored** via `.gitignore` (`data/*.sqlite3`). It is runtime persistence, never a tracked/protected evidence file.
- Policy: do NOT commit runtime SQLite; do not delete protected evidence. Seed/test data belongs in synthetic fixtures (e.g. `services/weather_fixtures.json`, `tests/` fixtures), never in runtime databases.
- Drift note: light_samples count has drifted across audit visits (3880 → 4074 → 4171). Investigate at owner acceptance time; no deletion proposed.

## Test reconciliation

- Linux full suite (this audit): `pytest tests tests_disease -q -p no:cacheprovider` → **508 passed, 1 warning** (508 collected).
- Windows record (HF01, different environment): 897 passed / 2 skipped. These are not comparable environments; do not claim Windows verification from Linux runs.
- Owner-side Windows acceptance procedure: see `OWNER_STEPS_NOT_VERIFIED.md` (source integrity, required tests, real disease inference, cucumber/tomato climate inference with valid 6×10, combined monitoring, scoped Rule3/Rule4, live Open-Meteo current+forecast).
