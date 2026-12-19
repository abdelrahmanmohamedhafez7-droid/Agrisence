# GC-G04-S01-R1 — requirement ledger and correction accounting

**Status flags:** `G01_ACCEPTED=True`, `G02_ACCEPTED_BOUNDED=True`, `G03_ACCEPTED=FALSE_PENDING_CANONICAL_QUALIFICATION`, `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`, `G04_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`, `G05_STARTED=False`, `G06_STARTED=False`, `GATE_FULL_ACCEPTED=False`, `GATE_SW_ACCEPTED=False`, `PHYSICAL_ENABLEMENT=False`, `TERM1_ACCEPTED=False`.

**Correction of:** GC-G04-S01 (entry `f956c1e3f749bca8812e2f43666442437696a391`). S01's artifacts are
preserved unedited in `../`; everything here is additive.

**Executed:** 2026-12-19T13:33:53Z on `3.11.2` (`/home/user/g03-runtime/venv/bin/python`), lane HEAD `f956c1e3f749`, tree `872fd37473bb`.
This is the sandbox CPython test runtime, **not** the canonical P1 runtime.

Machine-readable companion: `G04_R1_REQUIREMENT_LEDGER.json`. Executed evidence:
`G04_R1_CONTROLS.json`, `JUNIT_G04_R1_CONTROLS.xml`, `JUNIT_G03_R1_REGRESSION.xml`.

---

## 1. What this cycle corrected

| Correction                 | What was wrong                                                                                                                          | What now holds                                                                                                                                                                                                                                                                                                                                                                                          | Evidence                                                                  |
|----------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------|
| R1.1 producer authenticity | `resolve()` accepted a caller-supplied provenance label                                                                                 | resolution reads G02's durable audit itself: recomputed `event_id`, contract version, same `source_record_id`, exact scope, `recorded >= fault`, not future, age-bounded; absent readback refuses and names the dependency                                                                                                                                                                              | `test_g04_r1_authenticity.py` (10)                                        |
| R1.2 indicator truth/scope | green came from one fact; yellow accepted a projection handed in by the caller; muting one critical silenced the buzzer                 | green needs the complete fresh attributed in-scope set; yellow needs a verified durable receipt in an absolute `receipt <= now <= receipt + 2 s` window that re-evaluation cannot extend; unknowns fail closed; the buzzer sounds while any critical is unmuted                                                                                                                                         | `test_g04_indicators.py` (16)                                             |
| R1.3 authority/fencing     | no authority object meant no authority checks; recipients were not revalidated before dispatch; claims were not fenced; admission raced | operational actions refuse without an authority; the synthetic fixture is labelled in the audit trail; registration *and* current authority are revalidated before dispatch (including leased and provider-unavailable intents); revocation terminates pending intents; claims carry claim identity and a deadline; duplicate admission is arbitrated by the UNIQUE key; transitions are version-fenced | `test_g04_r1_authority.py` (10), `test_g04_r1_fencing_concurrency.py` (8) |
| R1.4 A6 boundary           | `facts.g02_handoff_events` fell back to a raw `sqlite3.connect`; G04 declared an operation id the accepted producer actually emits      | no `sqlite3.connect` in any G04 module (checked by AST); a missing managed opener is `EVIDENCE_NOT_DURABLE`; delegated reads carry the owner's id (`g03-state-read`); G04's own opens are fenced to its own operations                                                                                                                                                                                  | `test_g04_r1_a6_boundary.py` (5)                                          |
| R1.5 accounting            | the S01 ledger did not separate real producer evidence from synthetic controls                                                          | section 4 classifies every claim; the dependencies R1 discovered are DEP-12..16                                                                                                                                                                                                                                                                                                                         | this document                                                             |

## 2. Requirements as re-executed

**22/22** S01 requirements `executed-passed`; **5/5** R1 requirements `executed-passed`.

Renamed checks are shown with the checks that now carry them, so a rename cannot look like a requirement quietly disappearing.

