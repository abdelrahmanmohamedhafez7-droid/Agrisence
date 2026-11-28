# F02-B3.1-R2-B — partial dispatch implementation, not ready

2026-11-26. Base `88400554b7b96e889081f4291da6cba7077021c2`. The implementation is an executable increment, **not** R2-B closure or B3.1 acceptance. R2-C, B3.2 and B4 remain unstarted.

## Implemented

- `ProfileAuthority.normalize_registry` resolves the actual managed B2 session and channel on each call and returns the immutable registry snapshot alongside the result. It executes pinned BME compensated temperature/humidity/pressure conversions (°C/°F/K, percent/fraction, Pa/hPa/kPa), BH1750 raw decoding, and synthetic parameterized Modbus decoding. It rejects adverse quality and unsupported formula selection; no request can select a profile or formula. BH saturation is rejected by this specific profile's input range. BME compensation is not repeated.
- A version-2 profile extension validates synthetic/uncommissioned Modbus identity, input register stage, register identity, width, signedness, byte and word ordering, raw/decoded ranges, dimensional scale/offset, decoded intermediate unit and canonical output; it builds the existing R1 `RegisterSpec`. Registry-selected tests cover signed and unsigned registers and raw-register → °F intermediate → °C. These profiles are synthetic examples, not the owner's register map or plant-available NPK. Existing exact-unit and BH schemas still apply unchanged.
- R2-A pinned authority documents are byte-identical. New `f02-b3-1-r2b-authority-v3.json` chains v2, retains old profile content/states and adds synthetic BME, BH and Modbus bindings. Its SHA-256 is `ab28652fb8bdf8888fd84114a1d36e018a41e4e17d7ebedea750d5a28c0b2688`. It is a synthetic review candidate, not proof of deployment, physical commissioning or manufacturer accuracy.
- `offline_single_source`, `offline_multi_source`, `offline_time_series` and `offline_reference_fit` use fixed version-1 operation branches, exact keyword sets, and existing typed R1 functions, with no eval, dynamic function selection, or duplicate equations. Numerical tests exercise all 16 named transformations and both referenced fits. **These are caller-asserted offline arithmetic, not profile-authorized or authenticated multi-input derivation**. R1 types validate portions of the arguments, but not the complete formula-specific document schemas and authority required by R2-B.
- PA-02: history now identifies a registry channel by `(environment,node,binding_revision,channel)` independently of scope and inventory. Attempts to redefine tenant, farm, plot, inventory or profile for that identity are rejected; a new binding revision is required. The earlier R2-A binding mapping format is unchanged.
- PA-01: bounded, conservative simulation policy requires `observed_at == now`, with `now` provided by the **trusted harness**, and not earlier than actual B2 boot, binding and session creation; session creation must not precede binding or boot. This deliberately prohibits historical replay and future fixture observations and is not operational freshness policy. The old `bme280_temperature` method delegates to the same rule. Existing R2-A tests now pin registry/session clocks to their unchanged 2026-01-01 fixture time; assertions were not weakened. Earlier R2-A evidence and its old static-clock bootstrap are preserved as historical evidence; after this policy change that example requires a deterministic matching registry clock or current matching trusted time.

## Incomplete work and exact reproduction

The requested complete validated catalog and profile-authorized dispatcher are **not implemented**. `_FORMULAS` now includes exact units, BH1750 and Modbus only. Multi-input, calibration, light-estimate, DLI, MQ, counter, flow and float operations are callable offline through R1 typed inputs but do not have pinned formula-specific catalog documents or a trusted approved derivation path. Gas/circuit/coefficient dimensions, context, output-stage schemas and complete adversarial coverage still require implementation. A caller-created `MeasurementResult`, `GasFit`, `FlowCalibrationRun` or switch configuration is not authority; no experimental gas result is verified CO2. PA-03 remains open. R09–R13 remain partial and R2-C must authenticate multi-source/interval/circuit history, produce the unified immutable authority/result envelope and close quality/unsupported and compatibility integration.

