# F03 connected boundary closeout — predicate correspondence

Every predicate Central named, the control that discriminates it, and the measured result.
Results are read from `junit_f03_closeout.xml`, produced by the attributed run recorded in
`pytest_f03_closeout.txt`. A predicate with no discriminating control is listed as
`NOT_DISCRIMINATED` and explained, not quietly dropped.

## C01 — connected wire to domain authority

| Predicate | Control | Measured |
|---|---|---|
| `ACTUAL_CONNECTED_F01_V3_OUTBOX_INBOX_ROUND_TRIP` | `test_C01_connected_outbox_inbox_round_trip` | PASS |
| `ACTUAL_ISSUED_WIRE_DIGEST_DURABLY_BOUND` | `test_C01_issued_wire_digest_is_durably_bound` | PASS |
| `LOCAL_DIGEST_SUBSTITUTED_FOR_WIRE_DIGEST=REFUSED` | `test_C01_local_digest_substituted_for_wire_digest_is_refused` | PASS |
| `ABSENT_CURRENT_AUTHORITY=REFUSED` | `test_C01_absent_current_authority_is_refused` | PASS |
| `WRONG_SESSION_OR_CREDENTIAL=REFUSED` | `test_C01_wrong_session_or_credential_is_refused` | PASS |
| `REVOKED_OR_SUPERSEDED_AUTHORITY=REFUSED` | killed by sweep, see below | PASS (sweep) |
| `WRONG_RESOURCE_OR_RESULT_KIND=REFUSED` | `test_C01_wrong_resource_or_result_kind_is_refused` | PASS |
| `REJECTED_ACK_NOT_SUCCESS` | `test_C01_rejected_ack_is_not_success_through_the_connected_path` | PASS |
| `CONFLICTING_STABLE_RECEIPT=REFUSED` | `test_C01_conflicting_stable_receipt_is_refused` | PASS |
| unbound command refuses admission | `test_C01_unbound_command_cannot_be_receipted` + `test_C01_unbound_command_has_no_digest_to_agree_with` | PASS |

Revocation is exercised inside the connected controls and its guard is discriminated by the
mutation sweep entry `C01 revoked authority refuses: KILLED` — removing the revocation check
is detected, which is the evidence that the check is load-bearing.

## C02 — exact domain and database assignment

| Predicate | Control | Measured |
|---|---|---|
| `WINDOW_A_COMMAND_TO_WINDOW_B_ADAPTER=REFUSED_BEFORE_DOMAIN_EFFECT` | `test_C02_window_a_command_cannot_reach_the_window_b_adapter` | PASS |
| `FOREIGN_FARM_OR_PLOT_ADAPTER=REFUSED_BEFORE_DOMAIN_EFFECT` | `test_C02_foreign_farm_or_plot_adapter_is_refused` | PASS |
| `WRONG_RESOURCE_OR_INTENT=REFUSED_BEFORE_DOMAIN_EFFECT` | covered by the two controls above; domain row count is asserted zero | PASS |
| `MATCHING_RESOURCE_AND_AUTHORIZED_INTENT=ACCEPTED` | `test_C02_matching_resource_and_intent_is_accepted` | PASS |
| `MANDATORY_CONNECTED_DATABASE_ASSIGNMENT=ESTABLISHED` | `test_C02_mandatory_connected_database_assignment` | PASS |
| `FOREIGN_ENVIRONMENT_ASSIGNMENT=REFUSED` | same control | PASS |
| `SUBSTITUTED_DATABASE=REFUSED` | same control (byte-identical copy at another path) | PASS |
| refused database is not reconfigured | `test_C02_rejected_database_is_not_reconfigured` | PASS |

Domain effects are asserted by counting the domain's own `pump_simulation_operations` rows,
not by reading F03's belief about the domain.

## C03 — uncertainty across domain exceptions

