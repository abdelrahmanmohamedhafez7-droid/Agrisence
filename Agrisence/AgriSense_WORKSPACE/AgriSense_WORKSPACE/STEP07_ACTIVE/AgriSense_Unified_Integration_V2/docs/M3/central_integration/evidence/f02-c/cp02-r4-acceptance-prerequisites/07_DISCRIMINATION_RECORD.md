# Discrimination record — every control fails on the pre-correction code

A control that passes against both the defective and the corrected code proves nothing.
Each correction was therefore re-measured against the pre-correction implementation, one
at a time, with the other three corrections left in place. The reverts were local and were
restored immediately; the working tree at the time of the final suite run contains all four
corrections.

| Correction | Reverted to | Control | Corrected | Pre-correction |
|---|---|---|---|---|
| A01 | subject-level `COUNT(*)` gate, pooled receipts, `max()` after the gate | `test_A01_revoking_both_channels_removes_liveness` | pass | **FAIL** — `('ONLINE','RECENT_ACCEPTED_EVIDENCE')` |
| A01 | as above | `test_A01_newest_event_leads_and_selection_happens_after_authority` | pass | **FAIL** |
| A02 | `o.observed_at_utc = f.last_known_observed_at_utc` + `fetchone()` | `test_A02_ambiguous_origin_is_refused_not_guessed` | pass | **FAIL** — disclosed `31.5` |
| A03 | `claim_current = (authorized and c[4] == authority.session_id)` | `test_A03_telemetry_liveness_does_not_authorize_a_heartbeat_claim` | pass | **FAIL** — returned `CURRENT` |
| A04 | `verify_policy_identity_durable` reduced to a no-op | `test_A04_distinct_process_cannot_acquire_conflicting_thresholds` | pass | **FAIL** — distinct process printed `ACCEPTED` |

Totals observed while each revert was in place (the other corrections unchanged):

```
A01 reverted : 2 failed, 2 passed   of the 4 A01 controls
A02 reverted : 1 failed, 3 passed   of the 4 A02 controls
A03 reverted : 1 failed             (targeted run)
A04 reverted : 1 failed             (targeted run)
```

## Why some controls pass in both directions

Not every test in a group is a *discriminator*; the group also pins the positive path and
the fixture's own integrity. Stated explicitly so the counts are not over-read:

- `test_A01_withdrawn_grant_removes_that_channels_event_only` passes in both directions
  because it asserts on `channel_status`, whose per-channel authority was already correct.
  The liveness defect is exercised by the other two A01 tests. It is retained because it
  pins the *channel-level* guarantee that A01 must not regress.
- `test_A01_two_real_channels_with_independent_grants` and
  `test_A02_equal_source_instants_resolve_the_exact_origin` and
  `test_A02_unrelated_...` establish that the fixture really has the discriminating shape;
  they are preconditions, not discriminators. The A02 unrelated-origin test passes against
  the old code because `fetchone()` happened to pick the still-accepted event in that
  fixture — which is the defect's *nature*: the outcome depended on scan order, so a
  passing run is not evidence of correctness. The ambiguity control is the one that makes
  the difference visible deterministically, and that is why it is the cited discriminator.
- `test_A02_authorized_unambiguous_history_still_works` and
  `test_A03_restricted_scope_cannot_be_widened_by_a_node_flag` are positive/regression
  controls by design.

## A note on A04's first attempt

The initial A04 control used `f02c-synthetic-simulation/1`, which is pinned in source. Both
processes therefore refused the impostor for the *pin* reason, and the control passed even
with the durable check disabled — a false negative caught by running the revert. The
control was rebuilt against an identity that source does **not** pin
(`f02c-r4-site-calibrated/1`), so only the durable row can distinguish. The corrected
control fails when the durable check is removed.

This is recorded because the first version looked correct and measured nothing.
