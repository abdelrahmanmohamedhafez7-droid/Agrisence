# AgriSense Engineering Studio — User and Integration Guide

**Shell version:** `0.1.0`
**Status:** functional MOCK delivery candidate; real-browser qualification not run
**Audience:** reviewers, engineers and integration owners who will inspect,
exercise or eventually bind the studio to a private test backend.

This guide is the user-facing companion to the P3 engineering-gui contracts.
It describes what the shell does, what it deliberately does not do, and how to
integrate with it without weakening its safety boundaries. It is not a
production manual and it does not claim scientific, agronomic or operational
accuracy.

---

## 1. Purpose and scope

The Engineering Studio is a standalone, fixture-driven review shell for the
AgriSense AI V1 P3 lane. It exists so reviewers can inspect the intended
information architecture, page behaviour and evidence boundaries without
running a production system. It is not a second backend: it holds no database,
executes no rule engine, performs no model inference and exposes no actuator.

The canonical backend remains the only authority for real records. Nothing in
the shell writes to it, and no page converts a fixture value into a device
command.

## 2. Non-claims and acceptance boundary

The following are explicitly **not** claimed:

- production readiness, certification or field commissioning;
- scientific, agronomic or safety conclusions from fixture values;
- real-browser rendering, responsive-geometry or assistive-technology
  qualification (the browser suite is delivered but not executed in this
  environment);
- a live backend binding (the `READ_ONLY_BACKEND` profile is declared and
  disabled);
- notification delivery, incident-store behaviour or G04 functionality.

The honest disposition is
`P3_BLOCKED_WITH_ACTUAL_EVIDENCE`, subtype
`FUNCTIONAL_MOCK_DELIVERY_READY_BROWSER_QUALIFICATION_PENDING`. Lane and
project acceptance remain false; independent P3 review is still required.

## 3. Architecture at a glance

The shell is a static site: `index.html` supplies nine page containers, and
native ES modules in `src/` render them. `src/main.js` wires the hash router,
source state, profile controller, locale and theme controllers. Page renderers
live in `src/pages/`; shared DOM builders live in `src/components/`; deterministic
fixtures live in `src/fixtures/`; closed vocabularies live in `src/domain/`.

There is no build step and no runtime dependency. The only server is the
dependency-free `serve.mjs` static server. The browser never fetches a backend
endpoint in the MOCK profile; the export is generated in the browser from the
current view state.

## 4. Runtime prerequisites and clean checkout

- Node.js 20 or newer.
- A modern browser for the interactive shell.
- No package installation is required to run the application.
- The repository must be checked out from the published P3 publication ref;
  the shell has no absolute-path assumptions and no generated build artefacts.

The application directory is self-contained:

```text
engineering_gui/
  index.html
  serve.mjs
  assets/
  src/
  tests/
  config.example.json
```

`config.example.json` documents a future isolated-test configuration shape. It
contains no real values, and the shell does not read it.

## 5. Launching the studio

From `engineering_gui/`:

```bash
node serve.mjs
```

Then open <http://127.0.0.1:8080>. The server binds `127.0.0.1` by default and
refuses a non-loopback `HOST` at startup; there is no public-bind escape hatch,
because an environment variable is not separate authorization. Override the
port with `PORT=9000 node serve.mjs`. `npm start` is an alias for the same
command.

The server serves only `index.html`, `assets/` and `src/`; it refuses dotfiles,
hidden path components, raw and encoded traversal, double-encoded sequences,
malformed percent encoding, control characters and null bytes. Symlinks are
resolved with `realpath` containment before being served.

## 6. Static-server HTTP contract

| Method | Behaviour |
|---|---|
| `GET` | Serves an allowlisted file with a correct content type, or returns a controlled 4xx. |
| `HEAD` | Same path validation as `GET`, without a response body. |
| `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS` | Refused; the server is read-only by construction. |

The server never exposes directory listings, source maps, environment variables
or configuration files. A missing path returns 404; a traversal or hidden-file
attempt returns a controlled 4xx without path leakage. These are static-server
properties, not a backend API contract.

## 7. Routing and page map

