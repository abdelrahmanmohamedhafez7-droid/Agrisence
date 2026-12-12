# P3 Engineering GUI — Current Independent Acceptance

**Checkpoint:** `P3-04_FINAL_INDEPENDENT_MOCK_ACCEPTANCE`
**Disposition:** `P3_MOCK_QUALIFICATION_ACCEPTED`
**Qualified subject:** `027b690b70b0b466871a37ddebd801d43604d66d`

159/159 Node/DOM and 56/56 actual Chromium cases passed on first attempt. No remaining mandatory bounded MOCK blocker. See [`P3_FINAL_MOCK_ACCEPTANCE.md`](P3_FINAL_MOCK_ACCEPTANCE.md) and [`evidence/P3-04-FINAL/OWNER_QUALIFICATION_REVIEW.json`](evidence/P3-04-FINAL/OWNER_QUALIFICATION_REVIEW.json). `MOCK_LANE_ACCEPTED=true`; `FULL_BACKEND_INTEGRATION_ACCEPTED=false`; no project, production, physical or merge approval. READ_ONLY_BACKEND stays disabled. The material below is preserved as historical checkpoint evidence; earlier NOT_RUN, failure and pending statements are superseded for this qualified subject.

---

# P3 Engineering GUI — Status

**Checkpoint:** `P3-04-R2-R2_REAL_BROWSER_FAILURE_CLOSURE`
**Entry head:** `33bc78c810a7c854773181706f887ff4b76d58b6`
**Entry tree:** `ab4c9f5c86cbfce95dae132e93fb9c88b25d69d2`
**Disposition:** `P3_BLOCKED_WITH_ACTUAL_EVIDENCE` / `CORRECTED_CANDIDATE_PUBLISHED_PENDING_REAL_BROWSER_REQUALIFICATION`

This document describes the P3 engineering GUI checkpoint as published. It
is not an acceptance, not a production-readiness statement and not a claim of
guaranteed browser qualification or scientific verification.

## 1. What this checkpoint is

A standalone, fixture-driven engineering shell under `engineering_gui/`, plus a
documentation set that specifies its information architecture, design tokens,
page contracts, state and source behaviour, and fixture contract.

The shell exists to let a reviewer inspect the intended structure without
running a production system. It is not a second backend: it holds no database,
executes no rule engine, performs no model inference and exposes no actuator.

The canonical backend remains the only authority for real records. Nothing in
this checkpoint writes to it.

## 2. Delivered

### 2.1 Implementation (`engineering_gui/`)

| Path | Purpose |
|---|---|
| `index.html` | Semantic shell: banner header, labelled navigation, nine page containers, footer, skip link. |
| `src/main.js` | Bootstrap, profile/locale/theme wiring, route rendering. |
| `src/router.js` | Hash router over the nine pages. |
| `src/locale.js` | EN/AR message dictionary and direction switching. |
| `src/theme.js` | Light/dark token switching. |
| `src/api/profile.js` | Source-profile control with generation-based invalidation. |
| `src/api/mockAdapter.js` | Deterministic fixture bundle; no network path. |
| `src/api/readOnlyAdapter.js` | Symbolic-key GET adapter; disabled unless a loopback origin is configured. |
| `src/api/errors.js` | Typed source errors. |
| `src/domain/` | Channels, journeys, closed state vocabularies, forbidden-conversion guard. |
| `src/state/` | Source state machine and operation-record timeline ordering. |
| `src/components/status.js` | Accessible DOM builders for badges, state cards, tables, sparklines. |
| `src/pages/` | Nine page renderers. |
| `src/fixtures/` | Deterministic fixtures for channels, journeys and safety-sensitive domains. |
| `assets/` | Semantic tokens, layout, shared components and page compositions. |
| `tests/` | Dependency-free unit and static tests. |
| `serve.mjs` | Dependency-free static server (loopback-capable, traversal-safe). |
| `package.json` | Zero runtime dependencies; `npm test` and `npm start` scripts. |
| `config.example.json` | Example configuration shape; no credentials. |
| `README.md` | Setup, launch command and Egyptian Arabic quick-start. |

### 2.2 Documentation (`docs/M3/parallel/P3-engineering-gui/`)

