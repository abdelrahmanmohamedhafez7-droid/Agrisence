# C4 — Corrected A5 / A6 Applicable-Reuse Evidence Map

**This document corrects an attribution error in CP01.** Central is right, and the error
is stated plainly rather than explained away.

## What CP01 got wrong

CP01's `A5_A6_PREDICATES.md` cited `tests/test_f02_b3_2_s3_r18_a06.py` as evidence that
the seven A6 strict-connection-reconciliation predicates held. Central inspected that
file and found pump-runtime authority, representability and concurrent-policy controls.
Central is correct. Those tests are:

```
test_unrepresentable_reported_duration_is_controlled_direct_error_without_writes
test_unrepresentable_reported_duration_has_http_422_envelope_without_writes
test_unrepresentable_immutable_authority_is_controlled_direct_error_without_writes
test_unrepresentable_immutable_authority_has_http_422_envelope_without_writes
test_persisted_runtime_authority_mismatch_is_rejected_without_writes
test_persisted_runtime_authority_mismatch_has_http_422_without_writes
test_authorized_runtime_snapshot_guard_omission_recreates_widening
test_concurrent_policy_commit_between_advisory_and_create_is_recomputed_and_durable
test_workflow_policy_cycle_and_usage_share_one_snapshot_during_concurrent_commit
test_valid_immutable_runtime_and_duration_control_still_confirms
```

None of these is a strict connection-reconciliation control. A passing A06 run proves the
pump-runtime policy behaves; it proves nothing about unmatched attestations, contradictory
records or parent/child population conservation.

The canonical definitions live in
`docs/M3/central_integration/evidence/f04/post-a7-adoption-entry-readiness/11_a5_a6_reuse/A5_A6_REUSE_PREDICATES.md`,
which is explicit that **A6_INT_01 and A06 are different things** and that conflating them
"would let an F04 checkpoint claim A6" it has not established.

## The three dispositions, applied exactly

---

### `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE`

**Disposition: `VERIFIED_WITH_CAUSAL_EVIDENCE`** (for the predicates CP01-R1's execution
path actually relies on) — with the lane's Central acceptance explicitly **NOT** claimed.

| Predicate | Disposition | Actual mechanism reused / evidence |
|---|---|---|
| Pre-isolation failure prevents child spawn | `VERIFIED_WITH_CAUSAL_EVIDENCE` | `a3_run.py` validates `A3_ROOT`, assignment parent-root and `TMPDIR` as literal components before any create/chmod. **Observed in this checkpoint**: an invocation lacking `A3_LANE_PROCESS_DIR` returned `A3_DB_GUARD: FAIL`, `APPLICATION_IMPORT_REACHED: NO`, `DATABASE_MUTATION: NONE_BY_GUARD`, exit 3 — refused before the application was imported. |
| Unexpected post-execution reachability fails | `VERIFIED_WITH_CAUSAL_EVIDENCE` | Wrapper requires `mandatory_safety`, `post_state`, handle-lifecycle release and an empty tripwire; `A3_WRAPPER_FINAL` is PASS only when all hold. Every CP01-R1 run reports PASS. |
| Producer/probe/logger/verifier failures propagate into the enclosing verdict | `VERIFIED_WITH_CAUSAL_EVIDENCE` | The wrapper re-derives the verdict from raw child fields rather than trusting a child's verdict string. The exit-3 run above is a direct instance: a child-side guard failure surfaced as a non-PASS wrapper verdict. |
| Actual source identity + cleanliness enforced | `VERIFIED_WITH_CAUSAL_EVIDENCE` | `.pth` baseline byte-verified (`distutils-precedence.pth` `2638ce9e…`); `pip freeze --all` 123 entries `75d305cf…`; protected blobs pinned (see `03_CHANGED_PATHS_AND_PROVENANCE.md`). |
| Evidence namespaces / accounting accurate | `VERIFIED_WITH_CAUSAL_EVIDENCE` | All CP01-R1 evidence under `cp01-r1-connected-boundary/`; CP01 evidence untouched. Inventory computed from actual bytes. |
| Committed evidence bytes verified | `VERIFIED_WITH_CAUSAL_EVIDENCE` | Independent recomputation against committed bytes after the evidence commit (recorded in the publication readback). |

