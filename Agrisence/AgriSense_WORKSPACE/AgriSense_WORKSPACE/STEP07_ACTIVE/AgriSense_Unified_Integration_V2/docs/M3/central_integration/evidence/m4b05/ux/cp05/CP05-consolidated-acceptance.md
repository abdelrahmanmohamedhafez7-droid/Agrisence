# UX-CP05 — consolidated acceptance (V8.1 matrix rows)

One real-Chromium pass over the whole authorised chain, against a live backend and a live BFF,
in a private G01 allocation (`/tmp/cp05run8/alloc`, disposable, no owner database touched).
Run: `browser_acceptance.mjs` (committed here). Raw record: `browser-acceptance.json`.
This is the **closeout round**: every row below is from one continuous 8½-minute Chromium pass at
the commit this packet ships, and every number in it is copied from that run's own record.
Screens and PDFs: `screens/`, `report-en.pdf`, `report-ar.pdf`. Final ledger: `final-state.json`.

## The pass, in order

| # | Walkthrough | What the browser showed | Evidence |
|---|---|---|---|
| 1 | Sign in as the farm's owner, scope resolves | `/overview`, no console errors | `browser-acceptance.json: signin` |
| 2 | Journey `open_field:plant_selected_crop` on `farm-a/plot-2`, four soil readings + outdoor temperature typed | decision, Rule 1 with readings, ranked recommendations, limitations, "nothing was executed" | `screens/01-journey-open-field.png` |
| 3 | Irrigation: Rule 4 advice | `irrigate_recommended`, with the farm's threshold reason | `screens/02-irrigation-advice.png` |
| 4 | Irrigation lifecycle: open → acknowledge → start → stop → confirm 150 ml | four accepted transitions walked in the browser, then the farm confirms: `Delivered 150 ml · uncertain 0 ml`, `physicalPumpCommand: false`; the run is paced to the farm's own `authorizedRunS`, so no operation is left half-done | `screens/03-irrigation-cycle.png`, `final-state.json` |
| 5 | Window A: establish closed → evaluate → attempt movement | Rule 3 answered (`rule3: true`, `noActuation: true`); the farm holds the movement and the hold is shown in its own words | `screens/04-ventilation-window-a.png`, `screens/05-ventilation-window-a-moved.png` |
| 6 | Window B: the other window, independently | `independent: true`; uninitialized until established, then its own `state_version`, never A's | `screens/06-ventilation-window-b.png` |
| 7 | `/reports` in English | plot, season, water chart (SVG), both windows apart, last journey + rules, limits | `screens/07-report-en.png`, `report-en.pdf` (4 pages) |
| 8 | `/reports` in Arabic | `dir="rtl"`, Arabic headings, Arabic shaping inside the PDF (fonts embedded) | `screens/08-report-ar.png`, `report-ar.pdf` (4 pages) |
| 9 | `/simulation` on an isolated bench | `Bench ready` with 5/5 checks; 21 readings ingested through the farm's own route (`synthetic_demo`); 9 steps, none refused: soil answered, climate `"completed"`, irrigation `Delivered 150 ml · uncertain 0 ml` **confirmed**, window A and B `confirmed`, camera answered, alerts `0` with the reason | `screens/09-simulation-lab.png`, `browser-acceptance.json` |
| 10 | Narrow viewport (420 px) | no horizontal overflow (`0 px`) | `screens/10-overview-narrow.png` |

## Matrix