Navigation uses the URL hash. Nine destinations are available:

1. Overview
2. Sensor Studio
3. Six-Journey Scenario Builder
4. AI, Rules & Component Diagnostics
5. Irrigation
6. Ventilation A & B
7. Camera
8. Alerts & Event Timeline
9. Diagnostics & Settings

Exactly one page container is visible at a time. Back and forward navigation
restore the previous page. Every page states its data source and provenance in
the footer.

## 8. Source profiles and profile switching

| Profile | State | Behaviour |
|---|---|---|
| `MOCK` | Default, enabled | Deterministic fixtures assembled in process; session-local view state; no network. |
| `READ_ONLY_BACKEND` | Disabled | Would perform strict, allowlisted GET requests against a private loopback test backend. Disabled until isolation and request enforcement are proven. |

There is no automatic fallback between profiles. A failed read-only request is
reported as an error; fixtures are never substituted for it. Selecting the
disabled profile produces a typed `PROFILE_DISABLED` message and leaves the
active profile unchanged. A forced-invalid profile value is rejected by the
closed enumeration and cannot mutate the active profile.

## 9. Fixture model and provenance

All MOCK values are invented for interface testing. The fixture bundle carries
an explicit synthetic marker, a bundle identifier, an as-of timestamp and a
`provenance: "synthetic"` field. The shell reports `networkCalls: 0` for MOCK.

Missing values are rendered as an em dash, never as zero. Raw values keep their
recorded units; the shell does not invent conversions for CO₂, PPFD, litres,
tank level or physical position. A fixture replay is not a measurement and is
not a simulation result.

## 10. Overview

The Overview page identifies the selected journey, its fixture reference, the
actuation posture (`none` for every MOCK journey) and the operation records
belonging to that journey. It states clearly that the records are synthetic and
that no command was issued.

## 11. Sensor Studio

Sensor Studio renders fifteen channels: temperature, humidity, pressure,
soil moisture, soil temperature, soil pH, soil EC, soil nitrogen, soil
phosphorus, soil potassium, illuminance, raw ADC, flow pulses, float low and
float high. Each channel is a separate field; binary switches are never combined
into a level.

Six reading scenarios are available: nominal, missing, stale, zero-and-false,
duplicate and mixed. The missing scenario removes a channel and renders the gap;
the zero-and-false scenario preserves `0` and `false` as distinct values. The
stale scenario reports freshness separately from the value. Local overrides are
session-scoped and reset with the session-local reset.

The search/filter input is focus-stable: a re-render restores the same element,
its value and the caret position. Channel buttons expose `aria-pressed` and a
detail panel; the pressed state is not conveyed by colour alone.

## 12. Six-Journey Scenario Builder

Six journeys are defined: open-field plant, open-field recommendation,
open-field monitoring, greenhouse plant, greenhouse recommendation and
greenhouse monitoring. Each card presents a journey contract, component
applicability and the fixture facts.

The builder distinguishes four fixture-match states:

- `MATCHING_FIXTURE_OUTCOME` — the selected crop matches the fixture crop;
- `REQUIRED_INPUT_MISSING` — the fixture requires a crop and none is selected;
- `NO_CORRESPONDING_FIXTURE_RESULT` — the selected crop does not match the
  fixture crop;
- `NO_CROP_CONSTRAINT` — the fixture declares no crop constraint.

A journey contract separates the inputs presented by the reduced view, the
fields editable in this MOCK shell, the pinned backend requirement and the
capabilities the shell does not expose. The reduced form is not the canonical
backend contract. Ranked-alternative journeys do not require a crop unless
their contract does. No crop ranking, evaluation or scientific computation is
fabricated.

The canonical request surface is documented separately in
`CANONICAL_JOURNEY_CONTRACT.json` (mirrored at
`engineering_gui/src/domain/CANONICAL_JOURNEY_CONTRACT.json` and checked
byte-for-byte against the module that renders it). It inventories the
immutable `WorkflowRequest` fields from
`api/unified_workflow.py` at `ad0ee98d`, records which fields the schema
requires versus which journeys make a field mandatory, and lists the six
journey node sequences from `config/workflow_graph.json`. Documenting a field
does not make it executable here: the shell still performs no model inference,
no ranking and no actuation, and the request surface is never sent anywhere.

