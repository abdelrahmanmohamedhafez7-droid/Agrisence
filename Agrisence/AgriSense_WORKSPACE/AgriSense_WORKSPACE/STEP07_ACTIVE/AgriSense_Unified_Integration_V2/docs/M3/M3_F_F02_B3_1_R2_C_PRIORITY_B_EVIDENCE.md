# F02-B3.1-R2-C Priority B — bounded integration candidate

2026-11-26. Starting HEAD `386247d5b8eaadb9a0a8bc790288e234a6d35676`. This is a **candidate for independent review**, not owner acceptance, production authorization, a B4 acceptance token, physical calibration or proof that real devices reported truth. Prior NOT READY documents are historical and preserved.

## Trust boundary and executable slices

The existing `SimulationMeasurementContext` retains opaque context-owned references, immutable `SimulationEvidence`/role-specific `SourceContribution`, actual managed-registry rechecks and bounded in-process history. It now accepts digest-pinned, bounded synthetic harness configurations for the extra typed sources and fixed runs; these documents are operator-trusted configuration, not another persistent registry or device authentication. No arbitrary `MeasurementResult`, constructed evidence, snapshot, `CalibrationPoint`, run description, boot ID or wrap claim authorizes a trusted calculation. All final outputs are non-model-eligible. Rejected/unsupported or adverse-quality inputs raise `MeasurementRejected` (or the managed registry's `ProvisioningError`) rather than becoming successful normalized measurements. Successful arithmetic, source quality, profile approval, experimental classification and daily completeness remain distinct. Source profiles, transformation IDs/version/profile/indexes and source correspondence are checked for context-produced results; fit wrappers are checked and preserve their points/run. A caller-constructed envelope is not a capability. The simulation operator, fixture values and clock are trust roots; unrestricted Python/database access is outside this boundary.

* **MQ:** `MQHarnessConfig` pins a synthetic calibrated ADC source and static circuit; static supply/load are explicitly `MQCircuitEvidence` projections required by the existing math, not registry observations. Temperature and RH are actual B2 captures. `capture_mq_voltage` → `mq_resistance` → `mq_experimental_gas` internally applies both pinned policies and rechecks managed ambient authority. Fixture 5 V / 2.5 V / 10,000 Ω gives 10,000 Ω and the synthetic ammonia fit yields 100 ppm. `test_fabricated_divider_rejected_by_actual_gas_entry_point` submits the exact prior fake to the now-implemented gas entry point, which rejects it; a genuine owned path succeeds. Gas is experimental and not verified CO2.
* **Counter/flow:** `CounterRunConfig` pins exact source binding, boot, encoding/modulus, run interval, expected fixture values and independent simulation wrap classification. The context uses actual B2 registry captures and derives boot/time from the snapshots, never from caller claims. The approved one-minute fixture 98→2, modulus 100 gives 4 pulses; the pinned 200 pulses/L policies give 20 mL and 20 mL/min. This fixed synthetic run is not general-purpose hardware wrap detection, durable event replay or pump accounting. Reset, other values, altered interval, duplicate, fault, foreign refs, replacement session/boot and superseded binding reject.
* **Switches:** `SwitchHarnessConfig` pins two distinct typed synthetic roles and an uncommissioned independent-polarity policy. The result is always `uncommissioned`; a separately labeled fixture-only logical diagnostic covers all combinations including contradiction and explicitly has `physically_commissioned=False` and `pump_authorized=False`. Missing, wrong-type, adverse-quality, role/scope/foreign substitutions reject. Neither tank percentage nor pump authority is produced.
* **Reference fits:** `ReferenceRunConfig` pins a fixed synthetic run, independent reference instrument and observation schedule. Linear pairs use managed BME Celsius captures and synthetic thermometer evidence, fit 2x+1, retain points, residuals/RMSE and run identity. Flow uses the managed typed synthetic interval-pulse channel and a separate synthetic volume instrument; 100 pulses/500 mL over the pinned interval gives 200 pulses/L. The run is internally constructed by the approved dispatcher from the pinned context; caller-created points/runs are not authority. These fixtures are not physical commissioning.
* **Replacement:** the separate versioned, hash-pinned calibration association document binds environment/node/revision/channel/source profile to exact calibration profile identity. Revision 7 uses linear version 1, 20→41; revision 8 uses version 2 with changed factor, 20→61. The real managed B2 test checks old session invalidation, rejection of the wrong profile under either revision, frozen old evidence, new authorized session, and suspension of an optional BH channel while the reconnected temperature path still works. No silent latest-version selection. The association document is pinned in software; deliberate older-binary/operator rollback is not prevented.
* **DLI:** a separately pinned versioned association binds the existing approved DLI policy to the exact upstream PPFD estimate profile, without changing old profile bytes. A different active, internally consistent `.03` estimate and mixed histories reject; the approved `.02` estimate, partial coverage and zero coverage remain tested. A zero-coverage integral is not a complete measured day.

The v7 profile authority `f02-b3-1-r2c-authority-v7.json` SHA-256 `ba9e17a4cd897d233435d591e32283bec3ddf8e6031e88b06fed8cd79c00c6bb` chains unchanged v6. Synthetic harness and association documents are separately operator-pinned or hard-pinned by the code and checked before use; see their SHA-256 values in the source tests and configuration files. `ReferenceRunConfig` and `CounterRunConfig` are deliberately fixed synthetic fixture runs, not general production calibration frameworks. Contexts must be closed and reconstructed when the operator changes approved authority; there is no global retirement watcher, signature or anti-rollback mechanism.

## Individual findings

| Finding | Bounded candidate disposition |
|---|---|
| PA-03 | Context evidence covers managed and synthetic contributions, static MQ config, captured histories, derived intermediates and fit/run results. Typed rejections do not issue an authority envelope. Independent review pending. |
| SM-R09 | Context-owned managed source and pinned independent synthetic reference, scope, method/unit, schedule, stable identity and exact pairing; numerical evidence retained. Physical calibration pending. |
| SM-R10 | Pinned synthetic flow interval, managed interval-pulse source, independent fixed reference instrument and internally constructed run; no caller-supplied run authority. |
| SM-R11 | Fixed trusted synthetic classification/run, current managed snapshot, source/boot/time/encoding continuity and bounded interval; not durable replay or general hardware wrap detection. |
| SM-R12 | Context-owned ADC and internally derived resistance, pinned static circuit and managed ambient inputs; direct prior forged-divider rejection. Offline reference arithmetic remains non-authoritative. |
| SM-R13 | Context membership and internal normalization/history/output checks cover these bounded paths; unrelated legacy arithmetic/dataclasses remain non-authoritative. |
| SC-01 | Versioned pinned binding/calibration associations and managed changed-coefficient replacement plus optional capability suspension demonstrated. |
| SC-02 | Exact DLI→PPFD profile association, alternative active estimate and mixed-history rejection. |
| SC-03 | Explicit contribution roles, synthetic/static/run details, owned intermediates, result/profile/index and quality checks; incomplete DLI remains explicitly incomplete. |

## Sixteen transformation identities

Each identity below has bounded context execution with source evidence and pinned profile; `S` denotes the earlier shared-context tests, `P` the Priority B tests, `C` retained R2-B closure tests. None establishes physical calibration/model eligibility.

| Identity | Context path / representative evidence |
|---|---|
| exact_units | managed BME/soil normalization; S `test_current_synthetic_linear_calibration_uses_captured_temperature`, P `test_managed_pressure_soil_and_irradiance_in_context` |
| bme280_driver_compensated_input | managed BME normalization; S `test_current_vpd_and_light_sources_are_registry_resolved` |
| modbus_affine | managed synthetic soil tuple; P `test_managed_pressure_soil_and_irradiance_in_context` |
| bh1750_counts | managed BH capture; S `test_current_vpd_and_light_sources_are_registry_resolved` |
| linear_calibration | managed captured temperature, binding association; P `test_changed_coefficient_binding_replacement_and_optional_removal` |
| fao56_instantaneous_air_vpd | single-transaction managed multi-source VPD; S `test_vpd_capture_and_computation_use_one_read_transaction` |
| rule3_air_vpd_diagnostic | same managed compatibility adapter; existing `test_current_multi_source_transaction_and_envelope` |
| lux_ppfd_estimate | owned BH result and exact experimental policy; S light test and P DLI association test |
| lux_irradiance_estimate | owned BH result; P `test_managed_pressure_soil_and_irradiance_in_context` |
| dli_civil_day_trapezoid | captured experimental history; S `test_daily_full_partial_and_no_coverage_from_captured_light`, P DLI association test |
| mq135_load_divider | owned synthetic ADC and pinned static circuit; P `test_mq_valid_circuit_and_gas_with_managed_ambient` |
| mq135_gas_log_fit | owned divider and managed ambient; same P test and fake-history adversarial test |
| same_boot_counter_delta | managed counter + pinned synthetic run; P `test_managed_counter_wrap_volume_flow_exact_run` |
| pulse_volume | same run and pinned K; same P test |
| pulse_flow | same run and pinned K; same P test |
| independent_float_switches | pinned uncommissioned discrete fixture; P `test_uncommissioned_switch_combinations_are_diagnostic_only` |

Raw Modbus register tuples, boolean switches and interval counters are typed simulation-reference values, **not** an extension of the accepted F01 numeric wire contract. B4 needs explicitly reviewed compatible event schemas, device authentication, transaction-time authority rechecks, durable capture/deduplication/replay and quality handling. No observation/history writes, network ingestion, production migration, real gas proof or pump authorization are added.

## Regression verification

Linux, Python 3.11.2, SQLite 3.40.1, pytest 9.2.0, backend root. Each group independently allocated `d=$(mktemp -d /tmp/agri-r2cpb-<group>-XXXXXX); export AGRISENCE_DB_PATH="$d/app.sqlite"; TIMEFORMAT='wall_seconds=%R'`. `V=/home/user/.cache/agrisence-f02/venv/bin/python`. All exit 0; **zero failures and zero skips**. Times are pytest / wall.

```sh
# Priority B: 49 passed, 0 warnings, 11.59s / 11.918s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_priority_b.py
# Focus: 509 passed, 0 warnings, 29.63s / 29.950s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_priority_b.py tests/test_f02_b3_1_r2c_shared_context.py tests/test_f02_b3_1_r2c_partial_integration.py tests/test_f02_b3_1_r2b_closure.py tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# Combined numerical/sensor: 603 passed, 1 warning, 30.06s / 30.539s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_priority_b.py tests/test_f02_b3_1_r2c_shared_context.py tests/test_f02_b3_1_r2c_partial_integration.py tests/test_f02_b3_1_r2b_closure.py tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# B2/persistence: 341 passed, 1 warning, 38.68s / 39.507s
 time $V -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# F01/IoT: 612 passed, 1 warning, 3.20s / 3.954s
 time $V -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
```

The warning is the existing Starlette httpx test-client deprecation. Full Rule 3 ML regression remains **8 failed, 124 passed, 1 warning**, not rerun; `M3-B-RUNTIME-EXCEPTION-001` remains open, and supported runtime restoration belongs to B3.2.

All 26 scientific artifact manifest hashes passed. Authority v1–v6, candidate catalog, frozen plan, both owner inventories and both historical SQLite fixtures match starting-commit hashes. The original dirty workspace HEAD and status/binary-diff hashes remain `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd` respectively. B2, R1, R2-A, R2-B and starting R2-C are ancestors.
