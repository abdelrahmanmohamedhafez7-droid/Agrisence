# UX-R8 packet: closure pass

**Ready for Central review. This is not an acceptance**, and not a claim that everything is done or fit for production. No acceptance flag, merge, pull request, deployment, hardware, Flutter, device action or media.

| | Commit | Tree |
|---|---|---|
| Entry | `edd3610fc00d2a3ea9c19d03d43afa03380b72e4` | `10668b9c70941d39dd62e901ac8ca6c66e3d4c6e` |
| Ledger before any edit | `48f9f219a74e0a5eb8bdd14ff7ba1ab0c2e01153` | |
| A, late opening | `5f00aa88a376680b26fffee0631340029d35469f` | `29a99c548f42cb03cf6cb47f70d3462ffc603c83` |
| B, stale tab | `18330a021512d6ae21c9d2240ee1e08f8157cc65` | `8160d45028d3af929bee0820a9b409806eb67c46` |
| D, last-place sign-out, test only | `69d6abbe8d8eab203b42cb490cadf185041e20d5` | `a167a668c6f95e27c609cec3b07d8569deaea181` |
| C, title | `85da06c32867b192958a1d8ac8cd972cd6a09e8d` | `0b76dceaefa4fb72543bc37c8f8fbf9fa0549b00` |
| E, device clock | `8a64977489c4fc3cf24647d5b5ab8805d933d4ea` | `a0c33d79a81cc41f0e863ce5c26ea73da491c51e` |
| B, address after a refused sign-out | `dd235c4e68035c5fca47e8f1e4055dc1664e579c` | `05d3a0022a4b123ba16c14d49339833d8752cd0c` |
| F, heading level | `e4343905ce1b3a625b043d064ab09bb5025bc688` | `2ef5784b45010d8cfe27ecabae5e7218c7cac172` |
| **G, blank paper; the last code commit and the one tested** | `821d841f8f4878597dc72102f3c2b5d9dfdbc6c7` | `f0e92dfa56102a896bfb874af9f386076523f255` |

The evidence is the commit after it. A file cannot name its own commit; the report to the owner gives it. Code and evidence are in separate commits. Branch `arena/fd54290f-agrisence`, fast-forward pushes only, each read back.

## 1. Defects fixed

**A. A late opening was called "nothing was opened".** Shown first on the entry commit: the reply was held back, the first list was empty, and the page said that no watering was opened and offered a new one.
- Every opening carries an id made by the page. It travels in the free `payload` the farm already stores and returns, so no farm contract changed.
- A list without that id proves nothing: the page stays at "not known". When the watering appears, "Check again" recognises that very one.
- Only a refusal by the farm, or a refused connection between bridge and farm, says that nothing was opened. A timeout does not.
- While an opening is unresolved, no second one can be sent from that tab by that account, also after a page change or a reload. The memory is per account, farm and plot, and ends with sign-out. No repeat, timer or pump step was added; one press is one reading.

**B. A page of one account could change something under another.** Shown on the entry commit: after tab B signed in, tab A's pump stop and window record went through under B, and A's typed setup text stayed.
- Requests that change something name the account the page was drawn for (`x-notebook-expected-actor`). The bridge compares it with its own session and answers 409 before anything is sent to the farm.
- **The header grants nothing.** G01 still decides every action by the session's key. A missing header is accepted as before, so this is a guard against a mix-up and no authorisation. The log line holds no account id.
- The page also drops answers that arrive after a change of account, clears the first account's page and typed text, and does not end the second account's session.

**C. Title.** `document.title` follows the language, also after a switch, a reload and a print.

**D. Last-place sign-out.** No code was needed. The new test shows: the farm answers 403, the cookie is cleared, the session is dropped, and the old cookie opens nothing. **This closes the local trap only. The farm's own record of the key is not ended**; that stays with G01 (C6).

