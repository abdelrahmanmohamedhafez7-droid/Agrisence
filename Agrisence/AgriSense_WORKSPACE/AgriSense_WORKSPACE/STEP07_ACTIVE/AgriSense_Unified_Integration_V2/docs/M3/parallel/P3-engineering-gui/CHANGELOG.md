# P3-01 Changelog

Chronological record of changes inside `docs/M3/parallel/P3-engineering-gui/`.
Entries are grouped by authoring phase; each phase lists the artefacts it
produced and the reason.

## Phase 0 — Entry verification (no files written)

Before any artefact was authored, the checkpoint re-verified the live repository
state: remote URL, branch, HEAD, tree, parent, worktree cleanliness, shallowness,
and the remote head inventory. The checkout was shallow at entry; one
non-destructive `git fetch --deepen=1 origin` was required to resolve `HEAD^`.
No history was rewritten.

Outcome: entry gate PASS. See `evidence/P3-01/01_ENTRY_IDENTITY.md`.

## Phase 1 — Evidence scaffolding

Created `evidence/P3-01/` and the seven evidence documents:

1. `01_ENTRY_IDENTITY.md` — identity, ancestry, dependency objects, hygiene.
2. `02_REMOTE_INVENTORY.md` — 29-head inventory at entry, classification, post-publication readback placeholder.
3. `03_SOURCE_VERIFICATION.md` — route inventory, source hashes, per-source verification.
4. `04_TOOLCHAIN.md` — measured runtime and tooling facts.
5. `05_FOCUSED_VALIDATION.md` — exact commands, exit codes, observed output.
6. `06_SCOPE_VERIFICATION.md` — proof of exclusive path scope.
7. `07_KNOWN_LIMITATIONS.md` — limitations, blockers, inconsistencies.

## Phase 2 — Contract data

* `FEATURE_CONTRACT_MATRIX.json` — 99 feature records across nine functional
  areas. Generated deterministically from a single source table and then
  validated: JSON parses; all 25 fields present on every record; all status
  values within the six-value vocabulary; feature IDs unique; every journey
  reference resolves; all six journeys and all 15 channels represented.
* `SCENARIO_TEST_MATRIX.md` — 36 planned scenarios (S01–S36). None was executed.

## Phase 3 — Assessment and proposal

* `A4_PROTOTYPE_REUSE_ASSESSMENT.md` — selective reuse decisions for twelve
  prototype elements.
* `P3_ARCHITECTURE_PROPOSAL.md` — design proposal with six open questions.
* `READ_ONLY_ADAPTER_ALLOWLIST.json` — proposed allowlist; introduces no endpoint.

## Phase 4 — Provenance and status

* `SOURCE_PROVENANCE.json` — 40 source records with blob identifiers, SHA-256 and
  byte counts, plus eight A4 prototype file records.
* `STATUS.md` and `STATUS.json` — human-readable and machine-readable status.
* `P3_01_DISCOVERY_REPORT.md` — narrative discovery report.

## Phase 5 — Recovery and handoff

* `RECOVERY.md` — recovery procedures.
* `HANDOFF_MANIFEST.json` — byte-level inventory of the immutable artefacts.

## Phase 6 — Publication

* One commit on `arena/596f9a6f-agrisence`, published to
  `refs/heads/parallel/p3-engineering-gui` by fast-forward.
* No merge commit, no force-push, no tag, no PR.

## Post-publication

The content commit `260abc8f…` was published by a fast-forward push to
`refs/heads/parallel/p3-engineering-gui`. A post-publication `git ls-remote`
readback confirmed 29 heads with only the target ref changed; `main` and the
General Central branch were unchanged.

A metadata-only follow-up commit then recorded that readback in `STATUS.md`
§8 and `evidence/P3-01/02_REMOTE_INVENTORY.md` §3. It changed no evidence,
classification, or contract. The previously published commit is never
rewritten; corrections are always new commits.