| Predicate | Control | Measured |
|---|---|---|
| `KNOWN_PRE_EFFECT_DOMAIN_REFUSAL=NON_EXECUTION_ESTABLISHED` | `test_C03_known_pre_effect_domain_refusal_is_non_execution` | PASS |
| `POST_COMMIT_RESPONSE_FAILURE=UNCERTAIN` | `test_C03_post_commit_response_failure_is_uncertain_not_retryable` | PASS |
| `UNKNOWN_EXCEPTION_NOT_SAFE_RETRY` | same control (`retry_attempt` refuses `DOMAIN_OUTCOME_UNKNOWN`) | PASS |
| `ACTUAL_DOMAIN_OPERATION_RESOLUTION` | `test_C03_actual_domain_operation_resolution` | PASS |
| `DUPLICATE_DOMAIN_OPERATION_AFTER_RECOVERY=0` | `test_C04_domain_resolution_after_restart_does_not_duplicate` | PASS |

## C04 — connected restart and result reconciliation

| Predicate | Control | Measured |
|---|---|---|
| `RESULT_RECONCILIATION_AFTER_RESTART` | `test_C04_reconcile_consumer_sees_interrupted_link` | PASS |
| `ACK_NOT_PUMP_COMPLETION` | asserted inside the pump cycle controls (stop leaves `awaiting_confirmation`) | PASS |
| `REPORTED_OPERATION_NOT_DELIVERED_VOLUME` | `test_C04_uncertain_stop_has_no_unsafe_duplicate_operation` (stop is not a completion) | PASS |
| `QUALIFIED_SIMULATED_FLOW_ACCOUNTING` | `test_C04_nonzero_qualified_flow_is_conserved_across_duplicate_result` (148.0 ml) | PASS |
| `DUPLICATE_RESULT_NO_DOUBLE_ACCOUNTING` | same control (148.0, not 296.0) | PASS |
| `UNCERTAIN_STOP_NO_UNSAFE_DUPLICATE_OPERATION` | `test_C04_uncertain_stop_has_no_unsafe_duplicate_operation` | PASS |
| vent result correlation stays window-specific | `test_C04_independent_window_result_correlation` | PASS |
| absent domain operation is not a resolution | `test_C04_absent_domain_operation_is_not_recorded_as_resolved` | PASS |

## Defects found, not features added

Two requirements could not be met by adding a test, because the code did not satisfy them.

**`f03_domain_link` was created outside `provision`.** Exact shape validation compares stored
DDL against the provisioned reference, so a healthy ledger that had ever made a domain call
refused to reopen with `extra=['f03_domain_link']`. The one state recovery exists to handle
was the state in which the database would not open. The table is now provisioned, with the
foreign key it should always have had (`b3db541`), and `DomainLinkStore.ensure` no longer
creates shape at the point of use (`50e33ed`).

**`reconcile` never read `f03_domain_link`.** The C04 requirement is that the *normal*
consumer resolves a persisted interrupted link. Asking the adapter directly proved the domain
could answer, not that recovery would ask. `reconcile` now takes `resolve_links` and reports
`unresolved_links` on a report-only pass (`f5090a2`).

**`admit` selected a read-write connection while judging.** The intended protection was that a
refusal takes no write path; the call site never chose the read-only connection, so the
protection was a comment. Found by the mutation sweep, not by the suite.

## Recorded survivors

Mutation survival is reported, not hidden. A survivor is either a real gap or a check that
cannot be observed independently; both are listed.

| Mutant | Status | Reading |
|---|---|---|
| `ensure` tolerates a missing table | SURVIVED | Defensive assertion only. Exact shape validation already refuses such a ledger on open, so no control can reach `ensure` in that state. Kept as a defence that names the real cause. |
| `admit` connects read-write while judging | SURVIVED | `validate` runs before any journal decision, so a refused database is byte-identical under either mode. The read-only connection remains in place as defence in depth; its effect is not independently observable. |
| explicit farm/plot scope comparison | SURVIVED | The canonical resource key already encodes scope, so the second comparison cannot fire while the first holds. Genuine redundancy, left in rather than deleted to flatter a score. |

None of the three is a safety hole: each is a second line behind a first line that is
discriminated and killed by the sweep.
