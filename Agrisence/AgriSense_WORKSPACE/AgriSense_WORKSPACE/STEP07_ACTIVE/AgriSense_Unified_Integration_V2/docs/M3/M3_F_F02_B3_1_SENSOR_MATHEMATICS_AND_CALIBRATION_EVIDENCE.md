# F02-B3.1 — partial executable sensor mathematics and profile candidate

2026-11-26. Starting branch `arena/39adb68d-agrisence`, local and remote `9f4af4c60f12c3c3d4f81e145a4362dc74064a55`; B1 and F02-A are ancestors. Owner accepted bounded B2; see [acceptance](M3_F_F02_B2_BOUNDED_OWNER_ACCEPTANCE.md). This increment is **not complete and is not ready for independent acceptance**. It provides executable progress rather than only a source survey; unresolved requirements below remain mandatory. Neither physical calibration nor model compatibility is claimed.

## What is implemented

* Extended the existing `iot/sensor_math_reference.py`, not another mathematics engine. Added immutable quality, source unit/stage, method, timestamp, raw evidence and transform/reference fields to `Quantity`; `exact_convert`, `apply_linear`, estimate helpers and new VPD result retain available provenance. `air_vpd_measurement` combines both input identities/qualities, methods, profile references and timestamps and uses conservative aggregate quality; FAO version differs from frozen Rule 3. Existing legacy APIs and assumptions still have the limitations listed below.
* Added conversion coverage, parameterized 16/32-bit register/byte/word-order/signedness/scale/range decoding, daily civil-time DLI with full-day denominator/quality/gap/duplicate checks including DST, two independently configured typed floats with explicit uncommissioned/fault/missing/contradiction and no pump authority, and fit evidence with residuals, RMSE, distinct points, profile references and constant/ill-conditioned fit rejection. BH1750 max count rejects as saturation; flow and counter arithmetic gain selected numeric/domain checks. These are offline computations, not commissioned channels.
* Added pinned packaged profile candidate and immutable catalog in `iot/sensor_profile_catalog.py`, exact B2 binding-reference resolution and closed dispatcher for BME dimensional units and BH1750 high mode default MTreg only. It validates digest/identity, lifetime and core profile fields, and rejects unknown/mismatched bindings and formulas. Profiles are uncommissioned, and all quantities remain non-model-eligible. The original non-authoritative template is unchanged. Content digests are not signatures or physical evidence. No telemetry, observation writes or activation.
* Machine-readable *partial* capabilities and unchanged climate contract order appear in `config/sensor_reference_profiles/f02-b3-1-capabilities.json`. Formula sources, version identities, representative VPD differences, uncertainty and switch/camera/window boundaries: [formula reference](M3_F_SENSOR_FORMULA_AND_UNIT_REFERENCE.md). Profile replacement and B4 atomic evidence handoff: [lifecycle](M3_F_SENSOR_PROFILE_LIFECYCLE.md).

## SM dispositions and mandatory outstanding work

| Finding | Actual status |
|---|---|
| SM-01 | **PARTIAL.** Explicit quality and evidence propagate through the new VPD/catalog paths and adapted quantity transforms, but legacy `Quantity` defaults quality to `ok` for backward compatibility. Some old primitive helpers (`decode_register`, `bh1750_lux`, float/flow/MQ primitives) create results without original source identity, explicit quality or a full raw/result contract. Never use them as B4 ingestion authorization. Explicit source quality must become mandatory at a safe boundary; complete typed raw/decoded/calibrated/derived/unsupported/rejected result provenance and all reference/timestamps still need closure. |
| SM-02 | **PARTIAL.** FAO instantaneous air version and Rule 3 diagnostic are explicitly distinguished and compared; no frozen rule changed. The −40..85 software bound is not a verified uniform scientific accuracy range, especially below freezing; independent science review and evidence remain. Leaf and daily mean are not implemented or conflated. |
| SM-03 | **PARTIAL.** Pinned packaged candidate catalog validates core fields, BME/BH formulas and exact binding reference. It does not implement validated executable synthetic, experimental, documented Modbus, flow, or physical calibration profiles, complete coefficient dimensional checks for those methods, profile activation/persistence, or a fully authoritative reviewed catalog lifecycle. Candidate is not yet independently reviewed. Existing caller-supplied coefficient helpers are offline experiments only. |
| SM-04 | **PARTIAL.** New typed path supports independent polarities and fail-closed uncommissioned/fault/missing states without actuation. Legacy shared-polarity helper remains for compatibility; complete migration away from it and full edge coverage remain. |
| SM-05 | **PARTIAL.** Expanded units, explicit converted stage, numeric checks, Modbus and DLI boundaries, but complete canonical measurement catalog, consistent exceptions and comprehensive overflow/underflow and stage protections across **all** old helpers are not established. BH saturation currently rejects instead of returning a typed unsupported status. Parameterized Modbus still lacks exact register/profile identity in its result. |