A later inventory returned 30 heads: one ref
(`parallel/p2-flutter-handoff`) appeared, pointing at the entry commit and
not created by anything in this checkpoint. It is recorded in
`STATUS.md` §8.1 and `02_REMOTE_INVENTORY.md` §3 rather than omitted, because an
unexplained head-count change would otherwise look like an anomaly in this
lane's history.

## Revision R1 — P3-01-R1 targeted corrections

Independent review conditionally accepted the published discovery package and
required five targeted corrections. This revision applies them without
repeating discovery or re-running the A4 campaign.

- **R1-C01** — read-only semantics tightened: only allowlisted, source-reviewed
  `GET` operations are eligible; all non-`GET` operations, including advisory
  evaluation and synthetic ingestion, are excluded. The proposal, allowlist
  and scenario matrix were reconciled.
- **R1-C02** — `read_only_backend_eligible` added to every feature record;
  `read_only_safe` re-reviewed and corrected for `/api/v1/models/crops` and the
  three `/api/v1/pump-simulation/*` reads, which reconcile or lazily initialise
  state inside a `GET`.
- **R1-C03** — authorization and isolation boundaries documented; owner-data and
  production connectivity excluded; loopback test backend only; `AGRISENSE_DB_PATH`
  guard documented.
- **R1-C04** — coordination fields added to `STATUS.json`; identity statements
  aligned across STATUS.md, STATUS.json, RECOVERY.md and this changelog.
- **R1-C05** — documented unit and provenance ambiguities preserved; no invented
  conversions; timeline claims bounded.

Added `evidence/P3-01-R1/` (correction record, validation results, validator
source) and extended `SCENARIO_TEST_MATRIX.md` with S37–S39.

## Revision R1 publication readback

The correction revision was published as
`4d8bfc850f33ca751b5b6f274c862b324ee854a6` (tree
`998004e2476e413b19981471c6ff3ed6be37ab28`), parented on
`2be24d273bd4b9d7448af9357d1fd4e32e80ca46`. The push was a normal
fast-forward; no commit was amended, rebased or force-pushed, and no tag was
created. The published tree was compared with the local tree and is identical.
All 21 manifest entries were re-hashed from the published blobs with no
mismatch. `evidence/P3-01-R1/VALIDATION_RESULTS.json` records 31/31 structural
checks passing with exit code 0.

## P3-02 — UX and executable architecture foundation

Implemented the standalone engineering shell under `engineering_gui/` and the
P3-02 documentation set.

- **Shell** — nine navigable pages (Overview, Sensor Studio, Six-Journey Scenario
  Builder, AI/Rules/Component Diagnostics, Irrigation, Ventilation A & B, Camera,
  Alerts & Event Timeline, Diagnostics & Settings) rendered by native ES modules
  from semantic HTML, with no framework and zero runtime dependencies.
- **Profiles** — `MOCK` is the default and is the only enabled source; it
  assembles deterministic fixtures in process and never calls the network.
  `READ_ONLY_BACKEND` is declared but disabled; the selector cannot enable it and
  the shell shows an explicit unavailable state instead.
- **Profile isolation** — generation-based invalidation cancels in-flight work,
  clears source-specific data and rejects late responses from a previous
  generation (`STALE_RESPONSE`).
- **Read-only adapter** — symbolic endpoint keys for eighteen proposed GET
  templates, per-endpoint identifier validation and encoding, loopback-only
  origins without credentials, redirect refusal, query-key allowlisting and
  response sanitisation. No request was issued; the templates remain proposed.
- **Data model** — fifteen channels with raw value, unit, provenance, quality,
  timestamp, freshness and synthetic marker kept separate; six journeys with
  `actuation: none`.
- **Safety-sensitive views** — irrigation lifecycle with three-way water
  accounting; independent ventilation windows with no aggregate success; camera
  pipeline that never renders a non-image buffer as an image and never
  fabricates a diagnosis; alerts separating intent, feedback, acknowledgement,
  resolution and duplicates; timeline explicitly labelled as operation records.
- **Presentation** — semantic tokens for surfaces, text, borders, focus and the
  six status families; status conveyed by text and icon rather than colour alone;
  light and dark themes; EN/AR switching with `lang`/`dir` and logical-property
  layout; responsive breakpoints; `prefers-reduced-motion` and
  `prefers-contrast` handling; no external fonts.
