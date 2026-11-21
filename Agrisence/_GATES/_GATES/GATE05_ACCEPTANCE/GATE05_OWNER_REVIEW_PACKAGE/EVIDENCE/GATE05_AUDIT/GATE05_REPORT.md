# Gate05 final remediation report — remaining issues (severity + ownership)

Branch `arena/38ada4cb-agrisence` @ `8ca4fbe` (audited). No merge, no gate close. Software-only evaluation.

## Fixed this round
- P0-A: explicit missing-air-criteria in Rule2 greenhouse path (5 regression tests).
- P0-B: Open-Meteo HTTP provider rewrite (documented `wind_speed_10m`, 24h forecast window, humidity/precipitation/wind parsing, UTC normalization, honest failures) (10 regression tests); stale/unverified temperature never reaches qualitative outdoor screen/advisory ordering (3 regression tests).
- P0-C: scoped buffers + scoped light samples + scoped irrigation state + farm/plot identity + ignored-claim reporting + client_state_claim deferral (6 regression tests); unified monitoring/cycle path uses scoped buffer.

## Remaining issues (NOT fixed here, by design)
| Sev | Issue | Owner | Why not fixed |
|-----|-------|-------|---------------|
| HIGH | **Live Open-Meteo HTTP path NOT verified** — no network egress in this sandbox; mocked-network tests only | Owner (Windows + live network) | Must not fabricate a live claim; documented owner acceptance steps required |
| HIGH | **Real disease inference NOT verified** (real model weights missing) | Owner | Weights not vendored in this repo; do not claim model verified |
| HIGH | **18 crops lack criterion-level source provenance** — only tomato/cucumber carry legacy_source refs; others carry generic `ref0/ref1` placeholders | Owner/agronomic lead | Cannot fabricate crop-specific sources; profile schema unchanged |
| MEDIUM | Salinity/TDS/soil-texture not modeled (7-in-1 adapter contract incomplete) | AgEng | Profile schema + adapter changes are a separate project, not folded into Gate05 |
| MEDIUM | Frozen legacy artifacts (`rules/rule2_crop_suitability.py`, `rules/rule1_soil_analysis.py` etc.) not amended | AgEng/team | Registry-pinned integrity; changes require preflight/activate/restart flow |
| MEDIUM | `SHA256SUMS.txt` / `UPSTREAM_TEAM_SHA256SUMS_ORIGINAL.txt` stale (rule4 `3da0e7e2…` vs actual `50a24cd1…`) | Owner | No blind repin; registry is authoritative (actual hash inside). Owner must decide whether to refresh the canonical record via the real pipeline |
| MEDIUM | Runtime `data/agrisense_state.sqlite3` drift (3880→4074→4171 light rows; 0 irrigation) | Owner | Gitignored runtime DB; investigate before owner acceptance |
| LOW | In-memory scoped buffers cleared on restart (by design) | AgEng | Process-lifetime state; not persisted |
| LOW | Windows record (897 passed / 2 skipped, HF01) vs Linux 508 passed — different environments, not interchangeable | Owner | Windows acceptance is NOT VERIFIED |
| LOW | `windspeed_10m` vs `wind_speed_10m` documentation note was already fixed; owner should confirm Open-Meteo docs when on live network | Owner | Evidence recorded; live re-verification needed |

## Explicitly NOT done (by design)
- No merge to main; no Gate05 close; no Gate06/07; no hardware/ESP32 actuation; no simulated-recommendation-as-delivery.
- No agronomic/human approval beyond software-only evaluation; no fabrication of live/measured/verified claims.