## 13. AI, Rules & Component Diagnostics

This page describes the configured component set and distinguishes
**configured**, **loaded** and **executed**. It reports R1–R5 diagnostics as not
performed in this shell; it does not imply that a rule engine, model adapter or
pipeline ran. The page also exposes the known limitations of the fixture view,
including the absence of real inference and the absence of actuator authority.

## 14. Irrigation lifecycle and water accounting

Irrigation renders seven lifecycle variants: completed, acknowledged,
unknown, expired, stopped, duplicate and reserved. Reserved, delivered and
uncertain water are separate quantities and are never summed into a single
headline. An acknowledgement is not delivery confirmation: an acknowledged
operation keeps `deliveredMl` null. A stop correlation is recorded as
correlated only when the fixture says so. Duplicate acknowledgement records are
shown as records, not merged into a new operation.

## 15. Ventilation A & B

Ventilation renders eight independent window-pair scenarios. Windows A and B
have separate identities, states, histories and positions. A failure in one is
never averaged into a pair-level success. The pair summary reports counts only;
the combined-success value is `false` whenever either window is not confirmed,
and there is no “1 of 2 ok” headline.

Position statements are kept distinct: reported, stale, conflicting and
unconfirmed are not collapsed. The page exposes no open-field ventilation
control; the fixtures describe window identities only.

## 16. Camera capture stages and buffers

Camera renders four scenarios: heartbeat only, unavailable, non-image buffer and
unreadable image. Capture stages are separated: a heartbeat is not a capture,
a capture request is not a capture result, and a non-image buffer is never
decoded or displayed as a photograph. No diagnosis is fabricated from a buffer,
an upload or a receipt. The camera capture path remains unavailable where CAPTURE_ADMISSION_BLOCKER applies.

## 17. Alerts and event timeline

Alerts renders five synthetic bundles: sequence, reconnection, reboot, partial
failure and unknown delivery. The timeline is built from the **selected**
scenario's records; switching scenarios replaces the timeline rather than
leaving the previous scenario's entries in place.

Event identity is distinct from alert/incident identity: a timeline entry uses
the alert identifier plus the lifecycle transition, so an acknowledgement, a
resolution and a duplicate record are not collapsed into one event. Provenance,
timestamps, resource identity and event type are preserved where the fixture
exposes them; unavailable fields are labelled unavailable rather than invented.

The filter bar provides All sources, All severities, All lifecycle states, plus
resource and event-type filters. Resource and event-type fields are not exposed
by this fixture, so those selects are present but disabled and labelled as
unavailable. Filters can be applied individually or collectively and cleared
with one control.

Duplicate accounting distinguishes incident identity, lifecycle transitions,
true duplicate records, acknowledgement, resolution, expiry and unknown
feedback. An acknowledgement does not resolve an alert; an unknown/offline state
is never converted to zero or to resolved. No notification-delivery claim is
made.

## 18. Diagnostics & Settings

The Settings page reports the source profile, locale, theme, fixture identity,
known limitations, compatibility and version provenance. It also exposes the
export controls and the session-local reset.

The compatibility table distinguishes “present but disabled” from “verified”.
The read-only adapter is present but inert; the pinned response contracts cover
six endpoints, while the eighteen proposed GET templates remain proposals rather
than runtime-verified routes. No model-compatibility verdict is asserted where
the pinned source exposes none.

## 19. Session-local reset

`resetScenarios()` is behind an accessible two-step confirmation. The first
click opens an inline `role="group"` confirmation row; Cancel removes the row,
restores the button label and refocuses the reset button. Confirm removes the row
and invokes the reset.

Confirm resets only documented session-local synthetic state: sensor overrides,
sensor selection/search, sensor scenario, journey selection and local draft,
irrigation/ventilation/camera/alert variants, alert filters and synthetic event
view state. It performs no backend request, no database operation, no device
operation and no owner-data deletion. Locale and theme are preserved.

