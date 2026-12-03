# CP01-B R4-R3-R4-R3 — S3 sandbox and source identity reconciliation

**STATUS = READY_FOR_CENTRAL_FINAL_INTEGRATION_REVIEW**

Checkpoint resumed from the published  after a tool-call limit; no
work was restarted and no prior evidence was overwritten.

## Candidate identity chain

| Role | Commit | Tree |
| --- | --- | --- |
| Reviewed entry (resume point) | `d0e1179c4cd9089f40402b44543dfaee916a6910` | `102c109d…` |
| **S3 execution candidate** | `1412f5e020ae8e2ee0d241cc9589f512e92c4718` | `b634e5d2…` |
| **Semantic verification candidate** | `68383e439504d6baa8a1fa1bfc3c005bf122aa26` | `a61d1276bfbc8a87651308ab3b6fb4ebb8265ef0` |

Execution identity is preserved separately from verification identity: the S3
JUnit, transcripts and verdicts were produced at `1412f5e`; the composed
semantic verifier was subsequently corrected and run against that same
execution evidence, and the verifier reports the measured HEAD/tree rather than
a historical literal.

## Runtime

Reused, revalidated, never reconstructed: Python 3.12.12, nine-file native
manifest `sha256sum -c` **9/9 OK**, verified `.pth` `2638ce9e…`, A3 guard blob
`12de0e01…` unchanged. **ADDITIONAL_RUNTIME_RECONSTRUCTIONS = 0.**

## Delivered results

| Result | Measurement |
| --- | --- |
| S3 attempt 2 | **3,796 collected / 3,796 passed / 0 failed / 0 skipped**, exit 0, post-state PASS, 103.17 s |
| S3 population | historical 3,795 + 1 adoption control node = **3,796 exact** |
| Proof-wrapper verdict | **PASS**, zero failures (authentic verifier helper) |
| Generator-wrapper verdict | **PASS**, zero failures, exit 0 |
| Composed semantics | **PASS**, `completion_semantics_satisfied=true`, `unresolved_obligations=[]` |
| Connected pipeline | **8/8 stages PASS**, tree clean throughout |
| Full regression | **7,815 passed, 1 skipped**, exit 0, 252.74 s |
| C01 ten-node | 34 passed |
| C01 eleven causal controls | **11/11 PASS** (standalone and composed) |
| Isolation suite + controls (composed) | 19 passed, exit 0, post-state **PASS** |
| R25 whole file | 19 passed, exit 0 |
| Clock-dependency gate | 103 passed (r16 + r17 + r18_a06 + r18_accounting) |
| Connected failure propagation | producer child_status **0**, post-state **FAIL**, enclosing exit **5** |

## Defects corrected (no predicate relaxed)

1. Superseded HEAD literal and superseded branch literal replaced by the
   actually-executing candidate and the authorized branch.
2. Hand-authored wrapper verdict objects replaced by the authentic
   `cp01_verify_wrapped_run.py` derivation.
3. Historical 3,795-case manifest corrected for the exact 3,796 population
   (only the changed suite is derived; the other 48 stay pinned).
4. Nine-consumer proof groups resolved from `'suite::node'` identities instead
   of being passed to a helper with a different schema.
5. Candidate-specific source inventory bound through the separately-identified
   adoption record; historical inventory bytes preserved exactly.

Two additional controls were corrected because they were themselves wrong, not
because a predicate was loosened: A7 no longer opens the owner path it is meant
to protect, and the autouse cleanup no longer deletes the launcher's live
run-bound scratch.

## G01/G02 disposition (explicit, not implied)

* Conditional global gate: **satisfied**.
* Global proof closure: **NOT established**. `strict_completion_marker_emitted=false`,
  `audit_main_executed=false`, `integrated_s4_acceptance=PENDING_INDEPENDENT_CENTRAL_REVIEW`.
* Passing the conditional gate and passing synthetic R25 fixtures does **not**
  constitute G01/G02 closure, and this packet does not claim it.

## Preservation

* `…/r4-r3-r4-r2-durable-runtime-recovery/s3-attempt-1/` — byte-preserved, zero diff.
* Historical 3,778/17 baseline untouched.
* Historical inventory `812dfdac…` byte-identical; historical strict audit and
  `iot/f02_b1_preflight.py` unmodified; A3 guard blob unchanged.
* Every failed verifier invocation and every failed control remains in the
  transcript record; none was relabeled.

## Not authorized / not performed

No PR, no merge, no force-push, no branch deletion, no S5. Publication went only
to `refs/heads/arena/b7904c38-agrisence`. The unauthorized ref
`arena/b7904c38-agrisense` remains at `91ff1cf`, untouched.