**E. Device clock.** A trustworthy time existed already: `readAtUtc` in the farm's answers through the bridge, which runs on the farm's machine and takes the same clock as `startedAtUtc`. The device only measures how long ago that was, with a lower and an upper bound. Between the bounds, or without a farm time, the pump is "not known" and Stop stays offered. Run limits, `STOP_GRACE_MS` and Rule 4 are unchanged. If bridge and farm ever run on two machines, this must be looked at again.

**F and G were found by the final checks.** F: panels under a page title skipped a heading level. G: a report printed while the page's blocks still faded in came out as **empty pages**. Shown by holding the fade at its first moment: 1,600 bytes against 135,486. The entry commit printed empty pages too. Both fixes are one or two lines.

## 2. Evidence rerun on the last code commit

New build, restarted servers, fresh throwaway farms. Each result file names commit and tree.

| Check | Result |
|---|---|
| `npx vitest run` | 438 of 438 |
| `node --test server/__tests__/*.test.mjs` | 227 of 227 |
| `npx tsc -b`, `npm run build`, `git diff --check` | clean |
| Late opening, 6 cases | 53 of 53. Entry commit: 1 of 3, stopped there |
| Stale tab, pump, window (both languages), setup, sign-out, viewer | 16 of 16. Entry commit: 5 of 15 |
| Last-place sign-out in the browser | 5 of 5 |
| Titles | 13 of 13 |
| Six journeys, 4 views (both languages, 1366 and 390 px, both themes) | 290 of 290 |
| Overview, Journeys, Camera, Alerts, Setup, Ventilation, 4 views | 144 of 144 |
| The five R7 pages, 4 views | 84 of 84 |
| Device clock right, 3 h fast, 3 h slow | 7 of 7 |
| Reports on paper: 7 days, partial, 90 rows; both languages | 20 of 20 in the browser; 15 of 15 PDFs have A4, tags, language, embedded fonts, text on every page, repeated table headings |
| R6 script, unchanged: practice, live, scope, paper, windows | 64 of 64 |
| R6.1 pump script, unchanged, 4 cases | 34 of 34 |
| R7 script, unchanged: role, report, history, pages | 122 of 142 |
| R7 pump script, unchanged, 7 cases | 81 of 83 |

**The 22 failing rows are in published scripts and are not regressions.**
- 20 keyboard rows of R7 `pages`: the script reads the focus mark before this machine draws it. The same 20 fail on the R7 build here. The same question two frames later passes on all five pages.
- 2 rows of R7 `open-never`: they expect "nothing was opened" after one empty reading, the claim slice A removed. The numbers in one of them, `asked` 8 and `two` 7, are right; see section 7.
- The R6 group `report` was not run: it looks for a sentence R7 replaced.

## 3. What the farm answered in the six journeys

Inputs were typed and made up. Discovery sent no crop although one was growing.

| | Discover | Select tomato | Monitor |
|---|---|---|---|
| Greenhouse | partial, 1 crop | partial | partial, waits for a leaf photo; irrigation advised |
| Open field | evaluated, 5 crops | evaluated, suits | partial, waits for a leaf photo; target reached |

A leaf photo got "not available" (503) in all four views, and no disease was named.

## 4. Real, simulated, synthetic, unavailable

- **Real:** the farm service, G01 and the bridge, on throwaway farms with sample accounts.
- **Simulated:** pump and windows. **Synthetic:** sensor readings, labelled as demonstration data.
- **Made on purpose:** lost, delayed and refused replies; the 90-row table; unread parts of a report; wrong device clocks; the picture sent to the leaf check.
- **Unavailable:** leaf model runtime, a real graphics card, Firefox, Safari, a screen reader, any device.
- **Not run:** Python suites. No Python, Rule, threshold, profile, schema, model, G01 or G04 file changed since the entry commit.

## 5. Unknown

