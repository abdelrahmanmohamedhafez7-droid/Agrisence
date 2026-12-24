# UX-R7 packet: product readiness and safe continuation

Ready for Central review. **This is not an acceptance.** No acceptance flag, deployment, physical command, hardware, Flutter, merge, pull request or media.

| | Commit | Tree |
|---|---|---|
| Entry | `d0542e320c33a37e6a9b9615c8ea51e207bdc325` | `64acec02c5a289629f9d86f7f73e1dfcd7d2e29d` |
| A, role label | `0b2c16a8b54f1d01e044bd9db9e38e7cadcb4745` | `260b8bfa6c8cc8ef123509db6c98ea941f499f90` |
| B, print control | `d6680041ac02d455547e58c79decea21bb8c9a6a` | `98be553aea035154765808c154085f13fbc347a6` |
| C, history | `0f7c7c624aa2341946ea72b855101b2724816df9` | `92156f82ce7b02f41739efdac37d1299dbbe6d99` |
| D, practice pump | `50d3c37584c1b4229d8af820917a798e4e4777f9` | `0ba8df40996272cd29c06c37ba750ddc2a0e84f5` |
| **E, last code commit, the one tested** | `6e9a46cdc39424c3adedcac52bcea240cdf9a978` | `3975144935e583f97bb7fb90bf7ee4abf87932fd` |

The evidence is the commit after the last code commit. A file cannot name its own commit; the report to the owner gives it. Branch `arena/fd54290f-agrisence`, normal fast-forward pushes only, each read back.
Protected branches, read again at each push and unchanged: `arena/92fe256e-agrisense` `06b703b7c462789ff0385ceb979218c29bd4f109`, `arena/92fe256e-agrisence` `e36181b035ab33602974539bb6c0366771024109`.

One departure from the directive: the commits of A, B and C hold code and ledger together. From D on, code and evidence are separate commits.

## What changed, and why

| | Shown on the old code | Now |
|---|---|---|
| **A. Role** | Yes. The bridge named the first role in the alphabet, so an owner who joined the practice plot became "operator" in its session answer. No page printed it | The bridge names a role only when it is the same in every place. Settings says "Your role on House 1 · North field: Owner", from the farm's own answer for that place, or "Member" when there is no single role. Rights are decided as before and never read the label |
| **B. Print** | Yes. "Download PDF" and "Print" both opened the print window. Answers of the browser tab stood under "every part was read from the farm" | One button, "Save as PDF or print", with a line that names the browser's print window. The completeness line covers farm records only. No package and no route added |
| **C. History** | Yes, 12 of the first 14 new tests failed. A list that could not be read said "Nothing here". A report said "No photo was recorded" for days that a cut list never reached | Answers are marked "Only in this browser tab". No records, no permission, could not be read, cut short, and not kept by the farm are five different answers. The photo limit is always named. No storage change |
| **D. Pump** | Yes, 9 of the first 12 new tests failed | See below |
| **E. Pass** | Yes. In Arabic the practice plot had two names, and Settings wrote one number in other digits | One name; digits of the language |

### D. The practice pump after a lost answer

It can be proven with the farm's existing read, so "Check again" now works while the other checks of a practice still run.

- One press is one read, with a limit of 20 seconds. There is no timer. It never sends a step.
- Only the same watering answers for itself. On the old code, after a request that never arrived, an **older** watering was shown as "finished" in its place; on the Irrigation page a **later** one could be. Both are fixed.
- If no reference ever came back, the farm's list decides: nothing newer means nothing was opened; one newer watering of this account is taken; anything else stays unknown.
- A failed read leaves "not known", never "off". "Running" is said only inside the time the farm allowed.
- Stop and "Record the practice result" wait until the practice is over, and the page says so.
- An answer that comes after the page was left, after another account signed in, or after a newer reading is dropped. On the old code the page went on sending steps for the first account's watering.
- Picture, spoken label and words were compared at every change of the page.

One new test first failed for a reason of its own: past the allowed time the page offers Stop beside "not known", because the farm's record still says running. That is UX-R6.1 behaviour and stays. The test now asks for exactly that, and still compares picture and words in every frame.

## Checks on the last code commit

