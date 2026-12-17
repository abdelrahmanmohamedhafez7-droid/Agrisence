# S04-CP04 — G01 qualification record

Scope: `HOST_ONLY`. Nothing here is native qualification, authority activation or
production approval.

## Status ladder

| rung | state | basis |
|---|---|---|
| `G01_SOURCE_IMPLEMENTED` | **TRUE** | identity, api_scope, route_policy, R2 reconciler, corrected adapter |
| `G01_HOST_TESTED` | **TRUE** | 193 passed / 0 failed / 0 errors / 0 skipped, both collection orders |
| `G01_NATIVE_QUALIFIED` | **FALSE** | C13 not reached; recovery is at native build |
| `G01_INTEGRATED_QUALIFIED` | **FALSE** | routing/authentication/audit/defects are integrated and enforced; resource-scoped data selection and the device-authority binding are not complete |
| `G01_AUTHORITY_ACTIVATED` | **FALSE** | not authorized |

## Raw results

```
$ python -m pytest tests/g01/ -q -p no:cacheprovider
152 passed, 1 warning

$ python -m pytest tests/test_api_smoke.py tests/test_api_persistence.py \
    tests/test_api_controller_routing.py tests/test_unified_api_phase2.py \
    tests/test_unified_dependency_guard.py tests/test_unified_profile_gate_phase5.py \
    tests/test_sensor_modularity.py tests/g01/ -q -p no:cacheprovider
193 passed, 1 warning        # JUnit: 193 tests, 0 failures, 0 errors, 0 skipped
```

Environment: host CPython 3.11.2, SQLite 3.40.1, pytest 9.2.0. Raw JUnit:
`s04-cp04/junit-g01-s04.xml`.

## A06 / A6_INT_01 / A5_R1_Q02

Per the directive, the A06 collection was **not** rerun on the unqualified host
to repeat the already recorded 5-pass/5-fail result. It remains
`5 passed / 5 failed / 0 errors / 0 skipped` from S03, and the required
`10/0/0/0` is **NOT MET**. `A06_EXACT_REBIND` is applicable only after C13, so
`GC_S02_CONDITIONAL_EXACT_A06_REBIND_01` was not applied and
`tests/f04_a06_binding.py` is unmodified.

`A6_INT_01` stays `IMPLEMENTED_CANDIDATE` / `HOST_TESTED`. `A5_R1_Q02` remains
unqualified. A6 and A6_INT_01 are not conflated, and no A6 closure is claimed
from any G01 result.

## Finite requirements carried from CP02

* **A (connection coverage)**: implemented for the authority and the storage
  adapter. The imported P5 backup/restore primitives open their own connections
  inside byte-preserved modules; that is recorded as `SOURCE_BACKED_SCOPE`, not
  claimed as A6 coverage.
* **B (allocation provenance)**: implemented for creation and adoption checks
  (non-symlink, containment, owner uid, 0700, non-symlinked root). Residual:
  in-process trust rather than a capability.
* **C (device authority)**: **not implemented**. The G01 device table is not
  bound to the F02/F04 device lifecycle and is not claimed as device
  authentication.
* **D (migration)**: additive versioned G01 schema with a downgrade refusal;
  cross-domain compatibility with the existing persistence/F02 schema versions
  is not qualified and no representative nonempty cross-domain migration ran.
* **E (credential policy)**: reviewed; scrypt and session policy as documented.
  Login rate limiting is absent and stated as open.

## Nonpasses recorded, not hidden

1. `tests/test_api_crop_routing.py` still cannot be collected on this host
   (`ModuleNotFoundError: No module named 'numpy'`). It is the suite the
   directive asks to run once qualified dependencies exist; that requires C08,
   which the recovery has not reached. It is not counted as a pass.
2. The mandatory A06 collection remains 5/5 as above.
3. Native qualification, A6 native, A5_R1_Q02 and R25 G02-dependent items remain
   open.
