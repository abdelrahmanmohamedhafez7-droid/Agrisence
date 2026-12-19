# GC-M4-B05-S01 — integrated qualification (CP04)

Scope: the adopted P3 engineering shell under `engineering_gui/`, integrated with the
actual AgriSense backend over its supported HTTP boundaries. No backend source was
modified in this milestone (`changed_paths_outside_engineering_gui: []` in
`evidence/m4b05/cp04/RUN_IDENTITY.json`).

## 1. What was run

| Suite | Command | Result | Evidence |
|---|---|---|---|
| Unit + DOM | `npm test` in `engineering_gui/` (193 JUnit cases, `node --test tests/*.test.mjs`) | **0 failures, 0 skipped** | `evidence/m4b05/cp04/junit-engineering-gui-unit.xml` |
| Real browser | `npm --prefix tests/browser run qualify:backend` (24 cases) | **0 failures, 0 skipped** | `evidence/m4b05/cp04/junit-backend-qualification.xml` |
| Runtime identity | launcher start + `RUN_IDENTITY.json` | backend 1.2.4, isolated allocation | `evidence/m4b05/cp04/RUN_IDENTITY.json` |

The unit runner reports 195 assertions across 193 JUnit test cases (two top-level tests
register nested assertions under one case). Both numbers come from the same run.

Browser: Playwright 1.49.1 driving Chromium 131 (`@sparticuz/chromium`), headless, one
worker, against the studio process the operator runs. The suite is not a smoke test: it
fails if a route disappears, if a page throws, if a disabled control becomes clickable,
or if a credential appears in a downloaded file.

## 2. Requirement → case map