| Command | Result | Kind |
|---|---|---|
| `npx vitest run` | 406 of 406, 31 files | made-up farm |
| `node --test server/__tests__/*.test.mjs` | 190 of 190 | made-up farm |
| `npx tsc -b`, `npm run build` | clean | |
| `acceptance.mjs role,report,history,pages` | 142 of 142: role 13, report 16, history 28, pages 85 | 130 real, 12 with a failure or an answer made on purpose |
| `pump_recheck.mjs`, 7 cases, a new farm each | 83 of 83 | real farm; the lost replies are made on purpose |
| R6 script, unchanged: `live,practice,windows,scope` | 59 of 59 | 55 real, 4 deliberate failures |
| R6.1 pump script, unchanged: 4 cases | 34 of 34 | real farm; lost replies on purpose |
| `inspect_pdf.py` on 4 PDFs | A4, tagged, right language, fonts embedded, no raw words | text and metadata only |

The R6 group `windows` first stopped at 1 of 2, because the farm refuses window movements for 300 seconds after a recorded position and the farm was younger than that. It passed 13 of 13 later on the same farm, with nothing changed.

`pages` read Settings, Reports, History, Simulation and Irrigation in both languages, both themes, at 1366 and 390 pixels, with less motion and without WebGL: width, direction, overlap, names, contrast, headings, keyboard stops, focus marks, and the language after a reload. Text on gradients is left out of the contrast check.

**Real** means the real farm service with a throwaway farm and sample accounts. **Simulated:** pump and windows. **Synthetic:** sensor readings, labelled as demonstration data. **Unavailable:** the leaf model runtime, a real graphics card, any device.

### Not run, and why

- Python suites: no Python file was touched.
- The six journeys in the browser: no journey file changed. Their page tests are in the full run.
- Leaf model: no approved runtime or sample.
- Firefox, Safari and a screen reader: none here.
- Long tables in the PDF: run for slice B on `d6680041`, not again. No report file changed after slice C, which came later.
- The published R6 group `report` looks for the sentence that slice B replaced and would now fail two checks. It stays as a record of R6.

## Open items

| # | Item | Owner | Status |
|---|---|---|---|
| 1 | Without commit `dbad70eb…` the alert check answers 200 with records skipped | Central/G04 | open |
| 2 | No proven way to close `inference_degraded` photo alerts | Central/G04 | open |
| 3 | Leaf guidance not reviewed | Central/agronomy | open |
| 4 | Stages for open-field tomato; greenhouse garlic | Central/crop profiles | open |
| 5 | Approved pinned leaf model runtime and a permitted sample | Central/model | open |
| 6 | An account whose last place was removed cannot sign out until it expires | Central/G01 | open |
| 7 | Rule 4 adoption and six integrity failures | Central | open |
| 8 | No list of past window movements, stored forecasts or assessments | Central/backend | open; the page says so |
| 9 | Meaning and unit of `VentLee` and `Ventwind` | Central/data | open |
| 10 | Smoothness on a real graphics card | GUI/device | open |
| 11 | A stop that never reaches the farm had a page test only | GUI | **closed**: browser case `stop-never` on the real farm |
| 12 | A wrong device clock shifts the allowed-time comparison | GUI | open |
| 13 | A request that arrives late: a check made before it arrives says that nothing was opened. The next check shows it, because an open watering is always shown | GUI, Central/backend | new; read from the code, not tested |
| 14 | When another account signs in from another tab, the page notices when it is looked at again or with the next answer. One request can leave before that, and the farm decides it with the new account's own rights | GUI | new; read from the code, not tested |
| 15 | The browser tab's title stays in English on Arabic pages | GUI | new |

FRQ-SOAK-1 to 4 stay open. TERM1_ACCEPTED, GATE_SW_ACCEPTED, GATE_FULL_ACCEPTED and PHYSICAL_ENABLEMENT stay FALSE.

## Files

`RESUME_UX_R7.md`, `acceptance.mjs`, `pump_recheck.mjs`, and `results/`: `checks.json`, `role-and-scope.json`, `history-integrity.json`, `pump-reconciliation.json`.
Outside `user_web/` and this folder nothing changed since the entry commit.