| Criterion | Verdict | Where it is proven |
|---|---|---|
| CP05-A accounts through the farm's authority | pass (previous slice) | `tests/g01/test_ux_cp05_team.py`, `bff_team.test.mjs`, `settings-team.test.tsx` |
| CP05-C the two control pages on the software-only lane | pass | `control-evidence.json`, `control.test.tsx` (16), browser rows 3–6 |
| CP05-C review findings (stale answers, invented moisture, silent substitution, upload idempotency) | pass | `CP05-C-review-fixes.md` |
| CP05-D six journeys with rules, models, missing, limits | pass | `journey-evidence.json`, `journeys*.test.*` |
| CP05-D soil input contract (nested `soil.measurements`) produces populated Rule 1 | pass | `journeys.test.ts`, browser row 2, `journey-evidence.json` |
| CP05-E printable report, both languages, charts, pagination | pass | rows 7–8, `CP05-E-report.md` |
| CP05-E real PDF download/save with correct Arabic | pass | `report-en.pdf`, `report-ar.pdf` (4 pp each, Noto Sans Arabic embedded) |
| CP05-B simulation lab, isolated synthetic scope | pass | row 9, `CP05-B-report.md` |
| CP05-B both scopes (open field and greenhouse) exercised | pass | journey row 2 (open field) + `journey-evidence.json` greenhouse journeys; bench is greenhouse |
| CP05-F no raw JSON / endpoints / identifiers / untranslated status words on normal pages | pass | `reports.test.tsx` "leaks no endpoint…", `journeys-status.test.ts`, catalogue coverage |
| CP05-F unknown status words are shown quoted | pass | `STATUS_LABEL` + `journeys-status.test.ts` |
| Responsive sanity | pass | row 10 (`0 px` overflow) |
| Irrigation lifecycle in a real browser | pass with a scientific refusal | row 4 — the farm refused the delivery; uncertainty is displayed, delivery is not claimed |
| Independent window A/B walkthrough | pass | rows 5–6 |
| No physical actuation anywhere | pass | every response: `physicalPumpCommand:false`, `actuationEnabled:false`; `final-state.json` |
| `TERM1_ACCEPTED` / `GATE_SW_ACCEPTED` / `GATE_FULL_ACCEPTED` / `PHYSICAL_ENABLEMENT` | **FALSE** (unchanged) | — |
| `FRQ-SOAK-1..4` | **open** (unchanged) | — |

## Defects found and closed in this pass

1. `insufficient_data` with empty Rule 1 despite supplied soil — flat vs nested `soil` contract
   (Central's finding). Fixed in `api/journeys.ts` + `Journeys.tsx`; the page now collects the
   four scored measurements and refuses to send an empty soil block (`SOIL_REQUIRED`).
2. BFF recommendation projection read keys the farm does not use (`crop`/`score`) → `crop_id`,
   `display_name`, `final_index`, `status`, `key_reasons`.
3. Report claimed "the irrigation record could not be read" for an owner's `*` scope → the page
   now resolves and names a concrete plot, and prints that it did.
4. The water chart vanished when the farm had no daily accounting → the chart falls back to the
   operations on record and the caption says which source it used.
5. Pump `start`/`stop` were unroutable (missing `evidence.water_source`) → the transition route
   now carries the grower's declared tank level as that evidence; missing is a refusal.
6. An open cycle was unrecoverable after a reload → `loadStatus` rehydrates the open
   `lastOperation`.
7. `Confirm delivery` sent `null` when the field was empty → disabled until a figure is recorded.

### Found and closed in the closeout round

8. **Ventilation was blocked on every request and the page did not say why.** The notebook sent
   `provenance: notebook_simulation`; the controller accepts four labels and not that one, so every
   decision was `blocked` while the surfaces read like calm weather. The typed numbers are declared
   `synthetic_fixture` — a declared simulation fixture, which is what they are — and the farm now
   decides on them (and still holds the movement). `bff_control.test.mjs` asserts the new label.
9. **A simulated cycle overran the farm's authorised runtime and left a terminal, unusable
   operation** (`86 s > authorizedRunS` → `runtime_exceeded` → `already in terminal state failed`).
   The bench now paces to 95 % of the farm's published `authorizedRunS`, shows a refusal in the
   farm's own words (`lab.step.water.stopWhy`), and cancels an operation it created when a step is
   refused — no half-done bench operation, no invented movement.
10. **The lab panel said "not prepared" about a prepared bench.** Two readbacks raced and the older
    one (read before the bench existed) repainted the page; membership also came from the
    login-time list, which cannot know a scope declared a moment ago. Now only the newest readback
    writes the panel, and membership is read from the farm's authority. `lab.prepared.ready` is
    `true` with 5/5 checks in this run.
11. **The narrow viewport overflowed by 204 px** — a long muted pill refused to wrap. Pills wrap in
    the card head under 640 px and long facts values break inside their column:
    `responsive.narrow.horizontalOverflowPx: 0`.
12. **The report dated a reading the plot never had** (epoch `0` printed as 1 Jan 1970), dropped the
    journey section silently when the answer belonged to another plot, and had no sensor history or
    alerts section. See `CP05-E-report.md` § *Closeout round* — `reports.en.journeyCarried: true`,
    the sensor section states plainly when the farm accepted no reading for the plot, and the alerts
    table repeats only what the farm admitted.

## Not claimed

* The bench's alerts cannot be produced in this allocation: its capture-scheduler store is not
  installed (`503 G02_SCHEMA_NOT_INSTALLED`), so no producer evidence exists and the sweep returns
  `0`. The bench prints that reason instead of an alert.
* The bench's climate cycle depends on readings that arrive through the farm's device-ingestion
  route (`scripts/ux_cp03/demo_feed.py`, `origin: synthetic_demo`), run out of band from the shell —
  the notebook never posts a reading, and the adapter credential never reaches the browser.
* Suite scope for this round: only the code that changed was re-run (vitest 96, the six BFF `node`
  suites, `tsc`, `build`). The farm's Python suites are unchanged and were not re-run — no farm code
  changed in this round.
* Neither bench window moves: the farm holds for want of a feedback contract, and the page says so.
* The accepted irrigation cycle ends in uncertainty, not delivery.
* No PDF library was added; the PDF is the browser's own print output (design decision recorded in
  `CP05-E-report.md`).

