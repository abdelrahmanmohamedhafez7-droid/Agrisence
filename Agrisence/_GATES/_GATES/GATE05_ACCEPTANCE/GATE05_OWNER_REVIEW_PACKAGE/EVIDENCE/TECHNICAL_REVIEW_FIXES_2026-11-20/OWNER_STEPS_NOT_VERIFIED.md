# NOT VERIFIED — Owner Steps & Status

This file is an explicit record of what was NOT verified in this session and the exact
steps the owner must take. Nothing marked here is claimed verified.

## 1. Windows acceptance run — NOT VERIFIED

**Status: NOT VERIFIED.** Historical G5C_HF01 evidence (`G5C_HF01_REGRESSION_RECONCILE/OUTPUT/G5C_HF01_WINDOWS_EVIDENCE.json`)
reports tests-only 812 passed / 1 skipped, missing tests_disease 85 passed / 1 skipped,
full corrected 897 passed / 2 skipped (skips: `test_gate04_scoped_history_m10a.py:180`
symlink unavailable; `test_integration_contracts.py:181` Ultralytics).

**Owner steps (exact):**
1. On the Windows machine with the project checkout (`arena/38ada4cb-agrisence`, head 80420f6 + the working-tree changes for this correction set):
2. Create/activate the project venv (Python 3.12+ per `requirements.txt` header — **do NOT substitute the 3.11.2 Linux venv**; note the header discrepancy).
3. Install dependencies per `requirements.txt` and `requirements-unified.txt`.
4. Run: `python -m pytest tests tests_disease -q`
5. Record the pass/skip counts; they must be explicitly recorded into the G5C_HF01_WINDOWS_EVIDENCE.json or a successor.
6. If any test fails on Windows (e.g. symlink/path/platform issues), record the exact failure in the review package and do NOT mark Gate05 approved.

**Note:** Linux evidence (396 passed, 1 warning) is NOT interchangeable with the Windows
acceptance run. Do not copy the Linux number into the Windows evidence file.

## 2. Real model inference — NOT VERIFIED

**Status: NOT VERIFIED.** The disease models (tomato + cucumber), the Rule 3 GRU pipeline,
the light-conversion pipeline and the catboost T_air fallback are not run in this sandbox.
No prediction is claimed here.

**Owner steps (exact):**
1. On the machine that owns the model artifacts, confirm the artifact paths and sha256 match `MODEL_AUDIT_AR.md` / `SHA256SUMS.txt` (`verify_source_integrity.py` / `verify_real_models.py`, run on that machine).
2. POST `/api/v1/disease/predict` with the real leaf images (e.g. `G5B_REAL_AI_INPUT_OUTPUT/a1.jpg`, `p1.jpg`, `early_blight_leafcux1200.jpg`) to confirm the disease model routes and predictions emit honestly-gated outputs (not fabricated).
3. Run a greenhouse climate cycle through `/api/v1/cycle` with 6 valid 5-minute readings to confirm Rule 3 climate inference executes (the Linux evidence is test-level, not a live model run).
4. Record the outputs in the corresponding G5A/G5B evidence logs; do not mark these VERIFIED without a real response.

## 3. HTTP weather provider — NOT VERIFIED

**Status: NOT VERIFIED.** The `HttpWeatherProvider` (Open-Meteo) is implemented but never
reachable from this sandbox (network is unavailable; sandbox failure is reported honestly as
`provider_failure`). The `FixtureWeatherProvider` is deterministic and is the default
test/fixture source.

**Owner steps (exact):**
1. On a machine with outbound internet access, configure `weather_source="http"` and `weather_region="giza"` (or `cairo`) for the workflow call.
2. Confirm the response reports `provider="http"` with a fresh `fetched_at` and a plausible temperature; record the ISO-8601 timestamp and temperature in the review package.
3. Confirm a fresh reading scores (Rule 2 `weather_scored=true`) and a stale read is refused honestly.

## 4. Gate05 approval — explicitly NOT GIVEN

Gate05 is NOT approved. Do NOT close it, merge the PR, or declare production readiness.
