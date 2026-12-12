# P3-03D-R1 — DOM test accounting

**Recorded:** 2026-12-12

## Removed no-op fallbacks

`tests/interaction.test.mjs` and `tests/operational.test.mjs` previously ended
with `assert.ok(true)` bodies behind `jsdom ? … : …`. Both fallbacks are gone.
When `jsdom` is absent the tests are registered as genuine skips with a reason
(`{ skip: "jsdom is not installed" }`); they never report as passes.

The conditional crop-mismatch assertion in the jsdom journey test was replaced
by an unconditional assertion. The operational test now asserts the
combined-success value (`data-combined-success="false"`) and the fault count,
not a label.

## Reported accounting

`node --test tests/*.mjs` on 2026-12-12:

| Measure | Count |
| --- | ---: |
| TOTAL_REGISTERED | 117 |
| ACTUAL_PASSED | 114 |
| ACTUAL_FAILED | 0 |
| SKIPPED | 3 |
| BLOCKED | 0 |

The three skips are the jsdom-dependent interaction tests; jsdom is not part of
the dependency-free runtime and is not installed. A skip is not a passing
behavioral test. Static source-regex checks remain static tests and are never
labelled DOM interaction evidence.

## DOM isolation

Each jsdom test builds a fresh `JSDOM` document and re-imports `main.js` against
that document rather than reusing a cached module instance bound to a previous
DOM.