**What the wrapper does NOT do, and which is why the lane's acceptance is not claimed:**
the wrapper is a *startup-suppression, identity and post-state* mechanism. It does not
verify candidate-source adoption (that is the 74-file / 3796-case Q02 mechanism, whose
binding blobs are `28e25d1d` and `02707fd6`). CP01-R1 relies on the wrapper for
containment and identity, and on byte-level pins for source identity. It does not claim
the Q02 adoption proof.

`ACTUAL_WORKER_ENTRY_REFUSAL = OWNERSHIP_GATE` — preserved, not re-derived.
`CENTRAL_ACCEPTANCE_OF_A5_LANE = PENDING` — preserved, not claimed.

---

### `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE`

**Disposition: `OPEN_BLOCKING_APPLICABLE_REUSE`** — for the strict reconciliation
predicates, which are **not** established by anything in CP01-R1's execution path.

This is the honest disposition. The correct answer is not to find the seven predicates
somewhere and declare them verified; it is to say that this checkpoint's execution path
does not prove them, name what would, and state whether it blocks CP01-R1.

| Postulated predicate | Disposition | Why |
|---|---|---|
| Authorized test-local exceptions only | `NOT_APPLICABLE_WITH_SOURCE_EVIDENCE` | CP01-R1 introduces no test-local exception mechanism. The gateway has no exception path. |
| Every authoritative open failure fails | `OPEN_BLOCKING_APPLICABLE_REUSE` | Not established by CP01-R1. A06 does not test it. |
| Missing authoritative attestations fail | `OPEN_BLOCKING_APPLICABLE_REUSE` | Not established. `C3` now refuses an accepted outcome lacking a durable receipt (`accepted_outcome_without_receipt`) and an incomplete receipt (`receipt_incomplete`), which is *adjacent* but is an ingress-outcome predicate, not the A6 reconciliation predicate. |
| Exact identity + outcome correspondence | `OPEN_BLOCKING_APPLICABLE_REUSE` | Partially addressed by C1's pre/post F02 snapshot agreement, which is an authority predicate. Reconciliation correspondence between attestation identity and recorded outcome is not established. |
| Duplicate / contradictory / malformed / unmatched records fail | `OPEN_BLOCKING_APPLICABLE_REUSE` | Not established by CP01-R1. |
| Every material invalid record affects the verdict | `OPEN_BLOCKING_APPLICABLE_REUSE` | Not established. Note explicitly: **test-node conservation is not database-connection population conservation.** CP01-R1 conserves 73→94 test *nodes*; that says nothing about connection populations. |
| Parent/child attribution + population conservation | `OPEN_BLOCKING_APPLICABLE_REUSE` | Not established for connection populations. Test-node conservation is recorded separately and is not offered as a substitute. |

`B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED_BY_THAT_PROBE` — preserved unchanged.

---

### `A06` — the two F03 controls

**Disposition: `VERIFIED_WITH_CAUSAL_EVIDENCE` as what it actually is.**

A06 is two F03 controls: qualified-runtime identity, and accepted-F02-C source unchanged.
It is re-executed in the F02 affected population and passes. It is **not** evidence for
A6_INT_01 and is no longer cited as such.

---

## Does the open A6 disposition block CP01-R1?

**No, and the reason is scoped rather than convenient.**

`A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE` is a *reuse* gate on the A6 lane. CP01-R1
does not reuse the A6 reconciliation mechanism: it adds a connected receipt path and a
durable dispatch path, both of which run entirely through F03's existing ledger, inbox and
outbox ownership boundaries. Nothing in CP01-R1 consumes an A6 attestation, reconciliation
record or connection population.

What CP01-R1 **must** establish — and does, through its own controls rather than by borrowing
A6's credibility — is that its new paths cannot accept an unestablished outcome. That is C3:
unknown dispositions, missing receipts and incomplete receipts are all refused. Those are
CP01-R1's own predicates, proven by its own causal controls (R-mutants, 16/16 killed), and
they are **not** offered as A6 closure.

If a later checkpoint begins consuming A6 reconciliation records, this disposition becomes
blocking for that checkpoint. It is recorded here so that determination is made from
evidence rather than rediscovered.

## Explicit non-claims

- A5 lane Central acceptance — PENDING, not claimed
- A6_INT_01 closure — NOT claimed; `OPEN_BLOCKING_APPLICABLE_REUSE`
- B23-specific negative cause — NOT established
- Test-node conservation as connection-population conservation — NOT claimed
- A passing positive as proof that all malformed/unmatched attestations are rejected — NOT claimed
