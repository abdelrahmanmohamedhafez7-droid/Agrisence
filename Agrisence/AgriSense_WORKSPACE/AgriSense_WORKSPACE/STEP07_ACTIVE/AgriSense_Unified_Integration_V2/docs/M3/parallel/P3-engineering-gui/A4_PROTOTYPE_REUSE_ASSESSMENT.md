# A4 Prototype Reuse Assessment

**Reference commit:** `40ed0c3f1f4e78f7914dbf7fd4ad4ca44febe2d9` (tree
`ab7ad16…`; parent `884d0ad…`, the A4 tested candidate).
**Assessment date:** 2026-12-12. **Method:** direct source reading plus execution
of the A4 conformance suite against a read-only extraction; no A4 file was
modified, merged, or cherry-picked.

## 1. Executive summary

The A4 prototype is a **high-quality, deterministic, fixture-only presentation
shell**. It is not a data layer, not an integration, and not a simulator of
physical behaviour. Its value is concentrated in (a) the twelve-view information
architecture, (b) the accessibility and defensive-coding discipline visible in
the markup and styles, and (c) the conformance harness that proves the shell
behaves deterministically.

It is **not reusable as-is** for any feature that needs live data, real
inference, persistence, or actuator-adjacent state. Every one of those is
deliberately absent by design (`FIXTURE_ONLY`, `PHYSICAL_ACTUATION =
NOT_AUTHORIZED`).

The correct reuse strategy is **selective**: carry over the view taxonomy and the
presentation discipline; rebuild the data layer; do not carry over the fixture
data as though it were evidence.

## 2. What was verified, and how

| Check | Command | Result |
|---|---|---|
| Deterministic bundle regeneration | `python3 conformance/check_gui_prototype.py <a4> <backend>` | `checks_run=563 failures=0`, exit 0 |
| Negative-control self-test | same + `--self-test` | 4/4 controls detected (`pristine copy passes`, `banner-removal detected`, `bundle tamper detected`, `nav-view removal detected`) |
| DOM-stub runtime proof | `node conformance/tools/gui_smoke_test.cjs <a4>` | `checks=81 failures=0`, exit 0 |
| Bundle hash | `sha256sum fixtures/bundle.js` | `c93e6cf0ec4801dbfbd3be745400461c82af3efa276dd89e49624cabb7de5c7b`, matching the manifest's recorded output hash |
| Manifest input hashes | checker re-hash of 60 recorded inputs | all matched |
| Source-bytes preservation | `sha256sum` of `index.html`, `styles.css`, `app.js` | `84520258…`, `0f3cbc68…`, `87ce5f75…` (see `SOURCE_PROVENANCE.json`) |

The 563-check result is the A4 author's own conformance suite, not an
independent audit. It proves internal consistency of the A4 artefact set; it
does not prove that the views correspond to backend behaviour.

## 3. View taxonomy (12 views)

The prototype renders twelve client-side views from `window.A4_GUI_BUNDLE`:

| # | View | What it shows | Data origin in A4 |
|---|---|---|---|
| 1 | Dashboard | headline status cards | fixture |
| 2 | Environment | climate readings | fixture |
| 3 | Sensor detail | per-channel values | fixture |
| 4 | Journey / workflow | journey summary | fixture |
| 5 | Journey run | step-by-step execution | fixture |
| 6 | Irrigation | dose and accounting | fixture |
| 7 | Ventilation | window state | fixture |
| 8 | Camera | capture status | fixture |
| 9 | Alerts | incident list | fixture (G04 marked PLANNED) |
| 10 | Model diagnostics | model versions | fixture |
| 11 | Component registry | component versions | fixture |
| 12 | Settings | read-only configuration | fixture |

The taxonomy maps cleanly onto the nine functional areas in the P3-01 feature
matrix (`FEATURE_CONTRACT_MATRIX.json`). That mapping is the strongest argument
for reuse: the view structure is consistent with the journey and subsystem
boundaries already established in V3/V4.

## 4. Reusable elements

### 4.1 Information architecture

The separation between "journey" views (4–5) and "subsystem" views (6–9) is
sound. It keeps the six journeys legible without forcing every subsystem into
every journey, and it gives the operator a stable place to look for irrigation,
ventilation, and camera state regardless of journey.

### 4.2 Defensive DOM handling

`app.js` writes fixture data through `textContent` and `setAttribute`; it does not
use `innerHTML` with fixture-derived strings. Every control is
`type="button"` with `data-sim="preview"`. There is no `<form>`, no file input,
and no inline event handler. The event log is capped at 60 entries. These are
correct defaults for a future implementation and should be preserved as a
hard rule.

### 4.3 Accessibility baseline

`styles.css` provides `:focus-visible` outlines, `prefers-reduced-motion`
handling, a skip link, semantic landmarks, and a responsive breakpoint at 720 px.
`index.html` carries a static `fixture-banner` above `<main>` so that no
fixture value can be mistaken for live data. These are worth keeping.

### 4.4 Conformance harness pattern

`check_gui_prototype.py` is structured as numbered check families with a
`--self-test` mode that proves the checker detects deliberate regressions. That
pattern — *a conformance suite that must fail when it should* — is directly
portable to a future implementation checkpoint. The Node DOM-stub smoke test is
a useful complement where a real browser is unavailable.

