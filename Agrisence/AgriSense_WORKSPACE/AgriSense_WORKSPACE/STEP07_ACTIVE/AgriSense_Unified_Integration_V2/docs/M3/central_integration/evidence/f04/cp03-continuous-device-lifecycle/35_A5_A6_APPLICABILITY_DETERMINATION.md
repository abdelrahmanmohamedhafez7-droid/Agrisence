# A5 / A6 — applicability determination (source-backed, no new campaign)

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`

One concise determination per obligation. No campaign was run. The historical tripwire
`test_f04_reuse_predicates.py::test_the_a06_file_is_not_cited_as_a6_evidence_in_cp02`
remains in force and passing.

---

## A5 — `A5_R1_Q02_REUSABLE_WRAPPER_FAIL_CLOSED_REQUIRED_BEFORE_REUSE`

| | |
|---|---|
| **Actual mechanism consumed** | None new in this correction. CP03's new code paths run through the accepted F03 ledger/inbox/outbox owners and the accepted vent/pump services; they consume no Q02 reusable-wrapper artifact. |
| **Applicable historical obligation** | The wrapper's fail-closed startup suppression, identity and post-state guarantees, recorded in `cp01-r1-connected-boundary/C4_A5_A6_CORRECTED_MAP.md` as `VERIFIED_WITH_CAUSAL_EVIDENCE` for the predicates CP01-R1's execution path relied on. |
| **Existing accepted proof** | Preserved and unchanged. CP03 neither strengthens nor weakens it. |
| **Genuinely outstanding predicate** | `CENTRAL_ACCEPTANCE_OF_A5_LANE = PENDING` — a Central determination, not an engineering predicate. Not claimed. |

## A6 — `A6_INT_01_STRICT_RECONCILIATION_BEFORE_REUSE`

| | |
|---|---|
| **Actual mechanism consumed** | **None.** CP03 consumes no A6 attestation, no reconciliation record and no connection population. `test_A6_1` counts **broker** connections from `BrokerJournal` — a mechanism CP03 does rely on and did verify — but broker connection accounting is explicitly **not** managed-SQLite open-call reconciliation. |
| **Applicable historical obligation** | `A6_INT_01` strict reconciliation of managed SQLite open calls against authoritative attestations. Canonical definition in `post-a7-adoption-entry-readiness/11_a5_a6_reuse/A5_A6_REUSE_PREDICATES.md`. |
| **Existing accepted proof** | **None for these predicates.** The A06 suite is two F03 pump-runtime controls (verified directly: zero occurrences of `reconcil`, `attestation`, `parent/child`, `population` in that file). It is not cited as A6 evidence, and the tripwire enforcing that still passes. |
| **Genuinely outstanding predicate** | All seven remain **`OPEN_BLOCKING_APPLICABLE_REUSE`**, preserved unchanged from `C4_A5_A6_CORRECTED_MAP.md`. |

### Does A6 block CP03?
**No, and the reason is checked rather than assumed.** A6 becomes blocking only if an
applicable **managed-open boundary is reused**. This correction adds no such reuse: the
new refusals are evidence predicates over the accepted F03 durable owner, and the
`_admitted_receipt` access is a read of the existing inbox. No managed open-call boundary
is newly consumed.

This disposition becomes blocking if a later checkpoint begins consuming A6
reconciliation records. Recorded so that is determined from evidence, not rediscovered.

## What this correction did NOT do

- Did not re-run or re-open the A5 or A6 campaigns.
- Did not claim A6 discharge through broker connection counts.
- Did not infer A6 non-applicability merely from absence of an explicit consumer.
- Did not adjust the tripwire, and did not weaken it.
