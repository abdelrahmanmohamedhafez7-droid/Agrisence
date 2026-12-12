# P3-04-R1 — DOM isolation evidence

## Failure reproduced before the fix

`engineering_gui/tests/interaction.test.mjs` imported `../src/main.js` without
a cache-busting query in both tests while replacing `globalThis.document`.
ES module caching keys on the resolved URL, so the second test could receive the
instance bound to the first JSDOM document. The observed symptom was a journey
test that rendered zero journey cards (`0 !== 6`) even though the fixture and
page code were unchanged.

## Fix

Each test now imports a distinct URL:

* filter test — `new URL("../src/main.js?dom=filter", import.meta.url)`
* journey test — `new URL("../src/main.js?dom=journeys", import.meta.url)`

The query string forces a fresh module instance and therefore a fresh
application bootstrap against the document that test owns. The journey test
also renders its page from the `url` passed to `JSDOM` (assigning
`window.location.hash` does not trigger a re-render in this harness) and clicks
the crop-constrained journey before asserting the mismatch.

## Tooling isolation

`engineering_gui/tests/package.json` declares `jsdom` as a devDependency at
exactly `24.1.3`; `tests/package-lock.json` pins the resolved tree (63
packages). `engineering_gui/package.json` has no dependencies and does not
reference jsdom, so the production/runtime path remains dependency-free.
`engineering_gui/tests/node_modules/` is not committed.

## Results

```text
$ cd engineering_gui/tests && npm ci && npm test
# tests 126
# pass 126
# fail 0
# skipped 0
# todo 0

$ node --test tests/*.test.mjs        # from a clean copy without tests/node_modules
# tests 126
# pass 123
# fail 0
# skipped 3
```

The three skips are the jsdom-dependent cases; they are explicit skips, never
counted as passes, and no `assert.ok(true)` fallback was introduced.

## Static separation

`node --check` passes for every application source file and for the browser
spec/config. DOM checks, static syntax checks and browser discovery are reported
separately in `VALIDATION_RESULTS.json`; none of them is labelled as a
real-browser result.
