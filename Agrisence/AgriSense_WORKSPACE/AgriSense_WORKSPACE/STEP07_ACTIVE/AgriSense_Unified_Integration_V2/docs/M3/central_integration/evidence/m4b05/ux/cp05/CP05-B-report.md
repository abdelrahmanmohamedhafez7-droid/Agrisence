# UX-CP05-B — the Simulation Lab

**Status: delivered.** `/simulation` is a bench that drives the real services in its own scope.

## Isolation

The lab works in `synthetic-lab` / `bench-1`, created through the same routes a grower uses
(`PUT /g01/farms/{farm}` → `PUT /farms/{farm}/plots/{plot}` → `POST /g01/crops/sessions`). The
plot label is *Synthetic bench (not a real farm)* and the page says the isolation out loud:

> No operational plot is read for a decision and none is written to. Deleting this farm removes
> the bench entirely.

`screens/09-simulation-lab.png` shows `synthetic-lab` alongside `farm-a` in the farm list — a real
scope in the farm's own authority, not a shadow world.

## What the bench does

One button runs the whole bench in the grower's order; every step records the farm's own status
word, and stops where the farm stops:

| Step | Call | Result in the acceptance run |
|---|---|---|
| Rule 1 — soil | `POST /workflow/evaluate` with typed soil (nested `soil.measurements`) | answered; the farm names what is still missing |
| Rule 2 — crop suitability | same answer's ranking, when the farm returns it | on `farm-a/plot-2` the answer carries the ranked list; the bench answer in the accepted run carried rules 1 and 3 only, so the step is simply absent rather than substituted |
| Climate question | `run_climate_cycle` with indoor observations | the farm's own climate status, not a substituted outdoor reading |
| Irrigation | Rule 4 advice → open → acknowledge → start → stop → confirm | `Delivered 150 ml · uncertain 0 ml` — the farm confirmed the simulated cycle and books it as delivered, not as a claim of water at the root |
| Window a / Window b | initialize → evaluate → simulated movement → confirm | the movement is held by the farm (no feedback contract); after the farm's own minimum closed dwell each window's position is rated `confirmed`, window by window |
| Camera | capture history for the bench scope | the bench's own records, or the sentence saying there are none |
| Alerts | alerts for the bench scope | the bench's own alerts, or the sentence saying there are none |

The log is rendered as a list with a pill per step: `Answered` / `Refused` / `Not reached`, and
the farm's status word where it gave one. The page closes with:

> Nothing here commands a device: the pump and both windows run in the software-only simulation
> lane, and every answer carries that flag.

## Findings from running it (all fixed at this commit)

1. **The pump could be opened but never started.** `POST /pump-simulation/operations/{id}/transitions`
   demands `evidence.water_source` before `start`, and the BFF never sent it — so the browser
   could create and acknowledge a cycle and then be refused forever, while the preseeded
   operation blocked every new cycle as `incompatible active simulated operation`.
   Fix: the transition route now accepts the tank level the grower declared for the cycle and
   presents exactly that (nothing else) as the water-source evidence; a missing level is a
   refusal to send, not a default of 100 %.
2. **An open cycle disappeared on reload.** The page's controls were bound to an operation held
   in component state, so after a reload the ledger showed an open cycle with no controls.
   Fix: `loadStatus` rehydrates the record's own open `lastOperation` (`command_created`,
   `command_acknowledged`, `simulated_running`, `awaiting_confirmation`).
3. **Confirm delivery answered "delivered water must be a number"** when the field was empty.
   Fix: a confirmation without a recorded figure is disabled — a claim is not a reading.

## The readings, and where they come from

The bench is fed **through the farm's own device-ingestion route** and never through the page.
`scripts/ux_cp03/demo_feed.py` runs out of band from the shell (`lab.feed` in
`browser-acceptance.json`: `sent 21 · appended 21 · origin synthetic_demo`), so the climate
question is answered from 21 accepted readings in the bench window and comes back
`"completed"` — the farm's own word, not a substituted outdoor reading. The notebook has no
route that posts a reading, and the adapter credential never reaches the browser.

## Windows: the hold is real, and the position is the farm's

Rule 3 still holds the simulated movement: the bench answer carries
`Feedback no_current_feedback_contract · freshness not_established · communication unavailable`
and no movement operation is issued. That is the farm's refusal and the page repeats it.

What changed is the position. Both windows are established closed, and the farm will not judge a
window it has never seen a position for (`StateEqualityCheck`). After its own minimum closed
dwell — 331 s, measured, not guessed — each window comes back `confirmed`, with its own
`state_version` and its own `initialization_timestamp` (`final-state.json: benchVentilation`):

```
a  initialized  open  version 6  2026-12-20T14:04:37.307710+00:00
b  initialized  open  version 6  2026-12-20T14:04:37.332931+00:00
```

## Cycles: paced to the farm's own limit

The farm's simulated operation carries `authorizedRunS` and fails the operation when the run
overruns it (`runtime_exceeded` → `already in terminal state failed; no further transitions are
allowed`). The bench now paces the simulated run to 95 % of the authorised runtime the farm
itself published — never to a runtime the page computed and hoped for — and a stop that the farm
still refuses is repeated in the farm's own words (`lab.step.water.stopWhy`). In the accepted run
the cycle reached `awaiting_confirmation` and the grower confirmed `150 ml`: `Delivered 150 ml ·
uncertain 0 ml`, `physicalPumpCommand: false`.

## What the bench cannot do here, and says so

* **No alert can stand for the bench in this allocation.** An alert exists only when a producer
  wrote durable evidence and the farm admitted it. The bench's capture-scheduler store is not
  installed in this allocation (`/captures/requests` answers `503 G02_SCHEMA_NOT_INSTALLED`), so
  the bench holds no producer evidence, and the sweep returns `0`. The page prints the reason
  instead of manufacturing an alert: *"…a sweep is not a manufacture."*
* **Neither bench window moves.** The farm holds for want of a feedback contract, exactly as
  above. The full movement lifecycle is proven at the service level in `control-evidence.json`.

## Findings from the closeout round (all fixed at this commit)

1. **Every ventilation answer was silently blocked.** The notebook sent
   `source: notebook_simulation` / `provenance: notebook_simulation`, and the controller accepts
   exactly four labels — none of them that one. The decision came back `blocked` while the page
   read like calm weather. Fix: the notebook's typed numbers are declared `synthetic_fixture`,
   which is what they are; `POST /vent-simulation/evaluate` now decides on the weather it was
   given (and still holds the movement).
2. **The simulated cycle overran the farm's authorised runtime.** An 86 s run against a shorter
   `authorizedRunS` left the operation `failed`, with no transitions allowed afterwards — a
   half-done bench operation, which is exactly what must not happen. Fix: pace to the farm's own
   `authorizedRunS`, and cancel the operation the bench created if a step is refused.
3. **The panel said "not prepared" about a bench that was prepared.** Two readbacks raced: the
   one started at mount (before the bench existed) resolved last and repainted the page. Fix:
   only the newest readback may write the panel, and membership is read fresh from the farm's
   authority rather than from the login-time list.
4. **The narrow viewport overflowed by 204 px.** A long muted pill refused to wrap inside
   `.card-head`. Fix: pills shrink and wrap inside the card head below 640 px; a long value in a
   facts list now breaks instead of pushing its column (`responsive.narrow: 0`).

## Evidence

`screens/09-simulation-lab.png`, `final-state.json`, and the step log in `browser-acceptance.json`
(`lab.steps`, `lab.isolation`, `lab.noActuation`).
