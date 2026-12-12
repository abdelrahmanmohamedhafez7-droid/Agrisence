# P3-03D — Browser qualification suite

**Recorded:** 2026-12-12

## Delivered

`engineering_gui/tests/browser/` contains an executable Playwright suite:

- `qualification.spec.mjs` — desktop and mobile projects covering all nine
  destinations, back/forward navigation, repeated typing, focus and caret
  preservation, channel selection, sensor scenarios, six-journey selection and
  crop mismatch, theme/locale switching with `lang`/`dir`/`aria-pressed`,
  scrollable tables, keyboard reachability, ventilation A/B partial failure,
  profile rejection and recovery, confirmed local reset, JSON/CSV downloads,
  and absence of external/failed requests and uncaught errors.
- `playwright.config.mjs` — starts `../serve.mjs` on 127.0.0.1 and shuts it
  down; desktop and mobile projects; trace and screenshot on failure.
- `package.json` + `package-lock.json` — pinned `@playwright/test` 1.49.1,
  lockfile generated from the npm registry.
- `README.md` — exact install and run commands plus the blocker record.

## Not executed

`browser_qualification: NOT_RUN`. The environment has no browser binary and
blocks the Playwright Chromium download (`Download failure, code=1`); a prior
attempt failed with `net::ERR_BLOCKED_BY_ADMINISTRATOR` and was not repeated.
The suite is delivered so qualification can be completed in an approved
environment without redesign.

## Not claimed

No screenshot, rendering, responsive-geometry or accessibility result is
claimed from this suite. jsdom evidence is recorded separately and is not a
substitute.
