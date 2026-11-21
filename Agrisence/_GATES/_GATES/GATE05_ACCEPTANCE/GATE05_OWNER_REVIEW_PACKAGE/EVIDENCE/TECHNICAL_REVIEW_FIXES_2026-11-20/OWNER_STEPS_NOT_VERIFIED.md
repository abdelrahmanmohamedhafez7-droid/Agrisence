# NOT VERIFIED — Owner Steps & Status

This file is an explicit record of what was NOT verified in this session and the exact
steps the owner must take. Nothing marked here is claimed verified.

## 1. Windows acceptance run — NOT VERIFIED

**Status: NOT VERIFIED.** Historical G5C_HF01 evidence (`G5C_HF01_REGRESSION_RECONCILE/OUTPUT/G5C_HF01_WINDOWS_EVIDENCE.json`)
reports tests-only 812 passed / 1 skipped, missing tests_disease 85 passed / 1 skipped,
full corrected 897 passed / 2 skipped.

**Owner steps (exact):**
1. On the Windows machine with the project checkout (`arena/38ada4cb-agrisence`), create/activate the project venv (Python 3.12+ per `requirements.txt` header — **do NOT substitute the 3.11.2 Linux venv**; note the header discrepancy).
2. Install dependencies per `requirements.txt` and `requirements-unified.txt`.
3. Run: `python -m pytest tests tests_disease -q` — expect **484 passed, 1 warning** on the Linux reference tree (exact Linux log: `raw_pytest_linux_484_after_correction.txt`).
4. Record the Windows pass/skip counts explicitly; do NOT copy the Linux number into a Windows evidence file.
5. If any test fails on Windows (e.g. symlink/path/platform issues), record the exact failure and do NOT mark Gate05 approved.

**Note:** Linux evidence is NOT interchangeable with the Windows acceptance run.

## 2. Real model inference — NOT VERIFIED

**Status: NOT VERIFIED.** The disease models (tomato + cucumber), the Rule 3 GRU pipeline, the light-conversion pipeline and the catboost T_air fallback are not run in this sandbox. No prediction is claimed here.

**Owner steps (exact):**
1. On the machine that owns the model artifacts, confirm the artifact paths and sha256 match `MODEL_AUDIT_AR.md` / `SHA256SUMS.txt` (`verify_source_integrity.py` / `verify_real_models.py`, run on that machine).
2. POST `/api/v1/disease/predict` with the real leaf images (e.g. `G5B_REAL_AI_INPUT_OUTPUT/a1.jpg`, `p1.jpg`, `early_blight_leafcux1200.jpg`) to confirm the disease model routes emit honestly-gated outputs (not fabricated).
3. Run a greenhouse climate cycle through `/api/v1/cycle` with 6 valid 5-minute readings to confirm Rule 3 climate inference executes.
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

## 4. Scope-aware state isolation — honest boundary

**Status: VERIFIED at the code/test level for this repo; NOT a multi-tenant auth boundary.**
Farm/plot scope is an explicit persistence scope; it is NOT an authentication boundary. It prevents cross-scope state leakage at the persistence layer once a caller pins its scope.

**Owner step (exact):** commit to an adapter/reverse-proxy layer that authenticates each caller and pins the farm/plot scope (or requires an explicit trusted scope) before any untrusted client reaches the irrigation endpoints. Multi-tenant isolation requires that adapter.

## 5. Disabled tensiometer profile — NOT VERIFIED for real sensor use

**Status: disabled by design.** The `coco_tensiometer` profile is disabled because a tensiometer reports tension (kPa/centibar), not %VWC, and no substrate-specific calibration adapter exists. Do NOT enable it until an explicitly justified tension-to-VWC adapter is implemented and documented.

**Owner step (exact):** if tensiometer-based simulation is required, implement and document a substrate-specific tension-to-VWC adapter before enabling the profile.

## 6. Gate05 approval — explicitly NOT GIVEN

Gate05 is NOT approved. Do NOT close it, merge the PR, or declare production readiness.