`P3_02_UX_ARCHITECTURE_SPECIFICATION.md`, `P3_02_ARCHITECTURE_DECISIONS.md`,
`UI_DESIGN_TOKENS.md`, `UI_PAGE_CONTRACTS.json`,
`UI_STATE_AND_SOURCE_CONTRACT.md`, `SCENARIO_FIXTURE_CONTRACT.json`,
plus extended `FEATURE_CONTRACT_MATRIX.json`, `SCENARIO_TEST_MATRIX.md`,
`READ_ONLY_ADAPTER_ALLOWLIST.json` and `P3_ARCHITECTURE_PROPOSAL.md`.

`evidence/P3-02/` records the toolchain, build and test results, the browser
blocker, the simulator-persistence correction evidence and the validator
improvements.

## 3. Capability accounting

The P3-01 matrix remains intact: **99 records**, nine functional areas, six
journeys and fifteen channels. No P3-01 status was upgraded.

Fifteen P3-02 records are appended in a separate `p3_02_records` array:

| Status | Count | Meaning |
|---|---|---|
| `SIMULATION_ONLY` | 11 | Fixture-driven views that render synthetic data only. |
| `IMPLEMENTED_NOT_VERIFIED` | 4 | Implemented and covered by unit or static tests; not verified in a browser. |
| `IMPLEMENTED_VERIFIED` | 0 | No capability is claimed as verified. |

The P3-02 records cover journey selection, timeline labelling, diagnostics,
irrigation lifecycle and water accounting, window independence, camera stages
and buffer handling, alert lifecycle, profile switching, locale, theme and the
static server.

## 4. Safety posture

* **No actuation.** No pump, valve, vent or camera control exists. Irrigation and
  ventilation pages render records; they expose no control surface.
* **No invented values.** Missing readings render as an em dash; delivered water
  is never inferred from an acknowledgement; a tank percentage is never derived
  from two floats.
* **No fabricated science.** No rule, model or conversion is reimplemented in
  JavaScript. The four conversions the F04 node refuses are refused in code.
* **No fabricated diagnosis.** A non-image buffer is never rendered as an image,
  and a diagnosis is never produced from a buffer, an upload or a receipt.
* **No combined success.** Windows A and B keep separate identities and outcomes;
  a fault in one is never averaged into a pair-level success.
* **No silent fallback.** A read-only failure is an explicit error; the shell
  never substitutes fixtures for backend data.

## 5. Simulator persistence correction

The pinned backend simulation services are **SQLite-backed**, not in-memory-only:

* `services/pump_simulation.py` — `PumpSimulation` (line 540) accepts a store
  (line 547); reconciliation and persistence use `BEGIN IMMEDIATE`.
* `services/vent_simulation.py` — explicit SQLite lifecycle documentation;
  `VentSimulation` (line 336) accepts a store (line 344) and performs multiple
  `BEGIN IMMEDIATE` transactions.

Three concepts are kept separate:

| Concept | Execution | Persistence | Status here |
|---|---|---|---|
| Browser MOCK profile | In-process fixture assembly | None; session-local view state | Implemented |
| Isolated backend simulator | May reuse the real services | Dedicated isolated SQLite store | Not implemented; future, separately authorized |
| `READ_ONLY_BACKEND` | Strict allowlisted GETs | Read-only by definition | Declared, disabled |

The browser shell does not import, reimplement or execute those services, and no
statement in this checkpoint asserts that they ran. A fixture replay is not a
simulation result.

## 6. Read-only profile

`READ_ONLY_BACKEND` is declared but disabled. The adapter implements the strict
contract: symbolic endpoint keys instead of URLs, per-endpoint identifier
validation and encoding, loopback-only origins without credentials, redirect
refusal, query-key allowlisting and response sanitisation. The eighteen proposed
GET templates remain **proposed, not runtime-verified**; the nineteen eligible
feature records refer to a smaller set of distinct templates.

## 7. Explicit non-claims

* No browser acceptance: no browser engine was available, so no visual,
  interaction, responsive-layout or assistive-technology result is claimed.
  The disposition is deliberately `P3_02_PARTIAL_CHECKPOINT_PUBLISHED_WITH_ACTUAL_BLOCKER`.
* No backend verification: no FastAPI/pydantic runtime was available, so no
  backend import or request was exercised.
* No scientific claim: fixtures are invented values; nothing here is a
  measurement, a diagnosis or an agronomic recommendation.
