# M3-D evidence pack — 2026-11-22 (regenerated after hard-cap/tolerance corrections)

**Tested source commit:** `241c3776f2f3379a1f14ae2b30a9831e18dc358c` (this working tree)
**Date:** 2026-11-22 (actual verification date)
**Branch:** `arena/m3-d-irrigation-simulation` (Draft PR stacked on M3-C; not merged)
**State:** independent-review checkpoint — pre-merge, no physical actuation, no production thresholds

## Contents

- `full-regression-raw.txt` — `pytest tests tests_disease -q` → **1110 passed / 1 skipped / 1 warning (51.92s)**
- `focused-m3d-raw.txt` — 141 focused M3-D tests (water_source + pump_simulation + api_integration + e2e) → **141 passed**
- `inherited-m3c-raw.txt` — 157 inherited M3-C tests (unchanged) → **157 passed**
- `inherited-m3b-raw.txt` — 74 inherited M3-B tests (unchanged) → **74 passed**
- `00_source_hashes.txt` — sha256sum of the six M3-D-modified/new source files at the tested commit

## Note

This evidence pack is evidence-only. It is not a claim that any new production
threshold or calibration is verified. It is not a permission to claim a test
run that did not occur. It is not a release authorization.

## What changed since the previous pack

The tested source moved from `64791bc` to `241c377` (P0-1 immutable
authorized-dose hard cap sourced from the persisted authorization snapshot,
and P0-2 temporal-resolution duration tolerance: reported-duration tolerance is
10% of the recorded duration, the recorded-runtime bound has no temporal
tolerance, and the rate/volume consistency check is always applied — sub-floor
durations surface an explicit insufficient-evidence outcome). The full
regression grew from 1088 to 1110 passed because the CP-03 test corrections
replaced the real-time-sleep-based HTTP lifecycle tests with deterministic
injected-clock tests (genuinely compatible simulated stop timing).
