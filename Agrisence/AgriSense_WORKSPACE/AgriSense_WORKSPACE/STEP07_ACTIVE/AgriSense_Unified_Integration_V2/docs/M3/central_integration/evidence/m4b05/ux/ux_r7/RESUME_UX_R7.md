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
