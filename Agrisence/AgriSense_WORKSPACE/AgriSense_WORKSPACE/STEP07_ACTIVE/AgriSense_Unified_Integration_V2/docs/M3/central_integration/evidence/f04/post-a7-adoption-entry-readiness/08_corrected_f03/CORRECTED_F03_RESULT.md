# 09 — corrected F03 population on the qualified runtime

Execution: A3 trusted wrapper (`a3_run.py` → `a3_launch.py`) with `-E -s -S -B`, private fresh
assignment, `TMPDIR=/tmp/a3-tmp`, qualified runtime `/home/user/agrisence-a3/runtime`.

## The three required runs

| # | Run | Command target | Result |
|---|---|---|---|
| 1 | previously failing control | `tests/test_f03_cp03_connected.py::test_B_partial_window_failure_is_conserved` | **1 passed** |
| 2 | complete affected file | `tests/test_f03_cp03_connected.py` | **100 passed** |
| 3 | exact historical 225-node population | `tests/test_f03_b07_matrix.py tests/test_f03_cp02_isolated.py tests/test_f03_cp03_connected.py tests/test_f03_cp03_entry.py` | **225 passed** |

## Required outcome, per-node

```
collected  made 225
passed     225
failed       0
errors       0
skipped      0
xfailed      0
```

From the JUnit (`junit_r1_f03_225.xml`): `tests=225 failures=0 errors=0 skipped=0`, and no testcase
carries a `<skipped>` element, so `xfailed` is 0 by inspection rather than by inference.

## Historical node conservation

```
historical  (docs/M3/.../f03/f04-entry-consumer-gate/junit_f03_f04_entry_gate.xml)  225
corrected   (this run, junit_r1_f03_225.xml)                                         225
missing from corrected  []        added in corrected  []
set_identical          true
```

Conservation is established on **node identity** (`classname::name`), not on counts. Artifact:
`node_id_conservation_r1.json`.

## Wrapper safety, all runs

Every one of the three runs recorded:

```
"mandatory_safety": {"gate": "PASS", "launch": "SUPPRESSED_OK",
                     "startup": "PASS", "tripwire": "EMPTY"}
"post_state": "PASS"
"handle_lifecycle": {"acquired_before_workload": true, "fd_leaked": false,
                     "release": {"released": true}}
"startup": {"app_modules_imported_before_gate": [],
            "user_site_enabled": false, "sitecustomize_loaded": false,
            "version": "3.12.12",
            "pth_verified": {"distutils-precedence.pth": "2638ce9e…5f5d224"}}
```

Each run got its **own fresh assignment directory** (`a3-47a7f608…`, `a3-31f62a0c…`,
`a3-45e71dd3…`), and the store attestation confirms the app DB, env DB and store DB all resolve to
that private `state.sqlite3`, matching `PRAGMA database_list`, with `original_unchanged: true` and
`quick_check: ok`.

## One failed attempt, reported rather than hidden

A first attempt at run 3 used two wrong module names (`tests/_f03_cp02_isolated_suite.py`,
`tests/_f04_b07_matrix_suite.py`) and pytest exited **4** (usage error) with no tests collected. The
wrapper still reported `gate/launch/startup/tripwire/post_state` PASS and `child_status: 4`. That
log is preserved as `pytest_r1_f03_225_ATTEMPT1_PATH_ERROR.log`. It is an operator path error, not
a product result, and it is included so the record is complete.

## What is NOT claimed

* This is **not** a re-run of A06 as an "outstanding control" — A06's two nodes were separately
  PASS in EP-01 (`../05_a06/`) and appear PASS again here.
* No production file changed, so the F03 result is a statement about a **test-only** difference
  from `c3beeee0`.
* The historical EP-01 failure is **not** relabelled. It is preserved in
  `../02_failure_and_diagnosis/` with its own JUnit.
