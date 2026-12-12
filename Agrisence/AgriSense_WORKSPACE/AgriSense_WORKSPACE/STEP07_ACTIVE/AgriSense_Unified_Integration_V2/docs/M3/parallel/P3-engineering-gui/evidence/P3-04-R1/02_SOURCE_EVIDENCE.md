# P3-04-R1 — Before/after source evidence

All snippets below are from the working tree at the P3-04-R1 checkpoint; line
numbers refer to the corrected files. The "before" state is recorded from the
P3-04 entry commit `b75030a9` (`git show b75030a9:<path>`), not reconstructed
from memory.

## F01 — browser server configuration

Before (`engineering_gui/tests/browser/playwright.config.mjs`, entry commit):

```js
const SERVER = fileURLToPath(new URL("../serve.mjs", import.meta.url));
...
webServer: {
  command: `node "${SERVER}"`,
  url: `http://127.0.0.1:${PORT}`,
  reuseExistingServer: !process.env.CI,
  timeout: 30_000,
  env: { PORT: String(PORT), HOST: "127.0.0.1" }
}
```

After (current):

```js
const SERVER = fileURLToPath(new URL("../../serve.mjs", import.meta.url));
const ROOT = fileURLToPath(new URL("../..", import.meta.url));
...
webServer: {
  command: `node "${SERVER}"`,
  cwd: ROOT,
  url: `http://127.0.0.1:${PORT}`,
  reuseExistingServer: false,
  timeout: 30_000,
  env: { PORT: String(PORT), HOST: "127.0.0.1" }
}
```

`node -e "import('./playwright.config.mjs')"` now reports
`node "<root>/engineering_gui/serve.mjs"`, `cwd = <root>/engineering_gui`,
`reuseExistingServer = false`, projects `chromium-desktop,chromium-mobile`.

## F02 — browser expectations

`tests/browser/qualification.spec.mjs` (export test, before):

```js
await goto(page, "settings");
const [jsonDownload] = await Promise.all([page.waitForEvent("download"), page.click("text=Download JSON")]);
```

After:

```js
await goto(page, "journeys");
await page.locator('[data-journey="open_field:plant_selected_crop"]').click();
await page.locator('[aria-label="Crop for this scenario view"]').selectOption("tomato");
await goto(page, "settings");
const [jsonDownload] = await Promise.all([page.waitForEvent("download"), page.click("text=Download JSON")]);
```

Two new cases follow the same pattern: one asserts `REQUIRED_INPUT_MISSING`
with `matchingOutcome === null` on the untouched initial state, the other
selects `cucumber` and asserts `NO_CORRESPONDING_FIXTURE_RESULT` with a null
outcome and baseline crop `tomato`.

Locator corrections in the same file: `button[data-channel="temperature"]`
instead of `[data-channel="temperature"]`; `button.channel-select` instead of
`[data-channel]` for the 15-channel count; `hasText: "partialFailure"` instead
of `"partial failure"`.

## F03 — DOM isolation and tooling

`tests/interaction.test.mjs` (before): both tests imported `../src/main.js`
literally.

After:

```js
const moduleUrl = new URL("../src/main.js?dom=filter", import.meta.url);
...
const moduleUrl = new URL("../src/main.js?dom=journeys", import.meta.url);
```

`tests/package.json` (new, development-only):

```json
{
  "name": "agrisence-gui-dom-tests",
  "private": true,
  "type": "module",
  "scripts": { "test": "node --test *.test.mjs interaction.test.mjs operational.test.mjs" },
  "devDependencies": { "jsdom": "24.1.3" }
}
```

`tests/package-lock.json` pins jsdom 24.1.3 and 62 transitive packages. The
application package `engineering_gui/package.json` keeps zero dependencies and
does not reference jsdom; `tests/node_modules` is excluded from version control.

## F04 — reset contract

`engineering_gui/src/main.js`, `resetScenarios()` (before):

```js
function resetScenarios() {
  overrides = Object.freeze({});
  journeyDraft = Object.freeze({ cropId: "", note: "" });
```

After:

```js
function resetScenarios() {
  overrides = Object.freeze({});
  selectedChannel = null;
  selectedJourney = null;
  journeyDraft = Object.freeze({ cropId: "", note: "" });
```

The browser reset test now clicks `button[data-channel="temperature"]` and
`[data-journey="open_field:plant_selected_crop"]` before opening the reset
dialog, asserts `aria-pressed="true"` for both after Cancel, and asserts
`aria-pressed="false"` for both after Confirm.

## F05 — export consistency

`engineering_gui/src/export.js`, journey block (before): the note was part of
the serialised journey payload. After:

```js
journey: {
  journeyId: view.journey.journeyId,
  selectedJourney: view.journey.selectedJourney,
  cropId: view.journey.cropId,
  editableInputs: view.journey.editableInputs,
  freeTextNoteExcluded: true
}
```

`engineering_gui/src/viewState.js`, fixture outcome (after):

```js
return Object.freeze({
  status: "MATCHING_FIXTURE_OUTCOME",
  evaluated: false,
  basis: "fixture baseline; local edits are not a scientific evaluation",
  ...
});
```

`fixture.localEdits` is derived per edited channel; the operational view
carries `irrigation`, `windows` and `camera` projections built by
`projectIrrigation()`, `projectWindow()` and `projectCamera()`.

## F06 — contract reconciliation

`engineering_gui/src/domain/journeyContract.js`, first contract (after):

```js
backend: {
  canonicalInputs: "not pinned for this journey; the read-only adapter exposes only allowlisted GET data routes",
  allowlistedReads: ["/api/v1/profiles/crops"],
  source: "READ_ONLY_ADAPTER_ALLOWLIST.json v3; no journey-specific request schema or execution endpoint is pinned"
}
```

The recommendation journey declares `allowlistedReads: []` and states that
ranking is unavailable in this shell. `pages/journeys.js` renders
`canonicalInputs` and `allowlistedReads` in the contract row.

`engineering_gui/src/fixtures/operations.js` (new):

```js
export function summariseAlertRecords(alerts) {
  ...
  return Object.freeze({
    records: alerts.length,
    distinctIds: ids.size,
    distinctLifecycleStates: lifecycleKeys.size,
    lifecycleTransitions: Math.max(0, lifecycleKeys.size - ids.size),
    trueDuplicateRecords,
    acknowledged, resolved, expired, unknownOffline
  });
}
```

`engineering_gui/src/pages/alerts.js` uses it and labels the section
"lifecycle transitions are not duplicates".

## F07 — delivery location and status

`docs/M3/parallel/P3-engineering-gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md`
now exists (21,247 bytes) and is byte-identical to
`engineering_gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md`.
`engineering_gui/tests/checkGuideParity.mjs` compares the two buffers and
exits non-zero on difference; it reports parity when the documentation tree is
present and reports "not applicable" only when the canonical path is absent
from a standalone extraction.

`STATUS.json` (after): `checkpoint` =
`P3-04-R1_FINITE_CLOSEOUT_CORRECTIONS`; `production_ready` = `false`;
`next_action` = independent P3 closeout review plus any genuinely remaining
browser qualification; the earlier P3-03 boundary wording and the statement that
P3-04 acceptance was unauthorized were removed.
