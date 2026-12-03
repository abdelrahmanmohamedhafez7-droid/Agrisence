# Complete S3 — attempt 2 (post-correction, semantic verification complete)

Executed through the qualified A3-composed path on execution candidate
`1412f5e020ae8e2ee0d241cc9589f512e92c4718`; verified at semantic
candidate `68383e439504d6baa8a1fa1bfc3c005bf122aa26`.

## Actual counts (measured, not forced)

```
collected 3796
passed    3796
failed    0
skipped   0
A3_WRAPPER_FINAL=PASS   child_status=0   overall_status=0   wrapper_exit=0
POST_STATE=PASS   gate=PASS   launch=SUPPRESSED_OK   tripwire=EMPTY
attestation.matches=true
GENERATOR_EXIT=0
```

## Population reconciliation (exact, not forced)

| Quantity | Value |
| --- | --- |
| Historical expected cases | 3,795 |
| New candidate-specific adoption control node | +1 |
| **Collected / passed** | **3,796 / 3,796** |

The added case is
`tests/test_f02_b3_2_s3_r25_global_inventory.py::test_g01_g02_candidate_source_adoption_is_separate_and_fail_closed`.
Its identity was derived two independent ways that agree — AST of the
executable source (19 test functions) and the executed JUnit (19 cases) both
yield count 19 and digest `8771c561…`. Nothing was skipped or deselected.

## Composed semantic verification — every mandatory gate PASS

`candidate_pipeline.py` runs eight stages against this exact checkout:

| Stage | Result |
| --- | --- |
| candidate_identity | PASS (clean tree, measured HEAD/tree) |
| runtime_qualification | PASS (.pth `2638ce9e…`) |
| producer | PASS (child_status 0) |
| producer_exit | PASS (overall_status 0) |
| isolation_post_state | PASS |
| junit | PASS (3796 / 0 failed / 0 errors / 0 skipped) |
| generator_check | PASS (exit 0) |
| composed_verifier | PASS |

Verdicts are produced by the authentic `cp01_verify_wrapped_run.py`, not
synthesized: proof-wrapper **PASS** with zero failures, generator-wrapper
**PASS** with zero failures. Composed semantics **PASS**,
`completion_semantics_satisfied: true`, `unresolved_obligations: []`.

### Corrections made to reach this (all measured, none a predicate relaxation)

1. **Historical execution identity** — the verifier pinned a dead literal HEAD
   (`0644da84…`) from a superseded checkpoint and, separately, hardcoded the
   superseded branch `arena/d047b5b9-agrisence`. Both now bind the actual
   executing candidate and the authorized branch.
2. **Wrapper verdict schema** — verdicts are now derived from the real published
   verifier helper over the real transcript and JUnit, instead of a
   hand-authored object that the historical schema does not accept.
3. **Exact 3,796-case inventory** — the historical manifest pins 3,795 and the
   r25 entry pins 18. The candidate-bound manifest keeps all 48 other suites
   byte-identical and derives only the changed suite, cross-checked against the
   executed JUnit.
4. **Consumer proof groups** — `CONSUMER_PROOF_NODES` maps consumer to
   `'suite::node'` identities; the historical copy passed it to a helper whose
   schema is `(suite, nodes)`, producing spurious "invalid proof group
   specification" for all nine consumers. Now resolved against the executed
   JUnit directly.
5. **Reviewed candidate-specific source inventory binding** — the candidate
   document differs from the historical inventory at exactly the five adopted
   entries. The reconciler refuses any non-adopted digest change and any
   substitution; the reconciled document's `global_closure_authorized` is
   `false` and `independent_review_status` is preserved verbatim.

## G01/G02 disposition — closure NOT claimed

* Conditional global gate: **satisfied** against the reviewed inventory.
* `conditional_global_proven`: the audit's two conditional global obligations
  (`independent_all_nine_consumers_bidirectional_semantics_and_carriers`,
  `independent_all_supported_paths_and_ambiguities`).
* `strict_completion_marker_emitted`: **false**. `audit_main_executed`: **false**.
* **No global proof closure is established by this checkpoint.** Independent
  re-review of the adopted sources remains outstanding and no artifact asserts
  it.

## Both prior failures preserved

| Attempt | Result | Location |
| --- | --- | --- |
| Historical baseline | 3,778 passed / 17 failed | historical record |
| Attempt 1 | 3,783 passed / 12 failed / 95.54 s | `…/r4-r3-r4-r2-durable-runtime-recovery/s3-attempt-1/` (byte-preserved) |
| **Attempt 2** | **3,796 passed / 0 failed / 103.17 s** | this directory |

## Full integrated regression — run only after every S3 semantic gate passed

`tests` + `tests_disease`: **7,815 passed, 1 skipped, exit 0**, 252.74 s.
Baseline target 7,804 (7,803 passed + 1 known Ultralytics conditional skip) plus
the 12 candidate-specific nodes added by this checkpoint = 7,816 total. Exact.

Transcript and exit: `../pipeline/full-regression.log.txt` / `.exit`.
