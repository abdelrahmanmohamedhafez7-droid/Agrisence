# UX-R1: owner design review build

Authorization: AGRISENSE AI V1, TERM 1, UX-R1. Base: `06b703b7c462789ff0385ceb979218c29bd4f109`
(tree `b1aa9704c15eeb70e0f3bc5df4aa33eab0d68d53`) on `arena/92fe256e-agrisense`.
Work stops here for owner and Central review. UX-R2 has not started.

`TERM1_ACCEPTED`, `GATE_SW_ACCEPTED`, `GATE_FULL_ACCEPTED` and `PHYSICAL_ENABLEMENT` stay FALSE.
`FRQ-SOAK-1..4` stay open.

## Open issues

1. **Five pages still use technical words.** Irrigation, ventilation and settings print stored codes
   such as `farm-a`, `mineral_soil` and `not_established`. Camera and farm setup have the new look,
   but were not rewritten. Every route still works, and no page overflows on any tested size.
2. **The farm's own reason is wrong in one case.** After a first watering, the irrigation rule keeps
   going until its 40% target. At 36% it still answers "36.0% VWC is below start threshold 30.0%".
   The page restates it truthfully. *Smallest next change:* a separate sentence for the continuing
   case in `rules/rule4_dynamic.py`. It was not changed, because rules are outside this stage.
3. **No real graphics card was available.** Motion was checked with software rendering only (below).
   Smoothness on the owner's computer is unknown.
4. **Leaf photo requests are unavailable here.** The route answers 503 `G02_SCHEMA_NOT_INSTALLED` in
   the test farm. The page says it cannot tell whether a photo is waiting.
5. **Leaf disease analysis and a full climate prediction were not exercised.** The image model's
   packages are not installed here, and six readings five minutes apart were not collected. The pages
   show the farm's real "waiting" answers.
6. **No window movement was completed.** Straight after setup the farm refuses it: a window must stay
   closed for 300 seconds first. The refusal is shown in words. The full practice run and the picture
   were checked with both windows closed. An open window was checked only against a test double.
7. **The place name is cut short in the phone's place selector.** The page heading shows it in full.
8. **Watering limits are provisional.** They are unverified and for simulation only, and the page says so.
9. **One test-data warning.** `alerts.test.tsx` logs a missing React `key`. The browser runs show none.

## See it

* **Film:** `ux_r1_motion.mp4`, the real page in real time. Three cuts are listed under "Film".
* **Pictures:** `screenshots/`. `a-` welcome, `b-` my farm today, `c-` crop guide, `d-` simulation.
* **Live, on your own computer:** `bash owner_preview.sh`. It makes a throwaway synthetic farm in a
  temporary folder, prints an address and a one-time password, and removes everything on Ctrl+C.

The product refuses to be shown inside another site's frame and accepts only its own address. Those
rules were not relaxed, so there is no live Arena preview.

### What to click

1. Welcome: **Get started**, then sign in. Try the language and the theme at the top.
2. Choose **House 1**. Read the next action, switch the chart to **Last 7 days**, open the table.
3. Choose **Open block**. It has no readings, and the page says so.
4. **Crop guide → Find crops for my soil → Fill in example readings → Find crops.** Then **Reports**.
5. **Simulation**: agree to the setup, ask at 22%, press **Try moist soil** and ask at 42%. Then go back
   to dry soil, ask, and **Run a practice watering** (about 86 seconds).
6. After a practice watering the farm waits five minutes. It then expects a higher soil number, so 22%
   no longer gets "Yes". This is the farm's own rule. A new preview starts fresh.

## Coverage

| Requirement | State | Evidence |
|---|---|---|
| A. Welcome, sign-in, return, sign-out, bookmark, no-farm account | Verified | groups `welcome`, `simulation`, `keyboard` |
| B. My farm today: place, age, next action, chart with table, four time windows | Verified | group `today` |
| B. One place selector; a late reply for the old place is dropped; a grower sees only their plot | Verified | group `today` |
| B. Phone navigation: four destinations and a labelled More sheet | Verified | groups `keyboard`, `matrix` |
| C. Two choices; all six environment and goal pairs; stale answers removed; range checks | Verified | group `guide`, `guide.test.tsx` |
| C. Full positive recommendation from the farm, carried into the report | Verified | group `guide` |
| D. Two editable soils; same value in both checks; no silent clamp; explicit setup | Verified | group `simulation`, `simulation.test.tsx` |
| D. Practice watering, started only by its button | Verified, simulated | film, `simulation.test.tsx` |
| D. Window movement in the picture | Implemented; refusal verified, movement not completed | open issue 6 |
| 3D scene, dusk scene, soil-bed selection with an equivalent button | Verified in software rendering | groups `rendering`, `keyboard` |
| No WebGL, lost context, reduced motion, farm not answering, session ended | Verified | group `fallback` |
| Arabic and English, light and dark, 1366, 820 and 390 px, ten pages | Verified: no overflow, no console problem, no write on opening | group `matrix` |
| Leaf disease analysis, full climate prediction | Open | open issue 5 |
| Plain words on irrigation, ventilation, camera, setup, settings | Deferred | open issue 1 |

