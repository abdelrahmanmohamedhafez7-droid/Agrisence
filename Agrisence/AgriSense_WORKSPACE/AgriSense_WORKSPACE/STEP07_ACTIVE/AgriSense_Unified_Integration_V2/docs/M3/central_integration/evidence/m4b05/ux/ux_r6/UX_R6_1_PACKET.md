# UX-R6.1: pump state in the guided Simulation Lab after a lost reply

This is not a project acceptance. The practice plot has no pump: nothing here is evidence from a real farm.

## Result

**The defect was real and is fixed.** After any end of a practice watering, `Simulation.tsx` set `pumping` to false and did not pass on how the watering had ended. The page then said "Practice pump is off." until the whole practice was over and the plot was read again. This also happened when the farm could not be read back, and when its record said the pump was running.

| | Commit | Tree |
|---|---|---|
| Entry | `02bd338eab7e0dcc4c5d4de8ace26f83d14e7be3` | `1051c17f7fe6639fac1c9336c35d7c55e1b967f5` |
| Fix and tests, read back | `ffcbaa0af7f8582d49f66fd6bfd195d00d98c344` | `6142acb3073b097ce3cc1a5d12488d2846926c28` |

The commit that adds this file holds evidence only.

## Behaviour per case

| Case | Before | After |
|---|---|---|
| 1. Lost stop, read-back delayed | unknown | unknown, no step offered |
| 2. Lost stop, read-back unavailable | **"off"** while the practice went on | unknown to the end of the practice, no step offered |
| 3. Lost stop, farm: awaiting confirmation | "off", but **no card and no step** until the practice ended | off, with the open watering and "Record the practice result" at once |
| 4. Lost confirm, farm: confirmed | off, finished | off, finished |
| 5. Lost start, farm: running | **"off"**, no Stop | running, water drawn, Stop offered |
| Extra: the stop never reached the farm | **"off"** | running, Stop offered |
| Extra: the allowed time is over and nothing was read since | **"running"** | unknown: "The pump should have stopped by now, but no stop is recorded." |

In every case the lost step was sent once and one watering was opened. After the fix, the picture, its spoken label and the words beside it agreed in every recorded change of the page.

## Code changes

- `src/pages/Simulation.tsx`: the page keeps one `watering` state, shared by the guided practice and the watering example. It takes the end of the watering before `pumping` is cleared, and the `finally` block no longer clears `pumping`.
- `src/components/SoilSample.tsx`: uses that shared state. It stops saying "running" when the farm's allowed time plus two seconds is over.
- `src/state/plotFacts.ts`: the existing two-second constant is exported. Its value is unchanged.
- `src/__tests__/practice-pump.test.tsx`: new, seven tests.
- `src/__tests__/bench-watering.test.tsx`: one wait shortened from 60 to 55 seconds. It had run past the time the farm allowed, where the page now says unknown on purpose.

No change to the bridge, backend, Python, rules, thresholds, crop profiles, models, schemas, the six journeys or other pages.

## Commands and results

From `user_web/`:

| Command | Code before the fix | Code after the fix |
|---|---|---|
| `npx vitest run practice-pump bench-watering` | 5 failed, 22 passed | 27 passed |
| `npx vitest run practice-pump bench-watering practices simulation live-control control-scope setup` | not run | 110 passed, 7 files |
| `npx tsc -b` | not run | clean |
| `npm run build` | ok | ok |

Browser, with `node pump_reply.mjs <result file> <case>`. It uses the real farm service and a fresh throwaway farm per case. The farm accepts the step, and the browser throws its reply away. That loss is deliberate.

| Browser case | Covers | Before | After |
|---|---|---|---|
| `stop-unread` | 1 and 2 | 9 of 10 | 10 of 10 |
| `stop-read` | 3 | not run | 7 of 7 |
| `confirm-read` | 4 | not run | 7 of 7 |
| `start-read` | 5 and the allowed time | 8 of 10 | 10 of 10 |

Details are in `results/pump-reply.json`. The "before" figures come from the entry versions of the three product files, built again for that run and then replaced by the fixed ones.

Not run, as directed: Python suites, the six journeys. The full page suite and the bridge tests were not repeated either; no `server/` file changed.

## Remaining limits

- The lab does not poll. After a lost reply that could not be read back, the pump stays unknown until the practice ends and the plot is read again. If that reading fails too, it stays unknown until the person presses "Check again", which is not available while a practice runs.
- "Running" after a lost start rests on the farm's last record and its allowed time, not on a sensor. The allowed time is compared with the clock of the person's device, so a wrong clock moves that moment.
- The case where the stop never reaches the farm is covered by a page test only, not in the browser.