## 5. Non-reusable elements

### 5.1 The fixture bundle is not evidence

`fixtures/bundle.js` is a 127,581-byte synthetic bundle. Its manifest records 57
endpoints, 54 F01 vectors, 52 fixtures, 13 scenarios (J1–J6 plus seven
`fault-*` scenarios) and 12 views, with `deterministic: true` and 60 recorded
input hashes. Those hashes prove the bundle is reproducible; they say nothing
about whether the values correspond to real conditions. Reusing the bundle as a
data source would launder synthetic numbers into a production-looking UI.

### 5.2 No network layer

The prototype has no `fetch`, no `XMLHttpRequest`, and no `WebSocket`. Scenario
selection only highlights and filters fixtures and navigates; it never issues a
request. That is the correct behaviour for a fixture-only shell and the wrong
behaviour for a live view. A future implementation must add a real transport
layer, and that layer is a new attack surface requiring its own review.

### 5.3 No inference

The prototype does not call any model. Disease-related views render fixture
results. Any future wiring to `/api/v1/disease/predict` must keep inference
results visually and semantically distinct from fixture results; otherwise the
UI would present a synthetic label as a model output.

### 5.4 No actuator-adjacent state

`PHYSICAL_ACTUATION = NOT_AUTHORIZED` is explicit in the README. The prototype's
pump and ventilation views show states; they do not create operations. That is
appropriate for a discovery artefact and must remain true for any view that
displays real operations: displaying an operation is not the same as issuing
one.

### 5.5 Missing G04 and G03 surfaces

The alerts view exists but G04 (fault/alert engine) is `PLANNED`; the camera view
exists but G03 (capture admission) is `BLOCKED`. The prototype renders the *shape*
of these features without an implementation behind them. A future implementation
must not treat the presence of a view as evidence that the feature exists.

## 6. Reuse decision per element

| Element | Decision | Rationale |
|---|---|---|
| Twelve-view taxonomy | **Adopt, adapt** | Consistent with V3/V4 subsystem boundaries. |
| `fixture-banner` pattern | **Adopt** | Prevents synthetic/live confusion; generalizes to a mode indicator. |
| `textContent`-only rendering | **Adopt as a hard rule** | Eliminates an XSS class by construction. |
| `type="button"` + `data-sim="preview"` | **Adopt** | Prevents accidental form submission; makes simulation intent explicit. |
| Skip link, focus styles, reduced motion | **Adopt** | Low cost, measurable accessibility value. |
| 720 px breakpoint | **Adopt** | Matches the stated small-screen constraint. |
| `fixtures/bundle.js` contents | **Do not adopt** | Synthetic data; would misrepresent provenance. |
| Fixture manifests and hashes | **Keep as reference** | Useful for testing a future fixture layer, not for production data. |
| Scenario names (`fault-*`) | **Adopt as test-case names** | They already describe fault scenarios; useful in the test matrix. |
| Inline SVG / icon set | **Adopt selectively** | Presentational only; no semantic dependency. |
| `app.js` control wiring | **Do not port** | Coupled to fixture object shapes; would need rewriting against real API schemas. |

## 7. Specific technical observations

* **Bundle shape.** `window.A4_GUI_BUNDLE` is a single global object. A future
  implementation should replace it with typed, per-endpoint responses so that a
  single stale or partial payload cannot blank an entire view.
* **No error states.** The prototype models success paths and a few documented
  500 fixtures, but there is no general error boundary. A live client needs one.
* **Scenario selection is not execution.** Clicking a scenario highlights
  fixtures; it does not run anything. Any future "run" control must be labelled
  and must produce an auditable request, not just a visual transition.
* **Version strings.** The prototype displays fixture version strings. In a live
  view these must come from `/api/v1/components` and `/api/v1/models/crops`,
  not from a bundle constant.
* **Timing.** The prototype has no clock. A live view needs explicit timestamps
  and a stated freshness policy; otherwise "live" is ambiguous.

## 8. Effort and risk estimate (qualitative)

| Work item | Relative size | Principal risk |
|---|---|---|
| Rebuild the data layer against real schemas | Large | Schema drift between views and endpoints. |
| Port view taxonomy and styling | Medium | Visual regressions with no browser test available here. |
| Add error boundaries and empty states | Medium | Silent failure being rendered as "no data". |
| Add mode separation (read-only vs simulator) | Medium | Mode confusion between synthetic and measured values. |
| Wire inference behind a distinct state | Small–medium | Fixture result being mistaken for inference. |
| Extend conformance harness to real data | Medium | The harness's determinism assumptions may not survive a live backend. |

No numeric estimate is offered. Discovery did not measure implementation
throughput, and inventing a number would violate the no-placeholder rule.

## 9. Non-claims

* This assessment does not certify the A4 prototype as production-ready, and it
  does not certify it as unsuitable for everything; the per-element decisions in
  §6 are the actual output.
* The 563-check conformance result is A4's own suite, not an independent audit.
* No browser rendering was observed; the smoke test is a DOM-stub execution.
* Nothing here authorises merging or cherry-picking A4. The prototype remains at
  its immutable commit.