* No modularity or gate claim: MOD-01…MOD-12, G05 and G06 remain unclaimed.
* No production readiness and no physical commissioning.

## 8. Review status

`lane_accepted`, `project_accepted`, `production_ready` and
`physical_commissioning_performed` are all **false**.

`general_central_review_required` is **false**: this checkpoint was reviewed by
independent P3 Central, not by General Central, and no General Central escalation
condition was identified. `independent_p3_review_required` is **true**.

## 9. History of the preceding checkpoint

P3-01 (discovery and capability matrix) was published at `2be24d27…` and
corrected by revision R1 at `4d8bfc85…`, followed by readback and gate-record
commits. Those artefacts remain in the delivery root and are unchanged by this
checkpoint except where this checkpoint explicitly extends them (the feature
matrix gained an additive `p3_02_records` array; the scenario matrix gained
S40–S59; the architecture proposal was corrected for simulator persistence;
the allowlist advanced to v3).

The R1 correction record, its validator and its results remain under
`evidence/P3-01-R1/` and are preserved as history.

## 10. Publication

P3-02 was published by a normal fast-forward to
`refs/heads/parallel/p3-engineering-gui`: `0b8f9c17…` → `db44d24c…`, one commit
from the entry commit and eight from the immutable base. The published tree is
`270b0bfb…`; its immediate parent is the P3-01/R1 tip.

The authenticated readback — remote head, fetched tree, parent, ancestry, path
scope, 79 manifest entries re-hashed from published blobs (0 size mismatches, 0
SHA-256 mismatches) and the remote inventory (30 heads, 0 tags) — is recorded in
`evidence/P3-02/08_PUBLICATION_RECEIPT.md` and in `STATUS.json`
(`publication.p3_02`). The receipt and this status update are carried by a
follow-up metadata commit; no commit embeds its own SHA, and the manifest
excludes its own hash by construction.

## 11. P3-03A hardening

This section records the first incremental P3-03 checkpoint. It does not
upgrade any capability status and does not claim browser acceptance.

**Server.** `serve.mjs` now binds `127.0.0.1` by default and refuses a non-loopback
binding unless `ALLOW_NON_LOOPBACK=1` is explicitly set. The raw request target
is validated before URL parsing; dotfiles and hidden path components, raw and
encoded traversal, double-encoded sequences, encoded separators, malformed
percent encoding, control characters and null bytes are refused with controlled
4xx responses. An explicit allowlist (`index.html`, `assets/`, `src/`) replaces
"any file inside the root", and `realpath` containment still guards symlinks.
The previous claim that a 404 for `/.git/config` demonstrated dotfile
protection was withdrawn: the independent review reproduced the serving of an
existing hidden file against the published P3-02 server, and the corrected
server refuses it (see `evidence/P3-03A/01_REVIEW_DEFECT_REPRODUCTION.md` and
`02_SERVER_HTTP_CONTROLS.md`).

**Interaction.** Typing in the Sensor Studio filter no longer destroys focus or
the typed value: the focused control is identified before the page rebuild and
restored afterwards with its caret position. Channel rows are now buttons that
report `aria-pressed` and open a selected-record table. Missing values use
explicit `null`/`undefined` checks, so a legitimate `0` or `false` is no longer
rendered as absent.

**States and controls.** A disabled-profile attempt now produces an explicit
unavailable state with a one-click return to `MOCK`; it issues no request and
does not corrupt fixture data. Locale and theme toggles synchronize
`aria-pressed` with the active value, and the static chrome and navigation
translate through the existing message dictionary.

**Adapter.** Endpoint lookup uses own-property membership, so inherited names
such as `constructor` cannot resolve. A loopback origin alone no longer enables
access: an explicit authorization or a verified isolation record is required.
Where an endpoint contract is pinned, response projection keeps named fields;
generic key filtering remains only as a documented fallback and is no longer
described as a guarantee of secret-free output. Unknown parameters are rejected
rather than silently ignored.

**Tests.** `npm test` runs 87 assertions across eight files (55 P3-02 assertions
plus 10 HTTP integration tests, 9 interaction invariants and 5 additional
adapter tests). No browser was exercised.

## 12. P3-03B core workflows

The four core pages now carry local interaction rather than static tables.

