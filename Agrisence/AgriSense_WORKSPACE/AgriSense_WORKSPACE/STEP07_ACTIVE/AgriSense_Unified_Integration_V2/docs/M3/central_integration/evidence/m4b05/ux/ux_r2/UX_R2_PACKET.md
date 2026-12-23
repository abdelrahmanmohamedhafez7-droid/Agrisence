# UX-R2: guided first visit, with the UX-R1.1 corrections

Authorization: AGRISENSE AI V1, TERM 1, UX-R1.1 + UX-R2. Base `6758e1230d09191719a4a69ff8b8d4a4118f0e87` on
`arena/fd54290f-agrisence`. Work stops here. UX-R3 has not started.

`TERM1_ACCEPTED`, `GATE_SW_ACCEPTED`, `GATE_FULL_ACCEPTED` and `PHYSICAL_ENABLEMENT` stay FALSE.
`FRQ-SOAK-1..4` stay open. Visual design, speed on your computer and Term 1 acceptance are your decisions.

## See it

1. **Recordings:** `recordings/`, five short films. `INDEX.md` lists what happens at each time.
2. **Try it:** from this folder, `bash owner_preview.sh empty` starts with no farm, as a new owner sees it.
   `bash owner_preview.sh` starts with two plots and synthetic readings. Both print an address and a
   one-time password, use a temporary folder only, and remove it on Ctrl+C. They need Node 22 and this
   workspace's Python packages, and they install the packages in `package-lock.json`.
3. **Pictures:** `screenshots/`. `a-` welcome, `b-` today, `c-` crop guide and report, `d-` setup and practice,
   `f-` people, `g-` recovery.
4. **Corrections:** `../ux_r1_1/UX_R1_1_PACKET.md`.

There is no live Arena preview: the app refuses to be shown inside another site, and that rule was kept.

## Open issues

1. **Smoothness on a real graphics card is unknown.** Only software drawing was available (figures below).
2. **`rules/rule4_dynamic.py` still holds two wrong sentences.** The file is pinned, so it was not changed.
   The notebook does not show them.
3. **Practice belongs to the main owner's account.** The farm's rules allow nobody else to set it up. Other
   accounts are told so before any click.
4. **A new plot's crop makes the main owner a member of that plot.** The farm requires a member before it
   records a crop. The page says so before saving.
5. **A crop the farm cannot check in a greenhouse, such as guava, is still in the list.** The farm's crop list
   does not say where each crop is supported. The refusal appears beside the crop, in words.
6. **Leaf disease analysis and a full climate prediction were not exercised.** The image model's packages are
   not installed here, and six readings five minutes apart were not collected. Leaf photo requests answer
   503 in the test farm and are shown as unavailable.
7. **Small leftovers.** The phone's place selector cuts long names, the role list cuts its longest line, and
   the ventilation page still says "no feedback contract (simulation only)" for the position sensor.

## What changed

| Area | Result |
|---|---|
| Welcome | Three honest choices: sign in, new here, practice. "New here" explains that the main owner makes accounts. No invented sign-up. |
| Setup | Farm name and place, then a plot, then an optional crop. Errors sit beside fields. A refresh or a lost reply continues without a duplicate. |
| People | The main owner adds a person to a farm or one plot by name. Each role sees only what the farm will accept from it. |
| Today | An empty plot gets a clear first action. Mode, place and age sit beside the result. |
| Practice | Kept apart from the farm on every page, with a way back to the plot you came from. |
| Picture | A greenhouse plot and an open field have different scenes; no roof windows on a field. Motion slows its detail, then rests, on a slow computer, and Play starts it again. |
| Words | "Ask the farm" phrases and raw codes removed from the main pages, in both languages. |

Found late, by filming and by the last checks, and fixed: codes shown in the header while names were loading;
an unreadable note over the picture; an operator's page asking for a team list the farm refuses; a running
practice pump that did not say what happens if nobody stops it; an English service message for a crop that is
not supported.

## Checks

Tested source: commit `3b17152`, `user_web/` tree `9b3f1ed43518`. Only `user_web/README.md`, this evidence and
the packets were added after it.

| Check | Result |
|---|---|
| `npx vitest run` | 181 passed, 0 failed, 0 skipped (118 at the base) |
| `node --test server/__tests__/*.mjs` | 152 passed, 0 failed (148 at the base). Run at `1a2fe33`; the server did not change after it |
| `npx tsc --noEmit`, `npm run build` | clean |
| Rule 4 text tests | 32 passed; wide Python run 4030 passed, 6 failed, the same 6 as at the base |
| Browser acceptance on the real local stack | 121 of 121 rows, `acceptance.json` |

Browser rows: welcome 12, today 17, guide 10, simulation 16, fallback 9, keyboard 6, matrix 12, setup 13,
people 8, operator 4, cases 4, recovery 3, timing 2, rendering 5. In the full run, `operator` and `recovery`
stopped on mistakes in the check script (a resumed step, and a plot already watered). The script was corrected
and those two groups were run again on the same build.

`setup_failing_controls.txt`: the first 14 setup tests all fail on the old page. Several fail simply because the
old page had no such form, so they show a missing feature, not a wrong result.

**Real:** every farm answer, setup, crop answer, report and practice record. **Synthetic:** sensor readings and
the practice plot. **Injected, and named so in the results:** a farm that stops answering, an ended session, a
lost reply during setup, and a lost reply to "stop" during a practice watering. After that last one the page sent
nothing again, read the farm's record after a reload, and waited for one click.

**Moisture on two pages.** At 22% the crop guide says "too low, 30–45" and practice says to water. At 35% neither
asks for water. They answer different questions with different limits, and did not contradict each other.

### Existing tests that changed

`alerts` ("Severity S1" is now "Urgent"), `camera` (a raw model label is now plain words), `dashboard` (the empty
plot's text is now its first action), `settings-team` (people are listed per farm). UX-R1.1 changes are in its packet.

## Speed, measured separately

Chromium 158, headless, no graphics card (SwiftShader). **These times say nothing about a real graphics card.**

| Page | Main button usable | Motion at rest | Average frame | Worst frame |
|---|---|---|---|---|
| Welcome, desktop / phone | 2.5 s / 1.9 s | 9.6 s / 5.2 s | 139 / 63 ms | 767 / 233 ms |
| Today, desktop / phone | 2.3 s / 1.7 s | 7.3 s / 4.9 s | 98 / 58 ms | 417 / 333 ms |
| Practice, desktop / phone | 2.5 s / 2.2 s | 8.6 s / 5.7 s | 135 / 59 ms | 467 / 317 ms |

UX-R1 measured 135 ms average and 1.9 s worst on this kind of machine. Detail now drops to 0.8 and motion rests
after about 45 frames, so it is not left running slowly. Without 3D support the still picture is shown.

## Commits

| Commit | Content |
|---|---|
| `6973c2a` | Rule 4's simulated explanation, text only |
| `6911643` | Practice watering follows the farm's record |
| `5b94843` | Reports bound to one account, plot and reading |
| `7eb1ca7`, `d8e140a` | Irrigation and ventilation act on one named plot |
| `0c53065`, `d2bcf35` | Guided first visit, setup, people, practice, scenes |
| `1a2fe33`, `3b17152` | Faults found by the last checks |

**Written:** `user_web/`, `services/rule4_simulation.py` (text), `tests/test_ux_r1_1_rule4_reason_text.py`, and the
evidence folders `ux_r1_1/` and `ux_r2/`. Nothing else.

Next in the agreed sequence, when authorized: UX-R3, dashboard and sensor history.
