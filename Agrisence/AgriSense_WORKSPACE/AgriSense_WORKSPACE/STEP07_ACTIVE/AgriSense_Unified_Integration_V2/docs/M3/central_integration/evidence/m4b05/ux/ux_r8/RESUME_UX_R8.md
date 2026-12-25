# UX-R8 resume ledger

Read this first when continuing. This record is not an acceptance.

| Item | Value |
|---|---|
| Branch | `arena/fd54290f-agrisence` (the only branch this session may push) |
| Entry commit / tree | `edd3610fc00d2a3ea9c19d03d43afa03380b72e4` / `10668b9c70941d39dd62e901ac8ca6c66e3d4c6e` |
| Protected refs at entry | `arena/92fe256e-agrisense` `06b703b7c462789ff0385ceb979218c29bd4f109`; `arena/92fe256e-agrisence` `e36181b035ab33602974539bb6c0366771024109` |
| Work area | fresh clone `/home/user/uxr8/repo`; the older checkout was not touched |

Rules in force: English only, no media, evidence is text and JSON, fast-forward pushes with an explicit refspec, code commits separate from evidence commits. The cumulative R1 to R6 patch was not used.

Read before editing: `UX_R7_PACKET.md`, `RESUME_UX_R7.md`, the four R7 result files, and the code named below.

## What the inspection found, before any edit

| Item | Finding |
|---|---|
| P0-1 late open | `reconcile()` in `src/state/bench.ts` turns an empty list after an ambiguous open into `refused`. The page then says that nothing was opened, and offers a new watering. A list also cannot name the request it answers: the match is "the newest one of mine that was not there before" |
| P0-1 duplicate | A person can start the guided practice again while an earlier open is unresolved. After a page change or a reload the unresolved open is forgotten |
| P0-1 evidence available | The farm keeps the `payload` of an operation and hands it back; the bridge already uses it for `requested_by`. A page-made request id can travel the same way with no change to the farm's contract. A refused connection between bridge and farm proves that the request never arrived; a timeout or a lost reply proves nothing |
| P0-2 stale tab | The bridge compares nothing before it forwards. The page notices another account only from the answer, after the write. `handle()` in `server/bff.mjs` has one place where the session is known and nothing has been sent yet |
| P0-2 second gap | When the page itself adopts a new account, a step of the old page can still run between binding the new account and removing the old page |
| P0-2 sign-out | `signOut` unbinds the account before it asks to sign out, so a stale tab can end the other account's session |
| P1 title | `index.html` has a fixed English title and nothing changes it. `Reports.tsx` changes it for the time of a print and puts it back |
| P1 last place | The bridge already treats a 403 from `DELETE /g01/sessions/current` as a local sign-out (since R3) and one test covers part of it. Not covered: cookie cleared, the farm was asked, the old cookie causes no farm request. G01 answers 403 there because an account with no membership cannot be verified |
| P2 clock | `SoilSample.tsx` compares the farm's start time with `Date.now()`. The status and step answers already carry the bridge's `readAtUtc`, and the bridge only accepts a farm on the same machine (`server/main.mjs`), so both times come from one clock. `plotFacts.ts` already relies on it |

## Intended files, all under `user_web/`

| Slice | Files | Tests |
|---|---|---|
| A late open | `src/state/bench.ts`, `src/api/client.ts`, `src/api/contract.ts`, `server/bff.mjs`, `Watering.tsx`, `SoilSample.tsx`, `Controls.tsx`, `Simulation.tsx`, `Session.tsx`, `src/i18n/sim.ts` | `pump-recheck.test.tsx`, a new late-open test, a new bridge test |
| B stale tab | `server/bff.mjs`, `src/api/client.ts`, `src/state/Session.tsx` | new bridge test, new page test |
| C title | `src/i18n/I18nProvider.tsx` | new page test |
| D last place | tests only, unless the test fails | bridge test |
| E clock | `src/state/bench.ts`, `SoilSample.tsx` | fast and slow device clock |

No Python, Rule, threshold, profile, schema, model, G01 or G04 file is to be changed.
Then: final regression on the exact last code commit, results, packet, open items.

## Progress

| Slice | Commit | State |
|---|---|---|
| A late opening | `5f00aa88` | published, read back |
| B stale tab | `18330a02`, `dd235c4e` | published, read back |
| D last-place sign-out, test only | `69d6abbe` | published, read back |
| C title | `85da06c3` | published, read back |
| E device clock | `8a649774` | published, read back |
| F heading level in panels | `e4343905` | published, read back; found by the browser checks |
| G blank paper during the fade | `821d841f8f4878597dc72102f3c2b5d9dfdbc6c7` | published, read back; **last code commit, the one tested** |
| Evidence, packet, open items | the commit after it | see `UX_R8_PACKET.md` and `OPEN_ITEMS.md` |

Differences from the plan above: `Watering.tsx` needed only its sentence; new files are `src/state/opening.ts` and `src/state/farmClock.ts`; B also touched `App.tsx` and `Setup.tsx`; F and G were not planned.