**Sensor Studio** exposes one control per channel (15) for session-local synthetic
values. Numeric entries must be finite, pulse counts must be whole, and clearing
a field writes an explicit `null`. Edited rows are marked `local edit`; the
fixture bundle is never mutated and no model is invoked. A deterministic
12-point series per channel is charted with hatched gaps, so an absent reading
cannot be read as a drop to zero.

**Six-Journey Scenario Builder** adds a crop selector and an optional note. A
mismatch between the selected crop and the fixture scenario renders
`NO_CORRESPONDING_FIXTURE_RESULT`; an empty required selection renders a
required-input warning. Neither path fabricates a recommendation.

**Overview** now names the selected journey, its fixture id, `actuation: none`
and `request issued by selection: none`, and lists the scenario's operation
records.

**Diagnostics** reports R1–R5 as descriptions with execution explicitly marked
`not performed`, and separates "configured" from "loaded in this shell". No rule
table, threshold or conversion is duplicated.

These are DOM-level results. No browser engine was available, so layout,
keyboard order and assistive-technology output remain unverified.

## 13. P3-03AB-R1 corrections

Independent review found defects that the existing 84 tests did not detect.
They were corrected before P3-03C, without rewriting earlier history.

**Adapter authorization.** The `enabled` getter used a negated AND, so either
prerequisite alone activated the adapter. It now requires both explicit
operator authorization (`allowBackendAccess === true`) and a strict isolation
record (`verified === true` and `isolatedStore === true`); truthy strings,
partial records and arrays are rejected.

**Response contracts.** Unknown payloads were projected to `{}` and accepted.
Six endpoints now carry pinned field-level contracts; payloads are validated
before projection, invalid JSON and schema violations return
`INVALID_RESPONSE`, and twelve templates without a pinned contract remain
proposed and non-executable. The generic key-name sanitisation filter was
removed because a key blacklist cannot prove a payload safe. Body consumption
stays inside the timeout/cancellation window.

**Profile enumeration.** `PROFILES[...]` accepted `constructor`, `toString` and
`__proto__`. All lookups now use own-property membership through a shared
closed enumeration, and the constructor refuses the disabled backend profile.

**Server.** `ALLOW_NON_LOOPBACK=1` was removed; the server is loopback-only.
Symlink aliases are resolved and then re-admitted, so a link cannot smuggle in
a hidden file, private configuration or a non-servable file that lives inside
the root. The symlink negatives use non-hidden alias names so they exercise
the containment check rather than an earlier dotfile rule.

**Sensor Studio.** Six selectable scenarios (`nominal`, `missing`, `stale`,
`invalid`, `fault`, `conflicting`) now expose the conditions that the fixture
bundle already contained. Quality and freshness remain separate fields, so a
stale reading is not hidden by a good-quality filter; `0` and `false` survive
formatting and absence renders as an em dash.

**Six-Journey Builder.** Per-journey contract metadata (required/optional/
unavailable inputs, restriction, component applicability) is rendered for all
six journeys; ranked-alternative journeys declare no required crop.

No real backend was enabled, no browser was available, and no production or
device connectivity was attempted.

## 14. P3-03C operational diagnostics and export

**Irrigation.** Seven fixture variants render the full lifecycle vocabulary.
Acknowledgement, running and raw pulse counts are never converted into
delivered litres; `deliveredMl` stays `null` unless a physical confirmation
exists. Duplicate acknowledgements are counted once, and a stop command is
correlated to the same operation id without rewriting the delivered volume.

**Ventilation A and B.** Eight independent pairs render two separate panels.
Each panel carries its own identity, operation id, desired state, reported
state, position statement and history. Position is labelled reported, stale,
conflicting or unconfirmed; no PWM value is converted into an angle. The pair
summary reports counts only and never asserts combined success.

**Camera.** Four scenarios keep identity, heartbeat, capture request, capture
status, upload, image receipt, inference and diagnosis in separate stages. A
non-image buffer renders as a labelled placeholder and is never decoded; the
page contains no image-decoding API.

**Alerts and timeline.** Five bundles cover sequence, reconnection, reboot,
partial failure and unknown delivery. Source, severity and lifecycle filters
narrow the rendered records; acknowledgement is never treated as resolution,
and unknown/offline is never converted to zero.

**Settings and export.** The reset control clears session-local selections
only, with no network request and no stored-data deletion. JSON and CSV
exports are generated from browser state, carry an explicit synthetic marker,
exclude credential-like material, quote RFC-4180 fields and neutralise
formula-like text.

