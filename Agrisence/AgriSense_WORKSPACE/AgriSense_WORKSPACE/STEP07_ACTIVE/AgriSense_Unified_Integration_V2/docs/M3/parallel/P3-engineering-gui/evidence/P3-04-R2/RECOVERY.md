# P3-04-R2 — Recovery notes

## Restoring DOM coverage

`engineering_gui/tests/node_modules` is not committed. A fresh checkout runs
the same population with four explicit skips:

```bash
cd engineering_gui
node --test tests/*.mjs
# tests 144 / pass 140 / fail 0 / skipped 4
```

Restore full coverage with `cd engineering_gui/tests && npm ci && npm test`.

## Canonical contract drift

`tests/canonicalContract.test.mjs` compares
`engineering_gui/src/domain/CANONICAL_JOURNEY_CONTRACT.json` and the delivery
copy against the module's `buildCanonicalContractRecord()`. If either copy is
edited, regenerate both from the module rather than editing them independently;
the test fails on any mismatch. In a standalone extraction without the delivery
tree the delivery-copy assertion is skipped and the module copy is still
verified.

## Browser qualification

Real-browser execution requires a browser-capable environment. Do not install
an arbitrary browser or bypass an environment allowlist; use the pinned
Playwright revision and record its identity. Until then `BROWSER_EXECUTED`
remains 0 and the disposition remains blocked with actual evidence.
