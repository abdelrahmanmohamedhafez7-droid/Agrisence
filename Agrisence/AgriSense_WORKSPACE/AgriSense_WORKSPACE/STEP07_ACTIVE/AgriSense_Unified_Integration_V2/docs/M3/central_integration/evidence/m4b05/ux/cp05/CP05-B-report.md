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
| Rule 2 — crop suitability | same answer's ranking | answered, ranked list with advisory indices |
| Climate question | `run_climate_cycle` with indoor observations | the farm's own climate status, not a substituted outdoor reading |
| Irrigation | Rule 4 advice → open → acknowledge → start → stop → confirm | see the finding below |
| Window a / Window b | initialize → evaluate → simulated movement | the farm holds; see the finding below |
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

## What the bench does not do, and says so

* **It does not feed the climate cycle.** Readings ingestion is a device path; the browser has no
  route to it, so the climate question is answered from the indoor observations the page can send
  and the farm decides what that is worth.
* **Both windows hold.** With no feedback contract for the bench plot, the farm's Rule 3 answer
  carries `Feedback no_current_feedback_contract · freshness not_established · communication
  unavailable` and refuses the movement. The bench shows the hold and its reason; it does not
  invent a window position. The full movement lifecycle for both windows is proven at the service
  level in `control-evidence.json`.
* **The pump cycle ends `failed`.** In the consolidated browser run the grower confirmed 148 ml
  against an authorised 150 ml cycle; the farm refused the delivery and booked the whole 150 ml
  as **uncertain**, with `deliveredMl: 0` and `physicalPumpCommand: false`
  (`final-state.json`). The notebook prints precisely that. A demonstration that ends in
  uncertainty is a correct demonstration, not a failed one.

## Evidence

`screens/09-simulation-lab.png`, `final-state.json`, and the step log in `browser-acceptance.json`
(`lab.steps`, `lab.isolation`, `lab.noActuation`).