| Requirement | Status          | Checks | Superseded S01 checks |
|-------------|-----------------|--------|-----------------------|
| G04-R01     | executed-passed | 3      | 0                     |
| G04-R02     | executed-passed | 3      | 0                     |
| G04-R03     | executed-passed | 4      | 0                     |
| G04-R04     | executed-passed | 4      | 0                     |
| G04-R05     | executed-passed | 5      | 2                     |
| G04-R06     | executed-passed | 5      | 1                     |
| G04-R07     | executed-passed | 3      | 0                     |
| G04-R08     | executed-passed | 4      | 1                     |
| G04-R09     | executed-passed | 4      | 1                     |
| G04-R10     | executed-passed | 4      | 0                     |
| G04-R11     | executed-passed | 3      | 0                     |
| G04-R12     | executed-passed | 3      | 0                     |
| G04-R13     | executed-passed | 2      | 0                     |
| G04-R14     | executed-passed | 3      | 0                     |
| G04-R15     | executed-passed | 1      | 0                     |
| G04-R16     | executed-passed | 2      | 0                     |
| G04-R17     | executed-passed | 2      | 1                     |
| G04-R18     | executed-passed | 3      | 2                     |
| G04-R19     | executed-passed | 5      | 2                     |
| G04-R20     | executed-passed | 3      | 0                     |
| G04-R21     | executed-passed | 4      | 0                     |
| G04-R22     | executed-passed | 1      | 0                     |
| G04-R1.1    | executed-passed | 10     | 0                     |
| G04-R1.2    | executed-passed | 16     | 0                     |
| G04-R1.3a   | executed-passed | 10     | 0                     |
| G04-R1.3b   | executed-passed | 8      | 0                     |
| G04-R1.4    | executed-passed | 5      | 0                     |

* **G04-R05** — `test_g04_lifecycle.py::test_resolution_requires_producer_emitted_recovery_evidence` replaced by `test_g04_r1_authenticity.py::test_a_caller_supplied_recovery_fact_is_not_accepted_at_all`, `test_g04_r1_authenticity.py::test_without_durable_readback_resolution_is_refused_and_the_dependency_named`; `test_g04_lifecycle.py::test_recovery_evidence_must_match_the_alert_scope` replaced by `test_g04_r1_authenticity.py::test_a_recovery_from_a_foreign_scope_is_refused`
* **G04-R06** — `test_g04_indicators.py::test_a_fabricated_or_contradicted_receipt_is_refused` replaced by `test_g04_indicators.py::test_yellow_requires_durable_receipt_readback_not_a_caller_projection`, `test_g04_indicators.py::test_an_unknown_capture_and_an_unconfigured_g03_root_both_fail_closed`
* **G04-R08** — `test_g04_consumers.py::test_recovery_is_used_as_evidence_to_close_the_alert_it_recovers` replaced by `test_g04_consumers.py::test_recovery_closes_the_alert_it_recovers_through_durable_readback`
* **G04-R09** — `test_g04_indicators.py::test_green_requires_evidence_and_is_never_the_default` replaced by `test_g04_indicators.py::test_a_single_available_fact_is_not_green`, `test_g04_indicators.py::test_complete_fresh_attributed_in_scope_evidence_is_green`
* **G04-R17** — `test_g04_indicators.py::test_muting_silences_the_buzzer_without_changing_the_intent_or_the_alert` replaced by `test_g04_indicators.py::test_muting_one_critical_incident_does_not_silence_another`, `test_g04_indicators.py::test_the_intent_never_mutates_the_alert_it_reports_on`
* **G04-R18** — `test_g04_indicators.py::test_yellow_follows_a_durable_upload_receipt_and_expires_after_two_seconds` replaced by `test_g04_indicators.py::test_yellow_in_the_nodes_own_scope_inside_the_absolute_window`, `test_g04_indicators.py::test_repeated_evaluation_does_not_extend_the_receipt_window`; `test_g04_indicators.py::test_yellow_is_not_triggered_by_inference_completion` replaced by `test_g04_indicators.py::test_inference_completion_is_not_yellow`
* **G04-R19** — `test_g04_indicators.py::test_a_breach_or_a_stale_fact_prevents_green` replaced by `test_g04_indicators.py::test_a_fresh_reading_observed_48_hours_ago_is_not_healthy`, `test_g04_indicators.py::test_foreign_scope_future_timestamp_and_missing_producer_all_refuse_green`; `test_g04_indicators.py::test_an_intent_needs_a_node_and_a_scope_mismatch_cannot_widen_it` replaced by `test_g04_indicators.py::test_an_intent_needs_a_node_and_a_tenant_scope_still_binds_it`, `test_g04_indicators.py::test_a_foreign_node_scope_gets_no_yellow`

## 3. A6 campaign

