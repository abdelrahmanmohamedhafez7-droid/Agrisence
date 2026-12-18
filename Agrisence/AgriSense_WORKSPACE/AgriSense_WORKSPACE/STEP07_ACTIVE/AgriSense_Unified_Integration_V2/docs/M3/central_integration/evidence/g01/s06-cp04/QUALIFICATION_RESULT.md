# S06-CP04 — qualification result (host, G01 population)

| item | value |
|---|---|
| tested executable | `f26ac9bdbc4240f24f1250f1e69ce38d13aef5d5` |
| tested tree | `a84a9dcf270d515c1bfa8f94ca1264e652d28bba` |
| parent | `e45ada7205d303f101d705b8ebd94fd7ac3b61f6` |

```
$ pytest tests/g01/ <7 adapted suites> <3 M3 suites> -q    # order A
354 passed
$ pytest <same suites, reversed order> -q                  # order B
354 passed
JUnit: 354 tests, 0 failures, 0 errors, 0 skipped, 354 unique testcase identities
```

The population is 193 `tests/g01/` controls (identity, route policy, resource
authorization, login/bootstrap) plus 161 previously adapted historical tests.

## Full-tree execution (honest, not a qualification)

```
pytest tests/ --ignore=tests/parallel
8799 passed, 245 failed, 125 skipped, 12 errors
```

Triage of the 245 failures and 12 errors — none of them is claimed as passing:

* 12 errors and a majority of the F04 failures are `ModuleNotFoundError: paho`
  and real-broker campaigns (`test_f04_ttl01`, `f04_d41..d53`, `f04_d40_mqtt_wire`,
  `f04_d38*`): the host has no `paho` and no broker, so those campaigns cannot
  execute here at all.
* `test_f02_b3_2_s3_r12_callers` / `r13_flags` / `s2_r1` / `s3_r3` and
  `test_m3_b_*` depend on numpy/pandas model artifacts absent from the host.
* A remaining block (e.g. `test_p0_c_scope_identity`,
  `test_m3_e_real_workflow_lifecycle`, `test_patch_buffer_response`) fails on the
  trusted-internal-adapter boundary for suites that post readings without
  configuring the adapter secret; that is the same mechanical authentication
  fan-out already applied to 57 modules and is **not** completed everywhere.
* `tests/test_api_crop_routing.py` and 5 other modules remain uncollectable
  without numpy.

`G01_INTEGRATED_QUALIFICATION=FALSE` on that basis.

## A06 / A6_INT_01 / A5_R1_Q02

* `A06_EXACT_REBIND` — **not applied**; `paho` missing on both interpreters, so the
  subject cannot execute (see S06-CP01).
* `A06_ACTUAL_RESULT` — **5 passed / 5 failed**, unchanged; NOT MET.
* `A6_INT_01` — `IMPLEMENTED_CANDIDATE` / `HOST_TESTED` / `NOT_NATIVE_QUALIFIED`;
  the reconciler was not reopened.
* `A5_R1_Q02` — not qualified.

## Not attempted in this checkpoint (precise blockers)

1. **G01 device authority binding to F02/F04** — the F04 wire-credential lifecycle
   runs in the simulation/transport subsystem (`iot/f02_sessions.py`,
   `iot/f04_*.py`) and has no live broker here (`paho` absent), so the binding
   cannot be qualified on this host. The alternate issuer is already unreachable.
2. **Cross-domain nonempty migration** — requires the shared persistence/F02/G01
   version domains plus an isolated restore; not executed. `user_version` is 5
   now (additive `g01_login_attempts`), and the G01 authority still refuses to
   touch a database whose version is newer than the build.
3. **A5_R1_Q02 / A6 native qualification** — gated on the paho/interpreter gap.
