# P3-04-R2-R1 — Publication readback

| Item | Value |
| --- | --- |
| Publication ref | `refs/heads/parallel/p3-engineering-gui` |
| Prior remote tip | `8c92ac6def5d0abee2344ee9bff031cf4df43717` |
| Published commit | `82c07135215732f68a19d57894be998638edc87b` |
| Tree | `e1fe09c1e109e1f4f61ac1d3fca2c3bd67245689` |
| Parent | `8c92ac6def5d0abee2344ee9bff031cf4df43717` |
| Remote readback | `82c07135215732f68a19d57894be998638edc87b\trefs/heads/parallel/p3-engineering-gui` |

## Verification

* `git ls-remote` showed the expected transitions `8c92ac6..82c0713` and
  `f52b8c1..45a5a7e`; the final readback matches the local tip.
* The committed delta from the prior tip contains only paths under
  `engineering_gui/` and `docs/M3/parallel/P3-engineering-gui/`; no shared
  backend source is touched.
* The working tree was clean at publication; no dependency tree or Playwright
  artifact was committed.
* `tests/downloadRegression.test.mjs` executed under pinned jsdom and captured
  real Download JSON and CSV bytes; it is not a skipped test.
* The Playwright download spec was registered by `playwright test --list` but
  was not executed because no browser binary is available.

## Post-publication state

* `REAL_BROWSER_EXECUTION=NOT_RUN`; the blocker is recorded in
  `04_NODE_DOM_RESULTS.json` and is not converted into an acceptance claim.
* `lane_accepted=false`, `project_accepted=false`, `production_ready=false`,
  `physical_commissioning_performed=false`, `readOnlyBackendActivated=false`.
