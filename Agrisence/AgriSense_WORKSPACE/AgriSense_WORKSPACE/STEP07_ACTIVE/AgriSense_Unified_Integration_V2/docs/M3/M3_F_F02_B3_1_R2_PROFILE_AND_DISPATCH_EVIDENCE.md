# F02-B3.1-R2 — partial offline guard work, NOT acceptance ready

2026-11-26. Base `cf01271df806085491b5747ca2c2cea1c3371b16`; accepted B2 `9f4af4c60f12c3c3d4f81e145a4362dc74064a55` is an ancestor. This is an incomplete R2 increment, not trusted normalization, B3.1 acceptance, or a B4 interface. No telemetry, physical commissioning, service or actuation was implemented.

## What changed and what remains open

- The existing catalog rejects physical commissioning and contradictory verification/commissioning pairs. Its old `resolve_binding` is now explicitly documented as offline compatibility only: a caller-constructed `ChannelBinding` is not registry authority. The old pinned artifact was not altered. Digest is content identity, not signature, approval, or calibration proof.
- Linear reference fit now checks cross-pair kind/deployment/location and stable source location, sensor and profile in each series. It remains offline and caller-asserted: no independently trusted reference instrument, method compatibility policy or catalog approval is established.
- Flow reference fit now requires a `FlowCalibrationRun` description and checks same deployment/location, independent channels and observation time within the run and skew. It is an intentional API change to `fit_flow_reference`; the R1 test was updated to provide this description without weakening its assertions. The run is caller-constructible and **not trusted**; reference quantity integration interval, history, instrumentation and authorization remain unproven.
- Counter delta compares source profile identity (including version and digest), stage and unit. Unknown profiles still compare equal; there is no authenticated encoding/modulus/interval/wrap classification or trustworthy boot evidence. Caller-provided classification is not proof.
- MQ135 resistance now requires an explicitly labelled calibrated MQ135 ADC source; the gas path requires the documented circuit step shape, with existing ambient pairing/quality checks. Shape and caller-constructible dataclasses can be forged; arithmetic is not proof that a validated path was executed. Supply/load context is not registry-approved. No gas value is physical/model CO2.
- Result checks reject unknown kind/unit/stage, malformed supported values, missing reason and unknown transform/version. This is not a complete stage/history invariant or an authority mechanism. A syntactically valid result and its transformations are caller-constructible; it may falsely assert history or quality. All outputs remain non-model-eligible.

R09–R11 and R13 were reproduced on R1 before changes: unrelated temperature/pressure linear fit gave slope 2; different-location flow reference gave K=100; changed source profile v1→v2 gave delta 1; a bogus kind/stage/string result constructed. R12 was also reproduced from `git show HEAD:./iot/sensor_math_reference.py` loaded in an isolated Python module: unrelated decoded resistance 10000 ohm and synthetic ambient/fit yielded gas value 100.0. New tests reject those simple examples; none proves trust or full closure.

## Individual dispositions

| Finding | Status |
|---|---|
| SM-01 | Partial: strict evidence preserves explicit F01 quality; old helpers/lookup and caller records remain non-authoritative. |
| SM-02 | Bounded arithmetic only: distinct FAO instantaneous and frozen Rule 3 diagnostic; below-freezing science and model applicability remain unreviewed. |
| SM-03 | Open: catalog is pinned and more restrictive, but full versioned approval/history, retirement and trusted binding/dispatch absent. |
| SM-04 | Bounded offline switch behavior; no physical or actuation authority. |
| SM-05 | Partial: typed math and extra result checks; complete closed stage/history invariants absent. |
| SM-R01 | Bounded R1 provenance only; caller identity is not trusted. |
| SM-R02 | Bounded R1 indexed evidence only; history is forgeable. |
| SM-R03 | OPEN: comprehensive catalog lifecycle, exact context and trusted approval not implemented. |
| SM-R04 | R1 bounded light reference; saturation/adverse-quality restrictions preserved. |
| SM-R05 | R1 bounded instantaneous air pairing/reference; not an authorized physical input. |
| SM-R06 | R1 bounded civil DLI, zero and partial coverage not complete. |
| SM-R07 | Partial: offline arithmetic; reference, counter and MQ authority gaps remain. |
| SM-R08 | OPEN: strict actual managed B2-registry snapshot and closed dispatcher not implemented. |
| SM-R09 | PARTIAL: simple dimension/location/history mismatches rejected; trusted context and full method policy absent. |
| SM-R10 | PARTIAL: explicit untrusted run description and scope/timing checks; trusted run pairing and interval/history authorization absent. |
| SM-R11 | PARTIAL: source profile/stage/unit continuity; encoding, modulus and wrap classification are not trusted or registry-resolved. |
| SM-R12 | PARTIAL: requires MQ circuit-shaped history and ambient checks; history can be fabricated and path/context not trusted. |
| SM-R13 | PARTIAL: closed result kind/unit and transform ID/version plus basic value/stage checks; full history matrix and authority absent. |