- Text on gradients is left out of the contrast check, as in R7.
- An opening whose request never arrives and leaves no proof stays "not known" in that tab until sign-out or until the tab is closed. That is on purpose: the page cannot tell it from a late one. Another tab or another account sees only what the farm's record shows.
- The farm does not reject a second opening by the page's id, because it only stores that id. The guard against a double is the farm's own refusal of a second watering while one is active on the plot, together with the page's memory.

## 6. Open

See `OPEN_ITEMS.md`: five small GUI items, nine Central items (C1 to C9) with the evidence each needs, and what this environment cannot test. FRQ-SOAK-1 to 4 stay open. TERM1_ACCEPTED, GATE_SW_ACCEPTED, GATE_FULL_ACCEPTED and PHYSICAL_ENABLEMENT stay FALSE.

## 7. Follow-up: the two `open-never` rows

Full record: `results/open-never-reconciliation.json`. The published script (blob `45fa031a`), the farm service and the farm setup are the same for both commits. Each run had its own farm. `count_reads.mjs` listened to the script without changing it.

| | R7 `6e9a46cd`, 3 runs | R8 `821d841f`, 3 runs |
|---|---|---|
| Rows passed | 14 of 14 each | 12 of 14 each |
| Reads before the first press (`two`) | 7 | 7 |
| Reads when the row was judged (`asked`) | 8 | 8 |
| Reads added by three quick presses | 1 | 1 |
| Reads at the end of the case | 10 | 10 |
| Openings sent by the page / arrived at the farm | 1 / 0 | 1 / 0 |
| Pump steps sent | 0 | 0 |
| Page after the empty reading | "off", "No practice watering was opened" | "not known right now" |

- **There is no count mismatch.** `two` is the count before the press and `asked` the count after it. The script itself requires `asked === two + 1`, and 8 is 7 + 1.
- The row "one press is one read" joins that count with a second demand: the page must stop saying "not known" within 8 seconds. Only that part fails. The script prints its numbers only when a row fails, so on R7 they were never seen.
- The row "nothing was opened" has the same cause: the farm's list is empty as expected, and only the claim is missing.
- Both rows therefore fail on R8 only, from one obsolete expectation. It is no regression, and no code was changed. One empty reading still proves nothing, and the lost request is still not sent again.
- Run again on `821d841f`: `late` in both languages 15 of 15 each, `never` 9 of 9, `accepted` 4 of 4, and 60 of 60 page tests on the pump.

## 8. GUI closure 1: times on `/simulation`

Code `53d06634fd0860be897c14fe3563615a55e1d603`, tree `ef76b2a424ea68982cdd654dfbef153d7bea4042`; the last code commit until section 9. Sections 1 to 7 describe `821d841f`. Record: `results/farm-zone.json`.

- **Before:** the page wrote its times in the device's zone and named none. "Read at" was the one listed. The same held for "Checked at", the start of a watering that cannot be followed, the newest reading and the time of an alert. All five were changed, because one page must not mix two zones.
- **Source:** the `timezone` of the practice farm's own record, from `GET /farms`, which the page already read. Everything on this page belongs to that farm, so the zone of a grower's own farm is not used.
- **Now:** "Read at 17:17:07, Egypt time." and "قُرئت الساعة ٥:١٧:٠٩ م بتوقيت مصر."
- **No usable zone** (missing, empty or misspelt): "Read at 15:17:11 UTC (the practice farm's time zone is not known)." The device's zone is never used.
- **Display only.** Every request the page sends is the same whatever the zone, and the farm's record of the watering was the same before and after. No stored time, watering length, Rule 4, pump step, bridge or Python file was changed.

| Check on `53d06634` | Result |
|---|---|
| `farm-time.test.tsx`: one moment, three device zones, both languages, summer time, missing zone | 15 of 15; on `821d841f` 13 of the 15 fail |
| `npx vitest run`, bridge tests | 453 of 453, 227 of 227 |
| `npx tsc -b`, `npm run build`, `git diff --check` | clean |
| `farm_zone.mjs`: real farm service, devices in Tokyo and New York, both languages, right-to-left order, no write | 45 of 45 |
| Pump: `late` in both languages, `never`, `accepted` | 15, 15, 9 and 4, all pass |
| Device clock wrong by 3 hours; the five R7 pages | 7 of 7, 84 of 84 |

