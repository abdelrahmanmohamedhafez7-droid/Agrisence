# S07-CP04 — test populations and nonpass disposition

## Qualified population (host + native client launch)

```
$ pytest tests/g01/ <10 adapted suites> -q          # order A
361 passed
$ pytest <same suites, reversed order> -q           # order B
361 passed
JUnit: 361 tests, 0 failures, 0 errors, 0 skipped, 361 unique identities
```

Growth over S06 (354) is 7 new controls: directional coverage (4) and
source-constrained selection (3). Collection order is not counted as extra
testcases.

Native collection: `10 passed` (S07-CP02) under
`PYTHONPATH=<broker client>` + the qualified runtime interpreter with `-B`.

## S06 full-tree nonpass disposition (identities preserved, not re-run)

Central is right that 245 failures/12 errors were not established as
environmental. Disposition of the categories, with what is now actually known:

| class | evidence | disposition |
|---|---|---|
| **A. Wrong interpreter / missing approved client launch** | S06 ran the runtime with no `PYTHONPATH`; `paho` invisible → A06 5/5 failed, and ~90 F04/MQTT tests errored on import or fixture setup | **RESOLVED for A06** (10/10 with the approved launch). The F04 broker campaigns were **not** re-run in this checkpoint and are **not** claimed |
| **B. Authentication-contract change** | 57 modules aliased to the explicit helper; 3 M3 suites went 0→122 passed | **RESOLVED for those suites**; other modules may still assert anonymous 200s — unverified |
| **C. Unconfigured trusted-internal adapter** | `test_p0_c_scope_identity`, `test_m3_e_real_workflow_lifecycle`, `test_patch_buffer_response` fail with `a trusted internal adapter credential is required` | **OPEN** — needs the adapter secret inside the private fixture boundary of each suite, not a weakened route |
| **D. Genuine changed-source regression** | none identified in the suites actually executed | **NONE FOUND**, not a claim that none exist |
| **E. Historical residual (numpy/pandas artifacts absent)** | `test_f02_b3_2_s3_r12_callers` (26), `r13_flags` (10), `s2_r1` (6), `s3_r3` (4), `test_m3_b_*` (11+), 6 uncollectable modules | **OPEN** — the scientific venv has numpy 2.1.3 but these suites need model artifacts/report fixtures unavailable here |
| **F. Not yet established** | `test_f05_*`, `test_f04_d5x`, `test_regression_v123_fixes`, remaining F02 modules | **NOT ESTABLISHED** — explicitly not labelled historical |

No aggregate green claim is made. The qualified population is 361 host + 10 native.
