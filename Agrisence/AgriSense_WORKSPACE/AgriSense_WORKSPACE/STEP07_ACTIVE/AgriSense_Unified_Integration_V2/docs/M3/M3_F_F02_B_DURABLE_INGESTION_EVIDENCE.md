# F02-B — partial evidence and explicit stop

**F02_B=PARTIAL_NOT_READY**. F02-A remains an independently accepted bounded design. This is an append-only progress record for a partial increment, **not** the F02-B acceptance evidence. Base `ad9b172de7adebf939f17af6baaf2dac1d98c7a4`; assigned branch `arena/39adb68d-agrisence`. Work was done on a clean isolated checkout and the original dirty worktree was not intentionally touched.

## Implemented versus not implemented

`iot/sensor_math_reference.py` is offline-only, has no runtime import/wiring, endpoints or physical device I/O. It implements a subset of parameterized arithmetic, rejects basic invalid numbers/units/domains, delegates existing VWC/unit, lux/PPFD and DLI logic, and labels estimates. Tests are synthetic. `config/sensor_reference_profiles/f02-b-offline-v1.json` is documentation-only, no runtime loader. More detailed scope and caveats are in [measurement investigation](M3_F_SENSOR_MEASUREMENT_CALIBRATION_AND_MODEL_COMPATIBILITY.md).

**Not implemented:** the SQLite coordinator, migration/preflight/cross-process lock, schema, registry/grants, node lifecycle, sessions/boot tombstones, replay and current-authority checks, transactional raw evidence/observations/receipts/cursors/audits, v3 ingestion or server-time integration. No F02 database was created. Existing `GreenhouseStore` performs multiple initialization mutations and has instance-local locking; an F02 entry point must coordinate all cooperating startup paths and exclude old binaries before writes, recheck under SQLite lock and establish copied-source provenance. As none of this is implemented or tested here, exposing an ingestion service or claiming replay/migration safety would be unsafe. This is unfinished engineering rather than proof the design is impossible.

Additional gaps: no verified physical profile lifecycle or immutable machine-readable enforcement, no exact-variant registers, calibrated measurements, durable duplicate pulse accounting, calibrated tank-volume bounds, independent A/B feedback implementation, camera metadata schema, full crop/dataset audit, scientific validation or comprehensive sensor edge tests. No failure-injection, concurrent migration/replay, process crash, power-loss or hardware tests. Numeric examples are not physical commissioning. Restore missing integration pieces and mandatory matrix from F02-A and the owner authorization before independent F02-B acceptance review.

## Commands actually run

Environment: isolated Python 3.11.2/SQLite 3.40.1, venv outside repository, requirements-contract-tests plus FastAPI/httpx/python-multipart/Pillow installed from PyPI without changing dependency manifests. No full ML stack was rebuilt. Commands relative to `AgriSense_Unified_Integration_V2`; `V=/home/user/.cache/agrisence-f02/venv/bin/python`.

1. `$V -m pytest -q tests/test_f02_b_sensor_math_reference.py` initially exited 2 at collection due to an incorrect import name (`to_ec_ms_cm`); corrected to existing utilities and reran: **12 passed, exit 0**.
2. `$V -m pytest -q tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py tests/test_patch_iot_base.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_patch_rule3_device_safety.py` **640 passed, one Starlette deprecation warning, exit 0**; repeated after experimental-fit default gate, same result.
3. `$V -m pytest -q tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_d_pump_simulation.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_sensor_modularity.py tests/test_m3_b_feature_unit_validation.py` **134 passed, one Starlette deprecation warning, exit 0**. Existing suite results are regressions only; no new migration was exercised.

No full suite or remaining pump/vent/model suites were run in this increment; prior CP06-2 full suite is historical and does not validate new code. No skips or test assertions were modified. The venv is disposable and is not a reproducible deployment environment; keep `M3-B-RUNTIME-EXCEPTION-001` open.

## Status

* `F02_A=ACCEPTED_BOUNDED_DESIGN`
* `F02_B=PARTIAL_NOT_READY`
* `SENSOR_MATHEMATICS=PARTIAL_OFFLINE_REFERENCE_ONLY`
* `SENSOR_CALIBRATION=PHYSICAL_VERIFICATION_PENDING`
* `MODEL_FEATURE_COMPATIBILITY=PARTIAL_NOT_VERIFIED`
* `F02_C=NOT_STARTED`, `F03=NOT_STARTED`
* `TARGET_INTEROPERABILITY=NOT_VERIFIED`, `PHYSICAL_ACTUATION=NOT_AUTHORIZED`, `MERGE=NOT_AUTHORIZED`
