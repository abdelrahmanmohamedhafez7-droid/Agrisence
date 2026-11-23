# M3-D evidence pack — 2026-11-22 (refreshed 2026-11-23 after Final corrections)

**Tested source commit:** `ea5e55f7b623fe5ff58418927680814a78c81d22` (this working tree)
**Date of verification:** 2026-11-23 (actual verification date, UTC)
**Branch:** `arena/m3-d-irrigation-simulation` (draft PR stacked on M3-C; not merged)
**State:** independent-review checkpoint — pre-merge, no physical actuation, no production thresholds

## Contents

- `00_source_hashes.txt` — sha256sum of the seven M3-D sources + final-corrections test file at the tested commit
- `focused-m3d-raw.txt` — `pytest tests/test_m3_d_*.py -q` → **167 passed** (safety_contracts + pump_simulation + api_integration + e2e + water_source + final_corrections)
- `inherited-m3c-raw.txt` — `pytest tests/test_m3_c_*.py -q` → **157 passed** (unchanged)
- `inherited-m3b-raw.txt` — `pytest tests/test_m3_b_*.py -q` → **74 passed** (unchanged)
- `full-regression-raw.txt` — `pytest tests tests_disease -q` → **1136 passed / 1 skipped / 1 warning** (50.64s)

## What changed since the previous pack

The tested source moved from `362d93c` (CP-04) to `ea5e55f` (Final correction A — carried
unresolved uncertainty stays operationally relevant across cycle closure/midnight rollover;
Final correction B — one shared effective-policy resolution consumed by recommendation AND
lifecycle recompute). The focused M3-D suite grew from 155 to 167 tests (12
new Final-correction tests; 1 pre-existing events-ledger test rewritten to the corrected
semantics; 4 pre-existing tests updated to corrected-contract dose blocks). The full regression
grew from 1110 to 1136 passed. No physical actuation, no production thresholds.

## Note

This evidence pack is evidence-only. It is not a claim that any new production threshold or
calibration is verified. It is not a permission to claim a test run that did not occur. It is
not a release authorization.
