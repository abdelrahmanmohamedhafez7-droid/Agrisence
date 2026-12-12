# P3-03A — Scope and publication verification

**Recorded:** 2026-12-12

## 1. Published checkpoint

| Item | Value |
|---|---|
| Commit | `103ad8f9f78f3b034c747dc318563ad755076008` |
| Tree | `9a5374783a84c8b5f097e2d887939c8c147b5dd6` |
| Parent | `7d871104d97bc323d36d803498a32866133dc6b0` (P3-02 publication tip) |
| Remote ref | `refs/heads/parallel/p3-engineering-gui` |
| Push form | normal fast-forward, `7d871104..103ad8f9` |
| Commits from immutable base | 10 |
| Remote inventory after push | 30 heads, 0 tags |

The publication was preceded by the baseline re-run of the existing focused
suite (77 assertions, 0 failures) and by the structural validator run with
`--entry 7d871104…`, which reported 41/41 checks.

## 2. Path scope

```
$ git diff --name-only 7d871104 103ad8f9 | wc -l
25
$ git diff --name-only 7d871104 103ad8f9 | grep -v -E 'engineering_gui/|P3-engineering-gui/' | wc -l
0
```

The 25 files are 7 added (five `evidence/P3-03A/` documents and two test files)
and 18 modified (implementation, tests, shell documentation, contracts and
status records). No backend file under `ACTIVE_BACKEND_ROOT` was modified.

## 3. Manifest verification from published blobs

`HANDOFF_MANIFEST.json` was read from `103ad8f9` and every entry re-hashed with
`git cat-file blob`:

| Metric | Value |
|---|---|
| Delivery-root entries | 41 |
| `engineering_gui/` source entries | 46 |
| Total | 87 |
| Byte-size mismatches | 0 |
| SHA-256 mismatches | 0 |
| Self-hash | excluded by design |
| Coverage | complete; the only unlisted file is the manifest itself |

## 4. Verification commands and outcomes

```
$ cd engineering_gui && npm test
# tests 77
# pass 77
# fail 0

$ node --test tests/httpServer.test.mjs
# tests 10   # pass 10   # fail 0

$ node --test tests/interaction.test.mjs
# tests 9    # pass 9    # fail 0

$ python3 docs/M3/parallel/P3-engineering-gui/evidence/P3-01-R1/validate_p3_01_r1.py \
      --entry 7d871104d97bc323d36d803498a32866133dc6b0
41/41 checks passed   exit=0
```

The structural validator is the P3-01/R1 instrument; it was extended only to
recognize the additive P3-03A feature records in the scenario matrix and to
report the newer entry commit. Its historical result file
(`evidence/P3-01-R1/VALIDATION_RESULTS.json`) still describes the P3-01/R1 run
and is not restated as a P3-03A result.

## 5. Defect reproduction before correction

The published P3-02 `serve.mjs` was extracted from `7d871104` and executed
unchanged with a marker file inside its root; it returned 200 for
`/.p3-review-marker`, `/../.p3-review-marker` and `/%2e%2e/.p3-review-marker`,
and 500 for `/%zz`. The corrected server returns 404/400 for the same probes.
Full transcript: `evidence/P3-03A/01_REVIEW_DEFECT_REPRODUCTION.md`.

## 6. Remaining blockers

- No browser engine: focus, selection and keyboard behaviour are verified at the
  DOM level only.
- No isolated backend: the adapter's enabled path is exercised with injected
  `fetch` implementations; `READ_ONLY_BACKEND` stays disabled.
- P3-03B/C/D functional work is not part of this checkpoint.