A first full browser run on `e4343905` was stopped, because it led to the finding behind G. Everything was run again on `821d841f`; only the two runs on the entry commit are kept from it.

To continue: a fresh clone in a new folder, compare the remote head, read the packet, then `OPEN_ITEMS.md`. While browser checks run, nothing may build `user_web`, because the build removes the page files for a moment.

No acceptance, merge, pull request, deployment or device action was made.

## Follow-up: `open-never`

Asked by the owner after the packet: compare the two failing rows on `6e9a46cd` and `821d841f`. Done in new checkouts of both commits, three runs each. Result: equal counts, one obsolete expectation, no code change. See section 7 of the packet. The last code commit is still `821d841f`.

## GUI closure 1: times on `/simulation`

Written before any edit. Remote head at the start: `a8e5a6d955ed65e9b0a79222421d637ca16b94ea`; both protected branches as before. Last code commit: `821d841f`.

**What the code does now.** Five times on this page are written in the device's zone and name none: "Read at" (`Practices.tsx`), "Checked at" and the start of a watering that cannot be followed (`SoilSample.tsx`), the newest accepted reading and the time of an alert (`Simulation.tsx`).

**Where the zone comes from.** `GET /farms` returns `timezone` for each farm, and `verify()` on this page already reads that list. Everything on the page belongs to the practice farm `synthetic-lab`, so the zone of that record is the right one, as on the other pages for the same plot. The grower's own farm is not asked for it.

**Plan, page code only.**
- One strict helper: the farm's zone, or nothing. The shared `usableZone` turns a missing zone into the device's and is not used here; it stays as it is for the other pages.
- One formatter for all five times, so that the page never mixes two zones. It names the zone in the reader's language.
- No zone on the record: the time is given in UTC, marked as UTC, and the page says that the farm's zone is not known.
- Files: `Chart.tsx` (helper only), a new `src/state/farmTime.ts`, `Simulation.tsx`, `SoilSample.tsx`, `Practices.tsx`, `src/i18n/sim.ts`, a new test `farm-time.test.tsx`.
- Not touched: stored times, watering lengths, Rule 4, pump steps, the bridge, any Python file, the zone the page writes when it sets up the practice farm.

**Next:** test first and see it fail, then the change, focused and full tests, `tsc -b`, build, browser check on a throwaway farm, code commit, evidence commit.

**Done.** Code `53d06634fd0860be897c14fe3563615a55e1d603`, published and read back: **the last code commit now.** The new file is `src/state/farmZone.ts`, not `farmTime.ts`, because `farmClock.ts` already has a `farmTime()`. Results are in section 8 of the packet. Not part of this and left open: the times on other pages that still follow the device, see `OPEN_ITEMS.md`.

## GUI closure 2: farm time on every grower page

Written before any edit. Remote head at the start: `85b6ffe4467d80ed948e22c62533b72ea905c899`; both protected branches as before. Last code commit: `53d06634`.

**Owner decision.** The Egypt demonstration practice farm uses `Africa/Cairo`. This holds for that one farm only. A real farm keeps the zone on its own record.

**What the code does now.**
- `prepare()` in `Simulation.tsx` writes the practice farm with a fixed `UTC`, each time a person runs the setup. The provisioning script `cp05/cp06_bootstrap.py` already gives it `Africa/Cairo`; the page's setup then puts UTC over it.
- Alerts, Camera, Journeys, the photo line of the overview and the session's end in Settings use the device's zone and name none.
- The overview, its chart, Irrigation and Ventilation use the farm's zone. Only the chart names it. Without a usable zone they take the device's silently.
- Found while reading, and missing from the open items: the date a crop began in Setup falls back the same way, and History then names the device's zone as if it were the farm's. Reports says that it uses the device's zone.
- The zone on the farm's record is stored and returned by G01 and read by nothing else in the farm service.

**Plan, page code only.**
- Practice farm: the existing setup request writes `Africa/Cairo` when there is no record, or when the record carries the demonstration's code and exact name and its zone is UTC, missing or unusable. Another zone somebody chose there stays. A record with that code and another name keeps its zone. Nothing is written on a visit; an existing record changes when its owner runs the setup again, and the page says so.
- One hook for all farm times, with the zone's name. Without a usable zone: UTC, marked, with the words that the farm's zone is not known. While the farm's record is still being read: UTC, marked.
- The session's end: the viewer's own zone, named as this device's; UTC, marked, if the device gives none.
- The formatter without a zone and the shared fallback to the device are removed, so that no page can take them again.
- History and Reports keep the device's zone for a farm without a usable one, because there it also decides where the chosen days begin, and so what is asked. History will say it plainly.
- Not touched: requests other than that one zone, stored times, pump, Rule 4, the bridge, Python, any real farm.

**Next:** tests first, the change, full tests, `tsc -b`, build, browser on throwaway farms, code commit, evidence commit.

**Done.** Code `ee2424f38e700b37acab3acffc6e70d98f86d12d`, published and read back: **the last code commit now.** Results are in section 9 of the packet and in `results/farm-zones.json`. Left open, see `OPEN_ITEMS.md`: older practice farms need one press by their owner; History and Reports keep the device's zone, named, for a farm without one; two old unhandled errors in `render.test.tsx`. No further step is planned in this stage.

