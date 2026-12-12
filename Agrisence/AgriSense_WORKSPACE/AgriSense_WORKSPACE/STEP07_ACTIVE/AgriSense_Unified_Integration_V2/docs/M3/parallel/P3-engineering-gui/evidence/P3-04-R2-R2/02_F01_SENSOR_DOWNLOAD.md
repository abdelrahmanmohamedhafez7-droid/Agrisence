# F01 — Sensor download browser regression

## Observed failure

`tests/browser/download.spec.mjs`, test “JSON and CSV downloads carry the selected readings, overrides and absence”, failed on desktop and mobile at the initial count assertion.

- Locator: `#page-sensors table tbody tr`
- Expected: 15
- Received: 36

The page intentionally contains several tables: the reading table, the selected-channel detail table, the synthetic-input editor and the unit/provenance caveat table. The locator matched all of them.

## Correction

- The reading table now carries a stable semantic marker: `data-role="sensor-readings"`.
- The editor table carries `data-role="sensor-editor"`.
- `download.spec.mjs` scopes all reading assertions to `#page-sensors table[data-role="sensor-readings"] tbody tr`.
- Editor interactions are scoped independently to `#page-sensors table[data-role="sensor-editor"]`.
- The test does not slice the first fifteen rows; it asserts fifteen unique channel identities, non-empty labels equal to the channel identity, distinct non-empty `channel-<id>` focus keys, and fifteen records in every scenario.
- The test timeout was raised to 180 seconds so the full six-scenario interaction sequence is not cut off.

## Channel label and focus-key correction

`src/pages/sensors.js` previously assigned `button.dataset.focusKey = \`channel-${row.channel}\`` and `button.textContent = row.channel` while the row was an array whose identity was `row[0].channel`. The accessible label and focus key were therefore derived from `undefined`. Both now use `row[0].channel`.

The DOM regression and the browser regression assert that labels and focus keys are present, distinct and equal to the channel identity.

## Assertion reconciliation

- Rendered quality labels are normalized through the existing `qualityOf()` helper before comparison with canonical lowercase values.
- CSV comparison uses `protectCsvCell()` from `src/export.js`, so documented formula protection and empty-object/empty-array serialization are compared against the same contract rather than raw `String(value)`.
- Typed numeric values remain numeric in JSON; negative values are preserved as numbers in the projection. CSV formula protection remains explicit and documented.
- The complete six-scenario sequence, override application, override clearing, JSON download and CSV download all remain in the test.

## Result boundary

The local Arena environment has no browser binary. This correction was validated by source inspection, DOM regression and `playwright test --list`; it was not locally executed in Chromium. The owner-side failure above remains the measured baseline.
