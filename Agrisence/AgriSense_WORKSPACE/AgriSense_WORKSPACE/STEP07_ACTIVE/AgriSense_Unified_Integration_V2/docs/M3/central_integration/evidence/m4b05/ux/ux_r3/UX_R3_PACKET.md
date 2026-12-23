# UX-R3: a dashboard that stays true while you look at it

Authorization: UX-R2 follow-up and UX-R3 only. Base `256afacf6c9635e32fe1abbd55b080809ace819a` on
`arena/fd54290f-agrisence`. Work stops here. UX-R4 has not started.

`TERM1_ACCEPTED`, `GATE_SW_ACCEPTED`, `GATE_FULL_ACCEPTED` and `PHYSICAL_ENABLEMENT` stay FALSE.
`FRQ-SOAK-1..4` stay open. **Integration stays on hold** (section "Integrity").

## See it

1. **Films:** `recordings/`. `INDEX.md` says what happens when. Start with `01_water_and_windows.mp4`.
2. **Try it,** from this folder: `bash owner_preview.sh` (sample farm) or `bash owner_preview.sh empty` (no farm).
   It prints an address and a one-time password, uses a temporary folder only, and removes it on Ctrl+C. It needs
   Node 22 and this workspace's Python packages (`PYTHON=` selects the interpreter).
3. **Pictures:** `screenshots/`.

There is no live Arena preview: the app refuses to be shown inside another site, and that rule was kept.

## What to click

Use a normal window for `viewer.house1` and a private window for `manager.farm`, side by side. The password is the
same. Leave the first on **My farm today**, House 1.

**Water,** in the second window, on **Irrigation**, House 1:
1. Growth stage: Vegetative. Roots grow in: Mineral soil. Soil moisture: 22. Water left in the tank: 80.
   Under **Limits for this plot**, set the longest pump time to 20.
2. **Get watering advice**, **Start a practice watering**, **Prepare the pump**, **Start the practice pump**.
   Water appears on the other screen within about four seconds.
3. After 17 to 19 seconds press **Stop the pump**. The water ends.
4. Enter the seconds the pump ran, multiplied by 1.75 and rounded down. **Record this amount**.
   The farm refuses an amount more than 15 % below the 35 ml it set aside, so do not stop much earlier.

**Windows,** in the second window, on **Ventilation**, House 1. The preview prints when windows may first move:
1. Window A. Growth stage: Vegetative. Inside 33 °C and 88 %. Outside 24 °C and 45 %. Weather: calm.
2. **Get advice for window A**, **Start a practice movement**, then **Accept the movement** within 30 seconds.
3. **Start moving**. The other screen says "not known now". **It has stopped moving**, choose *open*,
   **Record this position**. Only now does that window open in the picture.
4. Do the same for B; A does not change. To close: wait five minutes, then use inside 18 °C and 60 %, outside
   15 °C and 60 %.

## Proven, and only simulated

| Proven here | Only simulated, or not shown |
|---|---|
| The dashboard follows the farm's own records without a reload, from another account | No real pump or window moved. `physicalPumpCommand` was false every time |
| A and B are independent; an unconfirmed window is never drawn closed | Window positions come from the practice record; there is no position sensor |
| Water is drawn only while the farm's record says it runs, and stops with it | Millilitres are pump time × flow, not measured water |
| Six readings five minutes apart produce a climate prediction through the real path | Those readings were synthetic. Here the predicted temperature only repeats the last one |

## Open issues

1. **Integrity hold.** One protected file changed in UX-R1.1 without passing the adoption route. Central decides.
2. **Smoothness on a real graphics card is unknown.** Only software drawing was available.
3. **The leaf disease model was not run:** its packages are not installed here.
4. **Photo requests answer 503** (`G02_SCHEMA_NOT_INSTALLED`) in the test farm. The page calls them unavailable, never "none".
5. **The practice water day is a UTC day.** It can differ from the farm's own day around midnight; the page says
   when the counted day begins. Changing it is a domain decision.
6. **The farm refuses the sign-out of an account with no place left.** The notebook then destroys its only copy of
   the key, but the farm's record of that session stays until it expires. A domain change would be needed to end it there.
7. **Without a full practice setup, Simulation does not name an open watering.** Irrigation does.
8. The climate inputs are marked not verified as field sensors, so ventilation advice stayed blocked. That is the farm's rule.

## Integrity (2A)

`results/integrity.json`. Two clean clones, one environment. `6758e12` and `256afac` each give **6 failed, 13 passed**,
with the same six test names. The equal count hides a real addition:

| Record | Files that differ at `6758e12` | At `256afac` | New |
|---|---|---|---|
| r25 inventory | 19 | 20 | `services/rule4_simulation.py` |
| Candidate source adoption | 17 | 18 | same file |
| `cp01_protected_identities.json` | 19 | 20 | same file |

* Four of the six messages now also name this file. The other two (guard call sites, condition references) are unchanged.
* No earlier difference changed. The three record documents are byte-identical in both trees.
* The r25 inventory is a historical snapshot. The protected-identity record lists the file by its old digest
  `9fcc48f6…`; it is now `8251aaa9…`. The UX-R1.1 change is explanation text and comments only (648 cases compared
  then), but that does not make it authorized.

