# P3-04-R2 — Real-browser blocker

## Status

`REAL_BROWSER_EXECUTION=NOT_RUN`

## Measured blocker

* No Chromium, Chrome, Firefox or Playwright-managed Chromium exists in the
  environment (`which` returns nothing; `~/.cache/ms-playwright` is absent).
* The pinned package reports `@playwright/test 1.49.1`; its managed browser
  revision is therefore not present.
* Earlier attempts in this repository failed with a Chromium download error
  (`Download failure, code=1`) and with an administrator-blocked navigation
  (`net::ERR_BLOCKED_BY_ADMINISTRATOR`). Those attempts were not repeated; no
  policy bypass, arbitrary substitute browser or unapproved network exposure
  was used.

## What was verified instead

* Full Node/DOM population with jsdom 24.1.3: 144/144 pass.
* Browser-independent server preflight: pass.
* Browser discovery: 54 tests registered, 0 executed.

Discovery and preflight are not browser qualification. No rendering,
responsive-geometry, focus-order or accessibility result is claimed, and no
screenshot is offered as evidence.

## Owner-side runner requirements

An owner-side qualification run remains the sole path to real-browser evidence.
It must be a Python-driven procedure (no PowerShell) that: (1) uses a fresh
isolated working directory; (2) checks out the exact published commit; (3)
verifies the delivery manifest before execution; (4) installs from the committed
`tests/package.json` and `tests/browser/package.json` lockfiles; (5) verifies
Node, npm, jsdom and Playwright identities; (6) installs the Chromium revision
pinned by the Playwright package through the official mechanism; (7) runs the
browser-independent preflight on loopback; (8) runs the full Node/DOM
population; (9) runs the full 54-case browser suite; and (10) archives raw logs,
machine-readable reports and browser identity. No live backend connectivity is
permitted.
