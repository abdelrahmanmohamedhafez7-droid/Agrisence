# R2-C shared simulation context — partial, NOT READY

2026-11-26. Starting HEAD `581cc90df044438f7b4f86c7f4aba49a7e85a282`. Retained VPD and RC-01/RC-02. This is a usable shared-context increment, **not R2-C closure or B3.1 acceptance**. R2-C Priority B, MQ and replacement remain open.

## Executable boundary

`iot/f02_measurement_context.py` defines `SimulationMeasurementContext`, with trusted harness-supplied managed lease/session, fixed role bindings and explicit profile pins, optional single-source policy-to-role assignments, and fixture clock. These inputs are operator/provider trust roots, not device claims. Current captures use `_resolve_registry_in_transaction` and `_normalize_snapshot`; results retain the exact `RegistryProfileSnapshot`, original source, normalized result and source role. Opaque object-identity references are stored in the live context; fabricated dataclasses, snapshots, results and foreign-context references cannot be used as references. The immutable `SimulationEvidence` record is read-time evidence, **not** authorization or a B4 token. It carries distinct source contributions with role, snapshot and normalized evidence; calculation, approved policy identity, approval-document digest, synthetic/experimental classification, source-quality and profile-at-execution indicators, and always-false physical-measurement/model-eligibility indicators. Calculation status, transformation history and explicit failure reason remain on the underlying result. Current admissible-quality inputs only are captured. Unsupported/inadmissible normalization or computation is rejected rather than producing an authority envelope. This is a partial outcome policy; it does not yet provide a unified typed unsupported/rejected envelope for every family.

The context bounds source roles (32), policy pins (32), records (default 256, maximum 1024), history inputs (256), and lifetime (default 30 hours, maximum 48 hours). The clock must be aware and monotonic. Capture time is taken from the trusted clock; no historical timestamp parameter exists. Duplicate `(role, time)` capture within a context is rejected; this is **not** durable event deduplication. Each history record keeps the original snapshot; it is never relabeled with current state. Historical DLI execution checks that all original snapshots and histories match and re-resolves the current binding/session/profile within the owned read transaction. A revoked or replaced session or superseded binding blocks new capture and computation; already returned immutable evidence remains historical evidence, not renewed authority. Closing a context clears its internal references and denies subsequent inspection/execution; callers may retain already-returned evidence. Contexts cannot survive a lease/process restart, though a new context can resolve current registry state after restart.

Profile authority is immutable per context and has no live global retirement watcher: the operator **must close old contexts and load a newly approved pinned chain** on policy/profile change. The retirement test verifies that a new context with a retired profile cannot capture; it does not claim that an old pinned context discovers a newer authority by itself. Nor does this boundary defend against arbitrary malicious Python or direct database access.

## Working slices and example

V6 authority `f02-b3-1-r2c-authority-v6.json` SHA-256 `08c45ddcaf9dddec7bcc5af192890438807218342e0355d51baba49a90d54d91` chains unchanged v5. It adds a synthetic converted-input linear policy and an explicitly **experimental estimated-PPFD** DLI policy bound to the BH1750 high-mode profile/method; it does not assert a physical PPFD instrument. The existing `ProfileAuthority.execute_current_vpd` routes through the shared context as a compatibility adapter; current two-source VPD source resolutions and calculation happen within one read transaction, tested using SQLite transaction trace.

Complete managed fixtures and exact pins are executable in `tests/test_f02_b3_1_r2c_shared_context.py`. In that fixture, with a live context `c` and trusted clock at each sample time:

```python
# actual registry-bound synthetic BH1750 raw reading; values are harness supplied
source_ref = c.capture({'light': (120, 'good')})['light']
ppfd_ref = c.estimate_light(source_ref, policy='light')
assert c.evidence(ppfd_ref).calculation.value == 2  # 100 lux × .02
# Capture and estimate again each hour, 25 endpoints over one UTC civil day.
# c.daily_light(tuple(hourly_refs), policy='dli', local_date=day)
# returns 0.1728 mol/m², complete, experimental, model_eligible=False.
```

