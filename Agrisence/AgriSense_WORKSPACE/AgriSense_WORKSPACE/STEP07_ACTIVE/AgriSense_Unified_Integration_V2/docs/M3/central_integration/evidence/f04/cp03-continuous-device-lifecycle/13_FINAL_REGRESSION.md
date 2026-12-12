# CP03 — Final Regression and Acceptance Determination

**Date:** 2026-12-12
**Determination:** **`INCOMPLETE`** — bounded blocker on canonical runtime qualification
**Not** `F04_CP03_CONTINUOUS_LIFECYCLE_ACCEPTANCE_CANDIDATE`

> `PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`,
> `FULL_RUNTIME_QUALIFICATION_PENDING=true`

---

## 1. Why acceptance is not claimed

One mandatory CP03 predicate is not established: **canonical runtime qualification**.
Three of its four identities now reproduce exactly, but `GLVND=1.6.0` does not (see
`11_G8_QUALIFICATION.md` §3). Because the runtime is not qualified, no regression result
in this checkpoint may be reported as a **qualified-runtime** result, and acceptance
requires one. Everything below is therefore **supplementary-runtime** evidence.

This is a bounded, precisely-identified blocker, not a failure of the F04 work.

## 2. Functional results

### 2.1 Full CP03 population — broker environment, no skips

```
test_f04_continuous_runtime.py      6
test_f04_main_node.py               9
test_f04_lifecycle_corrections.py  17
test_f04_pump_lifecycle.py          5
test_f04_camera_node.py            10
test_f04_restart_recovery.py       17
test_f04_dual_window.py             8
test_f04_pump_connected.py          5
test_f04_reuse_predicates.py        5
                                  ---
                                    82 controls + 1 fixture-level case = 83 passed
83 passed in 166.02 s, 0 skipped, 0 brokers, database ABSENT
```

Every broker-dependent control executed. **No skip is reported as a pass.**

### 2.2 Historical F04 population (isolated)

```
237 passed, 57 skipped in 12.96 s
```

The 57 skips are the broker-dependent historical controls, which skip by design when
no mosquitto/plugin is configured. The broker-enabled run in §2.1 covers the same
functionality with real execution.

### 2.3 Cross-feature conservation

| Feature | Result |
|---|---|
| F01 | **407 passed** |
| F03 | **226 passed** |
| F02 | 5612 passed, 8 failed, 8 skipped |

**F02's 8 failures are pre-existing and environmental — verified, not assumed:**

1. **No F02 file was touched anywhere in CP03.**
   `git diff --name-only a349807e HEAD | grep -E "iot/f02|b3_2"` returns nothing.
2. **Six `test_f02_b3_2_s2_r1` failures** are `AttributeError: module 'models' has no
   attribute 'prediction_pipeline'`, caused by `ModuleNotFoundError: No module named
   'pandas'` in this supplementary runtime.
3. **`test_repository_database_is_never_created_by_ingress` passes in isolation**
   (1 passed) and fails only inside the combined run — test-order state, not an F04
   effect. The F04 population run separately creates **no** repository database
   (`repo db after F04: ABSENT`).
4. **`test_f02_b3_2_s3_r25_global_inventory`** asserts on pytest JUnit artifact
   inventory and fails under a combined `-k` selection, not under its own run.

**An earlier measurement of 17 F02 failures was partly my own harness error.** Eleven of
them (`test_f02_b3_2_s3_c01_scratch_controls`) failed because `TMPDIR=/tmp/a3-tmp` had
mode `755`; the controls demand an owner-private `0700` directory. After
`chmod 700 /tmp/a3-tmp`, those eleven pass. The failure count fell from 17 to 8 with no
code change. This is recorded because a count taken before fixing an environment
precondition is not a regression measurement.

### 2.4 The `_ctypes` finding — recorded because it explains the ceiling

The canonical population **contains** `pandas`, yet `pandas` cannot import in it:

```
ModuleNotFoundError: No module named '_ctypes'
  File ".../Lib/ctypes/__init__.py", line 8, in <module>
```

`_ctypes` is absent from the CPython 3.12.12 build itself, so any package that imports
`ctypes` — `pandas`, and therefore `models.prediction_pipeline` — is unimportable in
**both** the supplementary and the canonical runtime. Package count and package
*usability* are different facts, and the freeze check alone does not reveal this.

## 3. Canonical qualification status

| Identity | Status |
|---|---|
| `PACKAGE_FREEZE_SHA256` `75d305cf…`, 123 entries | **MATCHED**, byte-identical, `pip check` clean |
| `PTH_SHA256` `2638ce9e…` | **MATCHED** exactly |
| `BUILD_TOOLS_FREEZE_SHA256` `60a5bf7f…` | **MATCHED** exactly |
| `GLVND=1.6.0` | **BLOCKED** |

**The exact missing input:** X11 and XCB development headers plus `x11.pc`
(historically xorgproto 2022.1 and curated headers from Chromium commit
`9df8ce98c2a14fb60c2f581853011e32eb4bed0f`). `libX11.so.6` is present; the dev symlink,
headers and pkg-config file are not. No package index is available, and the documented
source paths return 404 from this environment.

**GLVND source integrity was established** — archive sha `e31dd714…` matched the
recorded value — so the blocker is the build inputs, not the source.

No stub, hand-written `.pc` or fabricated artifact was produced to satisfy Meson.

## 4. Non-claims carried forward

- **No physical actuation.** No pump, servo or window moved. All evidence is
  `synthetic=True`.
- **No real JPEG, no image storage, no disease inference.**
- **No connected capture acceptance.** The G5 blocker is unchanged:
  `capture_status` has no accepted durable connected admission owner. The minimal
  amendment (add `capture_status` to `INBOUND_DELIVERY_KINDS` and add a capture
  boundary bound like `admit_receipt`) is **G03** work.
- **An ACK is not completion.** `ack_is_completion` is asserted `False` throughout.
- **`SENT` is not execution.** `G7p_1` observes real publication on the broker's down
  topic before consulting the outbox.
- **A5/A6 are applicability dispositions, not discharges.** Neither campaign was
  reopened; neither is claimed as satisfied.
- **No `api.app` modification, no new camera contract, no frozen-contract widening.**
- Production sources byte-identical to their pristine records:
  `f04_main_node.py 84adfdad…`, `f04_gateway.py 1a4d46e6…`,
  `f04_runtime.py d5b6b807…`, `f04_camera_node.py 7d2fc2e7…`.

## 5. Exact next operation

Resolve `GLVND=1.6.0` by obtaining X11/XCB development headers and `x11.pc`:

1. Restore a package index, or supply xorgproto 2022.1 plus the curated X11/XCB
   headers from Chromium `9df8ce98c2a14fb60c2f581853011e32eb4bed0f`.
2. Build `libglvnd` v1.6.0 with `meson setup --prefix=... -Dx11=enabled -Degl=false
   -Dgles1=false -Dgles2=false` using the qualified build-tools venv.
3. Install the resulting `libGL.so.1`, `libGLX.so.0`, `libGLdispatch.so.0`, run
   `ldconfig`, and re-verify all four identities on one runtime.
4. Re-run the full CP03 population **on that qualified runtime**, then determine
   acceptance.

Until then the determination remains `INCOMPLETE` with this single blocker.
