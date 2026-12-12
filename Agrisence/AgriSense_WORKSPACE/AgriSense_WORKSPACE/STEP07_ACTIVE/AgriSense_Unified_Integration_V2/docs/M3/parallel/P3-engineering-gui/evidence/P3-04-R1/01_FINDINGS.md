# P3-04-R1 — Independent findings and dispositions

This file records the seven findings from the independent closeout review and
the finite correction applied to each. The corrections are confined to
`docs/M3/parallel/P3-engineering-gui/` and `engineering_gui/`; no shared
backend source, production contract or safety default was changed, and no
backend or device campaign was restarted.

| ID | Finding | Disposition |
| --- | --- | --- |
| F01 | Playwright `webServer.command` resolved `../serve.mjs` to `tests/serve.mjs`, which does not exist; `reuseExistingServer` accepted any process on the port. | Corrected; browser-independent preflight added. |
| F02 | Export test asserted `MATCHING_FIXTURE_OUTCOME` without selecting a matching journey or crop; no explicit missing-input or unmatched-input case. | Corrected; three explicit cases added. |
| F03 | DOM tests re-imported the same `src/main.js` URL across tests, so a cached module instance could stay bound to the first document; no pinned DOM dependency. | Corrected; per-test module URLs plus a pinned jsdom tooling package. |
| F04 | `resetScenarios()` did not reset `selectedJourney` or `selectedChannel`; the browser reset test did not cover non-default selections. | Corrected; cancel/confirm behaviour extended. |
| F05 | Default export could serialise arbitrary free-text notes and did not project every selected synthetic record; fixture baselines could be read as evaluated results. | Corrected; explicit projections, `evaluated: false`, local edits separated. |
| F06 | Journey backend metadata cited fixture scenario ids rather than canonical backend inputs; alert duplicate accounting conflated lifecycle transitions with duplicates. | Corrected; allowlist citation and separate duplicate measures. |
| F07 | Authoritative guide existed only inside `engineering_gui/`; `STATUS.json` cited a P3-03 review boundary and an unauthorized P3-04. | Corrected; guide published under `docs/M3/parallel/P3-engineering-gui/`, parity checked, status rewritten. |

## F01 — browser server configuration

**Symptom.** `tests/browser/playwright.config.mjs` computed
`SERVER = fileURLToPath(new URL("../serve.mjs", import.meta.url))`. From
`tests/browser/`, that resolves to `engineering_gui/tests/serve.mjs`, which does
not exist; the real loopback server is `engineering_gui/serve.mjs`. The
`webServer` block also used `reuseExistingServer: !process.env.CI`, so any
unidentified process already listening on the qualification port could satisfy
the URL probe.

**Root cause.** A relative path written one directory too shallow, combined
with a reuse policy that treated "something answers" as "the candidate
server".

**Correction.** `SERVER` now resolves to `../../serve.mjs`; `cwd` is set to the
application root so the configured command runs where the server expects its
assets; `reuseExistingServer` is `false` unconditionally. A regression
preflight (`tests/browser/preflight.mjs`, invoked by `npm run preflight`)
asserts the resolved path is the committed `engineering_gui/serve.mjs`, imports
the config and checks the command, `cwd`, URL and reuse flag, then starts the
configured server on a free loopback port and probes it.

**Preflight assertions.** `index.html`, `src/main.js` and `assets/tokens.css`
return 200; a missing path returns 404; a second server started on a port
already occupied by another process exits non-zero instead of silently sharing
the port. The preflight launches no browser and does not depend on browser
availability.

**Residual.** The preflight proves the server and static assets; it does not
prove browser rendering. Real-browser execution remains `NOT_RUN` (see
`08_REMAINING_BLOCKERS.md`).

## F02 — browser test expectations

**Symptom.** The JSON/CSV export test asserted `MATCHING_FIXTURE_OUTCOME`
without selecting a journey or a matching crop. The default state for
`open_field:plant_selected_crop` is an empty crop selection, which correctly
produces `REQUIRED_INPUT_MISSING` with a null `matchingOutcome`. The assertion
described an expectation the application could not satisfy.

**Correction.** The export test now selects
`[data-journey="open_field:plant_selected_crop"]` and
`[aria-label="Crop for this scenario view"] = tomato` before exporting. Two
additional browser cases were added:

* initial state — no journey or crop selected — asserts
  `fixture.matchStatus === "REQUIRED_INPUT_MISSING"`,
  `fixture.matchingOutcome === null` and an empty `fixture.localEdits`;
* unmatched crop — `cucumber` selected for the same journey — asserts
  `NO_CORRESPONDING_FIXTURE_RESULT`, a null `matchingOutcome` and the unchanged
  baseline crop (`tomato`).

No application default was altered to make an assertion pass. Locators were
re-inspected against the rendered DOM: channel selection uses
`button[data-channel="…"]` (the per-channel override inputs also carry
`data-channel`), the channel count uses `button.channel-select` (15), and the
alert scenario key is the camel-case `partialFailure`, not `"partial failure"`.

## F03 — DOM reproducibility