No physical actuator, backend endpoint or owner record was contacted.

## 15. P3-03D complete verification

All nine pages were re-rendered in one jsdom document after the operational
work; each page produced a non-empty tree, exactly one page was visible, and
no renderer threw. The audit distinguishes working controls from controls that
are deliberately absent: there are no actuation buttons on irrigation or
ventilation, no capture button on camera, and no backend-profile switch on
settings.

The browser qualification suite is delivered under `tests/browser/` with a
pinned dependency and lockfile. It was **not executed**: no browser binary is
available and the Chromium download is blocked by the environment. The
disposition therefore remains
`P3_03_FUNCTIONAL_MOCK_CANDIDATE_PUBLISHED_BROWSER_QUALIFICATION_BLOCKED`.


## 12. P3-03D-R1 — Qualification and delivery consistency corrections

This correction pass closes the gaps left after the P3-03D verification
checkpoint. It does not upgrade any capability status and does not claim
browser acceptance.

**Browser suite.** The accidental `EOF` and shell-text contamination was
removed from `qualification.spec.mjs`; the undefined `...use` spread in
`playwright.config.mjs` was replaced by a scoped `baseUse` object; the webServer
command, base URL and port env were unified on `QUALIFICATION_PORT`. The suite
now registers 50 tests across desktop and mobile projects. `npm ci` from the
committed lockfile, module loading of the config and `npx playwright test
--list` all succeeded without launching a browser. Real-browser execution
remains `NOT_RUN`: no browser binary is present, the Chromium download is
blocked, and the earlier administrator-blocked navigation was not repeated.
Discovery is not browser evidence.

**DOM accounting.** The `assert.ok(true)` jsdom fallbacks were replaced by
explicit skips. `node --test tests/*.mjs` reports 117 registered, 114 passed,
0 failed, 3 skipped, 0 blocked. The skips are jsdom-dependent interaction tests;
they are never counted as passes.

**View consistency.** `src/viewState.js` is the single `agrisense.view-state/v1`
contract used by page rendering, fixture matching and export. The baseline
fixture reference is kept distinct from the matching outcome, which is `null`
for missing or mismatched inputs. Export serializes explicit field projections
from that snapshot, with RFC-4180 CSV quoting, formula protection for leading
whitespace/control characters, numeric/boolean/null preservation and an explicit
synthetic marker.

**Alerts and timeline.** The timeline is rebuilt from the selected scenario's
records instead of always `snapshot.alerts.sequence`; switching scenarios
replaces the timeline. All-severity, all-source and all-lifecycle options are
available, with resource and event-type filters labelled unavailable rather than
invented.

**Journeys.** The six contracts distinguish view inputs, MOCK-editable fields,
the pinned backend requirement and unavailable capabilities; the page renders
them separately and uses one match function for callouts and facts.

**Version.** `package.json` and `SHELL_VERSION` both read `0.1.0`; a version test
enforces the equality and the non-production-readiness boundary.

## 13. Review status

`lane_accepted`, `project_accepted`, `production_ready` and
`physical_commissioning_performed` remain **false**. The lane is not accepted by
this correction pass; independent P3 review remains required. No final
acceptance is claimed.

P3-03D-R1 was published by a normal fast-forward from `570e2a45…` to
`d26b5902…` (tree `36930339…`, one commit). The authenticated readback matched
the local tree, and the regenerated manifest covers 73 delivery and 58 UI files;
`validate_p3_01_r1.py` reports 41/41 checks. The receipt is
`evidence/P3-03D-R1/08_PUBLICATION_RECEIPT.md`.


## 14. P3-04 — User and integration delivery package

P3-04 packages the shell for review and integration without changing its
functional or safety posture.

**User guide.** The authoritative guide is
`docs/M3/parallel/P3-engineering-gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md`;
`engineering_gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md` is a
byte-identical portable copy checked by `tests/checkGuideParity.mjs`. It contains
27 numbered sections covering purpose and non-claims, architecture,
prerequisites and clean checkout, launch, the static-server HTTP contract,
routing and page map, source profiles, fixture provenance, each page, reset,
export, localization, theme, accessibility, security, the read-only integration
contract, testing and troubleshooting. It ends with an Egyptian Arabic
quick-start. The README quick-start was aligned with it and retains its own
Egyptian Arabic section.

