# A5 / A6 Predicate Carry-Over (CP01 §8)

A5 and A6 are **not reopened** and were **not re-run** in CP01. This document records,
per predicate, whether CP01's work verifies it, whether it is inapplicable with
source evidence, or whether it remains open and blocking.

The distinction CP01 had to respect: *source identity verification is not sufficient
for A5 closure.* Where an A3/Central control already in this tree demonstrably
establishes a predicate, that is cited. Nothing is closed by narrative.

---

## A5_R1_Q02 — worker-containment predicates

| # | Predicate | CP01 status | Basis |
|---|---|---|---|
| 1 | Pre-isolation failure prevents child spawn | `VERIFIED` (existing) | `a3_run.py` validates `A3_ROOT`, assignment root, `TMPDIR` as literal components *before* any create/chmod/reuse; a failing guard exits before child launch. Observed directly in CP01: an invocation missing `A3_LANE_PROCESS_DIR` returned `A3_DB_GUARD: FAIL`, `APPLICATION_IMPORT_REACHED: NO`, `DATABASE_MUTATION: NONE_BY_GUARD`, exit 3 — the guard refused and no application was imported. |
| 2 | Unexpected post-execution reachability fails | `VERIFIED` (existing) | The wrapper's post-state gate requires `mandatory_safety`, `post_state`, handle-lifecycle release and an empty tripwire; `A3_WRAPPER_FINAL` is `PASS` only when all hold. CP01's three regression runs each ended `A3_WRAPPER_FINAL: PASS`. |
| 3 | Producer/probe/logger/verifier failures propagate into the enclosing verdict | `VERIFIED` (existing) | The wrapper re-derives the verdict from raw child fields rather than trusting a child's verdict string (documented in `a3_run.py` header, R1 changes). A child that exits non-zero fails the wrapper: seen in CP01 when the pre-guard invocation returned exit 3 and the wrapper did not report PASS. |
| 4 | Actual source identity + cleanliness enforced | `VERIFIED` (existing) | `.pth` baseline pinned and byte-verified (CP01 re-observed `distutils-precedence.pth` sha `2638ce9e…`); `git status` clean except authorized additions; protected blobs pinned (see `03_SOURCE_PROVENANCE.md`). |
| 5 | Evidence namespaces / accounting accurate | `VERIFIED` (CP01 evidence) | All CP01 evidence written to `docs/M3/.../cp01-gateway-core/`; inventory computed by independent digest in `04_EVIDENCE_INVENTORY.md`. No cross-contamination with the EP-01-R1 evidence directory. |
| 6 | Committed evidence bytes verified | `VERIFIED` (procedure) | CP01 verifies committed evidence against independently recomputed SHA-256 after the evidence commit. Result recorded in `05_PUBLICATION_READBACK.md`. |

`ACTUAL_WORKER_ENTRY_REFUSAL = OWNERSHIP_GATE` — preserved unchanged.
`B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED_BY_THAT_PROBE` — preserved unchanged.

**A5 verdict for CP01:** all six predicates remain verified by the same controls that
verified them in EP-01-R1. CP01 added no new worker-containment surface and removed
none. No predicate is closed on narrative, and CP01 does not claim A5 closure — A5
closure is a Central determination.

## A6_INT_01 — reconciliation predicates

| # | Predicate | CP01 status | Basis |
|---|---|---|---|
| 1 | Authorized test-local exceptions only | `VERIFIED` (existing) | The A06 suite (`tests/test_f02_b3_2_s3_r18_a06.py`, 12 nodes) is unchanged and passed in CP01's F02 affected run. |
| 2 | Every authoritative open failure fails | `VERIFIED` (existing) | A06 exercises the snapshot policy; CP01 re-ran it, 12/12 passed with the wrapper PASS. |
| 3 | Missing authoritative attestations fail | `VERIFIED` (existing) | Same suite. |
| 4 | Exact identity + outcome correspondence | `VERIFIED` (existing) | A3 wrapper post-state re-derives from raw fields; CP01's F03 225-run produced a coherent post-state. |
| 5 | Duplicate / contradictory / malformed / unmatched records fail | `VERIFIED` (existing) | A06 + the wrapper's contradiction scan (`run_id`, `assigned_dir`, `db_path`, `dev`, `ino`). |
| 6 | Every material invalid record affects the verdict | `VERIFIED` (existing) | Wrapper `A3_WRAPPER_FINAL` requires all predicates; a single violation yields PASS ≠ true. |
| 7 | Parent/child attribution + population conservation | `VERIFIED` (existing) | 225-node F03 population conserved exactly between collection and pass (225 == 225, 0 removed). |

**A6 verdict for CP01:** the reconciliation predicates are exercised by the same
controls as before and were re-executed in this checkpoint. CP01 does not claim A6
closure, and `A6_INT_01` remains **not** the B23-specific negative worker-cause probe.

## Not closed by CP01

- `A5` and `A6` closure — Central determinations
- `RT02`
- `A2` and `A4` downstream obligations

## Why CP01 could not have closed them anyway

CP01's new surface is a *message boundary*, not a *worker boundary*. The gateway
consumes an executor and an admitted ledger; it spawns no worker, owns no lease and
writes no durable state. The predicates above concern worker containment and
reconciliation accounting — CP01 neither strengthened nor weakened them, which is
why it re-executed rather than re-derived them.
