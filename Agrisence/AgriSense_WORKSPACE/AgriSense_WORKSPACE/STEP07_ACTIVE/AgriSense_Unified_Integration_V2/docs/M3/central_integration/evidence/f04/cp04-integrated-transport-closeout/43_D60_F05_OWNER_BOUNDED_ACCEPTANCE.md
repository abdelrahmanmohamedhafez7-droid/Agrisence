# AgriSense AI V1 — F05 General Central + Explicit Owner Bounded Acceptance

**Decision ID:** `F05_D60_FINAL_BOUNDED_OWNER_ACCEPTANCE_01`  
**Date:** 2026-12-16 (Africa/Cairo)  
**Authoritative technical candidate:** `9e1b164f7572885de40cee7f06526da78ada8907`  
**Independent General Central review:** `42_D60_R5_INDEPENDENT_GENERAL_CENTRAL_REVIEW.md`, review-only commit `5c011eb722262c4f2ae89a105fafe1142ca43958`  
**Execution branch:** `arena/803721a2-agrisence`  
**Owner authorization:** The owner explicitly accepted the recommended bounded F05 software-simulation approval in this conversation on 2026-12-16. This is a documented owner instruction, **not** a separately authenticated digital signature.

## 1. Formal decision

```text
CHECKPOINT=F05_IOT_INTEGRATION_GATE
GENERAL_CENTRAL_TECHNICAL_REVIEW=ACCEPTED_BOUNDED_SOFTWARE_SIMULATION
OWNER_ACCEPTANCE=APPROVED_BOUNDED_SOFTWARE_SIMULATION
F04_PRIOR_ACCEPTANCE=PRESERVED
F05_ACCEPTED=TRUE
F05_ACCEPTANCE_SCOPE=BOUNDED_SOFTWARE_SIMULATION
F05_ACTUAL_PHYSICAL_QUALIFICATION=NOT_ACCEPTED
F05_TARGET_LANGUAGE_INTEROPERABILITY=PENDING
CENTRAL_PROMOTION=DEFERRED
MAIN_MERGE=NOT_AUTHORIZED
PRODUCTION_DEPLOYMENT=NOT_AUTHORIZED
GATE_SW_ACCEPTED=FALSE
GATE_FULL_ACCEPTED=FALSE
G01_G06_INTEGRATED_ACCEPTANCE=PENDING
P1_P8_ACTUAL_IMPORT=PENDING
SUCCESSOR_HANDOFF_PREPARATION=AUTHORIZED
SUCCESSOR_ACTIVATION=NOT_YET
```

The approval closes **only** the F05 software-simulation engineering gate on the fixed tested source. It does not claim the entire project is production-ready, physically qualified, deployed, merged or fully integrated.

## 2. Proven source and runtime boundaries

- F03 whole-second/fractional canonical comparator correction: `iot/f03_contracts.py` blob `2bec8ce4bc837b0aeeb58df3c9e477825e42a2b3`.
- F03 STOP owner boundary correction: `services/pump_simulation.py` blob `c6fa63cf42435d188d53bb60ebf0f8a396b9c804`.
- Durable SQLite high-water CAS/row-count/post-state correction: `iot/f03_clock.py` blob `25f3c3287ee68ae7aa8456799a14dfd142c815e6`.
- Exact A5 historical/current pin ledger: `tests/test_f04_reuse_predicates.py` blob `0cdb2c2852a9a0053b106b81f7e8c5633f511884`.
- Qualified/reused P1 runtime evidence: `/home/user/p1-runtime-d60r4a`, `/home/user/p1-broker-d60r4a`; fingerprint `1d3207178a95280b40c31096c029d9d68eb3dd9364a0b302509d5b66e659d2a0`. These paths are **not** asserted to survive future Arena resets.
- Correct immutable P1 input contract SHA-256: `52ac9491aa1e709b891ce701b1f5580450216942e6fc74d306a0109f6d6cc84a`, as pinned by `28_D60_R4A_EXACT_REPLACEMENT_TUPLE.json` and `tests/f04_a06_binding.py`. The mistyped candidate field in `40_D60_R5_FINAL_F05_QUALIFICATION_CANDIDATE.json` is superseded **for interpretation only** by the additive independent review; the historical candidate is not rewritten.

## 3. Evidence accepted in exact scope

