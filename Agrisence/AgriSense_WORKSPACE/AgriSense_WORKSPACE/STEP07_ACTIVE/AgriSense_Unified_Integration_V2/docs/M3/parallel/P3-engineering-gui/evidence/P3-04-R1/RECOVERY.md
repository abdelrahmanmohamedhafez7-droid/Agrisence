# P3-04-R1 — Recovery notes

## If the DOM tooling disappears

`engineering_gui/tests/node_modules` is not committed. A fresh checkout runs
the dependency-free suite with three explicit skips:

```bash
cd engineering_gui
node --test tests/*.test.mjs
# tests 126 / pass 123 / fail 0 / skipped 3
```

To restore full DOM coverage:

```bash
cd engineering_gui/tests
npm ci
npm test
```

`npm ci` installs strictly from `tests/package-lock.json`; `jsdom` must resolve
to `24.1.3`.

## If a browser becomes available

Browser execution is deliberately not attempted here. In an approved
environment:

```bash
cd engineering_gui/tests/browser
npm ci
npm run preflight
npx playwright test
```

`reuseExistingServer` is `false`, so a stray process on the qualification port
causes the run to fail rather than test the wrong server. A successful run must
be reported separately from the preflight and from `test --list`.

`npx playwright test --list` (and the HTML reporter) regenerates
`tests/browser/playwright-report/`; that generated directory is ignored by
`tests/browser/.gitignore` and is removed before the delivery manifest is
recomputed, because the structural validator walks every file under
`engineering_gui/`.

## If an edit breaks the guide parity check

`node tests/checkGuideParity.mjs` fails whenever the two guide copies differ.
Copy the authoritative file from
`docs/M3/parallel/P3-engineering-gui/` into `engineering_gui/` (or the reverse
after an approved edit to the authoritative copy) and re-run the check; do not
edit one copy in place.

## If STATUS.json is edited

Keep `checkpoint`, `production_ready=false`, `lane_accepted=false` and
`project_accepted=false` intact unless an authorized acceptance decision
explicitly changes them. The manifest must then be recomputed because the
delivery-root file set and digests change.