**Limits.** The page's setup writes UTC to the practice farm, so today a practice farm shows UTC until someone changes that record. The farm service puts UTC where no zone was given, so the page cannot tell a chosen UTC from a filled-in one. The farm service gives every farm it describes a zone; the missing one was made on purpose for the check, while the misspelt one was really stored on the throwaway farm. The other scripts of section 2 were not run again.

## 9. GUI closure 2: the farm's time on every grower page

Code `ee2424f38e700b37acab3acffc6e70d98f86d12d`, tree `14590b62ecaa81f62a6b8542832e957dee49a9eb`; the last code commit until section 10. Record: `results/farm-zones.json`.

**Practice farm.** The owner decided `Africa/Cairo` for the demonstration farm, and for no other. The page's setup wrote a fixed UTC; it now writes Egypt time, through the same existing route.
- An existing record is changed only when it has the demonstration's code and exact name and its zone is UTC, missing or unusable. Another zone that somebody chose stays. The farm refuses the change if the record moved since it was read.
- Nothing is written on a visit. The setup text says before the press what will change. The page cannot tell a chosen UTC from the old default, so a chosen UTC becomes Egypt time too.
- The pump takes its day from a separate trusted configuration and not from this record; the day's practice water read the same before and after.

**Farm times.** Alerts, Camera, Journeys, Overview with its chart, Irrigation, Ventilation and `/simulation` share one formatter, `useFarmZone`. Example: "24 Dec 2026, 18:55, Saudi Arabia time".
- Without a usable zone, or when the farm's record cannot be read: "24 Dec 2026, 15:55 UTC (the farm's time zone is not known)".
- Two short lists give bare times under a line that names the zone: the readings of the overview and the steps of an alert.
- The formatter without a zone and the shared fallback to the device are gone from the code.
- Also corrected, because they had the same fault: the first day of a crop in Setup, and the line in History that named the device's zone as if it were the farm's.

**The session's end** belongs to the account: "(time zone of this device: Asia/Tokyo)", or UTC with the reason if the device gives no usable zone.

| Check on `ee2424f3` | Result |
|---|---|
| `farm-zones.test.tsx`: devices in Tokyo and New York, both languages, four kinds of unusable zone, same requests, practice farm | 49 of 49; on `53d06634` 48 of the 49 fail |
| `npx vitest run`, bridge tests | 502 of 502, 227 of 227. Two unhandled errors in `render.test.tsx`, the same two on `53d06634` |
| `npx tsc -b`, `npm run build`, `git diff --check` | clean |
| `farm_zones.mjs`: real farm service, nine pages, five zones, both languages, order, widths, no write, records unchanged | 236 of 236; the same script on `53d06634` 84 of 236 |
| Pump: `late` in both languages, `never`, `accepted` | 15, 15, 9 and 4, all pass |
| Device clock wrong by 3 hours; the five R7 pages | 7 of 7, 84 of 84 |

**Limits.** A brand-new practice farm was checked in the page tests only; the browser farm already had the record. History and Reports keep the device's zone for a farm without one, and say so: there it also fixes where the chosen days begin. `farm_zone.mjs` of section 8 expects UTC from the setup and was not run again. All farms were throwaway farms; readings, photo and alert were made for the check.

## 10. GUI closure 3: headings, focus evidence, test exit code, local run

Code `e992f0d609d346efe21e62b0172ca8b6713b9786`, tree `07b420b5af82c7776fbb4074950cda54160f5b80`; **this is now the last code commit.** Everything in this section was run on it.

