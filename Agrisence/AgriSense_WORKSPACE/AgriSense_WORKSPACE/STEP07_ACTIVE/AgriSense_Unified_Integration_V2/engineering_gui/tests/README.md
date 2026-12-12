# Test layouts

## Dependency-free suite

```bash
cd engineering_gui
node --test tests/*.test.mjs
```

This suite does not require any package installation. The three DOM-dependent
cases in `interaction.test.mjs` and `operational.test.mjs` register explicit
skips when `jsdom` cannot be resolved.

## DOM-enabled suite

The DOM tooling package is pinned separately in `tests/package.json` with an
exact `tests/package-lock.json` (`jsdom` 24.1.3). It is not part of the
application runtime.

```bash
cd engineering_gui/tests
npm ci
npm test
```

`npm test` runs the three DOM-enabled test files; the application tests import
`jsdom` from this pinned package. The application package root keeps zero
runtime dependencies.

## Browser qualification

`browser/` is a separate Playwright package pinned to `@playwright/test`
1.49.1. Its server preflight is browser-independent:

```bash
cd engineering_gui/tests/browser
npm ci
npm run preflight
```

The preflight verifies the resolved `serve.mjs`, a clean startup on a free
loopback port, 200 responses for required assets, 404 for a missing asset, and
rejection of a port already occupied by another process. Browser execution is
reported separately and is not inferred from discovery or preflight.

## Guide parity

When the full delivery tree is present, `node tests/checkGuideParity.mjs`
compares the portable guide under `engineering_gui/` with the authoritative
guide under `docs/M3/parallel/P3-engineering-gui/`.
