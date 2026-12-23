# UX-R6 packet: reports, history, simulation lab and live state

Status: finished for review. **Not an acceptance.** Web pages and throwaway farms only.

## Identity

| Item | Value |
|---|---|
| Branch | `arena/fd54290f-agrisence` |
| Entry | `994f6472b06cf7fee66cf3927bca2047d9703edc`, tree `1d5059a244fa3b2554b192a3088e7f308b95efe5` |
| Last code commit | `2198716999c0f6c7e30ae3edc488ecfda8e83e37`, tree `91358111fbad883c82fb07bcddd886642445d190`, read back from the remote |
| This packet | the evidence commit right after it |

| Slice | Commit | Tree |
|---|---|---|
| A Reports and B History | `326f6b80f0b9aa430495abcefae4d1a01111a5da` | `62a56b62652935d9931a512738bbef7eca4689fc` |
| D Live state and picture | `13e45d94590f74ada1be158afcad416039c7b961` | `ba118c6324762f65bdc4a111337eeee36df9e020` |
| C Simulation lab | `df2b74f856769455897090e367a565c690ab7a06` | `76af201c74f4d1cb3a3c922cde33469682841bd2` |
| D fix, found while closing | `2198716999c0f6c7e30ae3edc488ecfda8e83e37` | `91358111fbad883c82fb07bcddd886642445d190` |

Every push was a normal fast-forward to this branch only, read back each time.

Before the work, the local branch pointer was repaired as authorised. That fetch also created the local tracking ref `origin/arena/fd54290f-agrisence`. No remote ref was changed by it.

## What a grower gets

- **Report.** One plot, one crop season and one period (24 hours, 7 days, or chosen days up to 31). Asked, allowed, set aside, recorded and uncertain water are separate columns. A part that could not be read is named, and the paper then does not call itself complete. "Download PDF" and "Print" both open the browser's own print window; no file is made on a server.
- **History.** One list, newest first, with time, time zone, source and how far each thing got. It can be narrowed by days and by kind. A lost source is named and the others stay.
- **Simulation lab.** Nine prepared practices, including "Your own numbers". Each says beforehand what it will do. One that writes records needs a tick first. The answers and the farm's records are read back afterwards. A step that is refused, not available or not answered says which, and the others go on.
- **Open watering before setup.** Closed from R5: the page names a practice watering that is still open while setup is incomplete, lets it be finished, and lists what is missing.
- **Irrigation and ventilation.** The picture, the cards and the buttons use one reading, with its time. They refresh by themselves. Water is drawn only while the farm reports a run.

## Not in the report or the history, and why

The farm has no route that lists past window movements, stored climate predictions, crop assessments or rankings. The pages say these are missing from the farm's lists. They do not say that none happened.

## Faults found in this stage, all fixed

1. After a pump step without an answer, the picture kept showing the pump running until the record was read back. It affected the irrigation page and the practice pump. No earlier test looked at that moment. Found while adding two planned tests, and proven by running the new test without the fix.
2. A long status label ran off a phone screen in the practice answers.
3. In print, the tails of some letters moved to the next page.
4. While a lost stop was being read back, the practice page said "Recording the result".

## Tests

| Check | Result |
|---|---|
| `npx tsc -b`, `npm run build` | clean, ok |
| `npx vitest run` | 345 passed, 0 failed, 28 files |
| `node --test server/__tests__/*.test.mjs` | 183 passed, 0 failed; run at `df2b74f8`, `server/` is unchanged since |
| `node acceptance.mjs` | 157 passed, 0 failed: 147 on the real farm service, 10 deliberate failures |
| `inspect_pdf.py`, five PDFs | A4, tagged, right language and title, fonts inside the file, no raw codes. Four reports have 4 pages. A made-up long table has 6 pages, with its headings repeated |

The browser checks cover Arabic and English, light and dark, desktop and one phone size. Overflow, cut-off text, overlap, control names and visible focus were measured. Details: `results/checks.json`.

How the browser total was made:
- `seed` only made waterings for a report. It ran once, earlier in the stage. All other groups ran on the last code commit.
- Three throwaway farms were used, because the farm limits practice water per day and waits between waterings.
- On the second farm the last `live` run had one failure: the farm refused a watering minutes after an earlier one. The group was then run on the third farm and passed, 13 of 13. That is the result counted.

Not run:
- Python suites: no Python file changed.
- The six journeys in the browser: their shared behaviour did not change. Their page tests are in the 345.
- A lost pump reply in the browser: proven by page tests only.
- A look by eye: no picture was allowed or made.

## What the evidence is

| Kind | Items |
|---|---|
| Real farm service, throwaway farms | reading reports and history, refusals, rights, practice setup, advice, alert check, read-back after every practice |
| Simulated by the farm itself | every watering and every window movement. No physical command was sent |
| Synthetic | climate readings of House 1, all typed numbers, the leaf picture, the 60 rows of the long table |
| Not available here | a model result for a leaf (the runtime is not installed; the page says "not available"), a camera |
| Not proven | disease accuracy; smoothness on a real graphics card |

