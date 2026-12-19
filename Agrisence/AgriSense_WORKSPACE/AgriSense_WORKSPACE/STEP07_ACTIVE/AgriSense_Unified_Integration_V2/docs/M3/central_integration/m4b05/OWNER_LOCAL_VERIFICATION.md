# GC-M4-B05-S01 — owner local verification (CP05)

Everything below runs on one machine. No hardware, no broker, no cloud account, no
Flutter toolchain. If a step asks for a credential, it generates one locally; nothing
secret is committed.

## 1. Prerequisites

| Requirement | Check | Notes |
|---|---|---|
| Node.js ≥ 20 | `node -v` | Tested on v22.22.3 |
| Python 3.12 with the backend's dependencies | `<venv>/bin/python -V` | The qualified runtime is `/tmp/p1-runtime2.BQRYcsVB/venv/bin/python` (3.12.12). The runbook's `.venv` does not exist; do not expect it. |
| A port pair free | — | The launcher picks free ports itself and prints them |
| `engineering_gui/tests/node_modules` (optional) | `npm --prefix tests install` | Only needed for the DOM tests |
| `engineering_gui/tests/browser/node_modules` (optional) | `npm --prefix tests/browser install` | Only needed for the browser qualification |

## 2. Start and stop

```bash
cd engineering_gui
npm run qualify
```

The launcher:

1. creates an isolated allocation (`AGRISENSE_STUDIO_STATE`, default `/tmp/m4b05/state`);
2. provisions a local operator account at `0700/0600` (owner-only) **outside Git** using
   the existing `G01Authority.authenticate` path — no secret is written to the repository;
3. starts the backend on a free loopback port and waits for `/api/v1/health`;
4. starts the studio on another free loopback port and prints both URLs.

```
[studio] Engineering Studio:  http://127.0.0.1:<studio>
[studio] Backend (proxied):   http://127.0.0.1:<backend>
[studio] Profiles: MOCK (fixtures) · SIMULATION (this backend) · MONITORING (unavailable: no hardware)
```

Stop with `Ctrl+C`: the launcher stops both processes. Nothing is left listening.

To run only the studio against an already-running backend:

```bash
AGRISENSE_API_ORIGIN=http://127.0.0.1:<backend> node serve.mjs
```

With `AGRISENSE_API_ORIGIN` unset the proxy answers **503**, and with the backend down it
answers **502 `"fallback": "none"`**. In neither case does the studio serve fixtures as if
they were backend data.

## 3. What the three profiles mean

| Profile | Data | Writes | Truth claim |
|---|---|---|---|
| **MOCK** | historical fixtures | none, ever | "nothing here is measured or executed" |
| **SIMULATION** | the actual backend, isolated allocation, synthetic inputs | J1–J6 evaluate, reading ingestion, upload inference, readings-buffer reset | results are the backend's; inputs are declared synthetic; no physical command |
| **REAL HARDWARE MONITORING** | the actual backend, read-only | refused before the request is sent | requires genuine enrolled hardware; **unavailable here**, with the reason shown |

There is no automatic fallback between them. If the backend is unreachable the studio
shows the error and offers two explicit choices: retry the same source, or switch to MOCK.

## 4. Walkthrough (about ten minutes)

1. Open the studio URL. The header reads **MOCK**; the banner says fixtures only.
2. Switch the profile selector to **SIMULATION**. The banner becomes
   *SIMULATION · actual backend · durable simulation state · synthetic inputs · no physical command*.
   **MONITORING** is disabled; hover it to read why.
3. **Overview** — system health, buffer count, resilience table. Note `actuation: false`.
4. **Sensor Studio** — ten editable declared values. Type `2450` into air temperature:
   the send is refused with the range, and nothing is sent. Fix it, press
   *Clear the in-memory buffer*, then *Send six synthetic readings* → `HTTP 200`.
5. **Journeys** — run all six (`#run-open-field-…`). Each shows `HTTP 200`, the
   `scenario_id` and the `environment` the service chose. The engine sequence below the
   list is the service's own plan (`GET /api/v1/workflow/plan`).
6. **Diagnostics** — R1–R5 provenance with the active identities
   (`rule2_comprehensive_v3`, `team-v1.2.4-patch01`, …), approval states, the scheduler's
   own `503 G02_BINDING_MISMATCH` answer, and the dependency inventory.
