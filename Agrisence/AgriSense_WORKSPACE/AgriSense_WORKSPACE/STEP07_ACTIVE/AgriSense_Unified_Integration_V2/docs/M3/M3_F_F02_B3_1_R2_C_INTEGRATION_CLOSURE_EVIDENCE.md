# F02-B3.1-R2-C — partial integration evidence, NOT CLOSED

2026-11-26. Starting HEAD `38d6134f990f3e594553afdb5f7193c5fb2243a3`. This is **not** the requested final acceptance candidate. No owner acceptance, B3.2, B4, device authentication, ingestion or physical activity is implied.

## Implemented current-reading slice

`ProfileAuthority.execute_current_vpd` resolves both BME inputs under **one owned B2 read transaction**, using the same snapshot to normalize internally and execute an explicitly pinned FAO or Rule 3 profile. The trusted operator supplies explicit immutable role assignments, source profile IDs/versions/digests, principal/session, scope and policy pin; the trusted synthetic provider supplies current readings. These are not device-authenticated. The method rejects prebuilt `MeasurementResult` readings, wrong roles/scope/pins, stale quality and revoked sessions. Computation does not issue an ingestion token and does not prove physical truth. Source snapshots and normalized source results are retained with explicit roles in a frozen `CurrentIntegrationResult`, alongside final calculation and authority-document digest. A caller-constructed instance has no authority. The envelope is **limited to this current VPD slice**, not the requested unified envelope across all families.

The v5 synthetic authority file SHA-256 `fa636b810a08d61915f27476cbea2c4f5cef2aeaec9daa19faf371551501b136` chains unchanged v4. It adds two VPD profiles for actual canonical `v1:["farm","plot"]` location. The old offline profiles use `greenhouse`; they were not silently reinterpreted. V1–V4 remain byte-identical. A managed fixture shows 68°F and 60% RH → FAO ~0.935313 kPa or frozen Rule 3 ~0.933376 kPa, with current registry metadata and distinct channel sources. Restart and database logical contents before/after are tested. The operator's configured role bindings are trusted setup, not a cryptographic policy, and this design does not defend against arbitrary Python/database access.

RC-01: policy execution now checks exact expected source/result/counter record class before accessing role fields, including time-series records; wrong shaped-but-valid objects raise `MeasurementRejected`. RC-02: DLI policy admission now requires `0 < min_coverage <= 1`, consistent with execution; loader and a directly constructed malformed policy execution are tested. Existing pinned profiles were not rewritten. This does not authenticate offline inputs.

## Exact open boundary reproduction

The old offline dispatcher intentionally remains non-authoritative. From the backend root, using the test fixtures:

```sh
PYTHONPATH=tests:. /home/user/.cache/agrisence-f02/venv/bin/python - <<'PY'
from iot import sensor_math_reference as m
from test_f02_b3_1_r2b_closure import authority, run
from test_f02_b3_1_r1_math import source, result
v=source('voltage',2.5,'V',sensor='MQ135',method='adc_calibrated')
s=source('voltage',5,'V',channel='supply',sensor='circuit',method='reference')
l=source('resistance',10000,'ohm',channel='load',sensor='circuit',method='reference')
fake=m.MeasurementResult('resistance',10000,'ohm','derived','supported',(v,s,l),(m.TransformEvidence('mq135_load_divider','1',None,(),(0,1,2)),))
r=run(authority(),'mq135_gas_log_fit',resistance=fake,temperature=result('air_temperature',20,'°C',channel='t'),humidity=result('relative_humidity',50,'%RH',channel='h'))
print(r.status,r.value)
PY
# supported 100.0, exit 0
```

Consequence: an externally fabricated history is still accepted by the **offline** reference path; do not treat its output as trusted gas measurement. R2-C must add harness-owned circuit/source evidence and recomputation rather than attempting to authenticate a caller-created result. Also unimplemented: trusted historical capture and lifecycle/revocation semantics; integrated DLI, fit/run, counters/flow, switches, MQ, linear/light and remaining sensor families; complete outcome/quality policy and integrated changed-coefficient replacement/removal. Raw Modbus tuples, boolean switches and counter intervals are typed offline inputs, not F01 numeric-wire observations. B4 needs explicit compatible event contracts and durable authentication/replay design; do not force them into numeric observations. No software blocker external to the repository has been established; these are incomplete implementation work.

## Regression commands and results

Backend root, Python 3.11.2 and SQLite 3.40.1, pytest 9.2.0. Each command independently allocated a private database with `d=$(mktemp -d /tmp/agri-r2c-<group>-XXXXXX); export AGRISENCE_DB_PATH="$d/app.sqlite"; TIMEFORMAT='wall_seconds=%R'`. `V=/home/user/.cache/agrisence-f02/venv/bin/python`. Shell `time` is used (an initial attempt with absent `/usr/bin/time` exited 127 before running tests). All following exit 0, no skips or failures:

```sh
# new only: 17 passed, 0 warnings, pytest 2.86s, wall 3.146s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_partial_integration.py
# focused: 443 passed, 0 warnings, pytest 21.01s, wall 21.528s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_partial_integration.py tests/test_f02_b3_1_r2b_closure.py tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# combined numerical/sensor: 537 passed, 1 warning, pytest 21.72s, wall 22.392s
 time $V -m pytest -q tests/test_f02_b3_1_r2c_partial_integration.py tests/test_f02_b3_1_r2b_closure.py tests/test_f02_b3_1_r2b_partial_dispatch.py tests/test_f02_b3_1_r2a_authority.py tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# B2/persistence: 341 passed, 1 warning, pytest 32.04s, wall 32.760s
 time $V -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# F01/IoT: 612 passed, 1 warning, pytest 3.02s, wall 3.782s
 time $V -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
```

The warning is the existing Starlette `httpx` test-client deprecation. Prior full Rule 3 ML run remains **8 failed, 124 passed, 1 warning** due to absent pandas/lightgbm; not rerun. `M3-B-RUNTIME-EXCEPTION-001` remains open. See the R2-B closure evidence for all sixteen formula identities and their strictly bounded reference coverage.
