# 09 — actual entry blockers versus F04-implementation-stage predicates

## ACTUAL entry blockers — none that stop F04 entry

The packet says "TRUE if and only if …". Every condition, with evidence:

| Entry condition | Status | Evidence |
|---|---|---|
| Authenticated identity + SHA capture | MET | `ENTRY_IDENTITY.txt` |
| Complete remote ref inventory, all frozen refs preserved | MET | `REMOTE_REF_INVENTORY_at_entry.txt` — 26 refs, 9 frozen refs MATCH |
| Environment recovery and requalification | MET | `03_runtime_qualification.md` — every pin reproduced |
| Minimum identity verified | MET | SQLite source id + OpenSSL/zlib/GLVND in `03` |
| A7 objects resolved, no re-execution, no import | MET | `04_a7_immutable_reuse_map.md` |
| Authority F02/F03 preserved | MET | `05_authority_map.md` |
| A06 outstanding control | MET — **PASS** | `a06/a06_attempt2.log` |
| F03 affected population | MET — **225/225 collected, node set conserved**, 1 test-only defect explained | `06_entry_execution_matrix.md` + `f03/DEFECT_REPORT.md` |
| Evidence preservation | MET | `f03/` — selectors, JUnit, raw logs, exit codes, isolation |
| A5_R1_Q02 / A6_INT_01 reuse gates | RECONCILED | `05` §5.4 |
| Implementation allowlist + causal tests | PROPOSED | `07` |
| Schema posture | CANDIDATE ALREADY IMPLEMENTS IT | `07` §7.1 |

## F04-IMPLEMENTATION-STAGE predicates — these are NOT entry blockers

These belong to the implementation checkpoint and must not block entry:

1. Mosquitto/broker availability and the principal-forwarding proof (P5).
2. `G1…G10` existing and each having a killed mutant.
3. Schema version 10 with a refusal test.
4. End-to-end broker-authenticated delivery.
5. A7-independent acceptance of any transport (A7 is adopted, but its transport is not
   independently accepted for F04's use — needs Central's explicit decision).
6. Hardware commissioning (`OWNER_HARDWARE_INVENTORY_V2.json` is `RECORDED_NOT_COMMISSIONED`;
   HW-620/624/611/615 are `UNVERIFIED_SPEC`). F04 must not assume a single measurement.

## The one thing reported as a defect rather than a pass

`test_B_partial_window_failure_is_conserved` fails on the qualified runtime for a **test-environment**
reason, and the historical run passed only because the wall clock happened to be near the frozen
fixture instant. It is not reported as a pass, not skipped, and not edited. Minimal correction
supplied and validated (`f03/DEFECT_REPORT.md`). The underlying production predicate —
`load_json` cwd resolution — is listed in `07` §7.4 for review.