B2 extension contains inventory reference, canonical unit and profile ID/version, **not** profile digest, exact model/variant or input stage. These must never be inferred as binding-authoritative. A future implementation needs a reviewed pinned configuration keyed to exact active registry binding/inventory, with explicit missing metadata rejection and no second persistent authority, under an actual managed lease. It must validate active deployment, tenant, node, revision, channel, grant, scope, plot and exact profile identity/status/time. No implementation in this increment provides such a snapshot. Closed typed formula dispatch, explicit history/retirement and formula-specific dimensional schemas for the required operations remain outstanding. Direct `ProfileCatalog.normalize` is legacy arithmetic, not B2 authorization.

## Verification

Linux, Python 3.11.2, SQLite 3.40.1, pytest 9.2.0, `/home/user/.cache/agrisence-f02/venv/bin/python` (`V` below). Run from the backend root. Each concurrent application-importing test process used a separate securely allocated `mktemp -d` directory, with `AGRISENSE_DB_PATH="$d/app.sqlite"`.

```sh
V=/home/user/.cache/agrisence-f02/venv/bin/python
$V -m pytest -q tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py
# 141 passed, exit 0
# Following each command was prefixed d=$(mktemp -d /tmp/agri-r2-<group>-XXXXXX) && AGRISENSE_DB_PATH="$d/app.sqlite"
$V -m pytest -q tests/test_f02_b3_1_r2_partial_guards.py tests/test_f02_b3_1_r1_math.py tests/test_f02_b3_1_sensor_math.py tests/test_f02_b_sensor_math_reference.py tests/test_light_conversion.py tests/test_sensor_modularity.py tests/test_patch_rule3_device_safety.py tests/test_p1_regression_weather_rule4_simulation.py tests/test_m3_b_feature_unit_validation.py
# 235 passed, 1 warning, exit 0
$V -m pytest -q tests/test_f02_b2_3_r1.py tests/test_f02_b2_3_sessions.py tests/test_f02_b2_2_registry.py tests/test_f02_b2_managed_database.py tests/test_f02_b2_registry_partial.py tests/test_f02_b1_3_database.py tests/test_f02_b1_schema.py tests/test_f02_b1_preflight.py tests/test_persistence.py tests/test_api_persistence.py tests/test_m3_e_vent_persistence.py tests/test_m3_e_vent_dual_window_migration.py tests/test_m3_e_vent_cp03cb_review.py
# 341 passed, 1 warning, exit 0
$V -m pytest -q tests/test_patch_iot_base.py tests/test_f01_d1_contracts.py tests/test_f01_d2_contracts.py tests/test_f01_e2a_contracts.py tests/test_f01_e2b_artifacts.py tests/test_f01_e2r1_contracts.py
# 612 passed, 1 warning, exit 0
```

Warnings are the existing Starlette httpx test-client deprecation; no skips. Intermediate guard suite failed twice (140 passed, 1 failed) because a catalog-edit script had a syntax error and did not apply; script was fixed and final commands above rerun. Previous full Rule 3 ML result remains **8 failed, 124 passed, 1 warning**, missing pandas/lightgbm; it was not rerun and is not covered by the green numerical group. `M3-B-RUNTIME-EXCEPTION-001` stays open. B3.2 must restore and document the pinned supported runtime, not arbitrarily upgrade dependencies.

Scientific manifest 26/26 verified with `sha256sum -c`; candidate catalog SHA-256 `0a18e085921f267bdc43f82e61824dbb672995399808ce5173d27d01c8210db2` unchanged. Original dirty checkout HEAD `fb77eb64c9ed0a7b7c25fb7b9a27614098ae57bd`, NUL-terminated porcelain status hash `4c16af753b11c316510bbcf387737aa260eabb4b7aed36ab3bb4a51bdfdfdff2`, binary diff hash `773cd58332c01f0d1955c5c90375eda24dd2f0f9714cb1c2ef85962e6b7472fd` unchanged. Final containing commit cannot be self-recorded; inspect local/remote branch HEAD.