- **Simulator persistence correction** — `P3_ARCHITECTURE_PROPOSAL.md`,
  `P3_02_ARCHITECTURE_DECISIONS.md` and the fixture contracts now state that the
  backend `PumpSimulation` and `VentSimulation` services are SQLite-backed
  (`BEGIN IMMEDIATE`, store injection) and are not executed by the browser shell.
- **Verification** — 55 dependency-free unit and static tests (`npm test`),
  plus a separate jsdom render smoke test covering all nine pages. No browser
  engine was available; no browser acceptance is claimed.

## P3-03A — Hardening and foundational interaction fixes

- **Static server** — loopback-by-default binding (`HOST` defaults to
  `127.0.0.1`; non-loopback refused unless `ALLOW_NON_LOOPBACK=1`); raw request
  target validated before URL parsing; dotfiles and hidden path components,
  raw/encoded/double-encoded traversal, encoded separators, malformed percent
  encoding, control characters and null bytes refused with 4xx; explicit asset
  allowlist (`index.html`, `assets/`, `src/`); symlink containment retained.
  `tests/httpServer.test.mjs` adds 10 HTTP-level positive and negative controls,
  including an existing hidden marker file and a symlink escape.
- **Interaction** — focus and caret preservation across Sensor Studio
  re-renders; accessible channel selection with `aria-pressed` and a selected
  record table; missing-value rendering now uses explicit `null`/`undefined`
  checks so `0` and `false` stay visible.
- **States and controls** — disabled-profile attempts produce an explicit
  unavailable state with a one-click return to `MOCK`; locale and theme toggles
  synchronize `aria-pressed`; static chrome and navigation labels translate.
- **Adapter** — own-property endpoint lookup, isolation-gated enablement,
  per-endpoint response projections, and rejection of unknown parameters.
- **Evidence** — `evidence/P3-03A/` records the defect reproduction, HTTP
  controls, interaction evidence, adapter results and remaining limitations.

## P3-03B — Core engineering workflows

- **Sensor Studio** — 15 session-local synthetic controls with finite-number,
  whole-count and boolean validation, explicit clear-to-missing, `local edit`
  markers and a reset control; deterministic per-channel series rendered with
  hatched gaps.
- **Six-Journey Scenario Builder** — editable crop selection and note; required
  input warning; `NO_CORRESPONDING_FIXTURE_RESULT` when the selection no longer
  matches the fixture.
- **Overview** — selected journey, fixture identity, `actuation: none` and the
  scenario's operation records.
- **Diagnostics** — R1–R5 rule families reported as not performed; configured
  versus loaded distinction; "loaded in this shell" column.
- **Tests** — `tests/workflowPages.test.mjs` (7 assertions); suite now 84.

## P3-03AB-R1 — Independent-review corrections

- **Adapter** — `enabled` now requires both explicit authorization and a
  strict isolation record; single-prerequisite configurations stay disabled.
- **Adapter** — six endpoints carry pinned response contracts; payloads are
  validated before projection; unpinned endpoints return `UNPINNED_CONTRACT`
  without issuing a request; generic key-name sanitisation removed.
- **Adapter** — body consumption remains inside the cancellation/timeout
  window; invalid JSON and schema violations are `INVALID_RESPONSE`.
- **Profile** — own-property membership and a closed enumeration for
  constructor, selection and description; the disabled backend profile cannot
  be initialised.
- **Server** — `ALLOW_NON_LOOPBACK` removed; loopback-only binding; symlink
  aliases to hidden, private or non-servable targets are refused.
- **Sensor Studio** — six selectable reading scenarios; zero and false
  preserved; absence rendered as a gap.
- **Six-Journey Builder** — per-journey contract and component applicability.
- **Tests** — `readOnlyAdapter` 17 assertions, `profile` 11, `httpServer` 10;
  suite now 97.

## P3-03C — Operational diagnostics and export

