# P3-04-R2-R1 — Publication readback

| Item | Value |
| --- | --- |
| Publication ref | `refs/heads/parallel/p3-engineering-gui` |
| Prior remote tip | `8c92ac6def5d0abee2344ee9bff031cf4df43717` |
| Code commit | `82c07135215732f68a19d57894be998638edc87b` |
| Evidence commit | `7d94f29cc19a8e4ec8b16b519d884876c62e3653` |
| Final tip | `f52b8c1ee3e3978ad3bd1acf80826537e6d0dec9` |
| Code tree | `e1fe09c1e109e1f4f61ac1d3fca2c3bd67245689` |
| Final tree | `765c49883c37f7724a5f0bf302887df3b2114be3` |
| Parent | `8c92ac6def5d0abee2344ee9bff031cf4df43717` |
| Remote readback | `f52b8c1ee3e3978ad3bd1acf80826537e6d0dec9\trefs/heads/parallel/p3-engineering-gui` |

## Verification

* `git ls-remote` showed the expected transitions `8c92ac6..82c0713` and
  `7d94f29..f52b8c1`; the final readback matches the local tip.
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