7. **Irrigation** — the simulated operation the backend holds; water quantities are
   `null` because no delivery is confirmed. Nothing here claims a litre was delivered.
8. **Ventilation A & B** — one record per window, position marked unconfirmed.
9. **Camera** — lifecycle table: not commissioned, no heartbeat, no capture route, upload
   only. Choose a PNG and run inference: the verdict, model version and
   `validation_blocked_development_only` status come from the service.
10. **Alerts** — the read-only G01 audit sequence, plus three controls that are
    deliberately disabled with their reasons (acknowledge, resolve, notify).
11. **Settings** — profile table, *Refresh source now*, *Clear the readings buffer* (with
    its exact scope and a confirmation), and *Download session evidence (JSON)*.
12. Press the Arabic toggle and the dark toggle: every page keeps working in RTL/dark.

## 5. Evidence export

Settings → **Download session evidence (JSON)** produces
`agrisense-session-evidence-<profile>-<timestamp>.json` containing: active profile, proxy
availability, roles and memberships, endpoints used, health, scheduler status, model and
actuation flags, the action log with HTTP statuses, provenance, stated limits, and a
SHA-256 over the payload. It contains no token, cookie, password, filesystem path or owner
data — the browser suite asserts that by scanning the downloaded file.

Attach that file to any review instead of a screenshot: it can be diffed and its digest
verified.

## 6. Troubleshooting

| Symptom | Cause | Action |
|---|---|---|
| Profile selector offers only MOCK | proxy not configured, or session not authenticated | Check `GET /api/v1/__gui/session`; restart via `npm run qualify` |
| `503` from `/api/**` | `AGRISENSE_API_ORIGIN` unset | Start through the launcher, or set the variable |
| `502` with `"fallback": "none"` | backend process is down | Restart it; the studio keeps showing the error until you retry |
| Ingestion answers `202 buffer_restarted` | readings arrived faster than the 300 s ± 6 s cadence | Clear the buffer, then send a window; this is the backend's rule, not a defect |
| `422` listing missing features | a partial feature set was sent | Send all ten features; the studio's window always does |
| Ventilation shows `uninitialized` | the window has not been initialized in this allocation | Expected in a fresh allocation; no position is invented |
| Monitoring profile disabled | no enrolled hardware | Expected. The reason is shown; it is not a bug to work around |
| Browser suite cannot find Chromium | Playwright download blocked | Use `CHROMIUM_PATH` + `CHROMIUM_LIBS` as in `tests/browser/README.md` |

## 7. Simulated versus physical, stated once

- Every reading in this build is either a fixture (MOCK) or a value you declared
  (SIMULATION). Nothing is measured from a plant, a soil probe or a tank.
- No CO₂ ppm, PPFD, tank level, window position, actuator feedback or camera capture is
  shown, because Hardware V3.1 cannot supply them. Their absence is rendered as missing,
  never as zero and never as "estimated".
- Irrigation and ventilation are *simulations*: the backend records intent and simulated
  state; no water flows and no window moves.
- A model prediction is not an authorization, and a recommendation is not a command.
  Nothing in this build issues a physical command.

## 8. Actual evidence from this milestone

| Item | Value |
|---|---|
| Branch / commit | `arena/92fe256e-agrisence` (see `git log --oneline -1`) |
| Unit + DOM | 193 JUnit cases, 0 failures, 0 skipped |
| Real browser | 24 cases, 0 failures, 0 skipped |
| JUnit files | `docs/M3/central_integration/evidence/m4b05/cp04/` |
| Runtime identity | `.../cp04/RUN_IDENTITY.json` (branch, commit, toolchain, runtime flags) |
| Qualification write-up | `docs/M3/central_integration/m4b05/CP04_INTEGRATED_QUALIFICATION.md` |
| Checkpoint ledger | `docs/M3/central_integration/m4b05/M4_B05_S01_RECORD.md` |

Standing flags, unchanged: `GATE_SW_ACCEPTED=FALSE`, `GATE_FULL_ACCEPTED=FALSE`,
`TERM1_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`. `FRQ-SOAK-1..4` remain open.
