# Browser qualification suite

This directory holds the real-browser qualification suite for the engineering
GUI. It is **not** part of the dependency-free runtime: the shell itself has
zero runtime dependencies and `npm test` (the Node suites) does not require
this directory.

## Status

`browser_qualification: NOT_RUN` as of this checkpoint. No browser engine is
available in this environment:

- `npx playwright install chromium` failed with
  `Download failure, code=1` (Chromium 131.0.6778.33, build 1148) because the
  environment allowlist blocks the download host.
- No system Chromium, Chrome, Firefox or Playwright browser cache exists in the
  sandbox (`/usr/bin`, `/usr/local/bin`, `/opt`, `/root/.cache`,
  `/home/user/.cache` were checked).
- A previously attempted real-browser run failed with
  `net::ERR_BLOCKED_BY_ADMINISTRATOR`; that operation was not repeated.

Nothing in this repository claims browser execution, visual rendering,
responsive geometry or assistive-technology output from these tests.

## Static gates completed

The following gates ran on 2026-12-12 and passed without launching a browser:

- `npm ci` installed the pinned `@playwright/test` 1.49.1 from the committed
  lockfile (3 packages).
- `node --check qualification.spec.mjs` and `node --check playwright.config.mjs`
  passed.
- Loading `playwright.config.mjs` as a module resolved two projects
  (`chromium-desktop`, `chromium-mobile`), `baseURL` and webServer URL
  `http://127.0.0.1:8080`, and the absolute `serve.mjs` command.
- `npx playwright test --list` discovered 50 tests (25 per project) without
  downloading or launching a browser. Discovery is therefore not browser-dependent
  and is not reported as a browser pass.

## Install and run

```bash
cd engineering_gui/tests/browser
npm ci                 # installs the pinned @playwright/test 1.49.1
npx playwright install chromium
npm test               # desktop + mobile projects
```

`playwright.config.mjs` starts `../serve.mjs` on 127.0.0.1:8080 (override with
`QUALIFICATION_PORT`) and shuts it down afterwards; the same value is exported
to the spec as `PORT` and `QUALIFICATION_PORT` is read first, so spec and config
always agree. `reuseExistingServer` is enabled outside CI, so an already running
instance can be reused.

Useful variants:

```bash
npx playwright test --headed
npx playwright test --project=chromium-mobile
npx playwright show-report
```

## Coverage

The spec covers: desktop and mobile viewports; all nine navigation
destinations; back/forward navigation; repeated typing with focus and caret
preservation; channel selection and pressed state; sensor scenario switching;
six-journey selection and crop-mismatch suppression; theme and locale
switching with `lang`/`dir`/`aria-pressed`; RTL/LTR; scrollable tables;
keyboard reachability of channel buttons; ventilation A/B partial failure; the
disabled-profile rejection and recovery path; confirmed local reset; JSON and
CSV downloads; and the absence of external or failed requests and uncaught
JavaScript errors.

## Recording a run

When a browser becomes available, run `npm test`, keep `playwright-report/`,
and record the version output of `npx playwright --version` and
`node --version` alongside the disposition. Until then the disposition remains
`P3_03_FUNCTIONAL_MOCK_CANDIDATE_PUBLISHED_BROWSER_QUALIFICATION_BLOCKED`.
