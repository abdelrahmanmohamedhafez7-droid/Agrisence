# UX-R4: the crop guide, from question to report

Base `534f8e8a2847ae60b26bd9565b979cfafda6497f` on `arena/fd54290f-agrisence`. Tested code: commit
`6059f5ef703b757be5c35a185077ca4add6ef353`, tree `8eba16057032823f3ee21b43fadacc867ea328b8`.
The commit after it adds only this folder. Work stops here; UX-R5 has not started.

`TERM1_ACCEPTED`, `GATE_SW_ACCEPTED`, `GATE_FULL_ACCEPTED` and `PHYSICAL_ENABLEMENT` stay FALSE. `FRQ-SOAK-1..4` stay
open. **Integration stays on hold**: see [the Rule 4 review](RULE4_ADOPTION_REVIEW.md).

## Try it

From `../ux_r3`: `bash owner_preview.sh` prints an address, a user name and a one-time password. It uses a temporary
folder and removes it on Ctrl+C. It needs Node 22 and this workspace's Python packages (`PYTHON=` selects them).

1. Choose **House 1**, then **Crop guide**, then **Find crops for my soil**.
2. **Fill in example readings**, **Continue**, **Continue**. Read "Check what you entered", then **Find crops**.
3. Open **Other crops it compared**. Crops with equal scores are said to be equal.
4. Press **Check** on one crop. The soil numbers are kept. Change the pH to 8.6 and ask again.
5. **Ask something else**, **Check a crop already growing**. The crop comes from the record. Choose a stage, **Continue**,
   tick **Also ask about watering**, choose Mineral soil, enter moisture 29.96, tank 80 and amount 150, then ask.
6. **Open the report**. Each question is there with its time, its inputs and what was an example.
7. Change the place to **Open block** and repeat. There is no window or indoor-air question there.

## The six journeys, on the real farm service

| | Question | Sent | Answer shown |
|---|---|---|---|
| J1 | Open field, one crop before planting | tomato, 4 soil values with methods, month, outside 24 °C | Suits the readings, 100 |
| J2 | Open field, find crops | the same soil, nitrogen, clay, outside 24 °C. **No crop** | 5 listed of 18 compared, all 100, said to be equal; 2 left out, with the reason |
| J3 | Open field, growing crop | tomato from the season, fruiting, watering at 45 % | "No, it has enough water"; a leaf photo is still needed |
| J4 | Greenhouse, one crop before planting | tomato, soil, month, inside air, stage, time of day | Partial, 85.3; carbon dioxide and light were not given |
| J5 | Greenhouse, find crops | the same without month. **No crop**, although tomato is growing | Partial; 1 listed of 9 compared, the other 8 shown; 11 left out |
| J6 | Greenhouse, growing crop | tomato from the season, vegetative, watering at 29.96 % | Water is advised, 150 ml; nothing was watered; a photo is still needed |

After all six, watering, window, season and alert records were the same as before, and the only requests that were not
reads were the six questions. Field summaries and statuses: `results/browser.json`, `journeys`.

**J6 with the climate prediction** (synthetic readings, real calculation): with three readings it says "3 of 6" and
predicts nothing. With six: last reading 26 °C and 66.5 %; forecast for 10 minutes later 26 °C and 66.9 %. The
temperature method is `persistence_fallback`, and the page says that it repeats the last reading. The model's own
26.1 °C is shown apart. Window advice was blocked for lack of a light series. Nothing moved.

**Leaf photo:** not proven. PyTorch is not installed here, so the farm answered that the model could not run, and the
page shows that. For garlic the farm refused (`CROP_MODEL_UNSUPPORTED`) instead of using another crop's model. The
picture was a made pattern, not a leaf.

## What changed for the grower

- Five short steps, with a review before anything is sent and a way back to each part.
- For a growing crop, the guide uses the recorded season. No season, an unread season, several crops, an unsupported
  crop and a season changed meanwhile each have their own message. The guide never starts or changes a season.
- Only crops the farm can check in that kind of place are offered; the others are named.
- `1,500` is not guessed: the page asks which number is meant. Zero is kept; an empty field is left out and named.
- Example values and values from the farm's readings stay marked at the field, the review and the report. The answer says when example values were used.
- Watering can be asked with a growing crop. It is evaluated only.
- The answer shows each check with the reader's number, the range and the result; nutrients, soil type, crops left out.
- The report keeps the latest answer to each question of a place, with its own time and inputs, until the tab closes.

