# A4-04 Engineering GUI Prototype (`gui-prototype/`)

Status: **GUI_PROTOTYPE_FIXTURE_ONLY** · Lane: A4 · Offline static HTML/CSS/JS,
zero network I/O, no framework, no build step.

This is the isolated, non-actuating engineering GUI prototype prepared by the
A4 integration lane from the frozen R12 baseline
`d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d`, per handoff doc §A4-04 and
[V4 §7.3](../../../AGRISENSE_MASTER_ENGINEERING_PLAN_V4_BACKEND_INTEGRATION.md)
(M4-B05). The real engineering GUI's framework/location still requires owner
approval; this prototype does not pre-empt that decision and duplicates no
Flutter or firmware project.

## Run it (offline)

Open `index.html` directly in a browser (works from `file://` — the fixture
bundle is loaded via a plain `<script>` tag, never `fetch`), or serve the
directory statically:

```bash
python3 -m http.server 8123 --bind 0.0.0.0 --directory <a4_dir>/gui-prototype
```

No backend, no broker, no internet access is used or required.

## Persistent fixture-only indicator

A sticky, high-contrast banner ("FIXTURE-ONLY PROTOTYPE — simulated lane-local
fixture data — NO live backend — NO physical actuation") is present in the
static HTML on every view, plus per-fixture `FIXTURE_ONLY` badges, dashed
`SIM` buttons, and a simulation event log that records every interaction as a
preview that sent nothing. No fake inference or measurement is presented as
actual anywhere: all displayed values come from the generated fixture bundle
and carry their `source_evidence` (file:lines@baseline).

## The 12 views (handoff mapping)

Handoff §A4-04 view list → this prototype's views (view ids in `bundle.js`):

| # | Handoff item | View id | Data authority fixtures |
|---|--------------|---------|-------------------------|
| 1 | device/sensor onboarding | `onboarding` | mock-health, mock-integration-status + F01 identity/vector summary + sensors endpoints |
| 2 | quality/freshness | `quality-freshness` | pos-readings-batch-6, neg-cycle-stale-buffer, neg-readings-batch-empty, mock-readings-batch-202-restart |
| 3 | history | `history` | pos-readings-batch-6, mock-readings-batch-202-restart, neg-readings-batch-empty |
| 4 | six journeys | `journeys` | pos-j1…pos-j6, pos-j6-irrigation-block, pos-pre-planting-open-field, mock-workflow-plan, mock-workflow-evaluate-j2-rank + J1–J6 preset buttons |
| 5 | soil/climate | `soil-climate` | pos-j1/j3/j4/j6, mock-workflow-monitor-disease-unavailable |
| 6 | irrigation advice | `irrigation-advice` | pos-j6-irrigation-block, mock-irrigation-state-get, neg-irrigation-state-missing-token, neg-cycle-stale-buffer |
| 7 | irrigation accounting | `irrigation-accounting` | pump fixtures (pos-pump-create, pos-pump-transition-acknowledge, pos-confirmed-dose, mocks + 7 negatives) + pump_simulation_lifecycle/water_accounting state maps + pump_a/pump_b |
| 8 | windows A/B | `windows-ab` | pos-vent-initialize-window-a, neg-vent-measurement-bool-value, neg-vent-transition-unsupported-event + vent_simulation_lifecycle + vent_a/vent_b |
| 9 | camera receipt/disease inference/Rule5 | `camera-disease` | disease negatives + monitor mocks (with-disease / disease-unavailable / no-image) + documented sanitized 503 + disease_pipeline state map + F01 image vectors |
| 10 | alerts | `alerts` | documented internal-failure fixtures (500/500/503) + mock-health; **no R12 alert endpoint** — M3-G04 PLANNED is shown explicitly |
| 11 | component registry/lifecycle | `registry-lifecycle` | mock-components, mock-integration-status, mock-health; PREVIEW ONLY (no upload/activation controls exist) |
| 12 | system health | `system-health` | mock-health, mock-integration-status, mock-components (actuation_enabled=false, esp32_connected=false fixture truths) |

Every view also shows: referenced R12 endpoints with their A4-01 static
inventory status badges, science/authority caveats (lux ≠ PPFD, MQ-135 ≠ CO2,
no tank % from floats, flow volume ≠ rate, servo command ≠ position, pump
command ≠ delivered volume, JPEG ≠ inference, recommendation ≠ delivery),
logical A/B resource tables, accepted-F01 vector summaries, and PLANNED
future-surface references (exact inventory names).

## Scenario runner

The scenario selector (header bar) offers **J1–J6 journey presets** plus seven
fault scenarios (`fault-stale`, `fault-unavailable`, `fault-auth-denied`,
`fault-scope-mismatch`, `fault-internal`, `fault-unsupported`,
`fault-invalid-boolean`), each mapping only onto preexisting accepted
fixtures. Selecting a scenario locally highlights its fixtures
(`in-scenario`), dims the rest, navigates to the first affected view, and
logs a simulation-preview line. It sends nothing.

## Data authority & bundle generation

`fixtures/bundle.js` is **generated exclusively** from lane-local canonical
fixtures — it is never hand-edited and no fixture data is copied into the GUI
sources:

- `packages/flutter/fixtures/{positive,negative,documented,mocks}/*.json` (52)
- `packages/flutter/fixtures/EXPECTED_OUTCOMES.json`, `journey-map.json`,
  `state-mapping.json`, `endpoints/flutter-endpoint-inventory.json`
- `packages/embedded/resource-ids.json`, `packages/embedded/contract-coverage.json`
- `interface-inventory.json` (A4-01: planned/blocked entries)
- `contracts/f01/vectors/v2/vectors.json` (read-only compact id/version/outcome
  summary; the GUI never re-canonicalizes — no second JCS authority)

Regenerate (deterministic — byte-identical output for unchanged inputs):

```bash
python3 conformance/tools/build_gui_bundle.py <a4_dir> <backend_root>
```

`fixtures/bundle-manifest.json` records sha256+bytes of every input (60
sources) and of the generated bundle.

## Conformance check

```bash
python3 conformance/check_gui_prototype.py <a4_dir> <backend_root>
python3 conformance/check_gui_prototype.py <a4_dir> <backend_root> --self-test   # negative controls
node conformance/tools/gui_smoke_test.cjs <a4_dir>                                # runtime render proof (Node DOM stub)
```

The checker (stdlib-only) verifies: file presence; 12 views in nav/sections/
bundle/README; persistent banner in static HTML; zero network constructs
(no `fetch`/XHR/WebSocket/remote URLs in any runtime file); bundle freshness
(regeneration byte-compare + input hash verification against disk); all
fixtures `FIXTURE_ONLY`; scenario coverage J1–J6 + faults with resolvable
fixture ids; simulation-only controls (all buttons `type="button"`,
`data-sim="preview"`, no forms/file inputs); forbidden physical-authority
claim phrases absent; accessibility basics (lang, skip link, landmarks,
labels, aria-live, focus-visible, reduced-motion, viewport). Exit code is
nonzero on any failure. `--self-test` proves the checker fails on corrupted
copies (negative control).

## Limits (recorded, not hidden)

- FIXTURE_ONLY: no live API, no real data, no inference. Disease/health values
  are fixture content, never presented as actual measurements.
- PHYSICAL_ACTUATION = NOT_AUTHORIZED: no pump/window/servo control exists;
  the R12 baseline has actuation disabled and Gate D is NOT_VERIFIED.
- No rule/controller math is duplicated here: every value is rendered as
  delivered by fixtures; science limits are quoted, never recomputed.
- No component upload/activation/replacement/rollback affordances (G05
  PLANNED); registry view is inspection-preview only.
- Alerts have no R12 surface; the view states M3-G04 PLANNED explicitly.
- Framework/location approval for the real GUI (V4 §7.3, M4-B05) is pending
  owner decision. The real GUI must later call the existing domain/API once
  reviewed and must not recalculate scientific rules.
- No Flutter/Dart or firmware duplication; this is a static prototype only.
