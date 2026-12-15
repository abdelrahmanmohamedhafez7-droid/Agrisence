> **CP05 R1 update:** CP05 actual A6_INT_01 remains OPEN_BLOCKING_APPLICABLE_REUSE, B23_SPECIFIC_NEGATIVE_CAUSE NOT_ESTABLISHED. F04 governing suite had two A5 pin failures and three broker-prerequisite skips; see CP05_FINAL_REGRESSION_REPORT.

# A6 Adoption Applicability Matrix (A6_INT_01 over CP02 artifacts)

**Classification:** bounded verification; A6_INT_01 is **NOT** globally closed.
**Pins:** `A6_ACCEPTED_EXECUTABLE=400b2919049194a554a9699429a2dee397d61660`,
`A6_FINAL_HANDOFF=0b811b56c9562f3ae88758ce0630d3b4ad4f0a7c`,
`G01_DECISION_PACKET.md` blob `738de8a24ffca44f31e10f56493ef2d64bd38e22`,
`A5_A6_PREDICATES.md` blob `8442d3289bf11968e82d0f304a012ab25a8c5ea9`.
**A6_INT_01 status:** `OPEN_BLOCKING_APPLICABLE_REUSE` (unchanged).
**B23:** `B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED` (kept distinct; not
conflated with A6 reconciliation).

## Seven strict predicates (verbatim, not renumbered)

| # | Predicate |
|---|---|
| P1 | Authorized test-local exceptions only. |
| P2 | Every authoritative open failure fails. |
| P3 | Missing authoritative attestations fail. |
| P4 | Exact identity and outcome correspondence. |
| P5 | Duplicate, contradictory, malformed and unmatched records fail. |
| P6 | Every material invalid record affects the verdict. |
| P7 | Parent/child attribution and population conservation. |

## Applicability matrix — CP02 artifact kinds

`applicable` = a real CP02 enforcement control exercises the predicate on that
artifact kind; `n/a` = explicit not-applicable with reason (in
`cp02_a6_adoption.APPLICABILITY_MATRIX`).

| Predicate | case records | runner JSON | JUnit XML | causal campaign | revocation records | audit rows |
|---|---|---|---|---|---|---|
| P1 | applicable | applicable | applicable | applicable | n/a | n/a |
| P2 | applicable | applicable | applicable | applicable | applicable | applicable |
| P3 | applicable | applicable | applicable | applicable | applicable | applicable |
| P4 | applicable | applicable | applicable | applicable | applicable | applicable |
| P5 | applicable | applicable | applicable | applicable | applicable | applicable |
| P6 | applicable | applicable | applicable | applicable | applicable | applicable |
| P7 | applicable | applicable | applicable | applicable | applicable | applicable |

(P1 not-applicable reasons: revocation records have no test-local exception
surface; audit rows record decisions, not test exceptions.)

## Enforcement controls (`cp02_a6_adoption.run_enforcement_controls`)

Verified by `test_cp02_a6_adoption.py`:

- Positive: a clean attestation set passes all seven.
- P1: a declared `authorized_exception` is honored.
- P2: an authoritative open failure fails the verdict.
- P3: a missing attestation fails.
- P4: an identity/outcome mismatch fails.
- P5: a duplicate record id fails.
- P6: a material malformed record fails.
- P7: population mismatch and dangling parent attribution fail.

All negative controls fail the verdict; positive passes.

## Reconciliation of actual CP02 case records

`reconcile_actual_cp02_case_records` maps the 75 executed case records to
attestations (case name → expected/actual reason, `attested` iff one audit row,
grouped by control prefix `t01..t07`/`aux`). Result: **passed** (population 75,
group counts conserved, no P1..P7 violation). Tampering one record flips the
verdict and reports `P4`.

## Not closed by CP02

- `A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE` (Central determination).
- A6 `A6-D03..D07` remain owner-pending; `A6-G01..G17` identities preserved.
- B23-specific negative worker-cause probe is distinct and unchanged
  (`NOT_ESTABLISHED`).
- No production evidence; CP02 applicability is bounded to the candidate
  artifacts/runners/evidence.

---

## CP03 reconciliation (Directive 03 §19 — SAME seven predicates over CP03 artifacts)

`cp03_a6_adoption.py` **reuses** the CP02 predicate evaluator
(`cp02_a6_adoption.reconcile` / `Attestation` / `A6_INT_01_PREDICATES`); it does
not reimplement or replace the predicates. The seven verbatim predicates and
`A6_INT_01_STATUS = 'OPEN_BLOCKING_APPLICABLE_REUSE'`,
`B23_SPECIFIC_NEGATIVE_CAUSE = 'NOT_ESTABLISHED'` are preserved unchanged.

### CP03 artifact kinds (6)

`cp03_family_case_records`, `cp03_constraint_control_records`,
`cp03_concurrency_crash_control_records`, `cp03_causal_campaign_record`,
`cp03_runner_result_json`, `cp03_junit_xml`.

### CP03 applicability matrix

| Predicate | family cases | constraint controls | concurrency/crash | causal campaign | runner JSON | JUnit XML |
|---|---|---|---|---|---|---|
| P1 | applicable | applicable | applicable | applicable | applicable | applicable |
| P2 | applicable | applicable | applicable | applicable | applicable | applicable |
| P3 | applicable | applicable | applicable | applicable | applicable | applicable |
| P4 | applicable | applicable | applicable | applicable | applicable | applicable |
| P5 | applicable | applicable | applicable | applicable | applicable | applicable |
| P6 | applicable | applicable | applicable | applicable | applicable | applicable |
| P7 | applicable | applicable | applicable | applicable | applicable | applicable |