## 20. Export

The export is generated from the current view-state snapshot
(`agrisense.view-state/v1`), not from a separately assembled payload. JSON and
CSV therefore describe the same selected sensor scenario, journey identity,
crop and validated inputs, fixture-match status, irrigation variant and
lifecycle, ventilation A/B variant and states, camera variant and stage status,
alert scenario and filters, and current events.

The sensor block projects every reading actually present in the selected
scenario — channel identity, label, unit, raw/effective value, quality,
freshness, timestamp, provenance and synthetic marker — and records which
channels carry a local override. A scenario that does not carry a channel omits
it rather than filling the gap; the fifteen-channel vocabulary is reported
separately. The irrigation block carries the full displayed lifecycle history
plus stop-correlation and duplicate-acknowledgement details; the camera block
carries an ordered eight-stage history; the alert block carries the selected
variant, its complete record set and the active filters. Fixture baselines
remain `evaluated: false`; an edited value is never presented as a new
scientific result.

The payload carries an explicit `syntheticMarker`, capability labels and a
limitations list. It uses explicit field-level projections; generic string
filtering is not treated as proof of secret absence. Credentials, tokens, owner
data, private paths and arbitrary raw configuration are excluded by
construction. The baseline fixture reference is kept distinct from the matching
outcome; an unmatched or incomplete input records the actual input plus a
missing/mismatch reason and sets the matching outcome to `null`.

CSV uses RFC-4180 quoting and doubles embedded quotation marks. Formula-like
values — including values beginning with `=`, `+`, `-`, `@`, a tab, a carriage
return, or leading whitespace/control characters followed by such a character —
are prefixed so spreadsheet software cannot evaluate them. Numeric, boolean and
null values survive serialization as distinct values. JSON and CSV bytes are
produced from the same payload; the export does not embed the containing
commit's own SHA.

## 21. Localization and direction

The shell ships English and Arabic message dictionaries. Arabic switches the
document direction to RTL while preserving numeric order and logical layout.
Translation coverage is chrome-oriented: navigation, labels and state messages
are translated; long-form prose and fixture data remain English. This is not a
claim of complete localization.

## 22. Theme and visual tokens

Light and dark themes are implemented through semantic tokens in
`assets/tokens.css`. Status is never conveyed by colour alone: every badge pairs
an icon or text label with its colour. Motion respects `prefers-reduced-motion`.

## 23. Accessibility and keyboard operation

The shell uses semantic landmarks, labelled navigation, labelled form controls
and visible focus. Channel buttons are reachable by Tab and activatable with
Space. Tables sit inside scrollable wrappers at narrow widths. The reset
confirmation is a labelled group with keyboard-operable Cancel and Confirm
buttons, and focus returns to the reset button after Cancel.

This guide does not claim a complete assistive-technology audit. No screen
reader, switch-control or automated accessibility engine was run in this
environment; the browser qualification suite is delivered but not executed.

## 24. Security and isolation posture

- No credentials, tokens or host configuration are embedded in source.
- The static server is loopback-only by default and refuses non-loopback binds.
- The read-only adapter refuses non-loopback origins, embedded credentials,
  redirects, unapproved methods and unapproved query parameters.
- Identifier validation rejects traversal segments, path/URL syntax, encoded
  separators and null bytes.
- The MOCK profile performs no network request; `networkCalls` is zero.
- A self-declared `READ_ONLY_BACKEND` flag is not proof of environment
  isolation. The adapter requires both an operator authorization and an
  independently established isolation record before it becomes executable.

## 25. Integration contract for `READ_ONLY_BACKEND`

The adapter is keyed by symbolic endpoint names, never by caller-supplied URLs.
The adapter owns the path template and the allowed query keys; identifiers are
validated against a per-endpoint pattern and encoded. The endpoint inventory
contains eighteen proposed GET templates. A response contract is pinned for six
endpoints; an endpoint without a pinned shape remains proposed and non-executable.
Unknown endpoints, unpinned endpoints, malformed payloads and payloads that do
not satisfy the pinned shape are rejected with a typed `SourceError`.

