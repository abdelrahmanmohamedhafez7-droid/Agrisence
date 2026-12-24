# UX-R8 open items

This record is not an acceptance. The R7 number is given where the item comes from the R7 packet.

## Closed in UX-R8

| R7 | Item | Closed by |
|---|---|---|
| 12 | A wrong device clock shifted the allowed-time comparison on `/simulation` | `8a649774`. The time comes from the farm's own answers, with bounds. What stays uncertain is shown as not known, and Stop stays offered |
| 13 | A late opening was called "nothing was opened" | `5f00aa88` |
| 14 | A page of one account could send a change under another account | `18330a02`, `dd235c4e` |
| 15 | The tab's title stayed English on Arabic pages | `85da06c3` |
| 6, local part | Sign-out of an account whose last place was removed | Test in `69d6abbe`: the notebook's session and cookie end. **The farm's own record of the key does not end**, see Central item C6 |
| new | Panels under a page title skipped a heading level | `e4343905` |
| new | A report printed while the page still faded in came out as empty pages. Older than UX-R8 | `821d841f` |
| follow-up | Two rows of the unchanged R7 case `open-never` fail on UX-R8 | **Explained, no code change.** Three runs on each commit: the page's reads are the same, 7 before the press and 8 after it, which is what the script asks for (`asked === two + 1`). Both rows fail only because they expect "nothing was opened" after one empty reading, the claim `5f00aa88` removed on purpose. They will keep failing on every later commit that keeps this rule; the script stays as published, and `pump_late_open.mjs` (`never`, `late`) asks the valid questions. Record: `results/open-never-reconciliation.json` |
| GUI closure 1 | `/simulation` showed its read time in the device's time zone and named no zone | `53d06634`. All five times of the page are in the practice farm's zone and name it, in both languages. Without a usable zone they are given in UTC, marked so, with the words that the farm's zone is not known. Record: `results/farm-zone.json` |
| GUI closure 2 | Alerts, Camera, Journeys, the photo line of the overview and the session's end used the device's zone and named none; Irrigation, Ventilation, the overview, its chart and Setup fell back to it silently; the practice farm was set to UTC | `ee2424f3`. Farm times are in the farm's zone and name it; without a usable one they are in UTC and say why. The session's end is in the device's zone and says so. The practice farm gets `Africa/Cairo` by the owner's decision. Record: `results/farm-zones.json` |
| GUI closure 3 | The full-page screens "no place", "cannot be reached" and first loading had no level 1 heading. Also found: the same on eight pages while the farm list is read before a plot is chosen | `e992f0d6`, one property of the shared panel. Same words, size and place. Record: `results/heading-hierarchy.json` |
| GUI closure 3 | Two unhandled errors in `render.test.tsx` made `npx vitest run` end with code 1 | `e992f0d6`: a complete stubbed answer in that test. 545 of 545, exit code 0. Record: `results/vitest-exit.json` |
| GUI closure 3 | 20 keyboard rows of the R7 browser script find no focus mark | **Explained, no code change.** The script reads during a 1 ms transition that exists only when less motion is asked for; one frame later every mark is there, on `6e9a46cd` and now. The script stays as published, so the rows keep failing; `closure.mjs five` asks the same at the right moment, 20 of 20 on both. Record: `results/keyboard-focus.json` |

## Decided, not a defect

| Item | Decision |
|---|---|
| History and Reports use the device's zone, and name it, for a farm without a usable zone. The other pages use UTC there | **Kept on purpose, confirmed by the owner.** On these two pages the zone also fixes where a chosen day begins and ends, and so what the farm is asked for. UTC would change the records shown. A farm with a usable zone gets its own zone here too. `Reports.tsx`, `History.tsx`, tests in `farm-zones.test.tsx` |
| `/reports` has two level 1 headings | The page, and the printable report, which is a document with its own title. Published in R7; its script expects both |

## Waiting for the owner

| Item | What it needs |
|---|---|
| A practice farm that was set up earlier stays on UTC | The owner has no running notebook yet. `LOCAL_RUN.md` gives a checked way to start one; its section 6 is the one press, "Check the practice plot setup" and "Set it up" on `/simulation`, where the record qualifies. No existing record was changed from here |

## Seen, not changed

| Item | Why it is written down |
|---|---|
| The screen "The notebook cannot reach the service" says "try again" and has no button; a reload asks again | Older than UX-R8. The task was to keep its wording and behaviour |
| `run_api.bat` and `LOCAL_SETUP_AND_RUNBOOK.md` suggest Windows without WSL | The farm service needs `fcntl` and file owners, which Windows does not have. Read from the code, not tried. Both files are outside the page code |

## Owned by Central

| Id | R7 | Item | Owner | Evidence that would close it |
|---|---|---|---|---|
| C1 | 1 | Without commit `dbad70eb21ea8e12644b78b600b69e34ee35cf97` the alert check answers 200 with records skipped, so alerts may be incomplete | G04 | That commit on the integration line, and a check that reads every record |
| C2 | 2 | No proven way to close `inference_degraded` photo alerts | G04 | A defined recovery event and a closing run on a real record |
| C3 | 3 | Leaf guidance is not reviewed, and is labelled so | Agronomy | A named review of the text in both languages |
| C4 | 4 | No stages for open-field tomato; no greenhouse garlic profile | Crop profiles | Approved profiles; no value may be made up here |
| C5 | 5 | No approved pinned leaf runtime and no permitted sample | Model | Pinned runtime, permitted sample, one run through the page |
| C6 | 6 | `DELETE /api/v1/g01/sessions/current` answers 403 for an account with no place, so the farm's session record stays until it expires | G01 | Sign-out accepted for such an account, or its sessions revoked together with its last membership |
| C7 | 7 | Rule 4 adoption and six integrity failures | Central | Central's own decision and rerun |
| C8 | 8 | No stored list of window movements, forecasts or assessments. The pages say so | Backend | Read routes for such records |
| C9 | 9 | Meaning and unit of `VentLee` and `Ventwind` | Data | The source's definition |

## Not possible in this environment

| Item | Why |
|---|---|
| R7 10: smoothness on a real graphics card | Software rendering only |
| Leaf photo with a model | No approved runtime. The page answers "not available" (503), checked in all four views |
| Firefox, Safari, a screen reader, a physical phone | Not installed here. Phone width was checked in Chromium |
| Python suites | Not run. No Python file changed since the entry commit |
| Any sensor, pump, window or other device | Out of scope |

FRQ-SOAK-1 to 4 stay open. TERM1_ACCEPTED, GATE_SW_ACCEPTED, GATE_FULL_ACCEPTED and PHYSICAL_ENABLEMENT stay FALSE.