| Requirement | Case |
|---|---|
| MOCK is fixtures only and touches no API endpoint | `MOCK is the default profile and makes no backend request` |
| Profiles are unmistakable and availability is measured | `availability is measured: SIMULATION is offered, monitoring is refused with its reason` |
| Authenticated connection through supported boundaries | `SIMULATION is served by the actual backend through the verified session` (roles, `session_id`) |
| Nine pages integrated, no page error | `all nine pages render in SIMULATION without a page error` |
| Explicit disabled reasons per page | `each page states which of its controls reach the backend` |
| EN/AR + light/dark preserved | `Arabic and dark mode survive the profile-aware rewrites on every page` |
| Six journeys execute with backend correspondence | `J1–J6 execute through the real workflow service and report their provenance` |
| Editable synthetic inputs, no fabrication | `synthetic inputs are editable, validated and never silently clamped` |
| Ingestion through the trusted-adapter boundary | `the synthetic six-reading window is accepted by the backend` |
| Inference on a real upload, refusal is real | `approved inference runs on a real upload and refuses a contentless frame` |
| Negative authentication | `an anonymous caller is refused by the backend itself` (401, service's own text) |
| Negative scope | `an unknown simulated operation is a 404 and writes nothing` (count before == after) |
| Device authority cannot be forged by a caller | `a device-authority route refuses a caller-supplied device header` |
| Scope is a server decision | `scope is the backend's decision: no client scope claim is ever sent` |
| Monitoring is request/response, not polling | `the studio does not poll: an idle view makes no further requests` (8 s idle, 0 requests) |
| R1–R5 provenance is read, not remembered | `R1-R5 provenance is read from the service, not remembered` |
| Alert ack/resolve ≠ notification status, both absent | `alert acknowledgement and notification delivery are absent, not faked` |
| Camera lifecycle honesty | `the camera lifecycle names every stage it cannot serve` |
| Sim-only reset with stated scope | `the backend reset states its scope and only clears the readings buffer` |
| Evidence export with digest, no credential | `session evidence downloads with a digest and no credential` |
| No silent fixture fallback | `a transport failure surfaces an error and never falls back to fixtures` |
| Cross-profile isolation | `switching back to MOCK leaves no backend datum behind` |
| A6 storage reconciliation | `the studio writes nothing to browser storage` |
| Credential absence | `no credential reaches browser code or browser storage` |

## 3. Findings the qualification produced (and what was fixed)

1. **A 60-second module cache hid source edits.** `serve.mjs` served `src/**` with
   `public, max-age=60`; a browser run could execute yesterday's module while the tree
   said otherwise. Source is now `no-store` (images keep a cache). This is why the first
   browser passes were green on screen and wrong underneath.
2. **The camera panel lost a staged file when a refresh replaced the panel.** The file is
   now kept as a `File` object across renders, and the run path reads the live input when
   present.
3. **Typed synthetic values were reset by a re-render after a refusal.** Staged values
   now survive; only "Restore declared defaults" resets them.
4. **The failure view had no way back to the backend.** It offered only "Return to MOCK
   fixtures", which is a deliberate downgrade, not a recovery. It now offers "Retry this
   source now" beside it; neither happens automatically.
5. **The ventilation page crashed on a non-array variant value** (`window.history is not
   iterable`) because a note was smuggled into the window-variant map. The map now holds
   arrays only, and the note has its own key.
6. **Diagnostics and overview asserted things that had become false** ("not performed",
   "loaded in this shell: no", "no browser engine"). They now report measured values and
   name the boundary that produced them.

## 4. Negative controls actually observed

| Control | Observed |
|---|---|
| Anonymous `GET /api/v1/g01/me` | 401 with the service's own "bearer session token" text |
| Unknown operation transition | 404, and the operation count is unchanged afterwards |
| `x-agrisense-device-node` on a trusted-adapter route | refused (401/403/422); nothing accepted |
| Contentless upload to `/disease/predict` | 422 refused before inference |
| Transport cut at the browser | error surfaced, profile unchanged, no fixture value in the view |
| Idle view for 8 s | zero API requests (no polling, no timers) |
| Disabled ack/resolve/notify controls | clicking changes no text and writes nothing |

## 4.5 Focused backend regression (no backend file was modified)

Because `changed_paths_outside_engineering_gui` is empty, the regression is a
compatibility check rather than a re-verification of the backend:

```bash
python -m pytest -q tests/test_api_smoke.py tests/test_core_lifecycle_unified.py \
  tests/test_f02_b3_2_feature_compatibility.py tests/test_invalid_irrigation_readings.py
# 43 passed
```

Output: `evidence/m4b05/cp04/focused-regression-backend.txt`.

`tests/test_f02_b4_ingest.py` was run as well and reports **40 passed, 1 failed**:

```
test_repository_database_is_never_created_by_ingress
AssertionError: an unexpected repository default database exists at
<lane>/data/agrisense_state.sqlite3.
Stopping: it is preserved untouched and must be reported, not deleted, renamed or migrated.
```

This is the project's own "stop and report" invariant firing, not a code defect, and it is
reported exactly as the invariant requires:

- The file is **gitignored and untracked** (`git status` is clean); it is not part of any
  commit in this milestone.
- It predates every commit of this milestone (created 13:54, first milestone commit 15:14)
  and was produced by a pre-CP00 probe of the backend with default environment, not by the
  studio.
- The studio launcher pins its own allocation and never writes there: the running backend
  uses `AGRISENCE_G01_DB=<state>/g01/authority.sqlite3` and
  `AGRISENSE_DB_PATH=<state>/app.sqlite3` under `/tmp/m4b05/state` (verified by inspection
  of the launcher and of the live allocation).
- **It was not deleted, renamed or migrated.** Disposition is a Central decision; the
  evidence needed to make it is above.

Output: `evidence/m4b05/cp04/focused-regression-ingest-invariant.txt`.

## 5. A6 reconciliation

The milestone introduced **no new persistent store**. The studio writes exactly one
browser key, `agrisense.theme` (a display preference inherited from the adopted shell);
no credential, scope, alert, reading or profile state is written to `localStorage`,
`sessionStorage` or IndexedDB. Server-side, the only durable store touched is the
existing backend allocation under `/tmp/m4b05/state`, created by the existing G01/G02
provisioning path.

## 6. Reproduction

```bash
cd engineering_gui
npm run qualify                      # prints studio + backend URLs
npm test                             # 193 JUnit cases

cd tests/browser                     # install once: npm install
STUDIO_URL=http://127.0.0.1:<studio> \
BACKEND_URL=http://127.0.0.1:<backend> \
JUNIT_OUT=<path>/junit-backend-qualification.xml \
npm run qualify:backend              # 24 cases
```

Offline sandbox note: Playwright's browser download can be blocked. The suite then uses
`@sparticuz/chromium` with `CHROMIUM_PATH` and, for that packaged build only,
`CHROMIUM_LIBS` pointing at its decompressed NSS libraries. A normal Playwright install
needs neither variable. See `engineering_gui/tests/browser/README.md`.

## 7. What this does not establish

- No physical enablement: no device, broker, MQTT topic or actuator was contacted.
- Real-hardware monitoring remains **unavailable** (no enrolled hardware), and that is
  asserted rather than worked around.
- `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`, `TERM1_ACCEPTED=FALSE`,
  `PHYSICAL_ENABLEMENT=FALSE` are unchanged by this record.
- `FRQ-SOAK-1..4` remain open obligations for release qualification; nothing here is a
  soak result.
