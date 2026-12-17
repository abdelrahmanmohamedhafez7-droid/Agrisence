# S02-CP02 — Actual A6_INT_01 Implementation (host-scoped candidate)

**Checkpoint:** `S02-CP02_ACTUAL_A6_INT_01_IMPLEMENTATION`
**Date:** 2026-12-17
**Execution ref:** `arena/92fe256e-agrisence` @ entry `9b374469c247debd7b99bd2e544d27b9d8534091`

```text
IMPLEMENTED_CANDIDATE=TRUE
HOST_TESTED=TRUE
NATIVE_QUALIFIED=FALSE
AUTHORITATIVE_REUSE_ACCEPTED=FALSE
HOST_ONLY=TRUE · NOT_NATIVE_QUALIFICATION=TRUE · NOT_AUTHORITY_ACTIVATION=TRUE
A6_INT_01=OPEN_BLOCKING_APPLICABLE_REUSE
```

---

## 1. What was implemented

`R/services/g01/sqlite_open_reconciliation.py` — strict reconciliation of **managed SQLite opens**.

It is explicitly **not** F04 broker connection accounting. Broker connections and managed SQLite opens are different populations observed by different authorities; substituting one for the other is prohibited by the governing record and is not done here.

Two roles, kept separate:

| Component | Role |
|---|---|
| `ManagedSqliteOpener` | the **authoritative instrumentation**. It performs the real `sqlite3.connect` + `SELECT 1` and records exactly one observation per attempt, plus one attestation on success and one failure record on failure. Outcomes are observed, never asserted by a caller. |
| `reconcile(...)` | the verifier. Pure function over the authoritative ledgers; never raises on bad input, always yields a nonzero verdict when anything is wrong. |

`ProducerGuard` exists so a producer/logger/verifier failure is recorded and re-applied to the final verdict rather than swallowed by a bare `except`.

## 2. The seven governing predicates, as implemented

| # | Predicate | Mechanism | Defect if violated |
|---|---|---|---|
| 1 | Authorised test-local exceptions explicit and restricted to the approved negative population | `ApprovedLocalCase(case_id, operation_id, approved_by)`; approval with no named approver authorises nothing | `unapproved_exception` |
| 2 | An actual authoritative open failure fails | any `failed` observation whose operation is not in the approved population | `authoritative_open_failure` |
| 3 | Every successful authoritative persistent open has its matching attestation | attestation index built from the authoritative attestor only | `missing_attestation` |
| 4 | Identity/outcome/process/operation/observation linkage reconciles exactly | per-attestation comparison of `observation_id`, `outcome`, `process_id` | `linkage_mismatch`, `wrong_process_attribution`, `unmatched_attestation` |
| 5 | Duplicate, contradictory, unmatched, malformed records fail | duplicate ids, per-operation outcome sets, orphan references, record shape/type/quality | `duplicate_observation`, `duplicate_attestation`, `contradictory_outcome`, `malformed_record`, `unmatched_failure_record`, `invalid_quality` |
| 6 | Every material validation error propagates to a nonzero verdict | single defect list → `ok` → `exit_code`; `ProducerGuard.apply()` re-surfaces stage failures | `stage_failure` |
| 7 | Parent/child attribution and complete population conservation | child must reference an existing parent of role `parent`; `expected_root_count`; unattributed children detected | `orphan_child`, `parent_attribution_mismatch`, `population_conservation`, `population_loss` |

The exact accepted wording in the governing map is more restrictive than a summary of it, and the implementation follows the map: **predicate 1 is never marked "not applicable"** merely because a test-local exception mechanism is absent — the mechanism now exists and is enforced.

## 3. The observation producer cannot be the test

An `OpenObservation` whose `producer` is not `g01.managed_sqlite_opener/v1` is refused:

```text
test_test_supplied_observation_is_refused_as_unauthorized_producer → unauthorized_producer
```

An expected test result therefore cannot act as the authoritative observation producer. The test may only declare *which* negative cases it expects.

## 4. Required positive and causal negative populations

All executed on disposable SQLite databases via real opens. **21 controls** in `R/tests/g01/test_sqlite_open_reconciliation.py`.

