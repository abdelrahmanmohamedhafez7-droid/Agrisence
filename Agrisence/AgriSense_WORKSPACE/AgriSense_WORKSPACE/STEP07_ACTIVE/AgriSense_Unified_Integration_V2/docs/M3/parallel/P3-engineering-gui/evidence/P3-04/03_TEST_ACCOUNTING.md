# P3-04 — Test accounting

**Recorded:** 2026-12-12

## Dependency-free Node suites

Command: `node --test tests/*.mjs` in `engineering_gui/`.

| Measure | Count |
|---|---:|
| TOTAL_REGISTERED | 123 |
| ACTUAL_PASSED | 120 |
| ACTUAL_FAILED | 0 |
| SKIPPED | 3 |
| BLOCKED | 0 |

The three skips are the jsdom-dependent interaction tests in
`tests/interaction.test.mjs` and `tests/operational.test.mjs`. They are
registered with `{ skip: "jsdom is not installed" }`; they are not counted as
passes and are not silently removed. The suite also includes static source and
package-integrity checks; those are labelled static and are not presented as DOM
interaction evidence.

## Browser suite

Command: `npx playwright test --list` in `engineering_gui/tests/browser/`.

| Measure | Count |
|---|---:|
| Discovered tests | 50 (25 desktop + 25 mobile) |
| Executed | 0 |
| Passed | not applicable |
| Failed | not applicable |
| Skipped | not applicable |

The suite is delivered with a pinned dependency and exact commands. It is not
executed because no browser binary is available; the Chromium download is
blocked and a prior administrator-blocked navigation was not repeated. Discovery
is not browser evidence.

## Structural validator

Command: `python3 docs/M3/parallel/P3-engineering-gui/evidence/P3-01-R1/validate_p3_01_r1.py`.

Result: 41/41 checks passed, exit 0. The validator covers structural and
manifest invariants; it does not render the GUI or execute a browser.
