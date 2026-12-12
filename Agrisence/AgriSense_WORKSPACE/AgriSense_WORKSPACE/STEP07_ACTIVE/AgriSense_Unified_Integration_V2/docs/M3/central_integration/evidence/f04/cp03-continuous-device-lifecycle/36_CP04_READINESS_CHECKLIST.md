# CP04 readiness checklist — preparation only, CP04 NOT started

`PHASE_COMPLETED=false`, `CENTRAL_ENGINEERING_ACCEPTED=false`
`CP04_IMPLEMENTED=false`, `F05_STARTED=false`

---

## 1. Exact preserved CP03 executable candidate

| | |
|---|---|
| Executable HEAD | `b6630d7e5a063d3a7819bcfe96741aeda0a82d16` |
| Tree | `6d46a875361180b85726608aa39b5ffb04ca3c92` |
| Published ref | `refs/heads/arena/b7904c38-agrisence` |
| Population | **351 nodes**, 351 passed, 0 failed, 0 skipped, 0 errors |
| Conservation | 339 prior + 12 additions = 351, computed by node identity |

This is a **functional candidate**, not an accepted runtime. No canonical runtime was
rebuilt and none is claimed.

## 2. P1 runtime adoption requirements

P1 independently owns recovery and qualification. What CP03 requires of it, stated as
requirements rather than instructions:

1. **Populate the frozen contract's execution evidence fields** in whatever runtime is
   qualified: `PumpResultEvidence.delivered_ml`, `flow_ml_per_min`,
   `execution_duration_s` must be device-reported, not derived.
2. **Carry them through F03** — see dependency D1 and the minimal amendment in `34_`.
   Until that lands, pump confirmation is correctly reported as unconfirmed.
3. **Fix the window evidence path** — F03 reads `body.reported_state` while the frozen
   contract carries `body.evidence.reported_state`. Also D1.
4. Preserve the four S01–S04 refusals unchanged; they are the guard rails, not obstacles.
5. Re-run the **351-node** population and conserve all 351 identities.

`P1_RUNTIME_DEPENDENCY_STATUS = OPEN` — CP03 is functionally complete and cannot itself
close it.

## 3. Qualified regression populations

| Population | Nodes | Status |
|---|---|---|
| `tests/test_f04_*.py` (all 30 files) | **351** | executed once, 351 passed, 1421.09 s |
| `tests/test_f04_domain_reconciliation.py` | **28** | 28 passed, 595.84 s |
| A06 suite (F03 pump-runtime, NOT A6) | 12 | passes; correctly attributed |
| A5/A6 re-execution | — | **not run**; no campaign reopened |

## 4. Remaining bounded camera dependency

C05 is preserved and untouched (`iot/f04_camera_node.py` unchanged since `6c2dc29`;
10 controls intact). Camera capture, JPEG, upload and inference remain **not claimed** —
they are a CP04+ dependency, not a CP03 gap.

## 5. Applicable A5/A6 disposition

- **A5**: `VERIFIED_WITH_CAUSAL_EVIDENCE` for the consumed predicates;
  `CENTRAL_ACCEPTANCE_OF_A5_LANE = PENDING`. Not claimed.
- **A6**: `OPEN_BLOCKING_APPLICABLE_REUSE`, unchanged. Does not block CP03; no
  managed-open boundary is newly consumed. Becomes blocking only if a later checkpoint
  consumes A6 reconciliation records.

## 6. CP04 integration acceptance prerequisites

1. P1 runtime qualified, with D1 resolved or explicitly deferred.
2. The 351-node population re-executed on the qualified runtime and conserved.
3. `A6_INT_01` disposition re-affirmed for CP04's own execution path — it will be
   blocking if CP04 consumes reconciliation records.
4. Camera dependency (C05) either adopted with its own evidence or explicitly deferred.
5. No protected F01/F02/F03/schema modification without a Central-approved amendment.

## 7. Exact first operation after runtime approval

Not "start CP04". The first operation is:

> **Re-run the 351-node F04 population on the qualified runtime and compute
> conservation against the 351 committed node identities**, refusing to proceed if any
> identity is missing, renamed, skipped, or newly failing.

Only after that passes does CP04 scoping begin. The point is that CP04 must not be built
on a runtime whose own population has not been conserved — that is precisely the failure
mode this checkpoint spent its effort documenting.

## Explicit non-claims

`PHASE_COMPLETED=false` · `CENTRAL_ENGINEERING_ACCEPTED=false` · `CP04_IMPLEMENTED=false`
· `F05_STARTED=false` · qualified runtime: no · connected capture: no · physical
execution: no · A6 closure: no · A5 lane acceptance: no
