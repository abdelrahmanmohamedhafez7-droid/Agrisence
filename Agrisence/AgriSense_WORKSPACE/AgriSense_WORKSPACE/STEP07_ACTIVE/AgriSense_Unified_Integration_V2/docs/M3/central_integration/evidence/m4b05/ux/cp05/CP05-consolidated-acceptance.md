# UX-CP05 — consolidated acceptance (V8.1 matrix rows)

One real-Chromium pass over the whole authorised chain, against a live backend and a live BFF,
in a private G01 allocation (`/tmp/cp05run/alloc`, disposable, no owner database touched).
Run: `browser_acceptance.mjs` (committed here). Raw record: `browser-acceptance.json`.
Screens and PDFs: `screens/`, `report-en.pdf`, `report-ar.pdf`. Final ledger: `final-state.json`.

## The pass, in order

| # | Walkthrough | What the browser showed | Evidence |
|---|---|---|---|
| 1 | Sign in as the farm's owner, scope resolves | `/overview`, no console errors | `browser-acceptance.json: signin` |
| 2 | Journey `open_field:plant_selected_crop` on `farm-a/plot-2`, four soil readings + outdoor temperature typed | decision, Rule 1 with readings, ranked recommendations, limitations, "nothing was executed" | `screens/01-journey-open-field.png` |
| 3 | Irrigation: Rule 4 advice | `irrigate_recommended`, with the farm's threshold reason | `screens/02-irrigation-advice.png` |
| 4 | Irrigation lifecycle: open → acknowledge → start → stop → confirm 148 ml | four accepted transitions (200 each: `command_acknowledged` → `simulated_running` → `awaiting_confirmation` → confirmed), then the farm books the cycle `failed` and the 150 ml **uncertain**, `deliveredMl: 0` | `screens/03-irrigation-cycle.png`, `final-state.json` |
| 5 | Window A: establish closed → evaluate → attempt movement | Rule 3 answered; the farm holds; the hold is shown with its reason | `screens/04-…`, `05-…` |
| 6 | Window B: the other window, independently | uninitialized until established; its own state, never A's | `screens/06-ventilation-window-b.png` |
| 7 | `/reports` in English | plot, season, water chart (SVG), both windows apart, last journey + rules, limits | `screens/07-report-en.png`, `report-en.pdf` (4 pages) |
| 8 | `/reports` in Arabic | `dir="rtl"`, Arabic headings, Arabic shaping inside the PDF (fonts embedded) | `screens/08-report-ar.png`, `report-ar.pdf` (4 pages) |
| 9 | `/simulation` on an isolated bench | farm created through the real routes; every panel reports the farm's own status | `screens/09-simulation-lab.png` |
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

## Not claimed

* The bench's climate cycle is not driven by ingested readings (no browser route to ingestion).
* Neither bench window moves: the farm holds for want of a feedback contract, and the page says so.
* The accepted irrigation cycle ends in uncertainty, not delivery.
* No PDF library was added; the PDF is the browser's own print output (design decision recorded in
  `CP05-E-report.md`).

## Regression at this commit

```
npx tsc -b ........................................ clean
npx vitest run .................................... 96 passed (14 files)
npm run build ..................................... clean (dist built before the run)
node --test server/__tests__/bff_control.test.mjs .. 14 passed / 0 failed
node --test server/__tests__/bff_journey.test.mjs .. 10 passed / 0 failed
pytest CP05 suites ................................ 56 passed / 5 skipped (previous gate, unchanged)
```

## CP06 launch instructions (owner-local, exact)

CP06 is not started. When the owner launches it, from the repository root
`AgriSense_WORKSPACE/AgriSense_WORKSPACE/STEP07_ACTIVE/AgriSense_Unified_Integration_V2`:

```bash
# 1. the farm's backend, loopback only, in its own allocation
export AGRISENCE_G01_DB=/absolute/path/to/authority.sqlite3
export AGRISENCE_G01_BOOTSTRAP_TOKEN='<one-off bootstrap token, then rotate>'
export AGRISENSE_G02_ROOT=/absolute/path/to/agrisense-state
export AGRISENSE_G02_ENV=broker
python -m uvicorn api.app:app --host 127.0.0.1 --port 8099

# 2. the notebook's BFF, loopback only (Term-1 profile; non-loopback is refused by design)
cd user_web && npm ci && npm run build
NOTEBOOK_UPSTREAM=http://127.0.0.1:8099 NOTEBOOK_DIST=$PWD/dist \
NOTEBOOK_PORT=8098 node server/main.mjs

# 3. the browser
xdg-open http://127.0.0.1:8098/        # or open the URL manually
```

Flags stay as they are for CP06: `TERM1_ACCEPTED=FALSE`, `GATE_SW_ACCEPTED=FALSE`,
`GATE_FULL_ACCEPTED=FALSE`, `PHYSICAL_ENABLEMENT=FALSE`; `FRQ-SOAK-1..4` open.
Do not run the notebook with `NOTEBOOK_ALLOW_NON_LOOPBACK=1` outside a reviewed deployment:
the refusal is the feature.