**Smallest compliant remedy, for Central to choose:** (a) review this one file through the separate adoption route,
without touching the r25 snapshot; or (b) restore the file and withdraw its UX-R1.1 text test, which brings the old
wrong sentence back. Either removes only this addition; the 17 to 19 earlier differences remain. Nothing was
changed, suppressed or recertified here.

## Practice watering (2B)

`results/practice_watering.json`. Practice plot, real browser and simulation, nothing injected. Asked 150 ml; the farm
allowed and set aside 35 ml, 20 s, 105 ml per minute.

| Run | Pump time | Time × flow, rounded down to 0.1 | Result | Uncertain |
|---|---|---|---|---|
| Before the fix | 17.082 s | 29.8 | confirmed, 29.8 | 0 |
| **After the fix** | **17.058 s** | **29.8** | **confirmed, 29.8** | **0** |
| After, stopped earlier | 16.653 s | 29.1 | failed, 0 (`flow_fault`) | 35 |

Page, history, report and database agree. Each run made one operation and one confirmation request, and a refresh added
neither. The third run shows that an unproven amount is not called a success.

**Defect found and fixed.** The page took the time of the last record update as the stop. The two are equal at first, but
recording the result moved it by 10.6 s, so a later update could have lengthened the pump time. The stop now comes from
the farm's own `stop` event. With no recorded stop the page works out nothing. This does not show that the 32.4 ml
of UX-R1.1 was wrong: that record lacks the times needed to check it.

## What changed

| Area | Result |
|---|---|
| Freshness | The open page reads again by itself: every 5 s while an operation is open, 15 s otherwise, readings every 60 s. It slows to 2 minutes when the farm does not answer, and stops when the tab is hidden. "Check now" does it at once. Reading time and checking time are shown separately |
| Reads only | Opening ten pages and leaving the dashboard running sent no write |
| Whose data | Every answer belongs to one account, plot, range and request. A late answer for another plot is dropped. Another account, an ended session or removed access clears the page |
| Failures | Each part fails alone. An unreadable part says so and is never shown as empty, zero or closed |
| History | One line per unit. Gaps stay open, repeats are dropped, order is corrected. Pointer, touch and keyboard give the exact value and time; a table holds the same numbers. A change is stated only against a comparable reading |
| Picture | Same facts as the words beside it. A field has no roof windows. An unknown window has a neutral look and a short reason |
| Place names | Long names are whole at 360 px, in both languages |
| Climate | The prediction says how far ahead it looks (10 minutes) |

Found late and fixed: an account that lost its last place was told the service could not be reached and had no way out.

## Climate path

`results/climate.json`. No readings: 0 of 6, no prediction. Three: 3 of 6, no prediction. Six, five minutes apart:
completed. Last reading 26 °C and 66.5 %; predicted 26 °C and 66.9 %. The model itself gave 26.1 °C, and the farm chose
its fallback, which keeps the last temperature. The readings were fed outside the browser; the prediction ran only
after the evaluation button was pressed. The newest reading must be under 10 minutes old, with 6 s of tolerance.

## Speed, on the same software renderer

From opening the page until the main button can be pressed, two rounds: R2 2.2 and 1.0 s on a desktop size, R3 1.6 and
0.6 s; R2 1.0 and 1.0 s on a phone size, R3 0.7 and 1.6 s. **R3 was slower in one of the two phone rounds.** Frames
took 72 to 105 ms in R3 and 80 to 106 ms in R2. On this slow renderer R3 rested its motion after about 6 s at both sizes;
R2 did not rest on the phone size in 20 s. These figures say nothing about your computer.

## Checks

Tested source: commit `f2ae1e3b`, tree `f5591033773f`. After it, only this evidence folder was added.

| Check | Result |
|---|---|
| Browser acceptance (`acceptance.json`) | 98 of 98, one run on one build |
| `npx vitest run` | 243 of 243 |
| `node --test server/__tests__/*.mjs` | 163 of 163 |
| `npx tsc --noEmit`, `npm run build` | clean |
| Affected Python tests | 271 passed, 6 failed, 6 skipped. The 6 are the integrity failures above. No Python file changed in this round |

* The films, the owner demo, both later waterings and the climate run used `7e10cf1d`, before the late fix. That fix touches
  only the session answer, one page and its words.
* Races, failed reads, a hidden tab, WebGL loss and one water picture used injected answers, and are labelled so.
  The owner demo, the watering, the climate run and the removed access did not.
* Every fault was shown by a failing test first (`results/failing_controls.txt`): 23 of the 29 dashboard tests failed on R2.
* Five older tests changed: three gained a field the farm now sends (stop time, or how far ahead), and two expect the plainer words.
* Not run: other Python campaigns, the disease model, real devices, screen-reader software, a real phone.

Commits: `c7e64066` stop time, `fedeb9f8` dashboard, `e3ecdbf8` wording and place names, `7e10cf1d` picture and horizon,
`f2ae1e3b` removed access. `tools/` holds the scripts used for the demo, watering, climate and integrity results; their
paths and environment are those of the test machine.
