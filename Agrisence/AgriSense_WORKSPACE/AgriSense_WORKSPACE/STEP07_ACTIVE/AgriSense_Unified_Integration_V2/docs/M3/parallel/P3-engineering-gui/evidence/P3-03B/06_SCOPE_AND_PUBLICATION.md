# P3-03B — Scope and publication receipt

**Recorded:** 2026-12-12

## Commit chain

| Role | SHA | Tree | Parent |
|---|---|---|---|
| P3-03A publication receipt (previous tip) | `547ba8313fe87e6ca0d614a0c4a9828198abe733` | `870728b315a8ba751a8230ff7874ae3afbe96fc3` | `103ad8f9f78f3b034c747dc318563ad755076008` |
| **P3-03B content commit** | `99889519c9e6f1d324fbfdea52fff1e8af6cf814` | `a55c67fe1ae14a387b8d7be41a6631473b514a9e` | `547ba8313fe87e6ca0d614a0c4a9828198abe733` |

The content commit was published by a normal fast-forward push; no force-push,
merge commit, tag or pull request was involved. The receipt and this status
update are recorded in the follow-up metadata commit, so no commit embeds its
own SHA.

## Paths changed by the content commit

20 files: 6 added, 14 modified.

* Added: `tests/workflowPages.test.mjs`; five documents under
  `evidence/P3-03B/` (this receipt's siblings).
* Modified: `src/main.js` (journey crop aggregation, stable override state),
  `src/pages/{sensors,journeys,overview,diagnostics}.js`,
  `src/api/mockAdapter.js`, `src/fixtures/channels.js`.
* Modified documents: `STATUS.json`, `STATUS.md`, `CHANGELOG.md`,
  `FEATURE_CONTRACT_MATRIX.json`, `SCENARIO_TEST_MATRIX.md`,
  `HANDOFF_MANIFEST.json`, `evidence/P3-01-R1/validate_p3_01_r1.py`.

`git diff --name-only 547ba831 99889519` restricted to paths outside
`engineering_gui/` and `docs/M3/parallel/P3-engineering-gui/` returned zero
files. No backend route, actuator adapter, shadow registry or duplicate service
was added.

## Verification performed

| Check | Result |
|---|---|
| `node --test tests/*.mjs` | 84 tests, 84 pass, 0 fail |
| `tests/workflowPages.test.mjs` | 7 assertions (series gaps, override, mismatch, required input, diagnostics wording, overview context, nine-page rendering) |
| `tests/httpServer.test.mjs` | 10/10 (unchanged server contract) |
| `tests/interaction.test.mjs` | 9/9 (DOM subtest skipped without jsdom) |
| `tests/readOnlyAdapter.test.mjs` | 13/13 |
| `tests/staticStructure.test.mjs` | 9/9 |
| `validate_p3_01_r1.py` | 41/41 checks passed, exit 0 |
| Manifest re-hash from published blobs at `99889519` | 94 entries (47 delivery + 47 UI), 0 byte-size mismatches, 0 SHA-256 mismatches |

The validator was extended once: its `all_feature_ids` set previously unioned
only `p3_02_records` and `p3_03a_records`, so the new `P3-A-11` scenario
reference failed `scenario_feature_references`. Adding `p3_03b_records` restored
41/41. The validator file is itself listed in the manifest, so the manifest was
re-hashed afterwards.

## DOM observations

`index.html` was loaded into jsdom 24.1.3 with `runScripts: "outside-only"`,
the document globals were installed, and `src/main.js` was imported. All nine
page hashes were visited in turn:

* exactly one page visible at a time; no renderer threw;
* 15 sensor inputs render; applying `31.5` to `temperature` marks the row
  `local edit`; the reset control clears the marker;
* selecting `cucumber` against a `tomato` fixture produces
  `NO_CORRESPONDING_FIXTURE_RESULT`; clearing the selector produces the
  required-input warning; restoring `tomato` restores the fixture table.

This is DOM-level evidence. It is not a browser run: layout, paint, focus order
and assistive-technology output were not observed.

## Known limitations carried forward

No browser engine was available. Series are invented fixtures. Edited inputs
never produce a computed recommendation. Local overrides are session-scoped and
disappear on reload. The four refused conversions remain refused.