- **Irrigation** — seven lifecycle variants; separate reserved/delivered/
  uncertain accounting; duplicate acknowledgement and stop-correlation
  records.
- **Ventilation A & B** — eight independent pairs; per-window position
  statements; no aggregate success.
- **Camera** — four scenarios; stage separation; non-image buffers labelled
  and never decoded; no fabricated diagnosis.
- **Alerts & timeline** — five bundles (reconnection, reboot, partial failure,
  unknown delivery); source, severity and lifecycle filters.
- **Settings** — compatibility/adapter availability, version provenance,
  session-local reset and clipboard error copy.
- **Export** — `src/export.js` with JSON/CSV serialization, RFC-4180 quoting,
  formula-injection protection and explicit synthetic markers.
- **Tests** — `tests/operational.test.mjs` (7) and `tests/export.test.mjs` (7);
  suite now 110.

## P3-03D — Complete verification

- Nine-page render audit recorded in `evidence/P3-03D/01_NINE_PAGE_AUDIT.md`.
- Executable Playwright qualification suite delivered under `tests/browser/`
  with pinned `@playwright/test` 1.49.1 and lockfile; not executed.
- `P3_03_IMPLEMENTATION_REPORT.md` and `P3_03_VERIFICATION_REPORT.md` completed.
- Browser qualification remains NOT_RUN; no rendering or accessibility claim is
  made.

## P3-03D-R1 — Qualification and delivery consistency corrections

- **Browser suite** — removed shell-text contamination from `qualification.spec.mjs`; replaced the undefined `...use` spread in `playwright.config.mjs` with a scoped `baseUse`; unified `QUALIFICATION_PORT` across config, server env and spec; registered 50 tests across desktop and mobile projects. Static gates (`npm ci`, `node --check`, config load, `playwright test --list`) passed; browser execution remains NOT_RUN.
- **DOM tests** — replaced `assert.ok(true)` fallbacks with explicit skips; conditional crop-mismatch assertion made unconditional; ventilation test now asserts the combined-success value and fault count.
- **View state** — added `src/viewState.js` (`agrisense.view-state/v1`); `src/export.js` now serializes that snapshot with explicit projections, RFC-4180 quoting and extended formula protection.
- **Alerts** — timeline is scenario-bound; All filters and unavailable-field labels added.
- **Journeys** — contracts now separate view inputs, MOCK-editable fields, pinned backend requirements and unavailable capabilities.
- **Version** — `package.json` and `SHELL_VERSION` unified on `0.1.0`, enforced by `tests/version.test.mjs`.

## P3-04 — User and integration delivery package

- **Guide** — added `engineering_gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md` with 27 numbered topics covering purpose, non-claims, architecture, clean checkout, launch, HTTP contract, routing, all nine pages, profiles, fixtures, reset, export, localization, theme, accessibility, security, read-only integration, testing and troubleshooting, plus an Egyptian Arabic quick-start.
- **README** — aligned the quick-start with the guide and retained the Egyptian Arabic section.
- **Portability** — verified a standalone extraction of `engineering_gui/`; bundled contract copies keep documentation-contract tests executable without the delivery-root docs tree.
- **Matrices** — added `P3_04_FINAL_MATRICES.md` with cumulative capability-record accounting (148 entries, no `IMPLEMENTED_VERIFIED` upgrade), journey/scenario counts and separate Node/browser test accounting.
- **Evidence** — added `evidence/P3-04/` records for package inventory, clean checkout, test accounting, browser boundary and delivery scope.
- **Disposition** — retained `P3_BLOCKED_WITH_ACTUAL_EVIDENCE` / `FUNCTIONAL_MOCK_DELIVERY_READY_BROWSER_QUALIFICATION_PENDING`; no lane or project acceptance claimed.

## P3-04-R1 — Finite closeout corrections

- **F01 Browser server** — `playwright.config.mjs` now resolves
  `engineering_gui/serve.mjs`, pins `cwd` to the application root and sets
  `reuseExistingServer: false`. `tests/browser/preflight.mjs` (run via
  `npm run preflight`) proves server identity, loopback startup, 200 responses
  for required assets, 404 for a missing asset and rejection of an occupied port
  without launching a browser.