**Symptom.** `interaction.test.mjs` imported `../src/main.js` without a
cache-busting query in two tests while swapping `globalThis.document`. ES
module caching keyed on the resolved URL meant the second test could reuse the
module instance bound to the first JSDOM document, producing a stale or empty
render.

**Correction.** Each test imports a distinct module URL (`?dom=filter`,
`?dom=journeys`), forcing a fresh application bootstrap against its own
document. The journey test renders the page from the URL passed to `JSDOM`
(the hash assignment alone does not trigger a re-render in that harness) and
clicks a crop-constrained journey before asserting the mismatch. The channel
assertion scopes to `button.channel-select` because per-channel override inputs
also carry `data-channel`.

**Tooling.** A separate development-only package (`engineering_gui/tests/package.json`)
pins `jsdom` at exactly `24.1.3`; `npm ci` installs from
`tests/package-lock.json` (63 packages). `jsdom` is never imported by the
application runtime, is never a dependency of `engineering_gui/package.json`,
and `tests/node_modules` is not committed. A standalone extraction without
that package still runs the application suite: 126 registered, 123 passed and
3 explicit skips, with no no-op pass replacements.

**Result.** `cd engineering_gui/tests && npm ci && npm test` executes the full
suite: 126 registered, 126 passed, 0 failed, 0 skipped.

## F04 — reset contract

**Symptom.** `resetScenarios()` cleared overrides, draft, sensor scenario,
variant selectors and filters, but left `selectedJourney` and `selectedChannel`
untouched, so a reset could leave a journey card and a sensor channel visually
selected.

**Correction.** Both variables are now set to `null` immediately after the
overrides are cleared, using the same documented default-state contract as
initialisation. The browser reset test selects a non-default channel
(`temperature`) and the crop-constrained journey, asserts both remain selected
after Cancel (alongside the preserved search value), then asserts both return
to `aria-pressed="false"` after Confirm. Locale and theme toggles are not
touched by the reset path.

**Residual.** The reset test is discovered but was not executed in this
environment; see `08_REMAINING_BLOCKERS.md`.

## F05 — export consistency

**Correction.** The journey block of the default export now contains only
`journeyId`, `selectedJourney`, `cropId`, `editableInputs` and
`freeTextNoteExcluded: true`; the free-text note is not serialised in JSON or
CSV. `viewState.js` projects the selected irrigation lifecycle, both window
outcomes, camera stage state and the alert scenario into explicit records, and
`fixture.localEdits` lists only the locally edited sensor channels. Fixture
outcomes carry `evaluated: false` and a basis string stating that the fixture is
a baseline and that local edits are not a scientific evaluation.

**Coverage.** `tests/export.test.mjs` exercises real fixture identifiers and
serialised bytes: missing crop, explicit match, unmatched crop, edited sensor,
non-default irrigation (`expired`, `deliveredMl: null`), an A/B partial failure
(two independent window records, one `fault` and one `nominal`), a non-default
camera stage (`BUFFER_RECEIVED`, `non-image-buffer`), a selected alert variant
with two reboot events and an `unknown_offline` lifecycle, private-marker
exclusion, null/zero/false values, JSON/CSV consistency and formula-injection
protection.

## F06 — contract reconciliation

**Correction.** All six `JOURNEY_CONTRACTS` backend entries now describe
`canonicalInputs`, `allowlistedReads` and a source note citing
`READ_ONLY_ADAPTER_ALLOWLIST.json` v3. None of the six journeys pins a
journey-specific execution schema; the allowlist covers only read-only GET data
routes (`/api/v1/profiles/crops`, `/api/v1/sensors/registry`) where the shell
actually reads them. Fixture constraints (for example a required crop id) are
documented as fixture-view constraints, not fabricated backend parameters. The
journey page renders the same fields.

**Alert accounting.** `summariseAlertRecords()` now reports records, distinct
ids, distinct lifecycle states, lifecycle transitions, repeated
`id+lifecycle` records and per-lifecycle counts. The alerts page labels the
section "lifecycle transitions are not duplicates" and no longer reports
`records − distinct ids` as duplicates, which previously counted genuine
`pending → acknowledged → resolved` transitions as duplicates.

## F07 — delivery location and status

**Correction.** The authoritative guide is
`docs/M3/parallel/P3-engineering-gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md`.
`engineering_gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md` remains as a
portable copy for the standalone package; `engineering_gui/tests/checkGuideParity.mjs`
compares bytes and fails on any difference, and `packageIntegrity.test.mjs`
exercises that check. `STATUS.json` no longer claims a P3-03 review boundary or
that P3-04 was unauthorized; `checkpoint` is
`P3-04-R1_FINITE_CLOSEOUT_CORRECTIONS`, `production_ready` is `false`, and the
next action is independent P3 closeout review plus any genuinely remaining
browser qualification. `STATUS.md`, `P3_04_DELIVERY_REPORT.md`,
`P3_04_FINAL_MATRICES.md`, `P3_LANE_CLOSEOUT_CANDIDATE.md` and the
verification report were updated to match the executed results.
