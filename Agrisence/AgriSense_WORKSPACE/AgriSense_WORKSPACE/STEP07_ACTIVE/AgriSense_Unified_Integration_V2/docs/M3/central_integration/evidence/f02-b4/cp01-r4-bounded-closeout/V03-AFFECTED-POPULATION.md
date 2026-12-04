# V03 — Affected B1/B2/B2.3 population and final executions

**Status: DERIVED FROM THE REAL DEPENDENCY GRAPH, THEN EXECUTED.**

V03's rule is that R3's 288 passes may not be transferred and that selectors may
not be invented from aggregate counts. The population below is derived, then
run, then reconciled against R3.

## How the population was derived

`grep -rln "f02_ingest"` over the tree (excluding evidence) returns the real
dependents of the changed module:

```
iot/f02_b23_executor.py
tests/test_f02_b4_ingest.py
tests/test_f02_b4_r1_faults.py
tests/test_f02_b4_r1_restart.py
tests/test_f02_b4_r2_verification.py
tests/test_f02_b4_r3_verification.py
```

`f02_b23_executor.py` is a production importer; the B4 test modules exercise it
through the executor. The B1/B2/B2.3 population is the `b12` set R3 already
pinned by collected node ids, so it is reused as a selector — the *file list* is
taken from R3's evidence, while the *result* is re-executed from scratch here.
Nothing is carried over.

| Population | Modules | R3 collected | R4 executed | Failed | Errors |
| --- | --- | --- | --- | --- | --- |
| b12 (B1/B2/B2.3) | 8 | 288 | **288** | 0 | 0 |
| b3 | 5 | 146 | **146** | 0 | 0 |
| b4 | 8 | 106 | **110** | 0 | 0 |
| v04 | 3 node ids → 7 cases | 7 | **7** | 0 | 0 |

## Reconciliations

**b4: 106 → 110 (+4).** Exactly the four C03 controls added in this checkpoint.
No pre-existing B4 case changed status. The delta is fully attributed.

**b12 and b3: unchanged.** 288 and 146 match R3 exactly. The narrowed exception
boundary is not exercised by B1/B2/B2.3 paths, which is consistent with the
dependency graph: those modules import the executor, not the normalization
boundary.

**v04: 7, but only after correction.** The first attempt ran the two *modules*
containing the R3 v04 node ids and collected 140 cases. That is over-collection,
not a regression: the R3 v04 population is 7 explicitly named node ids, five of
them parametrizations of
`test_all_supported_wrappers_reject_at_actual_climate_boundaries`. Re-run
against the exact node ids, v04 is **7 passed, 0 failed**. The over-collected
run is disclosed rather than quietly replaced.

## All four executions

| Run | child | overall | post-state | attestation |
| --- | --- | --- | --- | --- |
| b4 | 0 | 0 | PASS | matches |
| b12 | 0 | 0 | PASS | matches |
| b3 | 0 | 0 | PASS | matches |
| v04 | 0 | 0 | PASS | matches |

Every one ran through the accepted launcher with an assigned, guarded,
`0o600` database, and every one passed parent-side post-state revalidation
including the default-DB absence check.

## Scope discipline

No extra S3/S4/S5 regression was run. The population is exactly the changed
module's dependents plus the three previously pinned B4/B3 populations. S3's
3796 passes and the full-regression 7816 are historical facts and are **not**
claimed as R4 evidence.
