# P3-03D-R1 — Scope and publication record

**Base:** `570e2a451b1bdb0187058a96ad389cd7c1e5a288` (published P3-03D tip).

**Change scope:** `engineering_gui/` only — `src/main.js`, `src/export.js`,
`src/viewState.js` (new), `src/pages/alerts.js`, `src/pages/journeys.js`,
`src/pages/settings.js`, `src/pages/ventilation.js`,
`src/domain/journeyContract.js`, `tests/export.test.mjs` (new),
`tests/version.test.mjs` (new), `tests/interaction.test.mjs`,
`tests/operational.test.mjs`, `tests/browser/qualification.spec.mjs`,
`tests/browser/playwright.config.mjs`, `tests/browser/README.md`.

**Verification:** `node --test tests/*.mjs` → 117 registered, 114 passed,
0 failed, 3 skipped. `validate_p3_01_r1.py` → 41/41 checks, exit 0. Browser
static gates passed; browser execution remains `NOT_RUN` with the recorded
environment blocker.

**Publication:** one normal fast-forward to
`refs/heads/parallel/p3-engineering-gui`, followed by an authenticated readback.
No force-push, merge commit, PR or tag. The manifest is excluded from its own
coverage and recomputed with root-relative paths.
