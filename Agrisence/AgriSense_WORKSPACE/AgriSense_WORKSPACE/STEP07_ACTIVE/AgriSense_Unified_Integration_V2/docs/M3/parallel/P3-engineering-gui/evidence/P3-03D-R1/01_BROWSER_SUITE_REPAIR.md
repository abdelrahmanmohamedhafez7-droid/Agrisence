# P3-03D-R1 — Browser suite repair

**Recorded:** 2026-12-12

## Repairs

- Removed the accidental trailing `EOF` line and the following shell-command
  lines from `engineering_gui/tests/browser/qualification.spec.mjs`; the file is
  plain JavaScript again.
- Replaced the undefined `...use` spread in `playwright.config.mjs` with a
  module-scoped `baseUse` object. Added `fileURLToPath`; the webServer command
  now quotes the absolute `serve.mjs` path; `QUALIFICATION_PORT` (default 8080)
  drives `baseURL`, the webServer URL and the webServer `PORT` env.
- Desktop (1280×800) and mobile (390×844, `isMobile`, `hasTouch`) projects are
  explicit.
- Spec and config now agree on the port: the spec reads `QUALIFICATION_PORT`
  first and falls back to `PORT`; the config exports `PORT` to the server.

## Assertion repairs

- The crop-mismatch test asserts `NO_CORRESPONDING_FIXTURE_RESULT` and the
  `fixture match` fact row unconditionally; the old conditional `if (text
  includes "tomato")` was removed.
- The ventilation test asserts `data-combined-success="false"` and exactly one
  `[data-outcome="fault"]` card after selecting the partial-failure variant; a
  label-only assertion is no longer sufficient.
- The reset test navigates to Settings, exercises Cancel (search value
  preserved) and Confirm (search cleared) as separate paths.
- The keyboard test keeps tabbing until the active element is an actual
  `[data-channel]` button, then activates it with Space.
- The request monitor compares parsed URL origins (`new URL(url).origin`) rather
  than string prefixes; non-GET same-origin requests are recorded separately.
- Page-error and console listeners are installed per test in `beforeEach`, and
  every page test asserts an empty page-error list.
- Export assertions parse the downloaded JSON and check the schema, synthetic
  marker, version, fixture match status and absence of credential-like keys;
  CSV assertions check the RFC-4180 header and `fixture,matchStatus` row.

## Static gates that passed

- `npm ci` from the committed lockfile (pinned `@playwright/test` 1.49.1).
- `node --check qualification.spec.mjs` and `node --check playwright.config.mjs`.
- Module load of `playwright.config.mjs`: two projects, `baseURL` and webServer
  URL `http://127.0.0.1:8080`, absolute `serve.mjs` command.
- `npx playwright test --list`: **50 tests discovered** (25 per project), exit 0,
  with no browser download or launch.

## Not executed

`browser_qualification: NOT_RUN`. No browser binary is present; the Chromium
download remains blocked (`Download failure, code=1`) and the earlier
`net::ERR_BLOCKED_BY_ADMINISTRATOR` navigation was not repeated. Discovery is
not browser evidence and no rendering, responsive-geometry or
assistive-technology result is claimed.
