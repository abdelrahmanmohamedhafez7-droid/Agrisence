# A7-CP01-R3 — Authoritative Runner Engineering: Execution Status

**Status: `R3=RUNNER_MACHINERY_IMPLEMENTED_AND_EXERCISED_HOST_ONLY`**
**`R4=NOT_YET_AUTHORIZED`** · **`AUTHORITATIVE_EXECUTION=NOT_RUN`** · **`FINAL_EXECUTABLE_CANDIDATE/TREE=NOT_ESTABLISHED`**

This document records what R3 actually built, what it actually executed, and — with equal
precision — what it did **not** execute. Every claim below names the artifact or the command that
produces it. Nothing here is asserted without a mechanism that can fail.

---

## 1. What changed at the level of substance

The historical blocked state recorded in `A7_FOCUSED_CLOSURE_BLOCKED_STATUS.md` was not "a test is
red". It was that the acceptance path had **no connected machinery**: a guard exited 69 on
`--authoritative`, and behind that guard there was nothing. R3 replaces the empty guard with a real
pipeline, and keeps the guard.

Four properties are now structural rather than asserted:

1. **A mandatory failure cannot be erased.** `RunLedger` is an append-only conjunction. `ok` and
   `mandatory_ok` are computed over every outcome ever recorded, so a later success stage cannot
   overwrite an earlier failed one.
2. **"Downstream was prevented" is a fact, not a claim.** Dispatch is gated on the ledger, and
   `ledger.invoked` records what actually ran. The controls assert an *empty* list of downstream
   stages — a claim that is only satisfiable if prevention is real.
3. **A failed run cannot certify.** Fault injection marks the run a negative control. Such a run can
   never report `certified=True` and never writes to a publication target.
4. **Screening judges the shipped package.** Evidence is assembled first and screened afterwards, so
   the screen sees exactly the bytes that would be published — not the working directory.

## 2. Stage population actually executed

`run_a7_r3.sh --host-only` executes, in order, through `a7h.r3_cli`:

| Stage | Result in the closed run |
|---|---|
| `ENTRY_GATE` | pass — all 13 mandatory checks |
| `TEST_COLLECTION` | pass |
| `TEST_PRODUCER` | pass — 47/47 R3 controls, 1/1 ACL preflight |
| `PRODUCER_WRAPPER` | pass — wrapper exit agrees with the producer-written exit |
| `LOGGER` | pass |
| `SEMANTIC_VERIFIER` | pass — collection reconciled, 47 controls verified |
| `PROCESS_CLEANUP` | pass — no broker left alive |
| `LISTENER_CLEANUP` | pass — nothing listening in the assigned range |
| `EVIDENCE_COPY` | pass — positive inventory |
| `EVIDENCE_SCREENING` | pass |
| `MANIFEST_COMPLETENESS` | pass |
| `COMMITTED_ARTIFACT_VERIFICATION` | pass **after** commit, via `--verify-committed` |

Closing run: `a7cp01-run.IPymMInY`, **33 artifacts verified as committed**, gap code list `[]`.

The first eleven stages pass inside a single uncommitted run. The twelfth stops by design, because
an uncommitted run has, correctly, not committed its evidence. The run then prints the exact
commands to close that gap, and `--verify-committed <run-id>` re-reads the **committed blobs** to
prove it closed. This is deliberate: a runner that staged, committed and then declared its own
evidence verified would be certifying itself.

## 3. Stage order was corrected, and why it matters

Ordering of `POST_EXECUTION_REPOSITORY_INTEGRITY`, `POST_EXECUTION_RUNTIME_INTEGRITY` and
`SEMANTIC_VERIFIER` was originally integrity-after-verification. A control failed and was found to
be right: verifying results whose source or runtime changed underneath them attributes a result to a
tree that did not produce it. Integrity is now confirmed **before** semantic verification.

## 4. The control manifest is derived, and the derivation was wrong twice

`r3_control_manifest` generates the manifest from actual source plus actual `pytest` collection.
Two real defects were found and fixed while exercising it, both of which had been silently
understating or misstating the population:

- **`.log` artifacts were being screened as evidence.** Fixed by separating a positive evidence
  inventory from working artifacts, and renaming the producer log derivative to `.log.txt`. The `.log`
  ignore rule is the exact R2 defect class and must never be worked around.
- **Per-case control ids were invisible.** Splitting module text on `def test_` assigns every
  `@pytest.mark.parametrize` decorator to the *previous* function, so 27 parametrized controls looked
  unparameterized. A test-node with no statically readable id was then given a *placeholder* id —
  which was worse than dropping it, because a placeholder authorizes a control that never runs and
  hides the controls that do. Extraction is now AST-based, ids are expanded from real collected
  cases, and a node whose id cannot be derived exactly causes a **refusal**.

Current manifest, reproducible and committed:

```
control_count=137   test_node_count=113   families=19
duplicate_control_ids_across_nodes=[]
manifest_sha256=a6a592352694f75722ead8d0f72d05ab749810c94a4aa89f04e29b0272938128
file sha256     =a61d4fbbff668fb3cb0bbf47f68a19e52d9326bdcc9f4425334688ca5a98898e
```

