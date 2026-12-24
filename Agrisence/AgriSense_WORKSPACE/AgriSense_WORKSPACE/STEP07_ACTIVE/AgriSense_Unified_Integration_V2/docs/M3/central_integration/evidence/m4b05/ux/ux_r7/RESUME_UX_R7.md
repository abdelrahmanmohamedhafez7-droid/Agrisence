# UX-R7 resume ledger

Read this first when continuing. This record is not an acceptance.

| Item | Value |
|---|---|
| Branch | `arena/fd54290f-agrisence` (the only branch this session may push) |
| Entry commit / tree | `d0542e320c33a37e6a9b9615c8ea51e207bdc325` / `64acec02c5a289629f9d86f7f73e1dfcd7d2e29d` |
| Protected refs at entry | `arena/92fe256e-agrisense` `06b703b7c462789ff0385ceb979218c29bd4f109`; `arena/92fe256e-agrisence` `e36181b035ab33602974539bb6c0366771024109` |

Rules in force: English only, no media of any kind, evidence is text and JSON, normal fast-forward pushes only.

## Environment recovery

- The sandbox was new. `/home/user/Agrisence` stood at `06b703b7` with 104 changed or new paths. Compared through a temporary index in another clone, its files are identical to the published tree (0 differences). Nothing was lost. That directory was left untouched: no reset, no pointer repair.
- Work happens in a fresh clone of the authorised branch, `/home/user/uxr7/repo`, checked at the entry commit and tree with a clean worktree.
- Missing and rebuilt outside the repository: Node packages, Python environment, headless browser, throwaway farms. None of these is committed.
- Files read before editing: `UX_R6_PACKET.md`, `UX_R6_1_PACKET.md`, `RESUME_UX_R6.md`, `results/pump-reply.json`, and the code named below. No `AGENTS.md` is tracked.

## What the inspection found, before any edit

| Priority | Finding |
|---|---|
| A role | The bridge sets `actor.role` to the first of the sorted role names, so an owner who also joins the practice plot becomes `OPERATOR`. No page prints that field: it is in the bridge's session answer, its log and one page key. G01's `/me/capabilities` already gives the true role for every place the account holds |
| B report | Reproduced: "Download PDF" and "Print" both call `window.print()`. Also, the paper says that every part was read from the farm while it can hold answers that exist only in the browser tab |
| C history | Reproduced: when a chosen kind could not be read or is not permitted, the list still says "Nothing here in this period". Crop answers are not said to end with the tab. The limit of 100 photos is only named when it was reached |
| D pump | Reproduced as documented in UX-R6.1: "Check again" cannot be used while a practice runs. A slow read of the plot is not dropped when a newer watering answer has arrived |
| Farm routes | Still none that lists past window movements, stored forecasts or crop assessments |

## Intended slices, all under `user_web/`

| # | Slice | Intended files |
|---|---|---|
| A | True role for the chosen place | `server/bff.mjs` (display field only), `server/__tests__/bff.test.mjs`, `src/api/contract.ts`, `src/state/places.ts`, `src/pages/Static.tsx`, `src/pages/Journeys.tsx`, `src/i18n/catalogue.ts`, new `src/__tests__/role.test.tsx` |
| B | One truthful print control and truthful paper | `src/pages/Reports.tsx`, `src/i18n/report.ts`, `src/__tests__/reports.test.tsx` |
| C | History says what is kept, where, and what could not be read | `src/pages/History.tsx`, `src/state/records.ts`, `src/i18n/history.ts`, `src/__tests__/timeline.test.tsx` |
| D | Read-only "Check again" during a practice, with stale answers dropped | `src/pages/Simulation.tsx`, `src/components/SoilSample.tsx`, `src/components/Watering.tsx`, `src/i18n/sim.ts`, `src/__tests__/practice-pump.test.tsx` |
| E | Pass over the touched pages, browser and PDF checks, evidence | `ux_r7/` |

Slice D will be a button, not a timer: one read per press, never a write.

## Slice A: done

- Bridge: `actor.role` is the one role held in every place, or null. It is read from the memberships of the moment, not kept from sign-in. No route, permission or upstream call changed.
- Page: Settings says "Your role on {place}: ...", from G01's own row for that place (`roleAt`). Without one clear role it says "Member". The card starts empty for another account.
- `Journeys.tsx` needed no change; its key still accepts a missing role.
- Checks: `tsc -b` clean; vitest 117 of 117 in 11 files (role, settings, setup, guide, journeys, catalogue, render); Node 190 of 190; with the old bridge 5 of the 7 new Node tests fail; build ok; browser group `role` 13 of 13 on a fresh throwaway farm, with a real practice setup and a second sign-in.