| Fact                      | Value                                            |
|---------------------------|--------------------------------------------------|
| verdict                   | True                                             |
| opens declared / observed | 53 / 53                                          |
| attestations              | 53                                               |
| failures                  | 0                                                |
| undeclared observed       | []                                               |
| reconciled class          | {"g04-state-read": 32, "g04-state-write": 14}    |
| delegated class           | {"g03-state-read": 4, "g04-g02-handoff-read": 3} |

The pin moved from S01's 48 to **53** because resolution now re-reads G02's durable audit and the indicator re-reads G03's receipt; the campaign asserts the count, so a control-flow drift fails the verdict instead of quietly changing what was reconciled.

## 4. Requirement accounting (R1.5)

Real integrated producer evidence, synthetic mapping controls, and claims this cycle does **not** make — kept apart on purpose.

| Claim                                                                               | Class                                 | Basis                                                                                                                                                                                                      | What it does not show                                                                                                                                                                                                    |
|-------------------------------------------------------------------------------------|---------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Operational authority is the accepted G01 authority, re-derived per action          | real-integrated                       | `services/g01/identity.py:G01Authority, VerifiedActor` `tests/g04/test_g04_r1_authority.py::test_the_real_g01_authority_is_recorded_as_operational`                                                        | G01's accepted permission matrix has no alert permissions (G04-DEP-04); the harness grants `inventory:read` to the operator. The gate is real, the permission name is borrowed, and that is recorded rather than hidden. |
| G02 handoffs are read from the accepted G02 store through the accepted opener       | real-integrated                       | `tests/g04/test_g04_consumers.py::test_g02_handoffs_are_read_only_from_the_accepted_store` `tests/g04/test_g04_r1_a6_boundary.py::test_a_lifecycle_without_an_explicit_opener_still_uses_the_accepted_one` | the producer side is untouched: G04 still cannot make G02 emit a recovery record it does not emit (G04-DEP-12).                                                                                                          |
| G03 capture/receipt evidence and the 2 s yellow window come from G03's durable rows | real-integrated                       | `tests/g04/test_g04_indicators.py::test_yellow_in_the_nodes_own_scope_inside_the_absolute_window` `tests/g04/test_g04_r1_a6_boundary.py::test_g03_reads_are_visible_in_the_delegated_class`                | the inference runtime is absent (`torch`, `ultralytics`), so the *model* stage is exercised through G03's own stage logic, not through a qualified model; `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED` stands.           |
| The stage crosswalk agrees with G03's own projection                                | real-integrated-with-test-only-import | `tests/g04/test_g04_consumers.py::test_the_stage_crosswalk_agrees_with_g03s_own_projection`                                                                                                                | `services/g03/projection.py` is imported in the *test* only, to compare answers. No G04 service module imports it (G04-DEP-11 stays open and enforced).                                                                  |
| Alert identity and delivery vocabulary follow the pinned P7 adapter                 | executed-by-digest-from-pinned-ref    | `services/g04/p7_adoption.py` `tests/g04/test_g04_contracts.py::test_adapter_is_executed_from_the_pinned_ref_not_copied_into_the_lane`                                                                     | P7's CP05 disposition is pending, its gates 0/1/4/7/9 remain open and all 18 interface ids are synthetic-classed (G04-DEP-01). No P7 acceptance claimed.                                                                 |
| Notification intent, retry, backoff, terminal failure and revocation                | synthetic-control                     | `services/g04/a6.py:MemoryDispatcher` `tests/g04/test_g04_outbox.py` `tests/g04/test_g04_r1_authority.py::test_provider_unavailable_intents_are_terminated_on_revocation`                                  | FCM is not configured, so nothing here is evidence of push delivery (G04-DEP-03/G04-DEP-16). `DELIVERED` means the double said `delivered`.                                                                              |
| Indicator intent under mute, ack and outstanding criticals                          | synthetic-control                     | `tests/g04/test_g04_indicators.py::test_muting_one_critical_incident_does_not_silence_another`                                                                                                             | intent-only: no lamp, buzzer or relay is driven (G04-DEP-15, PHYSICAL_ENABLEMENT=FALSE).                                                                                                                                 |
| F02 sensor-fault integration                                                        | not-claimed                           | —                                                                                                                                                                                                          | absent: `f02c.liveness` is mapped through the pinned P7 vocabulary as a mapping control only (G04-DEP-14).                                                                                                               |
| Approved scope authority for tenant/crop/device labels                              | not-claimed                           | —                                                                                                                                                                                                          | the labels are candidate allocation configuration (G04-DEP-02).                                                                                                                                                          |
| G03 public consumer-contract adoption                                               | not-claimed                           | —                                                                                                                                                                                                          | evidence is read from G03's durable store; no contract is adopted (G04-DEP-13).                                                                                                                                          |
| Canonical P1 runtime / G03 canonical A06 qualification                              | not-claimed                           | —                                                                                                                                                                                                          | the payload is unrecoverable and the host floors are unmet (G04-DEP-07, `G03_CANONICAL_A06=OPEN_ENVIRONMENT_BLOCKED`).                                                                                                   |

