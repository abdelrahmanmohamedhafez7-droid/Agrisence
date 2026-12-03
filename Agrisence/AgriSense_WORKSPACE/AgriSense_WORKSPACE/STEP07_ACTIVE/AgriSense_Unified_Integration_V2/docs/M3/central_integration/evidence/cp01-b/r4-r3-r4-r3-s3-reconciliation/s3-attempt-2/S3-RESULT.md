# Complete S3 — attempt 2 (post-correction)

Executed through the qualified A3-composed path after the two authorized
corrections (C01 run-bound scratch, C02 candidate source adoption) were
accepted by their focused gates.

## Actual counts (measured, not forced)

```
collected 3796 items
3796 passed, 34 warnings in 103.17s (0:01:43)
A3_WRAPPER_FINAL=PASS   child_status=0   overall_status=0   wrapper_exit=0
```

## Population reconciliation

| Quantity | Value |
| --- | --- |
| Historical expected cases | 3,795 |
| This run's inventory (`s3-inventory.json`) | 49 suites, 3,795 cases |
| New candidate-specific adoption control node | +1 |
| **Collected** | **3,796** |

The single added case is
`tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_candidate_source_adoption_is_separate_and_fail_closed`,
the §7 source-identity control. The r25 manifest entry moves 18 → 19; no other
suite changed its case count. Nothing was skipped, deselected or filtered.

## Mandatory postconditions — all PASS

`post_state=PASS`, `gate=PASS`, launch suppression `SUPPRESSED_OK`, tripwire
`EMPTY`, `.pth` verified `2638ce9e…`, assigned database untouched.

## Both prior failures preserved, not overwritten

| Attempt | Result | Location |
| --- | --- | --- |
| Historical baseline | 3,778 passed / 17 failed | historical record |
| Attempt 1 (this checkpoint) | 3,783 passed / 12 failed / 95.54 s | `…/r4-r3-r4-r2-durable-runtime-recovery/s3-attempt-1/` |
| **Attempt 2 (this file)** | **3,796 passed / 0 failed / 103.17 s** | `…/r4-r3-r4-r3-s3-reconciliation/s3-attempt-2/` |

Attempt 1's directory is byte-preserved; this run is recorded separately, never
merged into it.

## Cause closure

* **Cause A** — the 10 managed-simulation nodes that raised
  `SnapshotRejected: sandbox must be a private owned directory below /tmp` now
  run inside `/tmp/a3-tmp/a3-run-<run_id>`, a run-bound, owner-private,
  non-symlinked scratch domain measured with its own dev/ino identity. Verified
  by the ten-node dispatch (34 passed) and the eleven §5 causal controls.
* **Cause B** — the 2 R25 nodes that failed on five stale source digests now
  consume a separate candidate adoption record. The historical inventory is
  still byte-identical (`812dfdac…`) and is still what the audit's reviewed
  identity pins; the record supplies only the authorized digests, and
  substitution is refused rather than repaired.

## Disposition

No G01/G02 global-proof closure is claimed. The synthetic COMPLETE/PROVEN
fixtures still pass through the conditional gate only; real closure remains
unestablished and is reported as such.