## Slice B: intended

One control that opens the browser's print window, called "Save as PDF or print"; the second button did the same thing under another name. The line "every part was read from the farm" must not cover answers that are only in this tab.
Files: `src/pages/Reports.tsx`, `src/i18n/report.ts`, `src/__tests__/reports-scope.test.tsx`.

## Slice B: done

- Reproduced by two new tests that failed on the old page: "Download PDF" opened the print window, two buttons did one thing, and an answer of this tab stood under "every part was read from the farm".
- Now one button, "Save as PDF or print", and a hint that names the browser's print window. The completeness line speaks of farm records only; the guide section says its answers are not farm records.
- The app has no PDF writer of its own, so the browser's print engine stays. No package and no route were added.
- Checks: `tsc -b` clean; vitest 46 of 46 in 5 files; build ok; browser group `report` 16 of 16 in both languages; the PDFs are A4 with embedded fonts, the right page language, no raw words, and the table headings again on the second page of a long table (the unchanged R6 `paper` group, 5 of 5).
- The published R6 group `report` looks for the old completeness sentence and would now fail two checks. That script is a record of R6 and stays as it is.

## Slice C: intended

Farm records and answers of this tab told apart in words on the history; "no records", "may not read", "could not be read" and "not kept by the farm" as four different answers under a filter; the photo limit always named. No storage change.
Files: `src/pages/History.tsx`, `src/pages/Reports.tsx` (photo limit line), `src/i18n/history.ts`, `src/i18n/report.ts`, `src/__tests__/timeline.test.tsx`, `src/__tests__/journeys*` only if needed.

## Slice C: done

- Reproduced: 12 of the first 14 new history tests failed on the old page. The two that passed (binding to account, farm, plot and period; answers gone with the session) were already right and now stay tested.
- One more fault found by test: a report said "No photo was recorded" and "No watering was recorded" for days the farm's capped list never reached. It now says the list does not reach back. An older test expected the wrong sentence and was corrected.
- An entry, the note under the list, the note under a new answer and the report section all say that an answer is only in this browser tab. The photo limit is always named.
- Under a filter: refused, unread, cut short, not kept by the farm and "no records" are five different answers.
- No storage, route or read changed. Extra files touched: `src/i18n/guide.ts` (`answer.reportNote`).
- Checks: `tsc -b` clean; vitest 146 tests in 12 files (one expectation corrected, then `reports` 26 of 26 again); build ok; browser group `history` 28 of 28 in both languages.

## Slice D: intended

A person can read the farm's record again as soon as the walk of a practice watering is over, while the other checks still run. One press is one read of `GET /irrigation/status`; no timer reads and nothing is ever sent again. A read is bound to the watering it is about; one that was overtaken is dropped. The page belongs to one account.
Files: `src/state/bench.ts`, `src/components/SoilSample.tsx`, `src/components/Watering.tsx`, `src/pages/Simulation.tsx`, `src/pages/Controls.tsx` (same rule for whose record it is), `src/i18n/sim.ts`, `src/__tests__/pump-recheck.test.tsx` (new).

## Slice D: done

- Code commit `50d3c37584c1b4229d8af820917a798e4e4777f9`, tree `0ba8df40996272cd29c06c37ba750ddc2a0e84f5`, read back.
- Reproduced: 9 of the first 12 new tests failed on the old page, and both tests in which an earlier watering stood for a lost one. One more test failed on the old Irrigation page.
- New browser script `pump_recheck.mjs`, 7 cases, a new farm for each.

## Slice E: done

- Found by reading the text of the five touched pages in both languages: two Arabic names for the practice plot, and one number in other digits on Settings. Fixed in `src/i18n/setup.ts`, `src/i18n/ux.ts`, `src/pages/Static.tsx`, with a test that failed before.
- Last code commit `6e9a46cdc39424c3adedcac52bcea240cdf9a978`, tree `3975144935e583f97bb7fb90bf7ee4abf87932fd`, read back.
- All final checks ran on that commit: see `UX_R7_PACKET.md` and `results/`.

## State

UX-R7 is finished and waits for Central review. UX-R8 was not started. Next safe command for a reader: `git log --oneline d0542e32..HEAD` on the branch.
