# S03-CP05 — G01 integrated qualification record

Scope: `HOST_ONLY`. Nothing here is native qualification or authority
activation.

## Status ladder

| rung | state | basis |
|---|---|---|
| `G01_SOURCE_IMPLEMENTED` | **TRUE** | `services/g01/identity.py`, `services/g01/api_scope.py`, mounted on `api/app.py`; R2 reconciler and corrected adapter |
| `G01_HOST_TESTED` | **TRUE** | 117 passed / 0 failed / 0 errors / 0 skipped, exit 0 (`junit-g01-s03.xml`); 20/20 enforcement probe checks against the real app |
| `G01_NATIVE_QUALIFIED` | **FALSE** | qualified C13 runtime not reached in this checkpoint |
| `G01_INTEGRATED_QUALIFIED` | **FALSE** | integration is real but **bounded**: two mutating admin routes plus the governed identity routes are enforced; every other route is enumerated as `NOT_YET_ENFORCED` residual in `s03-cp04` |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** | not authorized |

## Commands and raw results

```
$ /home/user/hostenv/bin/python -m pytest tests/g01/ -q -p no:cacheprovider
117 passed, 1 warning in 5.18s
exit code 0

$ /home/user/hostenv/bin/python -m pytest tests/test_api_smoke.py \
    tests/test_api_persistence.py tests/test_api_controller_routing.py \
    tests/test_unified_api_phase2.py tests/test_unified_dependency_guard.py \
    tests/test_unified_profile_gate_phase5.py tests/test_sensor_modularity.py \
    tests/g01/ -q -p no:cacheprovider
156 passed, 1 warning in 6.54s
exit code 0
```

Environment: host CPython 3.11.2, SQLite 3.40.1, pytest 9.2.0.

## Nonpasses that are recorded, not hidden

1. `tests/test_api_crop_routing.py` **errors at collection** on this host:
   `ModuleNotFoundError: No module named 'numpy'`. This is a pre-existing host
   environment gap, unrelated to the G01 change; it is not counted as a pass.
2. The mandatory A06 collection
   (`tests/test_f03_cp03_entry.py::test_A06_runtime_identity_is_the_qualified_one`
   + `tests/test_f04_d40_a06_binding.py`) measures **5 passed / 5 failed / 0
   errors / 0 skipped** on this host — not the required 10/0/0/0. Failures are
   `ModuleNotFoundError: No module named 'paho'` and the native-identity
   refusal controls that cannot pass without the qualified runtime. This is
   CP03 work and remains open.
3. `paho-mqtt`, `mosquitto` and the C13 interpreter are absent on this host; the
   recovery target was not started in this checkpoint.

## Test identities

* A6 reconciler: 21 S02 identities preserved by name, 31 controls total in
  `tests/g01/test_sqlite_open_reconciliation.py` after parametrisation.
* Storage adoption: 13 identities preserved.
* P5 manifest audit: 28 identities preserved.
* New: 27 identity/authorization controls in
  `tests/g01/test_identity_authorization.py`.
