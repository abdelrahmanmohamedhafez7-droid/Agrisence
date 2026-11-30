# F02-B3.2 S3-R5 — partial, NOT READY

R5 baseline `b527f558a7493e245b8950089d184229e50f4d72`; latest tested executable `05d89d49d1c3b76682a3fef2d2635ffd739d4d6a` on `arena/39adb68d-agrisence`. This is a **partial handoff**, not closure, acceptance, physical authorization, or permission to start S4. The user-requested whole-consumer oracle and remaining contract work have not been completed. Passing tests do not substitute for that work. No requirements or deadline have been waived.

## Contract ledger and independent checks

The existing generator now resolves explicit families during row creation for direct Rule4 simulation, direct greenhouse Rule4 request, direct water resolver and pump policy. Each has consumer-specific semantics; simulation declarations, authoritative policy, advisory claims and trusted accounting are not interchangeable. Direct greenhouse families qualify delegated Rule4 behavior as conditional on reaching the registered rule. The R4 seven water containers across five paths remain checked; R3 weather contracts remain intact. All rows remain `PARTIAL_PENDING_INDEPENDENT_REVIEW`.

| Consumer | Rows | Generic at R4 | Generic now | Without explicit family now |
|---|---:|---:|---:|---:|
| greenhouse_request | 37 | 37 | 0 | 0 |
| irrigation | 65 | 39 | 39 | 58 |
| pump_create | 70 | 44 | 44 | 63 |
| pump_policy | 10 | 5 | 0 | 0 |
| pump_transition | 50 | 24 | 24 | 43 |
| rule4_simulation | 69 | 36 | 0 | 0 |
| vent_lifecycle | 64 | 51 | 51 | 64 |
| ventilation | 134 | 124 | 124 | 134 |
| water_source | 29 | 3 | 0 | 0 |
| **Total** | **528** | **363** | **282** | **362** |

`evidence/f02-b3-2-s3-r5/family-assignments.txt` inventories exact path, family, feature, category and unit assignments and per-consumer family counts; `finite-audit-report.txt` gives the exact current unresolved path queue. These are generated-row inventories, not independent completeness evidence. The partial independent oracles in `tests/test_f02_b3_2_s3_r5.py` derive finite direct consumer roots and paths, compare signatures where applicable, test categories, units, family assignments and bindings and mutate selected row/alias/family/category/unit/validation/missing behaviors. Actual water freshness, policy rejection before reconciliation and greenhouse reading defaults/time validation are also exercised. These checks are **bounded**: validation/missing mutations cover selected examples, and a whole-consumer actual↔expected oracle and all-path semantic proof are not established. Dynamic profile traversal, unmapped supported families and competing mappings across every consumer require independent analysis; they are not zero merely because the report cannot count them. Strict audit correctly exits 1; `--report` is descriptive only.

Earlier exploratory runs are not represented as passes: direct simulation initially reported 649 passed/1 failed because a family mutation was not caught; the exact assignment check was strengthened and focused rerun passed. Direct water had an initial incorrect oracle-prefix assumption and was fixed. Per-group previous/current inventories and exact queues are in `checkpoints.txt` and `*-audit.txt`.

## Joined managed identity and accounting

Work package A is committed at `0e354d897997c607cb24381bc254b66ec906feba`. The R5 three managed tests join real B3.1 profile pin, source binding and scope rejection with the actual S3 consumers and same store/accounting context. Invalid managed contexts produce no eligible typed evidence; existing typed evidence cannot cross mismatched identity/scope, identity and path diagnostics are retained, scalar-only consumers reject without extraction, and complete durable snapshots are unchanged. A separate trusted 120 mL event and idempotent replay remains independent of synthetic evidence. These are bounded software-only proofs, not physical delivery or actuation. R4's managed counter/wrap and two-switch diagnostics, and independent trusted accounting, remain preserved.

## Six journeys and dispositions

R4's six-journey crosswalk and durable-state proof remain in `M3_F_F02_B3_2_S3_R4_CLOSURE_EVIDENCE.md`: J1/J2/J4/J5 preplant control rejection and no durable writes; J3 open-field and J6 greenhouse independent monitoring when disease/climate is unavailable, with unsafe/unknown vent handling and no actuation/writes. This verification reran those tests without reopening the accepted work.