Scope, rights and practice isolation: `results/scope-and-data-integrity.json`. What the picture shows for each farm answer: `results/3d-state-mapping.json`.

## Bridge change

One, described in the ledger before it was made: `GET /api/bff/irrigation/status` accepts `rows` (1 to 200, default 6), so that a report is not limited to the newest six waterings. It has no new route and no new farm call, and wrong values are refused with 400.

## Open items

| # | Item | Owner | Status |
|---|---|---|---|
| 1 | The alert check answers 200 with records skipped when commit `dbad70eb21ea8e12644b78b600b69e34ee35cf97` is missing (`P7_REUSE_UNAVAILABLE`) | Central, G04 | open, from R5 |
| 2 | No way to close a photo alert (`inference_degraded`) was seen | Central, G04 | open, from R5 |
| 3 | Leaf guidance is not reviewed; the page says so | Central, agronomy | open, from R5 |
| 4 | No growth stages for open-field tomato, no greenhouse profile for garlic | Central, crop profiles | open, from R5 |
| 5 | A real leaf result needs the pinned runtime and a permitted sample | Central | open, from R5 |
| 6 | An account whose last place was removed cannot sign out at the farm before its session ends | Central, G01 | open, from R4 |
| 7 | Rule 4 adoption and the six integrity failures | Central | untouched, not claimed as resolved |
| 8 | The record under the picture was read again only after an act | GUI | **closed** in `13e45d94` |
| 9 | Naming an open watering before practice setup is complete | GUI | **closed** in `df2b74f8` |
| 10 | Smoothness on a real graphics card | GUI, with a real device | open |
| 11 | No list of past window movements, stored predictions or assessments | Central, backend | new in R6 |
| 12 | Unit and meaning of `VentLee` and `Ventwind` are not confirmed | Central, data | new in R6 |
| 13 | After practice setup, an owner's next sign-in carries the label OPERATOR, because the bridge takes the first of the account's roles. Memberships are unchanged (`*` OWNER still held), and no page uses the label to allow an action. Older than R6 | GUI, bridge | new in R6; decide in UX-R7 |

## Not touched

- `git diff 994f6472` shows files only under `user_web/` and `ux_r6/`. `api/`, `services/`, `rules/`, `config/` and the package lock are the same.
- Protected refs read back unchanged: `arena/92fe256e-agrisense` at `06b703b7c462789ff0385ceb979218c29bd4f109`, `arena/92fe256e-agrisence` at `e36181b035ab33602974539bb6c0366771024109`.
- No physical command, merge, pull request, force push, deployment, notification or media.
- TERM1_ACCEPTED, GATE_SW_ACCEPTED, GATE_FULL_ACCEPTED and PHYSICAL_ENABLEMENT stay FALSE. FRQ-SOAK-1 to 4 stay open.

One departure from the commit rule: `21987169` also holds early copies of the three results files, which name the previous code commit. The evidence commit replaces them.

## Recommendation

Review this packet, then open UX-R7 by a separate directive. UX-R7 was not started. Item 5 is still the most useful thing to unblock first.

## Changed paths since the entry

- `user_web/server/__tests__/bff_control.test.mjs`
- `user_web/server/bff.mjs`
- `user_web/src/App.tsx`
- `user_web/src/__tests__/bench-watering.test.tsx`
- `user_web/src/__tests__/control-scope.test.tsx`
- `user_web/src/__tests__/live-control.test.tsx`
- `user_web/src/__tests__/practices.test.tsx`
- `user_web/src/__tests__/reports-scope.test.tsx`
- `user_web/src/__tests__/reports.test.tsx`
- `user_web/src/__tests__/simulation.test.tsx`
- `user_web/src/__tests__/timeline.test.tsx`
- `user_web/src/api/client.ts`
- `user_web/src/app/router.tsx`
- `user_web/src/components/PeriodForm.tsx`
- `user_web/src/components/PlotScene.tsx`
- `user_web/src/components/Practices.tsx`
- `user_web/src/components/Series.tsx`
- `user_web/src/components/Shell.tsx`
- `user_web/src/components/SoilSample.tsx`
- `user_web/src/components/Watering.tsx`
- `user_web/src/components/ui.tsx`
- `user_web/src/i18n/catalogue.ts`
- `user_web/src/i18n/history.ts`
- `user_web/src/i18n/report.ts`
- `user_web/src/i18n/sim.ts`
- `user_web/src/pages/Camera.tsx`
- `user_web/src/pages/Controls.tsx`
- `user_web/src/pages/History.tsx`
- `user_web/src/pages/Reports.tsx`
- `user_web/src/pages/Simulation.tsx`
- `user_web/src/state/bench.ts`
- `user_web/src/state/live.ts`
- `user_web/src/state/period.ts`
- `user_web/src/state/plotRecord.ts`
- `user_web/src/state/practices.ts`
- `user_web/src/state/records.ts`
- `user_web/src/state/timeline.ts`
- `user_web/src/styles/app.css`
- `user_web/src/styles/ux.css`
- `docs/M3/central_integration/evidence/m4b05/ux/ux_r6/` (this folder)
