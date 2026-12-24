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

## Can be closed in the GUI, not done here

| Item | What it needs |
|---|---|
| History and Reports use the device's zone for a farm without a usable one, and say so. The other pages use UTC there | A decision: the zone also fixes where the chosen days begin, so UTC would change what these two pages ask the farm for |
| A practice farm that was set up earlier stays on UTC until its owner opens `/simulation`, "Check the practice plot setup", and presses "Set it up" once | That one press by an owner account, on each installation. A visit writes nothing on purpose |
| Two unhandled errors in `render.test.tsx` make `npx vitest run` end with code 1 although every test passes. Older than this stage; the earlier reports did not name them | A complete stubbed answer in that test: `freshness` is missing |
| The full-page screens "no place", "farm cannot be reached" and the first loading screen have a level 2 heading and no level 1 heading | A level choice in the shared panel, and one test. Read from the code |
| The keyboard rows of the R7 browser script read the focus mark one frame too early on this machine | The R7 script stays as published; `closure.mjs five` asks the same with the right moment |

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
