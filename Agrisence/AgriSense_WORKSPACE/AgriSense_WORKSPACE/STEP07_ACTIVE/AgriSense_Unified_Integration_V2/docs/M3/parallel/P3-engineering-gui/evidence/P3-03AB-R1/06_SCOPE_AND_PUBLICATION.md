# P3-03AB-R1 — Scope and publication receipt

**Recorded:** 2026-12-12

## Commit chain

| Role | SHA | Tree | Parent |
|---|---|---|---|
| P3-03B publication receipt (entry head) | `e9bd7b5445a619106a6d6e80a1a419de3d122096` | `452b60d1edc931c6c15674a274c0445bfeeefa22` | `99889519c9e6f1d324fbfdea52fff1e8af6cf814` |
| **P3-03AB-R1 content commit** | `5c8535f5fe3ad5a05ef1057f4debe30bdf3e6531` | `e1777f6ff7893165383c0182029cb6eb7bb0ab91` | `e9bd7b5445a619106a6d6e80a1a419de3d122096` |

The content commit was published by a normal fast-forward push. No force-push,
merge commit, tag or pull request was involved. This receipt and the status
update are recorded in the follow-up metadata commit, so no commit embeds its
own SHA.

## Paths changed by the content commit

28 files: 11 added, 17 modified.

* Added — `src/domain/journeyContract.js`; five documents under
  `evidence/P3-03AB-R1/` (siblings of this receipt); updated test files.
* Modified — `src/api/readOnlyAdapter.js`, `src/api/profile.js`,
  `src/api/errors.js`, `src/pages/sensors.js`, `src/pages/journeys.js`,
  `src/pages/diagnostics.js`, `src/main.js`, `serve.mjs`, `README.md`,
  `tests/{httpServer,interaction,profile,staticStructure,workflowPages}.test.mjs`;
  `STATUS.json`, `STATUS.md`, `CHANGELOG.md`, `FEATURE_CONTRACT_MATRIX.json`,
  `SCENARIO_TEST_MATRIX.md`, `HANDOFF_MANIFEST.json`,
  `evidence/P3-01-R1/validate_p3_01_r1.py`.

`git diff --name-only e9bd7b54 5c8535f5` restricted to paths outside
`engineering_gui/` and `docs/M3/parallel/P3-engineering-gui/` returned zero
files. No backend route, actuator adapter, shadow registry or duplicate
service was added, and no real backend was enabled.

## Verification performed

| Check | Result |
|---|---|
| `npm test` (`node --test tests/*.mjs`) | 97 tests, 97 pass, 0 fail |
| `tests/readOnlyAdapter.test.mjs` | 17 assertions (truth table, invalid isolation records, unpinned endpoints, schema rejection, body cancellation/timeout) |
| `tests/profile.test.mjs` | 11 assertions (inherited names, disabled-profile refusal) |
| `tests/httpServer.test.mjs` | 10 assertions (loopback-only, symlink aliases, containment) |
| `tests/workflowPages.test.mjs` | 10 assertions (six scenarios, zero/false, journey contracts) |
| `tests/interaction.test.mjs` | 12 assertions (static invariants plus jsdom variants that skip without jsdom) |
| `validate_p3_01_r1.py` | 41/41 checks passed, exit 0 |
| Manifest re-hash from published blobs at `5c8535f5` | 101 entries (53 delivery + 48 UI), 0 byte-size mismatches, 0 SHA-256 mismatches |

The validator's feature-reference set was extended once to include
`p3_03ab_r1_records`; the validator file is itself manifest-listed, so the
manifest was regenerated afterwards.

## DOM observations

`index.html` was loaded into jsdom 24.1.3 with `runScripts: "outside-only"` and
`src/main.js` imported. The journey and sensor-scenario DOM variants are
written in `tests/interaction.test.mjs`; they self-skip when jsdom is absent,
which is how they were executed here. The workflow assertions therefore rest
on unit and static checks, not on a rendered interaction.

## Known limitations carried forward

No browser engine was available; no real backend was enabled; no production or
physical-device connectivity was attempted. The six pinned contracts describe
fields the shell consumes, not a live backend schema.