**Portability.** A standalone extraction of `engineering_gui/` (excluding
`node_modules/` and `playwright-report/`) runs the documented test command and
the documented launch command. The dependency-free suite reports 126 registered,
123 passed, 0 failed and 3 explicit jsdom-dependent skips; with the pinned
development-only jsdom tooling installed the same suite reports 126 registered
and 126 passed. A static-server smoke
from the extraction returned 200 for `index.html` and `src/main.js`, and 404 for
a missing file, `.git/config` and `../package.json`.

**Final matrices.** `P3_04_FINAL_MATRICES.md` records 148 cumulative
capability-record entries across the historical matrix arrays (no
`IMPLEMENTED_VERIFIED` upgrade), six journeys, fifteen channels, six reading
scenarios, seven irrigation variants, eight ventilation pairs, four camera
scenarios and five alert bundles. It also records the 123-test Node accounting
and the 50-discovered-test browser accounting separately.

**Browser boundary.** The Playwright suite remains `NOT_RUN`. Its 50 tests were
discovered with `playwright test --list`; `npm ci`, `node --check` and config
module loading also passed. No screenshot, visual comparison, responsive
geometry or assistive-technology result is claimed.

## 15. Review status

`lane_accepted`, `project_accepted`, `production_ready` and
`physical_commissioning_performed` remain **false**. The closeout candidate is
`P3_BLOCKED_WITH_ACTUAL_EVIDENCE` with subtype
`FUNCTIONAL_MOCK_DELIVERY_READY_BROWSER_QUALIFICATION_PENDING`. The lane is not
accepted by this delivery; independent P3 review remains required, and the
executor cannot authorise final independent Central acceptance.
`general_central_review_required` remains **false** because no General Central
escalation condition is identified; ordinary independent P3 review is the
correct next step.

P3-04 was published by a normal fast-forward from `f8cb3a4…` to
`7e8c9219…` (tree `0d0f669b…`, one commit). The authenticated readback matched
the local tree; the regenerated manifest covers 83 delivery and 63 UI files,
and `validate_p3_01_r1.py` reports 41/41 checks. The receipt is
`evidence/P3-04/06_PUBLICATION_RECEIPT.md`.


## 15. P3-04-R1 — Finite closeout corrections

The independent review findings were corrected without opening a new
implementation phase or changing any safety default.

**F01 — browser server configuration.** `playwright.config.mjs` now resolves
`engineering_gui/serve.mjs` (the prior `../serve.mjs` resolved to a nonexistent
`tests/serve.mjs`), pins `cwd` to the application root and sets
`reuseExistingServer: false`. `tests/browser/preflight.mjs` verifies the
resolved server, a clean loopback startup, 200 responses for `index.html`,
`src/main.js` and `assets/tokens.css`, a 404 for a missing asset, and rejection
of a port already occupied by another process. The preflight runs without a
browser.

**F02 — browser expectations.** The export test now explicitly selects the
open-field plant journey and a matching tomato crop before asserting
`MATCHING_FIXTURE_OUTCOME`. Separate browser cases assert
`REQUIRED_INPUT_MISSING` with a null matching outcome for the initial state and
`NO_CORRESPONDING_FIXTURE_RESULT` for an unmatched cucumber selection.
Locators were corrected for the actual DOM (channel buttons versus channel
inputs, and the camel-case `partialFailure` scenario key).

**F03 — DOM isolation.** The two DOM tests in `interaction.test.mjs` now import
fresh application module URLs (`?dom=filter`, `?dom=journeys`) so each test
binds to its own document; the second test no longer sees the first test's
cached application instance. A pinned development-only tooling package
(`tests/package.json` + `tests/package-lock.json`, jsdom 24.1.3) was added and
installed. `cd engineering_gui/tests && npm ci && npm test` executes all three
DOM tests; the full suite reports 126 registered and 126 passed. A standalone
extraction without that development-only package still reports 126 registered,
123 passed and 3 explicit skips.

**F04 — reset contract.** `resetScenarios()` now clears `selectedJourney` and
`selectedChannel` as well as the documented session-local fields. The browser
reset test selects a non-default channel and journey, verifies Cancel preserves
both, then verifies Confirm clears both. Locale and theme remain untouched.