What comes from the farm: readings, ages, alerts, water totals, window positions, crop answers,
watering advice and the practice watering record. What is only a picture or a draft: the landscape,
the soil colour under a typed number, and any number not yet sent. The page labels them.

### Sequence

UX-R1 (this) → review → UX-R2 → UX-R3 → UX-R4 → UX-R5 → UX-R6 → UX-R7 → UX-CP06 (final Arabic and
English, accessibility, degraded-state and two-actor checks, release packet). Central sets the content
of each stage. This stage hands over open issue 1 as the first candidate for UX-R2.

## Checks

Tested source: commit `b053234`, `user_web/` tree `eb9f37c3bd7c`.

| Check | Result |
|---|---|
| `npx vitest run` | 118 passed, 0 failed, 0 skipped (96 at the base) |
| `node --test server/__tests__/*.mjs` | 148 passed, 0 failed, unchanged from the base |
| `npx tsc --noEmit`, `npm run build` | clean |
| Browser acceptance on the real local stack | 87 of 87 rows, `acceptance.json` |

Browser rows: welcome 12, today 17, guide 10, simulation 16, fallback 9, keyboard 6, matrix 12, rendering 5.
Today, guide, simulation, fallback and rendering ran on `b053234`. Welcome, keyboard and matrix ran on
`ce16827`; the only later change is the wording of one watering answer and its test.

The matrix rejects stored codes only on the pages this stage rewrote. What it found on the others is listed
in `acceptance.json` as `openForLaterStages`. Python suites were not run: no backend file changed.

Found by these checks and fixed: the report printed every caveat but not the crop answer; an empty plot
was given another plot's reading time; a session that ended while the simulation page loaded was not
reported; a chart was once drawn stretched (seen in one picture, not reproduced, now prevented and
checked); waiting and blocked steps wore a green label.

## Rendering and size

Chromium 158.0.8127.0, headless, at 1366 × 768, 820 × 1180 and 390 × 844. WebGL 2 was available through
SwiftShader, which draws on the processor. **These times say nothing about a real graphics card.**

| Measure | Value |
|---|---|
| First load: script, styles | 541.7 kB (154.4 gzip), 52.1 kB (10.5 gzip). Base: 442.7 (122.2), 32.1 (6.9) |
| First load: fonts, still picture | 54.9 kB, 85.1 kB |
| Loaded later, only when 3D will run | 597.7 kB (153.6 gzip), requested 0.4 s after the page began |
| Software frame time | average 135 ms, worst 1.9 s, pixel ratio 1, 44 frames |
| Eight moves between the two scenes | 10.6 MB before and after, one canvas |
| Wheel over the picture | scrolls the page |
| No WebGL | the 3D code is never downloaded and the still picture stands in |

## Film

`ux_r1_motion.mp4`, 1100 × 700, no sound. Kept parts play at their own speed. Cut: typing the test
sign-in, and the wait while the practice watering ran.

Order: welcome, choosing a place, House 1 and its chart, Open block with no readings, a real crop answer,
simulation setup, dry-soil advice, a practice watering, the farm asking to wait, Arabic, dark theme.
It was filmed on the farm that `owner_preview.sh` makes, so that script is tested too.

## Assets

The landscape is original procedural geometry in `src/scene/FarmScene.ts`; the still pictures were made
from it. Three.js 0.188.0 is MIT. Readex Pro 5.3.1 is OFL-1.1. Both are bundled and exactly pinned.
Nothing loads from another site.

## Progress record

| Step | Commit | State |
|---|---|---|
| Entry check, isolated test farm, baseline | none | done |
| Dependencies | `1f8abfb` | done |
| Scene and still pictures | `e34ba13` | done |
| Visual foundation | `7d4bf64` | done |
| A, shell and phone navigation | `9fbc7dc` | done |
| B | `6ef3bd4` | done |
| C | `20ae4b5` | done |
| D | `c6a0647` | done |
| Fixes from browser acceptance | `ed031eb`, `ce16827`, `b053234` | done |
| Evidence packet | this folder | done |
| Owner and Central review | none | **next** |

To repeat the browser checks, see the first lines of `acceptance.mjs`.