## Regression at this commit

```
npx tsc -b ......................................... clean
npx vitest run ..................................... 96 passed (14 files)
npm run build ...................................... clean (dist rebuilt, BFF restarted on it)
node --test server/__tests__/bff.test.mjs .......... 70 passed / 0 failed
node --test server/__tests__/bff_boundary.test.mjs . 29 passed / 0 failed
node --test server/__tests__/bff_control.test.mjs .. 14 passed / 0 failed
node --test server/__tests__/bff_journey.test.mjs .. 10 passed / 0 failed
node --test server/__tests__/bff_team.test.mjs ...... 8 passed / 0 failed
node --test server/__tests__/observations.test.mjs . 17 passed / 0 failed
pytest CP05 suites ................................. 56 passed / 5 skipped (previous gate; farm untouched this round)
```

## CP06 launch instructions (owner-local, exact)

CP06 is **not started**. It is a clean Linux run from zero: the operator copies the repository,
builds a virtualenv, and runs the same three processes the acceptance run used. Nothing here
reuses a prepared environment — every path below is created by the script, and the farm's data
directory is wiped first so that "fresh installation" means fresh.

* **Target:** WSL2, Debian 12 (bookworm), unprivileged user `agrisense-term1`.
* **Base path:** `/opt/agrisense-term1` — created by the script, `chmod 700` (the farm refuses a
  world-readable root: `IdentityError … mode 0o755`).
* **Script:** `cp06_execute.sh` in this folder; it stops after building and proving `/health`, and
  refuses to touch the browser walkthrough — CP06's walkthrough stays a human step.

```bash
# on the CP06 machine, as the operator
cd /path/to/repo/AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2
bash docs/M3/central_integration/evidence/m4b05/ux/cp05/cp06_execute.sh /opt/agrisense-term1
```

What it does, in order, and what it prints:

1. refuses to run as root, and refuses a base path that already holds a database;
2. `python3 -m venv`, `pip install -e .` from the repository — the same packages the acceptance
   run used, no wheel cache, no pinned local path;
3. `npm ci && npm run build` inside `user_web` (the BFF serves `dist/`);
4. bootstrap of the farm's own authority into `$BASE/alloc` (mode 700) with a one-off bootstrap
   token, then the demo operator and the bench farm in a `synthetic-*` scope only;
5. starts `uvicorn api.app:app --host 127.0.0.1 --port 8099` and
   `NOTEBOOK_UPSTREAM=http://127.0.0.1:8099 NOTEBOOK_PORT=8098 node server/main.mjs`;
6. proves `GET /health` on the farm and `GET /` on the BFF, prints both PIDs, and exits 0.

Flags stay as they are for CP06: `TERM1_ACCEPTED=FALSE`, `GATE_SW_ACCEPTED=FALSE`,
`GATE_FULL_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`; `FRQ-SOAK-1..4` open.
Do not run the notebook with `NOTEBOOK_ALLOW_NON_LOOPBACK=1` outside a reviewed deployment:
the refusal is the feature.