**F05 — export consistency.** The default export excludes the free-text journey
note (`freeTextNoteExcluded: true`). It now serialises the selected irrigation
lifecycle and water accounting, both independent window outcomes, camera stage
state and the selected alert variant/events. Fixture outcomes carry
`evaluated: false` and a baseline basis, while local sensor edits are recorded
separately under `fixture.localEdits`; an edit is never presented as a new
scientific evaluation. Export tests cover missing, matching and unmatched crops,
non-default variants, partial A/B failure, null/zero/false values, private-marker
exclusion and CSV/JSON consistency.

**F06 — contract reconciliation.** Journey backend metadata now cites
`READ_ONLY_ADAPTER_ALLOWLIST.json` v3 and states that no journey-specific
execution schema is pinned; fixture constraints and MOCK-editable inputs remain
separate. Alert duplicate accounting now distinguishes distinct lifecycle
states and lifecycle transitions from repeated `id+lifecycle` records; distinct
lifecycle transitions are no longer counted as duplicates.

**F07 — delivery location and status.** The authoritative guide is now
`docs/M3/parallel/P3-engineering-gui/ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md`;
the UI package retains a byte-identical portable copy, checked by
`engineering_gui/tests/checkGuideParity.mjs`. `STATUS.json` no longer claims a
P3-03 review boundary; its next action is independent P3 closeout review plus
the genuinely remaining browser qualification. The lane remains unaccepted.


## 16. P3-04-R2 — Canonical contract and export completeness

The immutable request surface was re-read at `ad0ee98d` rather than inferred
from the fixture bundle or from the read-only allowlist. `WorkflowRequest`
contains 25 fields; the shell now documents each one with its type, schema
status, default, constraints and journey applicability in
`CANONICAL_JOURNEY_CONTRACT.json` (mirrored under
`engineering_gui/src/domain/` and checked byte-for-byte against the module).
The six journey node sequences come from `config/workflow_graph.json`.

Two distinctions are preserved deliberately: a schema-optional field can be
mandatory for a journey (`soil` for pre-planting, `crop` for plant/monitor), and
a rejected request differs from an accepted request whose optional component
simply does not run. `recommend_crop` forbids a crop; monitoring permits an
optional irrigation block but never actuates; open-field irrigation evaluation
requires the explicit software-only simulation double opt-in.

The export was completed without introducing a second state model. The sensor
projection now carries every reading actually present in the selected scenario
(channel, label, unit, baseline and effective value, quality, freshness,
timestamp, provenance, synthetic marker, override flag); the irrigation
projection carries the full lifecycle history plus stop correlation and
duplicate acknowledgements; the camera projection carries the ordered
eight-stage history; the alert projection carries the selected variant, its
complete record set and the active filters. JSON and CSV are serialised from the
same snapshot, so parity is structural; formula protection and RFC-4180 quoting
are retained.

`tests/canonicalContract.test.mjs` (8 nodes) and nine new export tests were
added; no historical test was removed or weakened. The population is now 144
registered nodes: 144/144 pass with jsdom 24.1.3, and 140 pass with 4 explicit
skips in a standalone extraction. The historical 127-node count (124 passed,
3 skips) remains reproducible when the helper script is counted as a test node.
Real-browser qualification remains `NOT_RUN`; the browser-independent preflight
passes and discovery registers 54 cases.


## Independent P3 review — R2-R1 manifest reconciliation

Reviewed source: `fcca3f7c89abb173cee38f6bc88ebc4c55a9d249` (35 linear commits from immutable base; 199 added paths, no out-of-scope paths). The independently applied cumulative patch had matching path/blob fingerprint `8eb878b9`. Independent Node 22.16.0 run: 155 registered, 150 passed, 5 skipped, zero failed. Arena reports 155/155 with jsdom and 56 browser cases discovered, zero executed. The original manifest incorrectly listed `engineering_gui/tests/browser/playwright-report/index.html`, an untracked generated report absent from the published tree. This correction removes only that stale entry, reconciles coordination status and prevents generated reports from entering future manifest walks. No application runtime files are changed. Browser qualification and final MOCK acceptance remain pending; READ_ONLY_BACKEND disabled. All integration/production/physical/merge permissions remain false.


## 17. P3-04-R2-R2 — Actual browser failure closure