- `HW01-HW14`: 21/21 genuine SQLite test passes; preserved pre-fix 9 failures from 21 tests.
- `A5`: 11/11 passes, preserving historical pins and refusing unauthorized drift; original 2/10 failures retained.
- `A06`: 10/10 live exact runtime-bound checks.
- `F05`: 5/5 connected MQTT/mTLS software simulation including `microsecond=0` and `microsecond=123456` STOP variants.
- `CLOCK01-CLOCK12`: 18/18.
- D60-R5 source-impact matrix: **1,632 passing test executions; 1,631 unique test identities**, no failures/skips in the 11 active suites. `test_A06_runtime_identity_is_the_qualified_one` was collected twice across A06 and F03-entry receipts.
- Reused, noninterfered D60-R4 records: F01 conformance 552/552; actual native-library model controls 34/34; F02 scope 2,936/2,936; P1 weather 51/51; persistence 6/6; DB isolation 8/8; B4 41/41; missing-Ultralytics refusal 1/1. These were **not** re-executed at the D60-R5 source.
- Earlier D60-R3 full collected-node manifest: 9,427 unique tests, 18 original failures and 2 skips explicitly adjudicated; NOT a claim that 9,427 were all green.

Authenticated GitHub JUnit files, exact source and receipt lists live in `37_*`–`42_*` of the same evidence directory. General Central inspected source and remote JUnit headers/individual test identities; did not independently reproduce live broker/physical execution.

## 4. Six exact P5 shared obligations

1. `tests.test_f04_reuse_predicates::test_a5_relevant_blobs_are_unchanged_by_cp02` — D60-R5 PASS.
2. `tests.test_f04_reuse_predicates::test_a5_basis_is_amended_only_where_cp03_d1_was_authorized` — D60-R5 PASS.
3. `tests.test_f04_a5_a6_discharge::test_A6_1_connection_open_accounting_comes_from_the_broker_not_the_test` — accepted D60-R2 PASS.
4. `tests.test_f04_a5_a6_discharge::test_A6_2_attestation_completeness_every_delivery_carries_an_attestation` — accepted D60-R2 PASS.
5. `tests.test_f04_a5_a6_discharge::test_A6_4_parent_child_population_conservation_is_read_from_the_journal` — accepted D60-R2 PASS.
6. `tests.test_m3_e_vent_cp03cb_review::test_b_r3_concurrent_store_initialization_is_safe_and_preserves_history` — D60-R5 M3 PASS.

Passing these controls **does not** discharge the separate `A6_INT_01` managed-SQLite-open strict reconciliation requirement before its applicable future reuse.

## 5. Known open obligations explicitly not waived

- `R25_GLOBAL_INVENTORY=OPEN_BOUNDED_REQUIREMENT` (6 historical G01/G02 test failures; future adoption review).
- D38 four preserved intentional negative QoS DUP defect-reproduction failures; later positive controls are independently recorded.
- D36 obsolete literal runtime prefix failure; current exact A06 accepted, historical failure not rewritten.
- B07-R14 12-versus-14 F03 module inventory failure; bounded OpenSSL verification scope analysis preserved; future executable structural guard to be reassessed upon integration.
- `A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE`, `B23_SPECIFIC_NEGATIVE_CAUSE=NOT_ESTABLISHED`, `A5_R1_Q02=NOT_CLAIMED_BY_CP03`, `OWNER_ACCOUNTING_COST_RESIDUAL=MEASURED_OPEN_FOR_INTEGRATED_SCALABILITY`, `C4_2_NIGHT_POLICY=OPEN`, `RT02`, and conditional A2/A4/A7 integration requirements.
- P1–P8 remain bounded separately published work/preparation, not automatically imported.
- G01–G06, Engineering GUI real binding, embedded target firmware, Flutter target implementation, M4/M5, software-release readiness, actual target-language interoperability and physically safe commissioning remain future milestones.

## 6. Protection and approval limits

No merge, tag, force-push, protected-branch advancement, release authorization, deployment or physical actuation is granted. Future source changes require applicable impacted tests and revised acceptance based on the new source, not blanket reliance on this historical record. Private runtime binaries, secrets, physical builds, owner-local artifacts and intentionally excluded raw evidence are **not** asserted to be committed to GitHub.

**Next:** publish final current-General-Central preservation/handoff document on the existing execution branch, verify readback, and transfer to the distinct successor only when the owner activates that role.