Every predicate applies to every CP03 artifact kind (each kind has an explicit
reason in `cp03_a6_adoption.APPLICABILITY_MATRIX`). No CP03 artifact kind is
claimed `not_applicable` without a recorded reason.

### Enforcement controls (`cp03_a6_adoption.run_enforcement_controls`)

Reuses the CP02 enforcement controls verbatim: positive clean set passes all
seven; P1..P7 negative controls all fail the verdict; `global_closure_claimed =
false`. Verified by `test_cp03_a6_adoption.py`
(`test_cp03_a6_predicate_enforcement_controls_pass`,
`test_cp03_a6_reuses_cp02_predicate_vocabulary_and_status`).

### Reconciliation of actual CP03 artifacts

`cp03_a6_adoption.reconcile_actual_cp03_artifacts(run_controls=True)` maps the
**actual** executed CP03 records to attestations and reconciles them against the
seven predicates:

- **Family-case records**: population 4 (`greenhouse_store`, `f02_iot`,
  `f03_command_ledger`, `cp02_candidate_fixture`), all `passed`; result
  **passed**, `family_failed_predicates = []`.
- **Constraint-control records**: population **53** refusal/acceptance checks
  across the four migrated families (cp02 24, f02 13, f03 10, greenhouse 6);
  rejection checks use expected/actual `refused`, acceptance checks use
  `accepted`; result **passed**, `constraint_failed_predicates = []`.
- Runner JSON `a6_adoption` block records the summary and the bounded result
  (`evidence/CP03/07_cp03_runner.json`, `09_cp03_a6_applicability.json`).

Tampering a family outcome flips the verdict and reports `P4`
(`test_cp03_a6_reconcile_detects_a_tampered_family_record`).

### Causal campaign structural predicate (P7)

`test_cp03_a6_causal_campaign_structure_matches_predicates` verifies the
9-mutant campaign is structurally well-formed (unique mutant ids, each targets a
`scripts/parallel/p5_storage_auth/` path with one `test_cp03_*` discriminating
test and a declared expected detection) — a structural predicate check, not a
re-run.

### Not closed by CP03

- `A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE` (Central determination).
- A6 `A6-D03..D07`, `A6-D09`, `A6-D10` and `A6-G01..G17` identities preserved;
  owner production decisions remain pending.
- B23-specific negative worker-cause probe stays distinct and unchanged
  (`NOT_ESTABLISHED`).
- CP03 applicability is bounded to the candidate artifacts/runners/evidence; no
  production evidence and no global closure.

---

## CP04 reconciliation (Directive 04 §19 — SAME seven predicates over CP04 artifacts)

**A6_INT_01 status:** `OPEN_BLOCKING_APPLICABLE_REUSE` (unchanged; **not** closed).
**B23:** `B23_SPECIFIC_NEGATIVE_CAUSE = NOT_ESTABLISHED` (kept distinct).

### CP04 artifact kinds (9)

`cp04_backup_record`, `cp04_wal_snapshot_control_record`, `cp04_restore_record`,
`cp04_refusal_control_records`, `cp04_revocation_trust_records`,
`cp04_history_control_records`, `cp04_causal_campaign_record`,
`cp04_runner_result_json`, `cp04_junit_xml`.

### CP04 applicability matrix

`cp04_a6_adoption.APPLICABILITY_MATRIX` maps every one of the seven predicates
over every one of the nine CP04 artifact kinds (all applicable, with a reason),
mirroring the CP03 kinds one-for-one for the shared predicate set. Summary via
`applicability_summary()`.

### Enforcement controls (`cp04_a6_adoption.run_enforcement_controls`)

Reuses `cp02_a6_adoption.run_enforcement_controls` (positive + one negative per
predicate); `positive_passed=true`, `all_negative_controls_fail=true`,
`global_closure_claimed=false`.

### Reconciliation of actual CP04 artifacts

`cp04_a6_adoption.reconcile_actual_cp04_artifacts(run_controls=False,
backup_result=, history_result=)` maps the ACTUAL CP04 control records into
`Attestation` objects and runs the CP02 evaluator:

- **49 attestations** total: backup_controls 7,
  corruption_and_wrong_subject_refusals 15,
  restore_target_and_source_admissibility_refusals 8,
  semantic_corruption_refusals 6, revocation_trust 5, history_controls 8.
- `all_passed=true`, `failed_predicates=[]`.
- Tampering a refusal outcome flips P4; a record without its authoritative
  attestation fails P3; a short population fails P7; a duplicate record id fails
  P5 (`test_cp04_a6_adoption.py`).

### Not closed by CP04

- `A6_INT_01` remains `OPEN_BLOCKING_APPLICABLE_REUSE` (Central determination).
- A6 `A6-D03..D07`, `A6-D09`, `A6-D10` and `A6-G01..G17` identities preserved;
  owner production decisions remain pending.
- B23-specific negative worker-cause probe stays distinct and unchanged
  (`NOT_ESTABLISHED`).
- CP04 applicability is bounded to the candidate artifacts/runners/evidence; no
  production evidence and no global closure.