Partial 11-hour coverage is 11/24 and not complete; a two-hour gap with 1-hour maximum gap gives 0 integral, zero coverage and **not complete**. The result does not describe a verified measured day of zero light. Source profile and both BH decoding and experimental estimation profiles are preserved. The source result and the DLI history must be context-owned. Captured managed 68°F is converted to 20°C and passed to a pinned synthetic linear policy, giving 41; this is not physical calibration and not the requested changed-coefficient replacement. Independent frozen Rule 3 and FAO VPD results and old rejection tests are retained.

## Open items / finding dispositions

| Finding | Actual disposition |
|---|---|
| PA-03 | Partial: reusable immutable evidence with explicit contributions exists for current VPD, light, linear and estimated-light DLI; outcome and integration coverage are not family-wide. |
| SM-R09 | Open: trusted reference-instrument calibration fit/scope/history integration absent. |
| SM-R10 | Open: trusted flow calibration-run pairing absent. |
| SM-R11 | Open: trusted counters, interval and wrap-classification evidence absent. |
| SM-R12 | Open: no trusted MQ circuit/gas integration. The exact prior fake divider result is rejected as a context reference and MQ policy is rejected as not integrated; this is **not** successful integrated MQ execution. The existing offline dispatcher remains deliberately non-authoritative and still accepts the reproduced fake. |
| SM-R13 | Partial: trusted context operations accept only owned references and recompute from captured source results, but full family-wide result/history invariants remain open. |

Unimplemented Priority B: MQ circuit and experimental gas, counter/pulse volume/flow, switches and both reference fitting contexts; historical sample policy outside this estimated BH light slice; fully unified unsupported/quality semantics; and managed changed-coefficient replacement and independent capability removal. Linear calibration is only a current synthetic slice. Policy-to-role assignments are trusted constructor configuration; they do **not** establish the required immutable binding-revision-to-calibration-policy replacement lifecycle. Raw Modbus tuples, switch booleans and counter intervals remain typed reference inputs, not a change to F01 wire observations. B4 must design typed authenticated durable events and replay handling. Physical specifications, calibration, actuator authority, verified gas/CO2, model compatibility and physical truth are not established.

## Regression verification

Linux, Python 3.11.2, SQLite 3.40.1, pytest 9.2.0. Backend root. Each command ran with a **separate** private directory: `d=$(mktemp -d /tmp/agri-shared-<group>-XXXXXX); export AGRISENCE_DB_PATH="$d/app.sqlite"; TIMEFORMAT='wall_seconds=%R'`. `V=/home/user/.cache/agrisence-f02/venv/bin/python`. All commands below exited 0, with no failures or skips; times are pytest duration and shell wall duration respectively.

```sh
# New context: 17 passed; 0 warnings; 4.66s / 4.941s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_shared_context.py
# Focused: 460 passed; 0 warnings; 27.73s / 28.499s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_shared_context.py tests/test_f02_b3_1_r2c_partial_integration.py tests/test_f02_b3_1_r2b_closure.py tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# Combined numerical/sensor, including all new tests: 554 passed; 1 warning; 28.80s / 29.408s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_shared_context.py tests/test_f02_b3_1_r2c_partial_integration.py tests/test_f02_b3_1_r2b_closure.py tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# B2/persistence: 341 passed; 1 warning; 34.37s / 35.029s
 time $V -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# F01/IoT: 612 passed; 1 warning; 3.00s / 3.757s
 time $V -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
```

The warning is the existing Starlette httpx test-client deprecation. Previous full Rule 3 ML regression: **8 failed, 124 passed, 1 warning**; not rerun. `M3-B-RUNTIME-EXCEPTION-001` remains open. No dependency/runtime rebuild.

All 26 scientific manifest checks passed; v1–v5 SHA-256 values match the prior evidence. Original dirty workspace HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, status hash `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, binary diff hash `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd` are unchanged. No ingestion, persisted observations, actuation, model or science changes were made.