The adapter refuses redirects, credentials and non-loopback origins, and it
keeps body consumption inside the timeout/cancellation window. There is no
fallback from backend failure to fixtures. The profile remains disabled in the
ordinary application; enabling it requires a private isolated test backend and
an isolation proof that this repository does not supply.

## 26. Testing and qualification

Two independent test families exist:

- **Dependency-free Node suites** (`npm test`, i.e. `node --test tests/*.mjs`):
  158 registered test nodes in `tests/*.test.mjs`; 158 pass when the pinned
  development-only jsdom tooling is installed (`tests/package.json`, jsdom
  24.1.3). `npm test` (`node --test tests/*.mjs`) also runs the guide-parity
  helper, registering 159 nodes. In a standalone extraction without jsdom the
  same population reports 159 registered, 154 passed and 5 explicit skips (four
  jsdom-dependent interaction cases and the canonical-contract render check);
  skips are never counted as passes. The suite covers domain vocabularies,
  fixtures, profile isolation, read-only adapter refusal rules, HTTP server
  behaviour, static structure, canonical contract provenance and export
  serialization.
- **Playwright browser suite** (`tests/browser/`): pinned
  `@playwright/test` 1.49.1 with a committed lockfile. It registers 56 tests
  across desktop and mobile projects (28 per project, including the download
  byte regression). `npm ci`, config module loading,
  the browser-independent server preflight and `playwright test --list`
  succeed in Arena. The owner executed all 56 cases against the earlier
  `33bc78c8` candidate: 48 passed, eight failed, zero retries. The corrected
  candidate requires a fresh complete owner-side browser run. Arena itself
  has no browser binary; discovery is not browser evidence.

`tests/canonicalContract.test.mjs` asserts the twenty-five-field inventory, the
six journey identifiers, required/optional/default distinctions, source pins and
byte equality of both canonical-contract copies.

The structural validator `validate_p3_01_r1.py` reports 41/41 checks, exit 0.
It is a source-analysis and manifest invariant check; it does not render the GUI
or exercise a browser.

## 27. Troubleshooting, versioning and release boundary

Common issues:

- **Port already in use** — set `PORT` to another loopback port.
- **Non-loopback host rejected** — this is intentional; the server has no
  public-bind override.
- **Missing value shown as “—”** — expected; absence is not zero.
- **Read-only profile unavailable** — expected; it stays disabled without a
  private isolated backend and isolation proof.
- **Browser tests skipped or unavailable** — the Node suites remain the
  dependency-free regression; browser qualification is reported separately and
  is not silently converted into a pass.

## 28. Causal export closure (R2-R1)

The export path uses one effective sensor-state projection. Sensor Studio
rendering, the local-override rule, the current-view snapshot, the JSON export
and the CSV export all consume `src/domain/sensorState.js`; the Download handler
passes the selected `sensorScenario` readings into `buildViewState()` instead of
letting the snapshot fall back to journey fixtures. A cleared override renders
and exports as `missing` with `value: null`; it is never labelled good-quality.
Baseline value, baseline quality, effective value, effective quality, freshness,
timestamp, provenance, local-override status and the synthetic marker remain
separate fields. `null`, `zero` and `false` stay distinct.

The application-level regression `tests/downloadRegression.test.mjs` boots the
committed `index.html` under pinned jsdom, selects Sensor Studio, cycles all six
scenarios, reads the rendered rows and selected-channel detail, applies and
clears a local override, then clicks the real Download JSON and Download CSV
controls. It captures the emitted Blob bytes, parses them and compares every
sensor leaf with the rendered effective state; it executes whenever jsdom is
installed and is never silently skipped. The Playwright spec
`tests/browser/download.spec.mjs` performs the same comparison over real
downloaded files; it remains unexecuted because no browser
binary is available in this environment.

Operational exports distinguish the full selected alert bundle from the
filtered record list (`recordCount`, `filteredRecordCount`, `timelineRecordCount`),
keep ventilation A/B outcomes independent with no aggregate verdict, preserve
irrigation delivery versus acknowledgement versus stop correlation, and carry
the complete eight-stage camera history with stage identifiers and availability.
The hash router now treats an empty or root hash as Overview, so browser
back/forward restores the preceding page instead of leaving it hidden; an
unrelated fragment does not displace the current page. Focused router controls
cover root, known, unknown and fragment hashes.

