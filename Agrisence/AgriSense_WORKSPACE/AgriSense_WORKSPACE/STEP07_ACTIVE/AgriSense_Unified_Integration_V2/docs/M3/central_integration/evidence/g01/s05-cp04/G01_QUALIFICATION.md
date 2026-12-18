# S05-CP04 — G01 qualification after the S05 corrections

Scope: `HOST_ONLY`. No native qualification, no authority activation.

| rung | state |
|---|---|
| `G01_SOURCE_IMPLEMENTED` | TRUE |
| `G01_HOST_TESTED` | TRUE — 207 passed / 0 failed / 0 errors / 0 skipped, both collection orders |
| `G01_NATIVE_QUALIFIED` | FALSE — C08 running, C13 not reached |
| `G01_INTEGRATED_QUALIFIED` | FALSE — enforcements are real; resource selection and device binding are not complete |
| `G01_AUTHORITY_ACTIVATED` | FALSE |

```
$ pytest tests/g01/ <7 affected suites> -q      # order A
207 passed
$ pytest <7 affected suites> tests/g01/ -q      # order B
207 passed
JUnit: 207 tests, 0 failures, 0 errors, 0 skipped, 207 unique testcase identities
```

## A06 / A6_INT_01 / A5_R1_Q02

`A06_EXACT_REBIND` is conditional on verified C13 and was **not** applied;
`tests/f04_a06_binding.py` is unmodified. The mandatory collection still stands at
5 passed / 5 failed from S03 and was not rerun on the unqualified host. The
required 10/0/0/0 is **NOT MET**. `A6_INT_01` remains `IMPLEMENTED_CANDIDATE` /
`HOST_TESTED`; the reconciler was not reopened. `A5_R1_Q02` remains unqualified.

## Nonpasses recorded

1. `tests/test_api_crop_routing.py` still cannot be collected on this host
   (`numpy` missing). It needs C08/C09, which are not finished.
2. The mandatory A06 collection is not met, as above.
3. Cross-domain nonempty migration qualification and backup/restore
   re-qualification were not executed in this checkpoint.
