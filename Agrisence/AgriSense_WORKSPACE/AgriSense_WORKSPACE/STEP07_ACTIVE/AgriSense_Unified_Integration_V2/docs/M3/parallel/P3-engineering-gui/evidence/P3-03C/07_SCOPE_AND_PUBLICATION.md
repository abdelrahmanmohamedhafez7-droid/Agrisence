# P3-03C — Scope and publication receipt

**Recorded:** 2026-12-12

## Commit chain

| Role | SHA | Tree | Parent |
|---|---|---|---|
| P3-03AB-R1 publication receipt (entry head) | `55f254a49afe7238be93bd140866a68571c212ac` | `ea8ff1c47ee22b6d42c2c3b15dcf63faef927648` | `5c8535f5fe3ad5a05ef1057f4debe30bdf3e6531` |
| **P3-03C content commit** | `7b845b4ca55a121af15b50c5c44be0f0d8bcb118` | `bcc504f4311cfe056d52b6fe028f5e9ea27045a5` | `55f254a49afe7238be93bd140866a68571c212ac` |

Published by normal fast-forward push; no force-push, merge commit, tag or pull
request. This receipt and the status update are recorded in a follow-up
metadata commit, so no commit embeds its own SHA.

## Paths changed by the content commit

24 files: 9 added, 15 modified.

* Added — `src/export.js`; `tests/export.test.mjs`; `tests/operational.test.mjs`;
  six documents under `evidence/P3-03C/` (siblings of this receipt).
* Modified — `src/fixtures/operations.js`, `src/main.js`,
  `src/pages/{irrigation,ventilation,camera,alerts,settings}.js`;
  `SCENARIO_FIXTURE_CONTRACT.json`, `FEATURE_CONTRACT_MATRIX.json`,
  `SCENARIO_TEST_MATRIX.md`, `STATUS.json`, `STATUS.md`, `CHANGELOG.md`,
  `HANDOFF_MANIFEST.json`, `evidence/P3-01-R1/validate_p3_01_r1.py`.

`git diff --name-only 55f254a4 7b845b4c` restricted to paths outside
`engineering_gui/` and `docs/M3/parallel/P3-engineering-gui/` returned zero
files. No backend route, actuator adapter, shadow registry or duplicate service
was added; no physical command was issued.

## Verification performed

| Check | Result |
|---|---|
| `npm test` (`node --test tests/*.mjs`) | 111 tests, 111 pass, 0 fail |
| `tests/operational.test.mjs` | 7 assertions (irrigation states, water accounting, window pairs, camera buffers, alert scenarios/filters, settings controls) |
| `tests/export.test.mjs` | 7 assertions (payload contents, exclusion of secrets, quoting, formula protection, file descriptors) |
| `tests/contracts.test.mjs` | fixture-contract domain coverage re-verified after adding fixtures |
| `validate_p3_01_r1.py` | 41/41 checks passed, exit 0 |
| Manifest re-hash from published blobs at `7b845b4c` | 111 entries (60 delivery + 51 UI), 0 byte-size mismatches, 0 SHA-256 mismatches |

The validator's feature-reference set was extended to include `p3_03c_records`.
`SCENARIO_FIXTURE_CONTRACT.json` was updated for the new irrigation variants,
window pairs and alert bundles; the contracts test compares those lists against
the fixture objects and passes.

## DOM observations

All nine page hashes were rendered in a jsdom 24.1.3 harness with
`runScripts: "outside-only"`; switching the ventilation, irrigation and alert
variants there produced the expected panels. The committed DOM variant in
`tests/operational.test.mjs` uses the same pattern and self-skips when jsdom is
not installed in the package environment, which is why the package test run
counts it as a skipped placeholder rather than a passing assertion.

## Known limitations carried forward

No browser engine was available; no real backend or device was contacted.
Fixture playback is not canonical service execution. Export is a snapshot of
browser state, not a backend report.