- **F02 Browser expectations** — the export test selects a matching journey and
  crop before expecting `MATCHING_FIXTURE_OUTCOME`; separate cases assert
  `REQUIRED_INPUT_MISSING` with a null outcome and
  `NO_CORRESPONDING_FIXTURE_RESULT` for an unmatched crop. Locators were
  re-inspected against the rendered DOM.
- **F03 DOM reproducibility** — per-test module URLs (`?dom=filter`,
  `?dom=journeys`) isolate application bootstraps; a pinned development-only
  jsdom 24.1.3 tooling package and lockfile were added under `tests/`. The
  application package remains dependency-free and `tests/node_modules` is not
  committed.
- **F04 Reset contract** — `resetScenarios()` now clears `selectedJourney` and
  `selectedChannel`; the browser reset test covers non-default selections,
  Cancel preservation and Confirm clearing.
- **F05 Export consistency** — free-text notes are excluded from the default
  export; irrigation, window, camera and alert projections are explicit;
  fixture outcomes are marked `evaluated: false`; local sensor edits are
  recorded separately.
- **F06 Contract reconciliation** — journey backend metadata cites
  `READ_ONLY_ADAPTER_ALLOWLIST.json` v3 instead of fixture scenario ids;
  `canonicalInputs` and `allowlistedReads` are rendered on the journeys page.
  Alert accounting separates lifecycle transitions from repeated records.
- **F07 Delivery location** — the authoritative guide moved to
  `docs/M3/parallel/P3-engineering-gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md`;
  the portable copy is byte-checked by `tests/checkGuideParity.mjs`.
- **Status** — `STATUS.json` no longer cites a P3-03 review boundary or an
  unauthorized P3-04; `checkpoint` is `P3-04-R1_FINITE_CLOSEOUT_CORRECTIONS`
  and `production_ready` is `false`.
- **Evidence** — added `evidence/P3-04-R1/` with findings, source evidence,
  command results, preflight, DOM isolation, reset/export behaviour, delivery
  path verification and remaining blockers.


## P3-04-R2 — Canonical contract and export completeness

- **Canonical contract** — re-read `WorkflowRequest` at `ad0ee98d`; documented
  all 25 fields with type, schema status, default, constraints and journey
  applicability in `CANONICAL_JOURNEY_CONTRACT.json`, mirrored in
  `engineering_gui/src/domain/` and verified byte-identical. The six journey
  sequences come from `config/workflow_graph.json`; the read-only allowlist is
  no longer cited as the request schema.
- **Export completeness** — sensor projection now carries every reading present
  in the selected scenario (including baseline/effective distinction for local
  overrides); irrigation carries lifecycle history, stop correlation and
  duplicate acknowledgements; camera carries an eight-stage history; alerts
  carry the selected variant, complete record set and active filters.
- **Tests** — added `tests/canonicalContract.test.mjs` (8) and nine export
  completeness tests; population now 144 registered nodes (144 pass with
  jsdom 24.1.3; 140 pass with 4 explicit skips without it).
- **Browser** — preflight passes and discovery registers 54 cases; real-browser
  execution remains NOT_RUN because no browser binary or Playwright browser
  cache exists and the previously blocked download was not repeated.


## Independent P3 review — R2-R1 manifest reconciliation

Reviewed source: `fcca3f7c89abb173cee38f6bc88ebc4c55a9d249` (35 linear commits from immutable base; 199 added paths, no out-of-scope paths). The independently applied cumulative patch had matching path/blob fingerprint `8eb878b9`. Independent Node 22.16.0 run: 155 registered, 150 passed, 5 skipped, zero failed. Arena reports 155/155 with jsdom and 56 browser cases discovered, zero executed. The original manifest incorrectly listed `engineering_gui/tests/browser/playwright-report/index.html`, an untracked generated report absent from the published tree. This correction removes only that stale entry, reconciles coordination status and prevents generated reports from entering future manifest walks. No application runtime files are changed. Browser qualification and final MOCK acceptance remain pending; READ_ONLY_BACKEND disabled. All integration/production/physical/merge permissions remain false.

