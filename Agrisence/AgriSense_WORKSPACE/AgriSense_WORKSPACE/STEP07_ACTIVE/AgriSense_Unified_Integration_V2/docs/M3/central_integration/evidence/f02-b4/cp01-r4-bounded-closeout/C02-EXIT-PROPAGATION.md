# C02 — Exit propagation

**Status: QUALIFIED.** The real child exit status crosses the wrapper boundary
and the wrapper exit code equals the failure it represents.

## Source under test

`a3_run.py` L951-965:

```
child_status = subprocess.call(cmd, ...)
if child_status != 0:      overall = child_status
elif post['post_state'] != 'PASS': overall = EXIT_POST_STATE
else:                      overall = EXIT_OK
```

The parent never rescues a failing child by post-processing, and never upgrades
a zero child over a failed mandatory post-state. `main()` returns `overall`,
which `raise SystemExit(main(...))` turns into the process exit code.

## Measured controls

All controls were run through the accepted launcher, unmodified. Probe tests
live in `/tmp` — no repository test file was altered to manufacture a failure.

| Control | Injected condition | child | wrapper | launcher exit |
| --- | --- | --- | --- | --- |
| `c02-pass` | accepted B4 verification module | 0 | PASS, post PASS | **0** |
| `c02-assert` | genuine assertion failure | 1 | FAIL, post PASS | **1** |
| `c02-usage` | unknown pytest flag | 4 | FAIL, post FAIL | **4** |
| symlink runtime | `LAUNCH_RUNTIME_UNSAFE` | 3 | FAIL, `POST_STATE_MISSING` | **3** |

The four observed statuses are `0`, `1`, `3` and `4`; each equals the condition
that produced it. Python's own `SystemExit` status is preserved verbatim,
including the non-canonical `4`.

### Why `c02-fail` reports 4

The first attempt at a "missing test" control
(`tests/...::no_such_test_exists`) returned **4**, not 1. That is correct
behaviour for pytest 9: an unresolvable node id is a usage error, not a test
failure. The control was replaced with a genuine assertion failure, which
returns 1. The earlier result was a wrong expectation in the probe, not a
defect in propagation; both results are retained here rather than discarded.

## Negative control — fail-closed on post-state

The `c02-usage` row is the important one: the child failed *and* no post-state
was written, yet the wrapper reported `FAIL` with exit 4 rather than masking
either condition. Likewise the symlink rejection produced
`POST_STATE_MISSING` with exit 3 and `APPLICATION_IMPORT_REACHED = NO` — the
gate refuses before the application is imported.

## Caveat

C02 qualifies exit *propagation*. It does not by itself guarantee that a
successfully exited child did real work: see C01's residual gap, where a child
can destroy the database and still obtain exit 0.
