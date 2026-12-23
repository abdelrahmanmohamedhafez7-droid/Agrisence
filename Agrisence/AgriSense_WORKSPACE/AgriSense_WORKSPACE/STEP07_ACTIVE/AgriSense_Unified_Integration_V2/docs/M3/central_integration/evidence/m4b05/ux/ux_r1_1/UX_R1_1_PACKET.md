# UX-R1.1: connected correctness

Authorization: AGRISENSE AI V1, TERM 1, UX-R1.1 + UX-R2. Base `6758e1230d09191719a4a69ff8b8d4a4118f0e87`.
Owner review starts at `../ux_r2/UX_R2_PACKET.md`; this file is the record of the corrections.

Every fault below was first shown by a test or a real run on the unchanged code.

## A. Rule 4's explanation (`6973c2a`)

**Reproduced.** The simulated rule said the soil was "below" the start threshold when it was exactly at it, or
above it and already being watered. 16 of the 32 new tests failed before the change and all 32 pass after it.

**Fixed** in `services/rule4_simulation.py`, text only. `rule4_text_comparison.json` compares 648 cases before
and after: every value except the sentence is identical, and 120 sentences changed.

**Not changed, and why.** `rules/rule4_dynamic.py` holds the same kind of sentence (lines 361 and 389). Its
hash is pinned in `config/core_component_registry.json`, and pins are outside this work. The notebook never
shows those sentences. It states only the two numbers.

`tests/test_f02_b3_2_s3_r25_global_inventory.py` has 6 failures at the base and the same 6 now. The changed
file's old hash is also written in two frozen inventories (r25 and `cp01_protected_identities.json`), which
were left as they are. Wide Python run: 4030 passed, those 6 failed.

## B. Practice watering and the control pages (`6911643`, `7eb1ca7`, `d8e140a`)

| Fault shown on the old code | Now |
|---|---|
| Confirmed 150 ml when the farm had reserved 35 | The amount is recorded pump time × flow, never above the reservation |
| Ran at least 5 s when 4 s was allowed | Never runs longer than allowed |
| Said "the pump is off" after a stop that failed | Says the state is not known until the farm's record is read |
| Lost a running watering after a reload | Read back from the farm, with the next step as a button |
| Showed a dose time worked out from constants | Shows the farm's own time |
| Irrigation and ventilation could act on a plot nobody chose | They act only on the plot named in the header |

The first five were shown by five failing tests. For the control pages, 14 of 15 new tests failed on the old
page (`control_pages_failing_controls.txt`).

Real run, nothing injected (`real_reduced_watering.json`): 150 ml asked, 35 ml allowed.

| | Result | Reserved | Recorded | Uncertain |
|---|---|---|---|---|
| Old way | failed | 35 | 0 | 150 |
| New way | confirmed | 35 | 32.4 | 0 |

The practice amount is a calculation from pump time on a synthetic plot. No water moved.

## C. Reports (`5b94843`)

9 of 9 new tests failed on the old page (`report_scope_failing_controls.txt`). It kept the previous plot's
numbers while another was loading, and it printed a plot nobody chose. A report is now bound to one account,
one plot and one reading of the farm. Late replies are dropped, and printing is off while anything loads. A
part that cannot be read says so and is never shown as empty or zero. Past and current seasons are separate.

Samples: `report_sample_en.pdf`, `report_sample_ar.pdf`, `report_sample_practice_plot.pdf`.

## Existing tests that changed

These encoded the faults above, or raw words the owner asked to remove.

* `reports.test.tsx`: expected failed photo records to read "No photograph has been recorded", and an account
  for every farm to print the first plot.
* `control.test.tsx`: expected codes such as `sim-1` and `irrigate_recommended` on the page.
* `settings-team.test.tsx`: the owner in its test data is now a main owner, and the team is read per farm.
* `simulation.test.tsx`, `bff_control.test.mjs`: extended for the reserved and recorded amounts.
