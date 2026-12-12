# P3-04-R2 — Browser preflight and runtime identity

## Identity

| Item | Value |
| --- | --- |
| Node.js | `v22.22.3` |
| npm | `11.x` (reported by `npm --version` at install time) |
| OS / arch | Linux (x86_64) |
| jsdom | `24.1.3` (development-only, `tests/package.json`) |
| @playwright/test | `1.49.1` (browser tooling lockfile) |
| Chromium | **none installed; no Playwright browser cache present** |
| Candidate | `6b3ba17734614eee4793861cd3528a8637f32942` (tree `69e658507414a5039340c6e368bb1a020c051672`) |

## Preflight

```bash
cd engineering_gui/tests/browser
npm ci
node preflight.mjs
```

Exit code 0; observed `browser server preflight OK on 127.0.0.1:38443`. The
preflight asserts the resolved `serve.mjs`, `reuseExistingServer: false`, a
clean loopback startup, 200 responses for `index.html`, `src/main.js` and
`assets/tokens.css`, 404 for a missing path, and rejection of an occupied port.

## Discovery

`npx playwright test --list` → **54 tests** (27 desktop + 27 mobile), exit 0.
Discovery launches no browser and proves nothing about rendering.

## Execution

Real-browser execution was **not attempted**: no browser binary or Playwright
browser cache exists, and the previously observed Chromium download failure and
`net::ERR_BLOCKED_BY_ADMINISTRATOR` navigation were not repeated, per the
instruction not to repeat a blocked download without evidence that
availability changed. No substitute browser and no allowlist bypass was used.