## Independent P3 review — R2-R2 actual browser failure closure

The owner-side browser campaign against `33bc78c810a7c854773181706f887ff4b76d58b6`
executed 56 cases and measured 48 passes and 8 failures in four distinct groups
(two cases each on desktop and mobile). The failures were an overly broad Sensor
Studio table locator, root-hash navigation leaving Overview hidden, and two
invalid Playwright selector compositions.

The correction scopes Sensor Studio reading assertions to a stable
`data-role="sensor-readings"` table, isolates the editor table, fixes channel
label and focus-key derivation, normalizes rendered quality labels, and uses
the exporter's formula-protection helper for CSV comparison. The router now
resolves an empty or root hash to Overview while leaving unrelated fragments
undisturbed. Reset and alert-filter tests use scoped role locators and retain
their full behavior assertions.

Local Arena still has no browser binary or Playwright browser cache, so local
browser execution remains NOT_RUN; no blocked download was repeated. The
corrected candidate is published for owner-side requalification, not declared
browser-qualified.


## Independent P3 prequalification review — R2-R2

Reviewed `e154f485c483093ca7c47d4b60fe505bf0c9bdc4` (tree `9c560c3152dc37f1709d45b3a2618fcae6893f81`): 39 linear commits from immutable base, 209 files, zero out-of-scope paths; cumulative patch inventory fingerprint `9a5b3d58`; all 208 manifest entries match; guide copies match. Node 22.16.0 independent run: 159 registered, 154 passed, five explicit jsdom skips, zero failed. Four remaining Playwright `filter({has: string})` calls were replaced with actual `page.locator()` objects; a finite negative numeric CSV value is now emitted without a formula-protection prefix, while the equivalent string remains protected. The existing negative-numeric test now checks serialized CSV bytes. Syntax checks and the independent dependency-free suite passed again (154 pass, five skips). Guide test accounting and prior browser execution wording corrected. No actual corrected browser run was performed here. The prior owner first-pass 48/56 failure evidence is preserved; full locked DOM/browser requalification is mandatory. Backend disabled; no integration, production, physical or merge acceptance.


## Independent P3 R2-R3 — measured mobile layout closure

Prior exact candidate `5b5d983417eeb2f2025eb227ea2c76e372f2a70d` (tree `242338174e371741c0d7aca4eb7df9a5ae3053c5`): verified owner archive SHA-256 `265d3ea1932b5178db0302fda9c5c9e68a05744ad8e9104c2f50aaae57197d08`; Node/DOM 159/159, browser 55/56 (desktop 28/28, mobile 27/28), no skips, retries or flaky cases. Mobile `download.spec.mjs` timed out at line 127 after filling soil_moisture=42.5: valid Apply local value target, repeated pointer interception by table cells and sticky header. Screenshot shows clipping. The new mobile CSS changes header flow and limits sensor grid/editor width; the browser assertion requires document/editor horizontal fit, then uses a normal bounded click (no force, no increased timeout). Local review of the corrected three files: SHA-pinned original files; CSS parsing and Node syntax check passed; dependency-free Node 159 registered / 154 pass / 5 explicit DOM skips / 0 failures. Full DOM and browser run against the correction remains pending; previous success is not transferred automatically. All original test names and counts retained. No live backend, device, production or merge authorization.


## Final independent MOCK acceptance — 2026-12-12

Exact tested subject `027b690b70b0b466871a37ddebd801d43604d66d`: 159/159 Node/DOM; 56/56 actual Chromium first-attempt passes. Owner archive SHA-256 `d461d9f028754c4c8938d5d3b73dbc067fbfeca660500677cef588bf042b8fe8`. Independent review and bounded acceptance recorded in `P3_FINAL_MOCK_ACCEPTANCE.md` and `evidence/P3-04-FINAL/OWNER_QUALIFICATION_REVIEW.json`. No executable changes; separate integration and merge remain unauthorized.
