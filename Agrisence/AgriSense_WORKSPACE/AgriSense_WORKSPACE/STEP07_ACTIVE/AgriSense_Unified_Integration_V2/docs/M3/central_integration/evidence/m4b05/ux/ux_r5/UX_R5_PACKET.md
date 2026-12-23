# UX-R5 packet: plant health, camera, alerts and controls

Status: finished for review. **Not an acceptance.** GUI and practice farm only.

## Identity

| Item | Value |
|---|---|
| Branch | `arena/fd54290f-agrisence` |
| Entry | `946336e22a003441e6f3e128c14ae3ced0c2a993` |
| Last code commit | `9a63707564b28202e04862990a6ff82c97214763`, tree `a7004ad373ef9dc9c4586753f54710b0412f37d8`, read back from the remote |
| This packet | the evidence commit right after it |

| Slice | Commit |
|---|---|
| 1 Plant health and camera | `d2517c57beedfdd8bb390b783aa8c0b8fbc5d17e` |
| 2 Alerts | `fc5aa65b4526c17f6ef43f41d09a55d1bd758976`, later fix `9a63707564b28202e04862990a6ff82c97214763` |
| 3 Irrigation and 4 Ventilation (one commit, because both use `ControlPage`) | `39a7cdd9e1ebef9d99f1c3d29398fe3361aff819` |
| 5 Picture on the control pages, faults found by the browser pass | `66a64bbe9b0a801a477db090d72f5341d3baf455`, `23aeef71e6c3b151321432c889530714ab8128d6` |

Every push was a fast-forward to this branch only.

## What a grower gets

- **Plant health.** The quick check (answers now, keeps nothing) and the photo request (kept in the farm's records) are two choices. The crop comes from the open season. Saving a photo and getting a result are shown as two steps. A picture file is never called a farm photo. A crop without a model is refused before a photo is chosen.
- **Alerts.** Seen is not solved, and the page says so. It says that no message is sent. A check that could not read every record no longer reads as "nothing wrong".
- **Irrigation.** The amount asked for stands beside the smaller amount the farm allows. Each step of a practice watering is shown. A stop is not a delivery. The recorded amount says where it came from: typed by a person, or worked out on the practice bench. No flow meter is involved.
- **Ventilation.** Windows A and B are separate throughout. A window that moves, or whose result is not confirmed, stands nowhere in the picture. Bad or unknown weather, the rest time and an open movement are said in plain words in both languages.
- **Picture.** The one existing 3D scene is on both control pages and is driven by the farm's record only, not by buttons.
- **Rights first.** An account that may only read sees the records and no action that would be refused.

## Faults the browser pass found, all fixed

1. Two plots offered an irrigation form that could never be sent, because the farm lists no growth stage or no profile for their crop. They now say so.
2. The source of a recorded amount was missing right after recording it, and appeared only on the next reading. A test fixture was more generous than the real farm and hid this.
3. The window card gave the day of its first setup as the day of its present position.
4. Weather refusals and several "hold" reasons appeared as English quotes on the Arabic page.
5. On a phone, the word "Acknowledged" ran out of its box.

## Tests

| Check | Result |
|---|---|
| `npx tsc -b` | clean |
| `npx vitest run` | 302 passed, 0 failed (25 files), at `23aeef71`; the commit after it changes only the bridge |
| `node --test server/__tests__/*.test.mjs` | 182 passed, 0 failed |
| `npm run build` | ok |
| `node acceptance.mjs results` | 102 passed, 0 failed: 100 against the real farm service, 2 deliberate failures. Full run at `23aeef71`; the alerts group was run again at `9a637075` |

The browser pass covers Arabic and English, light and dark, desktop and one phone size. It checks sideways scroll, cut-off text, overlapping blocks, names of controls and visible keyboard focus by measurement. Results: `results/browser.json`. No picture or recording was made. Python suites were not run: no Python file changed. The six journeys were not run again in the browser; their page tests are in the 302.

## What the evidence is

| Kind | Items |
|---|---|
| Real farm service, throwaway farm | sign-in, crop season, photo requests, storing a photo, refusals, alert check, acknowledge and refused close, viewer rights, irrigation advice, ventilation advice, rest time, weather refusal |
| Simulated by the farm itself | every watering (150 ml asked, 35 ml allowed, 31 ml recorded) and every window movement. No physical command was sent |
| Synthetic | the leaf picture and all typed readings |
| Page tests only, not seen live | a leaf **result**, a failed watering confirmation, a window whose position became uncertain after a movement |
| Unavailable here | a model result: PyTorch and Ultralytics are not installed, and no permitted leaf sample is available. The live answer is "the model cannot run" |
| Not proven | disease accuracy; smoothness on a real graphics card (software rendering only) |

## Open items

| Item | Owner | Next action |
|---|---|---|
| The farm answers an alert check with 200 and no alert when commit `dbad70eb21ea8e12644b78b600b69e34ee35cf97` is missing from the clone (`P7_REUSE_UNAVAILABLE`). The page now reports the unread records | Central, G04 | decide how a deployment carries that evidence |
| No way to close a photo alert (`inference_degraded`) was seen. Not proven impossible | Central, G04 | define the recovery evidence for photo alerts |
| All leaf guidance entries are marked not reviewed. The page says so | Central, agronomy | review the guidance |
| No growth stages for the open-field tomato, no greenhouse profile for garlic, so no advice there | Central, crop profiles | decide the coverage |
| A real leaf result needs the pinned runtime and a permitted sample | Central | provide both |
| An account whose last place was removed cannot sign out at the farm before its session expires | Central, G01 | unchanged since R4 |
| Rule 4 adoption and the six integrity failures | Central | unchanged, untouched, not claimed as resolved |
| The record under the picture on the control pages is read again after an act or on request, not by itself. The picture reads by itself | GUI | consider in UX-R6 |

## Not touched

No media added or changed. No backend, rule, threshold, model, pin or adoption file changed. Protected refs read back unchanged: `arena/92fe256e-agrisense` at `06b703b7c462789ff0385ceb979218c29bd4f109`, `arena/92fe256e-agrisence` at `e36181b035ab33602974539bb6c0366771024109`. TERM1_ACCEPTED, GATE_SW_ACCEPTED, GATE_FULL_ACCEPTED and PHYSICAL_ENABLEMENT stay FALSE. FRQ-SOAK-1 to 4 stay open.

## Recommendation

Review this packet, then open UX-R6 by a separate directive. UX-R6 was not started. A real leaf result is the most useful thing to unblock first.
