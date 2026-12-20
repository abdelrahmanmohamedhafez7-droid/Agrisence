# UX-CP05-C — the irrigation and ventilation pages, on the simulation lane

Scope: the two farm controls a grower actually operates from a browser — water and air — built
on the surfaces that already exist, with no new authority and no new physical capability.

## What a grower can now do

**Irrigation (`/controls/irrigation`).** Pick a plot; the page reads the plot's own crop session
and environment and prints them ("crop tomato and shelter greenhouse"), then offers:

- the water accounting the pump lane already keeps — delivered, reserved and *uncertain* ml for
  today, lifetime delivered, the open cycle's budget and usage, and the last six operations with
  their simulated amounts and estimated run times;
- an input card whose medium and moisture method are drawn from the crop profile's
  `allowed_media` **and** the profiles the farm documents, and whose stage list is the crop's own;
- **Ask Rule 4**, which posts to `/api/v1/workflow/evaluate` with the plot's crop and
  environment and prints the domain's decision, its first reason, the missing inputs if any, the
  documented threshold profile, the policy, the projection and the dose recommendation;
- a simulated cycle: create → acknowledge → start → stop → record the delivered amount, each
  step re-reading the operation's version, and each answer carrying
  `physical_pump_command:false` / `actuation_enabled:false` from the farm itself.

**Ventilation (`/controls/ventilation`).** Choose window A or window B; the two are asked about
separately and never conflated. The page shows the window's state, its reported position and
whether that position is trusted, the fault assessment in the farm's words (feedback status,
freshness, communication, suspected jam), and then:

- establish the window as physically closed or open — the only way a position becomes trusted;
- type the four synthetic measurements and the weather safety block and **Ask Rule 3**;
- open a simulated movement, acknowledge it, mark the result pending, and confirm only a
  position the operator declares.

## Contracts added

| Route (BFF) | Backend | Lane |
| --- | --- | --- |
| `GET /irrigation/profiles` | `GET /api/v1/irrigation/simulation-profiles` | `HUMAN_AUTHENTICATED` |
| `GET /crop-profile` | `GET /api/v1/profiles/crops/{crop}` | read |
| `GET /irrigation/status` (+`lastOperation`, `history[≤6]`) | pump accounting + operations | `HUMAN_AUTHENTICATED` / scoped |
| `POST /irrigation/advice` | `POST /api/v1/workflow/evaluate` | Rule 4, no command |
| `POST /irrigation/simulation{,/transition}` | `POST /api/v1/pump-simulation/operations{,/{id}/transitions}` | simulated only |
| `GET /ventilation/status?window=` | `GET /api/v1/vent-simulation/state` | per window |
| `POST /ventilation/{evaluate,initialize,simulation,simulation/transition}` | `POST /api/v1/vent-simulation/*` | simulated only |

Backend changes were two: the simulation-profile read (503 when the configuration cannot be
read, never a silent default), and `GET /pump-simulation/operations` now admitting the
farm/plot it is given through membership instead of ignoring it — a caller-supplied
`resource_key_query` that disagrees with the scope is refused with 422.

## Live evidence (`control-evidence.json`, produced by `run_control_evidence.py`)

Driven against `api.app` with the project's private-allocation helpers, in the BFF's call order:

- `GET /irrigation/simulation-profiles` → `mode: software_only_simulation`, `verified: false`,
  `production_actuation_enabled: false`, two provisional profiles
  (`mineral_soil` / `capacitive_calibrated` and `peat_perlite` / `capacitive_calibrated`).
- Rule 4 on tomato / greenhouse / `mineral_soil` / `capacitive_calibrated` at 25.0 %VWC →
  `evaluated: true`, `decision: irrigate_recommended`, profile
  `mineral_soil_capacitive_calibrated`, `pump_command_sent: false`.
- Simulated cycle: created (`command_created`) → acknowledge → start → stop → confirm **200**,
  every answer `simulated: true`, `physical_pump_command: false`.
- Accounting afterwards: `delivered_today_ml: 0.0`, **`uncertain_today_ml: 150.0`**,
  `daily_used_ml: 150.0`. A declared delivery on this lane is booked as *uncertain* water — the
  farm will not call a fixture-measured amount delivered — and the page shows both numbers side
  by side rather than one flattering total.
- Ventilation: window A initialized closed and evaluated → Rule 3 `insufficient_data` (no light
  or CO₂ readings), `advisory_recommendation: null`, `physical_vent_command: false`. Window B,
  never initialized, reports `state: uninitialized`, `position_trusted: false`.

## Gates

| Gate | Result |
| --- | --- |
| `pytest tests/r1 tests/g01 tests/g03 tests/g04 tests/g02` + M3 D/E + F02 callers | **960 passed, 31 skipped** (318 s) |
| `tests/g01/test_ux_cp05_control_routes.py` (new) + `test_route_coverage.py` | 20 passed |
| `node --test` — `bff` 70, `bff_boundary` 29, `observations` 17, `bff_team` 8, `bff_control` **14** | all pass |
| `npx vitest run` | **73 passed** (11 files, `control.test.tsx` new) |
| `npx tsc -b`, `npm run build` | clean |

## Limits, stated plainly

- Nothing on these pages moves water or air. Both mutations are the software-only lane with the
  double opt-in; `physical_pump_command` / `physical_vent_command` are `false` on every answer.
- The delivery the grower records is `uncertain`, and the confirm step carries
  `calibration_provenance: "synthetic_fixture"` with `synthetic: true` — the farm refuses a
  delivery that claims a calibration it does not have. The notebook does not fabricate one.
- Rule 3 on a fresh window answers `insufficient_data` until light and CO₂ are supplied: the page
  shows that rather than a movement suggestion it cannot support.
- A window's first trusted position comes only from an initialization the operator performs with
  its synthetic-evidence declaration; the page never assumes "closed".
- Chromium walkthroughs of the two pages were **not** re-run in this pass; the page behaviour is
  covered by `src/__tests__/control.test.tsx` against a stub that answers as the BFF does. A
  screenshot pass is owed with the CP05-D journey work.

## Remainder of the authorised chain

D — the six journeys (`journeyAnswer` still projects only environment/scenario/decision/
provenance/skipped/recommendations/refusals/climate; `rule4_independent` and `ventilation` must
join that projection). E — PDF reports with in-house Arabic shaping and bidi. B — the Simulation
Lab. F — UX cleanup. CP06 is not started.