**Defects found and fixed.** The tests were written first and failed first (`results/failing_controls.txt`). The 23 page
tests failed together, partly because the new steps did not exist yet, so they do not isolate each defect. One further
test, for readings outside the climate model's range, first ran with its fix half done; it is not a clean before-and-after.

- After a partial check the farm names one crop only, and orders equal crops by name. The page showed cucumber alone at
  85.3; tomato had 85.3 too. All compared crops are now listed.
- An open field showed an air section nobody had asked for.
- An empty check read as "0 out of 100". It now says "no score".
- A greenhouse whose record held a zero heat load was refused by the farm. The zero is now left out and named.

## Where each result comes from

| Result | Farm service | Bridge (`server/bff.mjs`) | Screen |
|---|---|---|---|
| Soil (Rule 1), nutrients, soil type | `rule1`, `nutrition_assessment`, `soil_texture` | `rules`, `nutrition`, `texture` | Answer, report |
| Crop fit (Rule 2) | `ranked_crops`, `actual_crop_recommendations`, `excluded` | `recommendations`, `others`, `excluded` | Check table, lists, report |
| Windows (Rule 3), climate models | `environment_monitoring`, `ventilation` | `climate`, `ventilation` | Air section, report |
| Watering (Rule 4) | `rule4_independent`, from `irrigation` in the request | `watering` in, `irrigation` out | Watering section, report |
| Disease model, Rule 5 | not requested here | `missing.blocked` | Link to the camera page |

Watering does not depend on the climate model or a photo. The guide and the irrigation page use the same wording rules,
so equal answers read the same.

## Checks

`results/checks.json` has the commands. Typecheck and build pass. Bridge tests 179 of 179, page tests 267 of 267.
Browser: **107 of 107**, of which 102 are the farm's real answers or the real page, 1 used a prepared answer, and 4 were
failures made on purpose. Every row says which. Screens: Arabic phone and desktop, English phone and desktop, both themes,
keyboard only, reduced motion. No recording and no screenshot was made. Of the UX-R3 browser checks, the five groups on
the pages touched here were rerun: 34 of 34.

**The climate group ran 25 minutes later than the rest,** on the same commit. The first time, its test readings were
older than ones the farm already held, and the farm refused them.

**Older tests changed, with the reason in each file:**
- `journeys.test.ts`: a zero heat load is not sent, because the farm refuses it. A greenhouse without a description, or
  without inside readings, is no longer refused by the page: the farm answers both. Soil now carries its source.
- `guide.test.tsx`, `journeys-climate.test.tsx`: the new steps, and the crop from the season.
- `bff.test.mjs`: one exact expectation has the new fields.

## Blockers and limits

1. **Rule 4 adoption** needs a Central brief. Adopting it alone would not turn any of the six failing nodes green.
2. **A leaf result** needs PyTorch and Ultralytics on the machine, and a permitted leaf sample.
3. **An account with no place left** still gets 403 from the farm, even for signing out. The farm's record of that
   session stays until it expires. This needs a domain change.
4. **Simulation does not name an open watering** while its practice setup is incomplete. Irrigation does. Not changed.
5. The farm scores inside air of any age the same way (tested up to 25 hours). The page states the age.
6. Crop ranges are research values not checked locally, and watering limits are for practice only. The page says both.
7. A place with no recorded type could not be made on the test farm, because the farm requires a type. That message is
   covered by page tests only.
8. Smoothness on a real graphics card is still unknown.

## Paths changed

Code, all in `user_web/`: `server/bff.mjs`; `src/api/` (`client`, `contract`, `journeys`); `src/components/`
(`AnswerParts` and `GuideFields` new, `JourneyReading`, `Watering`); `src/i18n/` (`farmWords`, `guide`, `number`);
`src/pages/` (`Journeys`, `Overview`, `Reports`); `src/state/lastJourney.ts`; `src/styles/ux.css`; six test files.
Evidence, only in this folder: this packet, `RULE4_ADOPTION_REVIEW.md`, `acceptance.mjs`, `tools/`, `results/`.