## 5. Dependencies

| ID         | Owner                      | State                    | Summary                                                                                                                                                                 |
|------------|----------------------------|--------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| G04-DEP-01 | Central (P7 review)        | OPEN                     | P7's CP05 Independent Central disposition is still pending; P7 gates 0/1/4/7/9 remain open and all 18 P7 interface ids are synthetic/fixture-classed                    |
| G04-DEP-02 | P5/G01                     | OPEN                     | No accepted scope authority supplies tenant/crop/device labels to an alerting consumer                                                                                  |
| G04-DEP-03 | Deployment configuration   | OPEN                     | FCM (or any external provider) is not configured in this environment                                                                                                    |
| G04-DEP-04 | G01 owner (Central)        | OPEN                     | G01's accepted permission matrix has no alert permissions (14 permissions, roles owner/operator/viewer)                                                                 |
| G04-DEP-05 | P4/Central                 | OPEN                     | P4's per-node indicator contract remains a proposal (`p2-g04-proposed/1.0.0`)                                                                                           |
| G04-DEP-06 | Central / operations owner | OPEN                     | Alert policy numbers are candidate policy, not owner-approved                                                                                                           |
| G04-DEP-07 | Central / P1 runtime       | OPEN_ENVIRONMENT_BLOCKED | G03's canonical A06 qualification remains environment-blocked (payload unrecoverable, host floors unmet)                                                                |
| G04-DEP-08 | G02                        | MONITORED                | G02 handoff consumption depends on `g02-p7-handoff/1` as accepted                                                                                                       |
| G04-DEP-09 | G03                        | MONITORED                | G03 projection consumption depends on `g03-consumer-projection/1.0`                                                                                                     |
| G04-DEP-11 | G03 owner (Central)        | OPEN                     | G03's accepted boundary control forbids any service outside G03 from importing `services/g03/projection.py`                                                             |
| G04-DEP-10 | G04                        | BOUNDED                  | Durability is a single SQLite file on one host                                                                                                                          |
| G04-DEP-12 | G02                        | OPEN                     | G02's durable audit does not carry a producer-emitted recovery record for every incident class G04 can admit                                                            |
| G04-DEP-13 | G03                        | OPEN                     | G03 exposes capture and receipt rows through its store (`G03Store`); no accepted public consumer contract is adopted by an alerting consumer                            |
| G04-DEP-14 | F02 / Central              | OPEN                     | No F02 sensor-fault producer is integrated with G04: `f02c.liveness` states are mapped through the pinned P7 vocabulary, which is a mapping control, not an integration |
| G04-DEP-15 | P4 / G05                   | MONITORED                | Indicators remain intent-only: the per-node indicator contract is still the proposal `p2-g04-proposed/1.0.0` and no actuation path exists                               |
| G04-DEP-16 | Deployment configuration   | OPEN                     | No external notification channel exists; delivery is exercised against an in-process provider double                                                                    |

Unresolved (anything not `MONITORED`/`BOUNDED`): `G04-DEP-01`, `G04-DEP-02`, `G04-DEP-03`, `G04-DEP-04`, `G04-DEP-05`, `G04-DEP-06`, `G04-DEP-07`, `G04-DEP-11`, `G04-DEP-12`, `G04-DEP-13`, `G04-DEP-14`, `G04-DEP-16`.

## 6. What this cycle does not establish

- G04 is **not** accepted: `G04_ACCEPTED=FALSE_PENDING_CENTRAL_REVIEW`.
- G03's canonical A06 is still `OPEN_ENVIRONMENT_BLOCKED`; the model runtime is absent (`torch`, `ultralytics`) and G03's 14 failures in this harness fail identically at the entry commit, so R1 owns none of them.
- No FCM, no real push, no physical enablement, no actuation, no new lane, no merge.
- No accepted producer file was edited to satisfy a G04 requirement; where a producer cannot prove something, G04 refuses and the dependency is recorded (DEP-12, DEP-13).