**Changed in the code.** The shared panel can say that it is the whole page; its title is then the level 1 heading. Used for first loading, "no farm open to this account", "cannot reach the service", and the moment in which eight pages read the farm list because no plot is chosen. Panels under a page title keep level 2. Words, size, colour and place of the titles are the same as before, measured.

**Changed in a test only.** `render.test.tsx` now answers `/observations` with a complete empty history. No assertion, setting or product code was changed for it.

**Evidence only, no code change.**
- Focus marks: the 20 failing R7 rows are early readings, on `6e9a46cd` and now alike. With less motion asked for, `ux.css` lets every property change within 1 ms, and the R7 script reads inside that millisecond.
- History and Reports keep the device's zone, named, for a farm without a usable one: a deliberate exception, confirmed by the owner, because that zone sets the borders of the chosen days.

**Local run.** `LOCAL_RUN.md` is a guide for the owner made only from scripts the repository already has. Every command in it was run as written from a fresh copy. Addresses: `http://127.0.0.1:8198` for the throwaway preview, `http://127.0.0.1:5198` for a farm that stays. No hosted preview, no deployment.

| Check | Result |
|---|---|
| `npx vitest run` | 545 of 545 tests; **exit code 0**, no unhandled error. Before: 502 of 502, exit code 1 |
| of these, `headings.test.tsx` | 43 of 43; on the old code 26 fail |
| Bridge tests | 227 of 227, exit code 0 |
| `npx tsc -b`, `npm run build`, `git diff --check` | clean |
| `full_page_headings.mjs`: both languages, 1366 and 390 px, direction, contrast, names, keyboard | 116 of 116; on `ee2424f3` 74, and only heading rows fail |
| Keyboard rows of `closure.mjs five`, on `6e9a46cd` and now | 20 of 20 on each |
| R7 script `pages`, unchanged, on `6e9a46cd` and now | 65 of 85 on each, the same 20 rows |
| `local_run.py` | 23 of 23 steps, 72 of 72 checks in the browser |
| Pump `late` (both languages), `never`, `accepted`; device clock | 15, 15, 9, 4; 7 of 7 |
| Six pages, five pages, farm times | 144 of 144, 84 of 84, 236 of 236 |
| R6 script, unchanged: practice, live, scope, paper, windows | 24, 13, 9, 5, 13, all pass |
| R6.1 pump script, unchanged, 4 cases | 34 of 34 |
| R7 script, unchanged: role, report, history | 57 of 57 |
| R7 pump script, unchanged, 7 cases | 81 of 83; the two known rows of `open-never`, section 7 |

Three R6 groups were run twice, because the first run lacked what the script asks for; `results/gui-closure-3-regression.json` says what.

The setup of a brand-new practice farm, which section 9 left to the page tests, was now done in the browser, on a farm without any record: Egypt time after one press.

**Limits.** No Windows, WSL, macOS, Firefox, Safari, screen reader or physical phone. Python 3.11.2 only. The owner's own practice farm was not touched. All farms were throwaway farms.

## Files

`RESUME_UX_R8.md`, `OPEN_ITEMS.md`, scripts `lib.mjs`, `pump_late_open.mjs`, `cross_tab_actor.mjs`, `closure.mjs`, `count_reads.mjs`, `farm_zone.mjs`, `farm_zones.mjs`, `farm_zones_seed.py`, `full_page_headings.mjs`, `focus_timing.mjs`, `local_run.py`, `local_run_check.mjs`, the guide `LOCAL_RUN.md`, and `results/`: `heading-hierarchy.json`, `keyboard-focus.json`, `vitest-exit.json`, `local-run.json`, `gui-closure-3-regression.json`, `farm-zones.json`, `farm-zone.json`, `open-never-reconciliation.json`, `checks.json`, `pump-late-open.json`, `cross-tab-actor.json`, `signout-no-place.json`, `six-journeys.json`, `pdf-final.json`, `localized-title.json`.

## 11. Global 3D farm scene

