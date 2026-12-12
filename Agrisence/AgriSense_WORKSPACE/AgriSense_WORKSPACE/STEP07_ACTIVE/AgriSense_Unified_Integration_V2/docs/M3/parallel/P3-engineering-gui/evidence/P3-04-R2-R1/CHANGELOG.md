# P3-04-R2-R1 changelog

- Added `engineering_gui/src/domain/sensorState.js` as the single sensor-state
  projection and removed the duplicate private projection from `viewState.js`.
- `main.js` now supplies the selected scenario readings to `buildViewState()`
  inside `downloadExport()`.
- Cleared overrides project as `missing`; baseline and effective quality remain
  separate.
- Added the application-level jsdom download regression and the Playwright
  download regression.
- Added operational reconciliation tests for irrigation, ventilation A/B,
  camera stages and alert-bundle filtering.
- Added canonical-contract provenance metadata and regenerated both JSON copies.
- Extended the integration guide with the R2-R1 section and updated test counts.
