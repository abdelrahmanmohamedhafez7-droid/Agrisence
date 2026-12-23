# Rule 4 source change: adoption review (proposal only)

Nothing was adopted, re-pinned, suppressed or reverted here. The file stays as published and **the integration hold
stays**. Every path below starts at the lane root.

## The change

| | |
|---|---|
| File | `services/rule4_simulation.py` |
| Entry | `6758e1230d09191719a4a69ff8b8d4a4118f0e87`, SHA-256 `9fcc48f6a20b3d43d43c15d36baeb6c33e9dcb1d0c067f3739ae9312ec128190` |
| Now | SHA-256 `8251aaa910b5f465a2864f01f8fa62bff925b5fb53f04f1afaed8b7507591468`, unchanged since UX-R2 |
| What changed | The text of `reasons`, plus comments. No condition, status, dose, run time or `details` value |

The old text could contradict the rule: 29.96 % was printed as "30.0 % is below 30.0 %", and an ordinary "no action"
did not give the value. The new text prints one decimal, then two, then the full value, until the printed number falls
on the same side of the three limits as the value compared.

**Evidence**
- UX-R1.1, 648 cases: all non-text output identical, 120 sentences changed (`../ux_r1_1/rule4_text_comparison.json`).
- UX-R4, only what that run did not cover: values within 1e-12 of each limit, the smallest and largest floats, NaN,
  infinities, booleans, text and missing values. 237 cases: all non-text output identical and no exception in either
  version. Of 165 sentences with a moisture value, 0 now fall on the wrong side of a limit. At entry it was 45
  (`results/rule4_text_risks.json`, `tools/rule4_text_risks.py`).

**Residual risk:** the limits themselves print with one decimal, as before. Every limit in
`config/irrigation_simulation_thresholds.json` is a whole number today. A future limit such as 30.04 would need the
same care. The longest value can also be long to read (`29.999999999999996`).

## The procedure that exists

The repository has one, from CP01-B: `docs/M3/central_integration/evidence/cp01-b/r4-r3-r4-r3-s3-reconciliation/`.

1. The historical inventory (`docs/M3/evidence/f02-b3-2-s3-r25/…-source-inventory.json`) is never edited.
2. `commands/build_candidate_source_adoption.py` writes a candidate record: one row per file with its original,
   baseline (`bca1ad5a`) and live digest, disposition, authorization and affected proof nodes. A changed file that is
   not in its fixed `AUTHORIZED_SOURCES` list is reported as "unauthorized source drift", and the record fails.
3. `commands/build_reviewed_adoption_binding.py` binds the reviewed record to committed blobs.
4. `candidate_pipeline.py` and `candidate_composed_verifier.py` check the exact clean checkout.
5. The result is `SUBJECT_TO_CENTRAL_CLOSEOUT`.

**Authority:** a Central brief that names the files. The existing one is
`CENTRAL_CP01_B_INTEGRATION_CORRECTION_AND_FINAL_VERIFICATION`. Its list has five test files and one clock helper, and
no service file. The record lists `services/rule4_simulation.py` as `UNCHANGED` with the old digest.

**So the procedure is real, but this file has no authorization under it.** An implementer cannot supply one: adding
the path to `AUTHORIZED_SOURCES` would be self-authorization.

## Three separate things

| | Count | Caused by the Rule 4 change? |
|---|---|---|
| Failing r25 nodes | 6, the same names before and after | No. Four now also name this path; two compare source line lists and do not involve it |
| New path outside its records | 1: this file | Yes |
| Older drift, unchanged since before UX-R1.1 | 19 in the r25 inventory, 17 in the adoption record, 19 in the protected identities | No |

Source: `../ux_r3/results/integrity.json`. The nodes were not rerun, because no file they read has changed since.
**Adopting only Rule 4 would turn none of the six green.** The older drift would still fail them.

## What remains, and who does it

1. **Central:** a brief that names `services/rule4_simulation.py`, both digests above, the reason ("text only"), the
   proof nodes, and the branch and commit it applies to. It must also permit a successor builder and record in a new
   evidence folder, so that the CP01-B files stay as they are.
2. **Implementer, under that brief:** build the successor record and binding with this one added row, on a clean checkout.
3. **Independent reviewer, not the author of the change:** read the diff, rerun both comparisons, check the binding.
4. **Central:** decide what happens to the older drift, because the composed verifier cannot pass while it stands.
5. **Then:** one composed verification on the exact commit, and closeout.

## Recommendation

Issue **one** brief that covers this file and the older drift together, just before integration. Adopting this file
alone costs a full cycle and leaves the same six failures.

**Bounded alternative, if no brief is planned soon:** keep the hold and record this file as "changed, reviewed as text
only, not adopted". Prototype work in `user_web` can continue, because it does not touch the file. Integration cannot.
