# M3-D evidence pack — 2026-11-22 (regenerated after contract-test corrections)

**Tested source commit:** `64791bcb3c38e7ec286171ff6f78dac41acd1d27` (this working tree)
**Date:** 2026-11-22 (actual verification date)
**Branch:** `arena/m3-d-irrigation-simulation` (Draft PR stacked on M3-C; not merged)
**State:** independent-review checkpoint — pre-merge, no physical actuation, no production thresholds

## Contents

- `full-regression-raw.txt` — `pytest tests tests_disease -q` → **1088 passed / 1 skipped / 1 warning (49.08s)**
- `focused-m3d-raw.txt` — 119 focused M3-D tests (water_source + pump_simulation + api_integration + e2e) → **119 passed**
- `inherited-m3c-raw.txt` — 157 inherited M3-C tests (unchanged) → **157 passed**
- `inherited-m3b-raw.txt` — 74 inherited M3-B tests (unchanged) → **74 passed**
- `00_source_hashes.txt` — sha256sum of the six M3-D-modified/new source files at the tested commit

## Note

This evidence pack is evidence-only. It is not a claim that any new production
threshold or calibration is verified. It is not a permission to claim a test
run that did not occur. It is not a release authorization.

## What changed since the previous pack

The tested source moved from `2499130` to `64791bc` (workflow/lifecycle
authoritative-state wiring + stop-time deadline parity + canonical-intent
replay identity + P0-3 evaluate-only lifecycle contract + honest contract-test
corrections). The full regression grew from 1044 to 1088 passed because the
M3-D suite now includes the e2e chain (test_m3_d_e2e.py) and the rewritten
HTTP contract (tests/test_m3_d_api_integration.py).