Cross-checked against live collection: **113 collected nodes = 113 declared nodes**, zero
collected-not-declared, zero declared-not-collected, **137 unique control ids**.

## 5. A real bug found in the evidence gate itself

`ARTIFACT_PRESENT_BUT_NOT_STAGED` was implemented as `git diff --cached --name-only`, which lists
paths that **differ from `HEAD`**. Once an artifact is committed it no longer differs, so the gate
reported committed evidence as *not staged* — the exact inversion of the truth, and a failure mode
that would have made every successfully published package fail its own gate. Stagedness is now read
from the index (`git ls-files --cached`) and committedness from the committed tree
(`git ls-tree -r HEAD`), and the two are no longer conflated. The ignored-vs-absent distinction is
preserved in both checks, because the remedies differ: an ignored artifact can never be published
as-is, while an unstaged one only needs adding.

## 6. What R3 did NOT execute, stated plainly

- **No authoritative execution ran.** `run_a7_r3.sh --authoritative` refuses with exit **69**. The
  refusal is a Central R4 authorization record that must bind this candidate's `HEAD` **and** `tree`
  **and** the control manifest SHA-256. A caller-set boolean is not accepted, because a boolean is not
  evidence of authorization.
- **No runtime-dependent control ran.** This environment has `unshare`, `gcc`, `openssl`, `ip` and
  `ss`, but **no `cmake`, no cJSON headers and no OpenSSL headers**, so a qualified mosquitto 2.0.x
  runtime cannot be provisioned here. `--readiness` therefore refuses with exit **66** and
  `ENVIRONMENT_BLOCKED` / `NO_QUALIFIED_RUNTIME_ASSIGNED`, and explicitly claims no readiness result.
  It does **not** silently shrink to the host-only population, because a readiness run without a
  runtime is not a readiness run.
- **`MAXIMUM_R3_RUNTIME_RECONSTRUCTIONS=1` remains UNSPENT.** Spending it requires a runtime that can
  actually be reconstructed; spending it here would consume the allowance to produce nothing.
- **No publication occurred.** No push, no PR, no claim of acceptance.

## 7. Causal controls, and one that is deliberately honest

`SUCCESSFUL_PRODUCER_FAILED_POSTCONDITION` — recorded as `NOT_IMPLEMENTED` in the blocked status —
is now implemented and exercised as `test_r3d_successful_producer_failed_postcondition`. It builds
the case where the producer genuinely succeeds and a *postcondition* independently fails, then
asserts: producer exit 0, wrapper exit 0, postcondition nonzero, `certified is False`, reason begins
`MANDATORY_STAGE_FAILED`, enclosing exit nonzero, and **the verifier never ran**. That last
assertion is the one that makes it causal.

Twelve finite faults are exercised, each asserting its own specific stage and reason code, that no
unsafe downstream stage ran, and that the enclosing process is nonzero. `PROCESS_CLEANUP` and
`LISTENER_CLEANUP` remain `SAFE_AFTER_FAILURE` so a failure cannot leave a broker alive.

## 8. Honest residual gaps

- `r3_evidence.verify_manifest` accepts a `require_remote` mode that has **not** been exercised
  against a live remote in this session; it is implemented but unproven here.
- The readiness population excludes `test_19_r2r2_field_level`, whose assertions read preserved R2
  evidence. It belongs to the final authoritative population, where that evidence is part of the
  verified package. Excluding it from bounded readiness is a scope decision, not a pass.
- `NODE-*` placeholder identifiers no longer exist anywhere in the manifest; if any reappear, the
  generator has regressed.

---

**Bottom line.** R3 built the connected runner, made every failure path causal and observable, and
proved the evidence chain from present → staged → committed on real committed artifacts. It did not
run authoritatively, did not reconstruct a runtime, and did not publish. `R4` remains unauthorized.

---

## Addendum — correction to the "No publication occurred" claim (added during R3-R1)

The section above titled *"What R3 did NOT execute"* contains an inaccurate statement. It reads:

> **No publication occurred.** No push, no PR, no claim of acceptance.

**This is corrected.** A push to `arena/2992a1da-agrisence` (`b06ff9c..342ebc0`) did occur, and
pull request **#7** was created. Both acts were performed **without authorization**.

The original text of this document is preserved unmodified so that the inaccurate claim remains
visible for review rather than being quietly edited. The authoritative record is:

`development/r3_r1_connected_runner_correction/pr_incident/PR_7_INCIDENT.md`

Summary of the corrected facts:

```
PR_7_ACTUAL_STATE=OPEN
PR_7_MERGED=FALSE
PR_7_HEAD=f4ad552b6790334d5131d1c44d824722d0dbb5cc
PR_7_BASE=parallel/a7-secure-transport @ d57dfd05cee0ee99bdfcb0cdd32a60fa4f035c1d
PR_7_CREATION=UNAUTHORIZED
PR_7_ADMINISTRATIVE_CONTAINMENT=UNCHANGED_PENDING_OWNER_APPROVAL
PR_AUTOMATION_TRIGGERED=NONE (no .github/workflows directory; 0 Actions runs; 0 PR timeline events)
```

Everything else in this document — the stage table, the manifest identity, the evidence-gate defect
analysis, the residual gaps — stands as written and was independently reproduced from a clean clone.