The canonical contract keeps its twenty-five-field inventory and six journeys;
its provenance block records that schema-required fields are not defaults,
conditional domain requirements are distinct from schema requirements, request
validation is distinct from downstream evidence eligibility, and nested
soil/weather/climate/irrigation constraints are labelled by scope rather than
inferred from fixtures.

Version identity is `0.1.0`, shared by `package.json` and `SHELL_VERSION` and
enforced by an automated consistency test. The version is a shell version, not a
production-readiness or backend-compatibility claim. Publication is restricted
to the P3 engineering-gui ref by normal fast-forward; no force-push, merge commit,
PR or tag is used, and no commit embeds its own SHA.

---

## Quick start — Egyptian Arabic

### شروع سريع (باللهجة المصرية)

المطلوب: Node.js 20 أو أحدث. مفيش أي حاجة لتثبيت حزم — المشروع بيشتغل كملف
HTML وفرق ES modules مباشرة.

```bash
cd engineering_gui
node serve.mjs
```

بعدها افتح المتصفح على `http://127.0.0.1:8080`.

لو عايز تشغل الاختبارات:

```bash
npm test
```

ملاحظات مهمة:

- الأرقام الافتراضية كلها افتراضية بعرض واجهة، ومفيش قياس فعلي. لا تستخدم أي
  قيمة من الصفحة في قرار زراعي.
- مصدر البيانات الافتراضي `MOCK` مش محادثي مع جهاز. `READ_ONLY_BACKEND`
  معطل عمدًا، وبفتحه هتظهر رسالة بيان بدل ما يتم أي طلب.
- التبديل EN/AR بيغير اتجاه الصفحة، والحسابات والأرقام بتبقى مقروءة.
- زر "Reset session-local scenarios" بيطلب تأكيد أولًا؛ Cancel بيحفظ كل
  حاجة، Confirm بيمسح فقط الحالة المحلية المؤقتة.
- صفحة الإعدادات فيها زرَي تصدير JSON وCSV؛ الملفات محلية بالكامل، وما
  بيشمل أي سر أو بيانات مالك.


### Mobile layout requalification (R2-R3)

On the prior exact `5b5d9834` candidate, owner-side Windows qualification with pinned Chromium revision 1148 completed 55/56 browser cases (desktop 28/28, mobile 27/28), and 159/159 Node/DOM nodes. The remaining mobile export case timed out because the wrapping sticky header and table elements intercepted the ordinary Apply local value click at 390 × 844. The focused CSS correction keeps the header in normal flow on small screens, constrains the Sensor Studio grid and editor, and preserves separate table scrolling. The existing download test now asserts document/editor horizontal fit and performs an ordinary, bounded click. These changes require actual fresh qualification; no corrected browser pass is claimed. All backend integration and acceptance boundaries are unchanged.


## Final independent MOCK qualification (2026-12-12)

Exact executable subject `027b690b70b0b466871a37ddebd801d43604d66d` (tree `06d24b73c37b62985e01087c8d52811694eccd0a`) completed 159/159 Node/DOM and 56/56 real Chromium browser tests, 28 desktop and 28 mobile, with zero retries, failures or skips. Independent Central reviewed the owner archive and accepted the bounded MOCK scope under delegated authority. Earlier pending or NOT_RUN notes in this guide describe historical campaigns, not the current accepted subject. `MOCK_LANE_ACCEPTED=true`; `FULL_BACKEND_INTEGRATION_ACCEPTED=false`; `PROJECT_ACCEPTED=false`; `PRODUCTION_READY=false`; `MERGE_AUTHORIZED=false`. READ_ONLY_BACKEND stays disabled. The authoritative P3 status and `P3_FINAL_MOCK_ACCEPTANCE.md` in the delivery root govern future integration. The documentation-only receipt does not alter the qualified executable or tests. No routine further owner-side qualification is required unless executable content changes.