A reproducible remaining failing operation from the backend root:

```python
import json
from iot.sensor_profile_catalog import _profile, canonical_digest
p = json.load(open('config/sensor_reference_profiles/f02-b3-1-candidate-v1.json'))['profiles'][0]
p.update(formula='lux_ppfd_estimate', permitted_transformation='lux_ppfd_estimate', formula_version='1')
p['digest'] = canonical_digest(p)
_profile(p)  # MeasurementRejected: unsupported formula
```

This deliberately does not constitute a proper light profile; it shows that the formula is not in the catalog whitelist at all. The corresponding R1 arithmetic is executable only through the explicitly untrusted offline path. Further work must add a versioned exact light schema and authority integration before retrying with a valid profile. Other missing family schemas have the same classification. No readiness claim is justified.

## Tests

Linux; Python 3.11.2, SQLite 3.40.1, pytest 9.2.0. Run from backend root. `V=/home/user/.cache/agrisence-f02/venv/bin/python`. Each concurrent group was prefixed with `d=$(mktemp -d /tmp/agri-r2b-<group>-XXXXXX) && AGRISENSE_DB_PATH="$d/app.sqlite"`, groups `focus`, `num`, `reg`, `f01`.

```sh
$V -m pytest -q tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# 232 passed, exit 0 (43 R2-B, 48 R2-A, 141 earlier)
$V -m pytest -q tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# 326 passed, 1 warning, exit 0
$V -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# 341 passed, 1 warning, exit 0
$V -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
# 612 passed, 1 warning, exit 0
```

Warnings are Starlette's existing httpx deprecation; no skips. Intermediate tests exposed: saturation is outside the pinned BH range and therefore rejects instead of returning unsupported; a test incorrectly shadowed the math module with a lease variable; and an attempt to mutate a B2 session timestamp correctly hit SQLite `IntegrityError: immutable identity`. Tests were corrected respectively to expect rejection, avoid shadowing, and use independent deterministic fixture clocks. Final runs above pass.

The prior Rule 3 ML run remains **8 failed, 124 passed, 1 warning** due to missing pandas/lightgbm, not rerun here. `M3-B-RUNTIME-EXCEPTION-001` remains open. No model dependency restoration or changes were performed.

```text
F02_B2=OWNER_ACCEPTED_BOUNDED_SIMULATION_REGISTRY_AND_SESSIONS
F02_B3_1_R2_A=RETAINED_BOUNDED_IMPLEMENTATION
FORMULA_PROFILE_SCHEMAS=PARTIAL_EXACT_BH_MODBUS_ONLY
CLOSED_FORMULA_DISPATCHER=PARTIAL_OFFLINE_ARITHMETIC_NOT_PROFILE_AUTHORIZED
REGISTRY_RESOLVED_NORMALIZATION=BOUNDED_BME_BH_SYNTHETIC_MODBUS
OFFLINE_MULTI_INPUT_DISPATCH=EXECUTABLE_UNTRUSTED_ARITHMETIC_ONLY
PA_01=BOUNDED_TRUSTED_FIXTURE_CLOCK_CANDIDATE
PA_02=CHANNEL_IDENTITY_GUARD_CANDIDATE
PA_03=OPEN_PENDING_R2_C
F02_B3_1_R2_B=PARTIAL_NOT_READY
F02_B3_1_R2_C=NOT_STARTED
F02_B3_1=IN_PROGRESS_NOT_ACCEPTED
F02_B3_2=NOT_STARTED
RULE3_FULL_ML_REGRESSION=FAILED_ENVIRONMENT_PENDING_RERUN
F02_B4=NOT_STARTED
SENSOR_CALIBRATION=PHYSICAL_VERIFICATION_PENDING
PHYSICAL_ACTUATION=NOT_AUTHORIZED
MERGE=NOT_AUTHORIZED
```
