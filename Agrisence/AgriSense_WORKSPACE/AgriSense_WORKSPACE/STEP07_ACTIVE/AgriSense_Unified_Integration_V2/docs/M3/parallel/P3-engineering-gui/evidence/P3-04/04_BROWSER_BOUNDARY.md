# P3-04 — Real-browser boundary statement

**Recorded:** 2026-12-12

## What is delivered

`engineering_gui/tests/browser/` contains a real-browser qualification suite:

- `qualification.spec.mjs` — 50 tests across desktop (1280×800) and mobile
  (390×844, `isMobile`, `hasTouch`) projects.
- `playwright.config.mjs` — starts `../serve.mjs` on `127.0.0.1:8080`, with
  `QUALIFICATION_PORT` controlling both base URL and server URL.
- `package.json` + `package-lock.json` — pinned `@playwright/test` 1.49.1.
- `README.md` — install/run commands, static-gate record and blocker statement.

The suite covers all nine destinations, back/forward navigation, repeated typing
with focus/caret preservation, channel selection and pressed state, sensor
scenarios, six journey contracts, crop-mismatch suppression, theme/locale
synchronization, responsive tables, keyboard activation of a channel button,
ventilation A/B partial failure, profile rejection and forced-invalid recovery,
reset cancel/confirm paths, JSON/CSV export contents, and absence of external,
failed or non-GET requests and page exceptions.

## What was not executed

No browser engine is installed. `npx playwright install chromium` failed with
`Download failure, code=1`; a prior navigation attempt failed with
`net::ERR_BLOCKED_BY_ADMINISTRATOR`. Neither operation was repeated. The
download and navigation hosts are outside the environment allowlist.

## Static gates that did run

- `npm ci` from the committed lockfile (3 packages installed).
- `node --check` on `qualification.spec.mjs` and `playwright.config.mjs`.
- Module loading of `playwright.config.mjs`: two projects, consistent base URL
  and webServer URL, absolute `serve.mjs` command.
- `npx playwright test --list`: 50 tests discovered, exit 0.

Discovery proves that the spec and config are syntactically valid and that test
selection works without a browser. It does **not** prove that any test passes,
that the UI renders, that geometry is correct, or that the interface is usable
with a screen reader or other assistive technology.

## Honest disposition

`browser_qualification: NOT_RUN`. No screenshot, visual comparison, responsive
measurement or accessibility result is claimed. The suite can be executed in an
approved environment without redesign; that is the intended completion path.