| Required population | Test | Result |
|---|---|---|
| Complete valid authoritative population | `test_complete_valid_authoritative_population_passes` | PASS |
| Valid explicitly approved test-local negative case | `test_valid_approved_test_local_negative_case_passes` | PASS (reported distinctly as an approved negative control) |
| Unapproved exception | `test_unapproved_exception_fails` | PASS |
| Authoritative open failure | `test_authoritative_open_failure_fails` | PASS |
| Missing authoritative attestation | `test_missing_authoritative_attestation_fails` | PASS |
| Duplicate observation | `test_duplicate_observation_fails` | PASS |
| Duplicate attestation | `test_duplicate_attestation_fails` | PASS |
| Contradictory outcome | `test_contradictory_outcome_fails` | PASS |
| Unmatched observation / attestation | `test_unmatched_observation_attestation_fails` | PASS |
| Malformed record | `test_malformed_record_fails` | PASS |
| Wrong process attribution | `test_wrong_process_attribution_fails` | PASS |
| Parent/child population loss | `test_parent_child_population_loss_fails` | PASS |
| Population conservation | `test_population_conservation_enforced` | PASS |
| Producer failure | `test_producer_failure_propagates_to_verdict` | PASS |
| Logger failure | `test_logger_failure_propagates_to_verdict` | PASS |
| Verifier failure | `test_verifier_failure_propagates_to_verdict` | PASS |
| Error not propagated into final verdict | `test_error_cannot_be_silently_dropped_from_the_final_verdict` | PASS |
| Approved case cannot authorise a different operation | `test_approved_case_cannot_authorise_a_different_operation` | PASS |
| Test-supplied observation refused | `test_test_supplied_observation_is_refused_as_unauthorized_producer` | PASS |
| Only a clean population with clean stages passes | `test_valid_population_and_no_stage_failure_is_the_only_pass` | PASS |
| Serialisation agrees with `ok` | `test_verdict_serialisation_agrees_with_ok` | PASS |

The "error not propagated" control is the decisive one: the reconciliation itself is valid (`ok is True`) yet the recorded stage failure still forces the final verdict to `ok is False`.

## 5. A5_R1_Q02 at the actual boundary

The G01 storage path does **not** reuse the authoritative A5 wrapper (`a3_run.py`), because that wrapper is a startup-suppression/identity/post-state mechanism for process-isolated application runs and nothing in the G01 storage increment spawns a child process.

Per the directive, the equivalent applicable properties of the *actual* chosen path are established instead of forcing unused infrastructure into G01:

| A5 property | Equivalent established here |
|---|---|
| Fail closed before allocation | `assert_disposable_subject` refuses any non-disposable subject before any connection is opened |
| Process containment | no child process is created; all work is in-process against disposable temp subjects |
| Post-execution isolation | restored targets are newly allocated private roots, never the source |
| Namespace/evidence conservation | backup artifact bytes + SHA-256 re-verified against its own manifest; `source_unchanged_by_backup` asserted |
| Producer/logger/verifier propagation | `ProducerGuard` controls |

`A5_R1_Q02` remains **NOT qualified at the native boundary** and is not reopened globally.

## 6. Host execution evidence

| Item | Value |
|---|---|
| Command | `python -m pytest tests/g01/ -q` |
| Environment | host CPython **3.11.2**, SQLite **3.40.1**, pytest 9.2.0 |
| Result | **62 passed, 0 failed, 0 errors, 0 skipped**, exit **0** |
| Raw | `G01_HOST_TEST_EXECUTION.txt`, `junit-g01-host.xml` |
| Unique identities | 62 (no repeated executions) |

This is `HOST_ONLY` evidence and is **not** native qualification.

## 7. What remains open

`A6_INT_01` stays `OPEN_BLOCKING_APPLICABLE_REUSE`:

- The candidate is qualified only against host SQLite 3.40.1, not the required SQLite 3.50.4 within the qualified C13 target.
- Mandatory native qualification is blocked — see `s02-cp03/RECOVERY_CAMPAIGN_STATUS.md`.
- No authoritative reuse is claimed, and no G01 path whose A6 requirement is unqualified is activated.