## GUI closure 3: headings of the full-page screens, focus evidence, test exit code, local run

Written before any edit. Remote head at the start: `9e8088f17e41482589613c384325a1c93fc05318`; both protected branches as before. Last code commit: `ee2424f3`.

**What the code does now.**
- `StatePanel` always writes a level 2 heading. That is right under a page title. `App.tsx` also uses it as the whole page three times: first loading, "no farm open to this account", "cannot reach the service". Those have no level 1 heading.
- Found while reading, the same fault: `ChoosePlace`, which seven pages show instead of themselves while no plot is chosen, and one passing moment of Setup.
- `render.test.tsx` answers every read with one body. For `/observations` it has no `freshness`, so the overview throws after two tests have already passed. That is where the two unhandled errors and exit code 1 come from.
- `ux.css` gives every element a transition of 1 ms on all properties when less motion is asked for. The R7 browser script asks for less motion and reads the focus outline in the same moment. This may be why it reads `0px`; it is to be measured, on `6e9a46cd` and on the current code.

**Plan.**
- Code: one property of the shared `StatePanel` for "this is the page", used at the places above. Same words, same look. No heading is added where a page has its own.
- Tests: headings of the three screens and of the waiting moment of every page, both languages. A complete observation answer in `render.test.tsx`; no assertion and no production code is changed for it.
- Evidence only: the focus question. The R7 script stays as published. A product change only if a real defect is reproduced.
- History and Reports keep the device's zone, named, for a farm without a usable one. The owner confirmed it: that zone also fixes the chosen days.
- A local-run guide for the owner, from the existing scripts, tried from a new clone with a new Python environment.
- Not touched: Python sources, bridge, contracts, Rules, any farm record.

**Done.** Code `e992f0d609d346efe21e62b0172ca8b6713b9786`, published and read back: **the last code commit now.** The pages that showed the farm list being read without a main heading were eight, not seven. The guess about the 1 ms transition was right. Results: section 10 of the packet and five new files in `results/`. Left: the owner's own practice farm, once the owner has a running notebook (`LOCAL_RUN.md`, section 6); Central items C1 to C9 as before. No further step is planned in this stage.

## Global 3D farm scene: whole model in every place, visible motion, zoom

Written before any edit of the application. Remote head at the start: `5caaaa181975749dc1ad5432eda7c2e7206a82b2`; both protected branches as before. Last code commit: `e992f0d6`.

**What the code does now, seen in the browser on an unedited build** (19 of 20 places; the list is `scene3d/hosts.mjs`).
- One model (`scene/FarmScene.ts`) and one host (`scene/SceneStage.tsx`). Every page uses them; there is no second scene to repair.
- The camera is a fixed table with one distance per view. Nothing is measured from the model. Only the sign-in view shows all of it. My farm today, crop guide, place choice, irrigation, ventilation and simulation cut the palms, the ground or the beds.
- The motion is a turn of about 3 degrees each way in 28 seconds. That is why it cannot be seen.
- There is no zoom and no pan. With less motion asked for, there is only a fixed picture, so the model cannot be turned either.

**Plan.**
- A camera part of its own beside the model. It measures the real geometry, fits all of it into the free part of its own box for the whole width of the motion, and does so again on every resize. The buttons are part of what is kept free.
- The model, its colours, materials and light are not changed.
- Zoom moves the camera towards a point on the model. It never scales the canvas. The camera stays outside a hull around the model.
- Wheel: towards the pointer. At the whole view, scrolling down still scrolls the page, and so does a scroll that began outside. Pinch and two-finger move on touch; one vertical finger still scrolls the page.
- Motion: a wider, slow turn. It stands back while somebody uses the model, and goes on only if it was playing.
- With less motion asked for: the live model at rest, with every control. This replaces the fixed picture there, because the request asks for manual use to stay possible. Published scripts R1 to R5 expected the fixed picture; that expectation is obsolete, not a regression.
- The fixed pictures are renders of this model in the old frames. They are rendered again from the same model in the new frames.
- Not touched: backend, bridge, contracts, Rules, any farm record.

**Done.** Code `66bb0ce7e359b2162822a9cb2c9f138f63aa8595` and `f1667f11463c02d7109c9aeee84a2e73e7db8847`, published and read back: **the second is the last code commit now.** Results: section 11 of the packet, `results/scene3d.json`, `results/scene3d-final.json`, and the pictures in `scene3d/`.
- The commit that holds this plan, `cce4ad7a`, has the message "x". It was published by a trial call of a helper script. Its content is the plan and two scripts, as meant. Published history is not rewritten, so the message stays.
- Found on the way and corrected before publishing: closing two fingers all the way left the farm pushed aside; a half pixel hid the better button arrangement on phones; the note about resting made the farm smaller.
- The rule "no media" at the top does not hold for this step: the owner asked for screenshots from before and after. They are in `scene3d/` only.
- Left: section 11, "Limits". No further step is planned in this stage.