The owner-side qualification campaign against the exact entry candidate
`33bc78c810a7c854773181706f887ff4b76d58b6` executed all 56 browser cases.
It produced 48 passes and 8 failures, not 56 passes. The eight failures were
four distinct groups, each reproduced on desktop and mobile:

1. the Sensor Studio download test counted 36 rows because its locator
   included the detail, editor and caveat tables;
2. back/forward navigation left Overview hidden after returning to the root
   URL;
3. `.reset-confirm text=Confirm reset` mixed CSS and Playwright text-selector
   syntax;
4. `#page-alerts text=Clear filters` used the same invalid composition.

The corrections are bounded to those failures. The Sensor Studio reading table
now carries `data-role="sensor-readings"`; the editor table carries
`data-role="sensor-editor"`; the download test scopes all reading assertions
to the semantic table and does not slice rows. Channel labels and focus keys
now derive from `row[0].channel`, and the test asserts fifteen distinct,
non-empty identities. Quality labels are normalized through the existing
`qualityOf()` helper; CSV comparison uses the exporter's own
`protectCsvCell()` so formula protection and empty-object/empty-array
serialization are compared against the implemented contract.

The router now resolves an empty or root hash to Overview. Known page hashes
still resolve normally, while an unrelated fragment does not displace the
current page. Focused router controls cover root, known, unknown and
fragment hashes. The browser back/forward test retains its original
expectations.

The reset test now uses a scoped role locator for Confirm and Cancel and
retains the full behavior sequence, including locale/theme preservation and
zero non-GET or external requests. The alert-filter test uses a scoped role
locator for Clear filters and now selects real severity and lifecycle filters,
verifies filtered results, clears them, and verifies restoration of the full
selected bundle. Resource and event-type filters remain visibly disabled
because the fixture does not expose those fields.

The local Arena environment still has no browser binary or Playwright browser
cache; local browser execution remains NOT_RUN. Local Node/DOM execution is
159 registered and 159 passed with jsdom 24.1.3, and 159 registered / 154 passed /
5 explicit skips without jsdom. The owner-side requalification of the corrected
candidate remains outstanding; the prior 48/56 result is not overwritten.


## Independent P3 prequalification review — R2-R2

Reviewed `e154f485c483093ca7c47d4b60fe505bf0c9bdc4` (tree `9c560c3152dc37f1709d45b3a2618fcae6893f81`): 39 linear commits from immutable base, 209 files, zero out-of-scope paths; cumulative patch inventory fingerprint `9a5b3d58`; all 208 manifest entries match; guide copies match. Node 22.16.0 independent run: 159 registered, 154 passed, five explicit jsdom skips, zero failed. Four remaining Playwright `filter({has: string})` calls were replaced with actual `page.locator()` objects; a finite negative numeric CSV value is now emitted without a formula-protection prefix, while the equivalent string remains protected. The existing negative-numeric test now checks serialized CSV bytes. Syntax checks and the independent dependency-free suite passed again (154 pass, five skips). Guide test accounting and prior browser execution wording corrected. No actual corrected browser run was performed here. The prior owner first-pass 48/56 failure evidence is preserved; full locked DOM/browser requalification is mandatory. Backend disabled; no integration, production, physical or merge acceptance.


## Independent P3 R2-R3 — measured mobile layout closure

Prior exact candidate `5b5d983417eeb2f2025eb227ea2c76e372f2a70d` (tree `242338174e371741c0d7aca4eb7df9a5ae3053c5`): verified owner archive SHA-256 `265d3ea1932b5178db0302fda9c5c9e68a05744ad8e9104c2f50aaae57197d08`; Node/DOM 159/159, browser 55/56 (desktop 28/28, mobile 27/28), no skips, retries or flaky cases. Mobile `download.spec.mjs` timed out at line 127 after filling soil_moisture=42.5: valid Apply local value target, repeated pointer interception by table cells and sticky header. Screenshot shows clipping. The new mobile CSS changes header flow and limits sensor grid/editor width; the browser assertion requires document/editor horizontal fit, then uses a normal bounded click (no force, no increased timeout). Local review of the corrected three files: SHA-pinned original files; CSS parsing and Node syntax check passed; dependency-free Node 159 registered / 154 pass / 5 explicit DOM skips / 0 failures. Full DOM and browser run against the correction remains pending; previous success is not transferred automatically. All original test names and counts retained. No live backend, device, production or merge authorization.
