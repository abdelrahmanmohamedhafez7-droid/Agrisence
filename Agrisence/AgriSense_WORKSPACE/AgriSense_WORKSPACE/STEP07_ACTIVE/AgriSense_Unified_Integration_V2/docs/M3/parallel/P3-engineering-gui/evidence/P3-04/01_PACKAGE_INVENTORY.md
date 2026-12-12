# P3-04 — Package inventory

**Recorded:** 2026-12-12

## Application package

`engineering_gui/` is a self-contained static application:

- `index.html` — semantic shell with nine page containers.
- `serve.mjs` — dependency-free loopback static server.
- `assets/` — semantic tokens, layout, shared components and page styles.
- `src/` — native ES modules for bootstrap, routing, locale, theme, source
  profiles, domain vocabularies, fixtures, state, DOM builders and nine page
  renderers.
- `config.example.json` — configuration shape only; no real values; not read
  by the shell.
- `package.json` — private package, version `0.1.0`, zero runtime dependencies.
- `README.md` — setup, launch, data rules, security posture and Egyptian Arabic
  quick-start.
- `ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md` — 27-section user and
  integration guide with an Egyptian Arabic quick-start.

The package contains no build artefact, no bundled dependency, no `node_modules`
and no machine-specific absolute path. The only external tool required to run
it is Node.js 20 or newer.

## Test packages

- `tests/*.mjs` — dependency-free Node test suites. `npm test` runs exactly
  `node --test tests/*.mjs`.
- `tests/browser/` — separate Playwright qualification package, pinned to
  `@playwright/test` 1.49.1. It is not part of the application runtime and is
  not invoked by `npm test`.
- `tests/contracts/` — bundled copies of two documentation contracts so the
  Node suite remains runnable from a standalone extraction. The canonical
  documents remain in the delivery root; see `tests/contracts/README.md`.

## Runtime dependency audit

`package.json` declares `dependencies: {}` and `devDependencies: {}` for the
application. The browser package's single dev dependency is the pinned
Playwright version. No runtime module imports a bare package specifier; all
application imports are relative ES module paths.