Further mandatory items include MQ topology/ADC/attenuation context and evidence-gated experimental gas fits; full provenance-bearing flow/calibration and confirmed-single-wrap constraints; all required domain/quality/fixture tests; approved synthetic/reference profile transformations and result-contract integration; exhaustive B3.2 compatibility is deliberately not started. Experimental gas fits must not be activated; no default CO2, radiation, NPK or water-level percentage has been fabricated. Distinguish sample-method metadata (especially soil and nutrients) before any B4 normalization. Existing `dli_reference` with arbitrary expected duration is a legacy partial-period reference, not a daily coverage boundary. `M3-B-RUNTIME-EXCEPTION-001` remains open.

## B3.2 handoff, not compatibility approval

Ten climate features remain exactly `Tair, Rhair, CO2air, VentLee, Ventwind, Tout, Rhout, Windsp, Rain, Iglob`, six observations at five-minute spacing, ten-minute horizon. Tair/Rhair need exact conversion **and** location/method/commissioning; CO2 needs a gas-specific instrument; lee/wind openings need position feedback and wind mapping, not servo command; Tout/Rhout require an independent external source; Windsp/Rain require measurement/provider and training semantics; Iglob needs independently verified global solar radiation, not BH1750 lux. Forecast features and rule inputs require lineage, cadence, unit, method and model-version verification. Soil nutrient availability, water potential, texture, pH method and crop-specific rules need separate independent methods. Camera JPEG→RGB→model-specific preprocessing and independent domain validation are future work. This is a handoff, not the exhaustive B3.2 matrix and no mapping is activated.

## Verification and failures

Backend root `Agrisence/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2`; freshly recreated `/home/user/.cache/agrisence-f02/venv/bin/python` Python 3.11.2, SQLite 3.40.1, pytest 9.2.0, Linux. Each final parallel test group used a distinct disposable `AGRISENSE_DB_PATH=$(mktemp -u /tmp/<prefix>-XXXXXX.sqlite)` to avoid importing the app against one shared throwaway database. Set `V=/home/user/.cache/agrisence-f02/venv/bin/python`.

```sh
"$V" -m pytest -q tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# 29 passed, exit 0 (17 new parameterized cases + 12 legacy cases)
"$V" -m pytest -q tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# 123 passed, 1 warning, exit 0
"$V" -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# 341 passed, 1 warning, exit 0
"$V" -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
# 612 passed, 1 warning, exit 0
```

Each combined warning is Starlette TestClient `httpx` deprecation. First attempted combined runs encountered missing `PIL`, `rfc8785`, and `jsonschema` (collection exits 2); one simultaneously-imported disposable default app database also encountered a duplicate migration column due to concurrent initialization. Installed Pillow, rfc8785 and jsonschema in the isolated venv and used separate temporary test databases, then reran as above. No production/application database or original dirty checkout was touched. A full selected sensor/rule run **including** `tests/test_m3_b_rule3_end_to_end.py` exited 1: **8 failed, 124 passed, 1 warning**, because pandas or lightgbm are absent in this intentionally minimal venv; no claims of those eight passing, and no tests were weakened or skipped. The 123-pass numerical run above explicitly excludes that separate full-ML end-to-end file; the open ML exception remains. One new B2 binding test initially failed on a missing farm/plot constructor argument; corrected test setup before final rerun.

## Status

```text
F02_B1=OWNER_ACCEPTED_BOUNDED_SIMULATION_FOUNDATION
F02_B2=OWNER_ACCEPTED_BOUNDED_SIMULATION_REGISTRY_AND_SESSIONS
SM_01=PARTIAL
SM_02=PARTIAL
SM_03=PARTIAL
SM_04=PARTIAL
SM_05=PARTIAL
SENSOR_MATHEMATICS=PARTIAL_OFFLINE_NOT_READY
CALIBRATION_PROFILE_ENGINE=PARTIAL_NOT_READY
F02_B3_1=IN_PROGRESS_NOT_READY
F02_B3_2=NOT_STARTED
F02_B3=IN_PROGRESS_NOT_ACCEPTED
MODEL_FEATURE_COMPATIBILITY=PARTIAL_PENDING_B3_2
SENSOR_CALIBRATION=PHYSICAL_VERIFICATION_PENDING
F02_B4=NOT_STARTED
F02_C=NOT_STARTED
F03=NOT_STARTED
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```

Preservation check before commit: the B1, F02-A and original sensor commits are ancestors; all 26 scientific manifest hashes verified. Frozen fixture SHA-256 values are `fe362152d5da8106918de2f0ad08dcecd83c26977eed50b594dcf54d8fa130d8` (moving) and `616c93acd0afdbe9b607aa45044d99b9bed9a90b534980fa99383cb6c749355c` (awaiting). Plan/inventory V1/V2 hashes remain `46d4a1d43b287cdccc4666c593e61b896f5786874a1e6f1297a25e4a8cec3cdc`, `41d905d8f81f2011f48cc0db6e40bb39da3c85ffdd409dd60977775b9ca52409`, `8c6f3c2cca60fcd2dd66f3256aa98483d47b589431913b806a5c55bcc997adbf`. Historical sensor test, old profile template and preliminary evidence remain unchanged. Original dirty checkout HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, status hash `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, binary diff hash `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd` matched baseline.