| Requirement | Disposition | Evidence and remaining blocker |
|---|---|---|
| R01 | INCOMPLETE_WITH_REPRODUCTION | 282 generic rows, 362 no explicit family, finite whole-consumer paths/semantics unestablished; strict audit fails. |
| R02 | INCOMPLETE_WITH_REPRODUCTION | Direct simulation has 69 explicit historical assignments and bounded oracle, but full independently derived supported dynamic profile/path and semantic coverage is unestablished. |
| R03 | INCOMPLETE_WITH_REPRODUCTION | Direct greenhouse/water assignments checked; workflow irrigation, pump create and transition families and independent end-to-end actual-to-expected proof remain incomplete. |
| R04 | INCOMPLETE_WITH_REPRODUCTION | Requested joined incorrect pin/source/scope + S3/accounting cases now pass; full R04 family/consumer compatibility coverage is blocked by unresolved ledger and independent oracle. |
| R05 | INCOMPLETE_WITH_REPRODUCTION | 124 ventilation generic rows and full ventilation family/path oracle remain. |
| R06 | INCOMPLETE_WITH_REPRODUCTION | 51 vent lifecycle generic rows and full lifecycle oracle remain; pump policy is now explicitly assigned but transition coverage remains incomplete. |
| R07 | INCOMPLETE_WITH_REPRODUCTION | No independent whole-consumer expected↔actual oracle for categories, metadata traversal, exact families, validation/missing semantics and competing mappings; unmapped and ambiguous totals are unestablished. |
| R08 | IMPLEMENTED_AND_VERIFIED | Only the bounded six-journey cases and independently unavailable component behavior documented in R4; not physical commissioning. |

## Verification of current partial checkpoint

All following ran sequentially at executable `05d89d49d1c3b76682a3fef2d2635ffd739d4d6a`. Commands, disposable DB locations, exits and timings are retained separately in `evidence/f02-b3-2-s3-r5/*.txt`. Runtime: supported Python 3.12.12, Torch-first pytest plugin, isolated per-process SQLite databases, `YOLO_AUTOINSTALL=False`, `CUDA_VISIBLE_DEVICES=-1`, CPU/thread limits and runtime library paths as logged. Generator `--check` passes; its existing invalid-escape SyntaxWarnings are retained. Strict audit fails as intended while incomplete.

| Selection | Result | Wall seconds | Exit |
|---|---|---:|---:|
| Generator | check passed | 0.147 | 0 |
| Strict finite audit | 282 generic; unmapped and ambiguity unestablished | 0.758 | 1 |
| Descriptive finite report | same incomplete inventory | 0.728 | 0 |
| R5 | 67 passed, 1 warning | 5.478 | 0 |
| R4 | 30 passed, 1 warning | 5.944 | 0 |
| R3 | 145 passed, 1 warning | 5.395 | 0 |
| R2 | 370 passed, 1 warning | 8.877 | 0 |
| Independent R1 | 91 passed, 1 warning | 5.018 | 0 |
| Prior S3 | 129 passed, 1 warning | 4.875 | 0 |
| Irrigation/ventilation | 297 passed, 1 warning | 14.677 | 0 |
| Boundary/journey | 239 passed, 1 warning | 15.636 | 0 |
| B3.1 | 497 passed | 27.926 | 0 |
| S1 | 563 passed, 1 warning | 13.668 | 0 |
| S2 | 299 passed, 1 warning | 35.901 | 0 |
| Historical nine | 9 passed, 1 warning | 12.735 | 0 |
| Trusted dose | 12 passed, 1 warning | 3.957 | 0 |
| Full `tests tests_disease -ra --tb=short` | 4327 passed, 1 skipped, 1 warning; pytest 134.39 s | 138.822 | 0 |

Conditional skip: `tests_disease/test_integration_contracts.py:181` (Ultralytics installed; full cucumber model tested separately). Warning: Starlette TestClient/httpx deprecation. Test logs record exact commands and executable SHA.

## Integrity and next work

Runtime preflight passed with retained freeze SHA `75d305cf99f971a5aa434f532cb5b4be1be62551b4deb0796e61f7a1ed339597`; clean-host reproducibility/runtime exception remains separate. All 26 scientific artifact checks and six registered digests passed, active/rollback unchanged. Registry, Rule2 downstream, inventory and V3/V4 hashes match baseline; integrity log retains an initial mistyped V3 filename and its corrected successful check. Original dirty checkout status, diff and untracked-content fingerprints matched. Existing S1/S2 coverage, aliases, dynamic grammar, six-journey crosswalk and protected implementation paths match R5 baseline; see baseline and integrity logs. No re-pinning, hardware, physical actuation, lifecycle rewrite, migration or S4 work was introduced.

Continue B1 workflow irrigation and pump-create (and independently finish direct semantics) before B2 pump-transition/lifecycle, then B3 ventilation and B4 vent lifecycle. Derive full consumer grammar independently from implementation, prove representation/units/metadata/authority/validation/missing behavior, exact bindings and ambiguity with meaningful mutations; verify each group and checkpoint. Run all requested exact-SHA verification again when executable work is complete. Do not mark ready until every applicable obligation and R01–R07 blocker is genuinely resolved; stop for independent review before S4.
