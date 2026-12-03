# Preserved genuine prior failures

## cp02-junit-aftermath — 1 failed, 11 passed (wrapper exit 1, post-state PASS)

`tests/_s5_aftermath_probe.py::test_no_synthetic_hook_survives_the_scratch_controls`

```
E   AssertionError: an arbitrary /tmp SQLite was refused (DatabaseIsolationError):
    a synthetic hook leaked out of a scratch control
```

This is **not** a hook leak. Under the composed launcher the authoritative Central
guard is live and correctly refuses arbitrary `/tmp` databases. The probe had
encoded standalone semantics unconditionally, so it asserted the wrong direction
for composed mode.

The probe was corrected to take its mode from measured bootstrap state and to
require the opposite outcome in each mode. The failure is preserved here rather
than overwritten, and the corrected run is recorded separately under
`executions/junit/`.

Files: raw transcript, wrapper exit, case, and the failing JUnit report.