Request: the whole farm in every place, motion that is seen, zoom to a chosen point. Tested code: `f1667f11463c02d7109c9aeee84a2e73e7db8847`. Not an acceptance.

**Cause.** One fixed distance per view and nothing measured from the model, so only the sign-in view showed all of it. The motion was a turn of 3 degrees each way in 28 seconds. There was no zoom.

**What was built.** Still one model and one host for all pages; no new library.

| File in `user_web/src/` | Part |
|---|---|
| `scene/SceneCamera.ts` (new) | Measures the real geometry; fits it into the free part of the box for the whole motion; zoom, focus, move, motion, limits |
| `scene/sceneGestures.ts` (new) | Mouse, wheel, trackpad, fingers |
| `scene/FarmScene.ts` | Uses that camera. Geometry, colours, materials and light: no line changed |
| `scene/SceneStage.tsx` | Buttons, keys, chosen point, less motion, arrangement of the buttons |
| `styles/ux.css` | Scene rules; more height for four phone boxes |
| `components/SoilSample.tsx`, `components/ui.tsx`, `i18n/ux.ts` | The soil label is kept free; three icons; words in both languages |
| `assets/scene/*.webp` (8) | The fixed pictures, rendered again from the same model in the new frames (`scene3d/stills.mjs`) |

**How it behaves.**
- Whole view: the distance is calculated from the outermost points of the model, the box, and the rectangles of the buttons. Near and far planes follow the model.
- Motion: 18 degrees to each side, one sway in 15 seconds. It stops while somebody uses the model and moves off again 2.5 seconds after the last touch, only if it was playing.
- Zoom: 1 to 6 times. The camera stops at least half a unit outside a hull around the model. A press chooses the point; the buttons go there. A wheel or two fingers keep the point under them in place.
- Move: right button or Shift with a drag; two fingers; Shift and arrows. Keys on the buttons: `+`, `-`, `0`, arrows.
- The page keeps its scroll: one finger up or down, a wheel down at the whole view, and a scroll that began outside.
- Less motion asked for: the live model at rest, everything by hand, changes at once.

**Results.**

| Check | Result |
|---|---|
| Vitest | 585 of 585 in 37 files, exit 0 (40 new tests) |
| Bridge tests | 227 of 227 |
| `tsc -b`, build | clean |
| 20 places, English light and Arabic dark at 1366, English dark and Arabic light at 390 (on `66bb0ce7`) | 1040 of 1040, `results/scene3d.json` |
| The nine distinct layouts again on `f1667f11` | 468 of 468, `results/scene3d-final.json` |
| Rest, tired device, hands, touch, resize, on `f1667f11` | 10, 28, 65, 40, 70: all |
| Earlier stages on `f1667f11` | R8 pages 144/144, five 84/84, headings 116/116; R7 role 13/13, report 16/16, history 28/28; R6 practice 24/24, live 13/13, scope 9/9, windows 13/13; R5 picture 6/6 |

The size check reads the drawn canvas. It takes every pixel of the farm and compares it with the edges of the box and with the buttons.

Pictures from the running application: `scene3d/before_after/` (20 places, before above after, four variants each; before is `5caaaa18`) and `scene3d/zoom/` (whole, chosen point, nearest, Reset). They show throwaway farms.

**Limits.**
- Software rendering only. Whether it runs smoothly on a graphics card, on a real phone or in Firefox and Safari is not tested. Touch was sent by the browser's own test interface.
- A device that draws fewer than about 11 pictures a second still stops the motion by itself. The play button starts it again and says why. This now needs 24 slow pictures, not 8, so a page that is still loading does not cause it.
- On a phone the farm takes the room that six buttons of 44 px leave. In the four low boxes it is about 130 to 170 px high.
- At 320 px the bar over the sign-in page is wider than the screen. It was so before this change and is not touched.
- With less motion asked for, the scene is now live at rest and not a fixed picture. Older published scripts that expect the fixed picture on a browser with WebGL describe the former behaviour.
