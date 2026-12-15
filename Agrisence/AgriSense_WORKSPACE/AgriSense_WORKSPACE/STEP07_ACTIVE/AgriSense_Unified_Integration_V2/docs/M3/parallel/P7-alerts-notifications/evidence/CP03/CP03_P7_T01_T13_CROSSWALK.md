# P7 CP03 / CP03-R1 candidate crosswalk to P7-T01–T13

**Current checkpoint:** `P7_CP03_R1_FINITE_CORRECTION`
**Current disposition:** bounded synthetic candidate qualification and scoped execution-branch publication are complete; CP03 Independent Central review is pending.
**Historical baseline:** the Directive 08 crosswalk below preserves the original 32-control / six-mutation / 104-node result; Directive 09 qualification/corrections and Directive 10 handoff disposition are separately recorded in the later addenda.
**Prior gate:** CP02 is `ACCEPTED_BOUNDED` only within the disposable synthetic-development scope recorded in `../CP02/INDEPENDENT_CENTRAL_ACCEPTANCE.json`.
**Authority:** P7-T01–T13 labels preserve the Directive 04 §5 definitions. This table maps current candidate evidence only; no row is a full-control acceptance.

## Directive 08 initial bounded qualification identity — historical snapshot

The initial qualification was executed with `PYTHONDONTWRITEBYTECODE=1` and `/tmp/p7-cp03-bounded/venv/bin/python` (CPython 3.11.2, SQLite 3.40.1, OpenSSL 3.0.20, `rfc8785==0.1.4`; approved wheel SHA-256 `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48`). The environment was private and outside the repository. Its original counts and hashes below remain an immutable historical account and are superseded for current qualification by the Directive 09 addendum at the end.

| Gate | Collected | Passed | Failures | Errors | Skipped | Exit | JUnit SHA-256 |
|---|---:|---:|---:|---:|---:|---:|---|
| CP03 controls C01–C32 (`cp03_controls`) | 32 | 32 | 0 | 0 | 0 | 0 | `a5b92185552e6f6bb5b9cfdd4599d7d1352fef17615e2c3241d41e39f366a5df` |
| Preserved CP01/CP02 regression (`cp01_cp02_preserved`) | 72 | 72 | 0 | 0 | 0 | 0 | `755e2b31ea458bf96e8def5479462fbfb92f7daf878dd02c3ed9e69345c09a13` |
| Final complete discovery (CP01/CP02/CP03) | 104 | 104 | 0 | 0 | 0 | 0 | `673dd54a9cb3356ecc15c4098398b2188a1d0fa047baaefba6612309af8a7aef` |
| CP03 causal mutation campaigns | 6 | 6 | 0 errors | 0 skips | — | 0 | `3f9203dd3b9349dc4db2b886c83e2a58cee384d8a878dc9ecf9b1d48cd0cad8f` (structured report) |

The 72-node run is the preserved CP01/CP02 test set, separately selected after adding the CP03 group. The 104-node complete run was after all mutation campaigns had restored the original CP03 source bytes. All seven frozen source identities matched before/after mutation restore and final combined discovery. The CP02 source SHA-256 remained `8a215cdbb954a890e4dbd20a5866260157ec7bd37c6cca9f79b727d87c36e589`. Historical CP02 acceptance counts remain identified as historical in the separate CP02 acceptance record; the CP03 qualification above is fresh.

## Candidate-to-control mapping and limits

| P7-T | Directive 04 §5 definition | CP03 candidate result | Explicit limit / next gate |
|---|---|---|---|
| `P7-T01` | Low tank and no flow. | CP03 C12–C16 hand off only a pre-existing, scoped synthetic incident transition and preserve it through outbox deduplication, reconciliation, and rollback. CP02's low-tank/no-flow behavior remains accepted only as bounded synthetic fixture behavior. | CP03 does not classify tank/flow evidence, map a producer, measure flow, choose severity, or authorize recovery. No physical source or production G04 policy is accepted. |
| `P7-T02` | Unknown window and offline device. | CP03 accepts only the finite transition action/status/severity vocabulary; it does not reinterpret device/window labels. Existing CP02 evidence continues to preserve OFFLINE/unknown as nonphysical labels. | No ventilation-window source, online/offline policy, threshold, or physical-state conclusion is introduced. |
| `P7-T03` | Invalid or stale sensor. | Handoff and worker operations require explicit canonical UTC timestamps; C22 rejects invalid clock input. CP03 carries only an already formed transition and does not calculate freshness. | No sensor feed, clock authority, freshness threshold, stale/healthy inference, or sensor recovery policy. |
| `P7-T04` | Camera/model failures and disease-supported evidence. | CP03 has no camera, model, inference, diagnosis, or disease mapping. Its generic transition payload has no message/body field. | No image receipt, model output, diagnosis, clinical claim, or service-graph dependency. |
| `P7-T05` | Duplicate storm and out-of-order handling. | C13–C19 verify exact handoff deduplication, conflicting same-ID refusal, durable reconciliation, rollback, subprocess restart, and cross-process duplicate handoff/claim behavior. Mutation `durable_handoff_deduplication_bypass` fails the intended C13 assertion. | One immutable transition identity is tested; no accepted storm window, source ordering policy, rate control, production delivery dedup, or provider idempotency. CP02 and CP03 are separate files and are not cross-database atomic. |
| `P7-T06` | Severity escalation and recovery evidence. | CP03 preserves the supplied status/severity labels in a hashed transition and does not alter lifecycle state. C14 rejects changed immutable content under a reused scoped transition ID. | CP03 does not rank severity, escalate, clear, recover, or set a recurrence policy. CP02 severities/recovery remain synthetic proposals only. |
| `P7-T07` | ACK/read/mute do not resolve. | C11 keeps CP03 synthetic mute in separate outbox state/audit rather than CP02 interaction history. Preference/mute suppression does not change an incident transition or resolve it. | No interaction API, user-facing preference contract, ACK, read, resolution action, or production mute behavior. |
| `P7-T08` | Tenant/recipient isolation and revocation. | C03–C09 and C29 enforce all five synthetic scope dimensions, separate actor-grant checks, scoped recipient registration, revocation, lease fencing, scope-filtered reads, and scoped aggregates. `five_dimension_scope_comparison_bypass` and `recipient_authorization_bypass` each fail their intended assertions. | Fixture equality is not production authentication or recipient authority. No P5/G01 principal or membership registry, external identity, production destination, or production revocation policy is implemented. |
| `P7-T09` | Outbox retry/backoff and duplicate/restart. | C01–C03, C12–C22, and C26–C27 exercise the exact candidate schema, transaction handoff, durable dedup/reconciliation, subprocess restart, concurrent workers, atomic leases/fencing, deterministic retries, and terminal failure. `deterministic_retry_backoff_bypass` fails the intended C26 assertion. | Candidate-only SQLite mechanics. No live scheduler, production worker, shared migration, network provider, cross-database transaction, exactly-once delivery, or operational retry policy. |
| `P7-T10` | Provider error is not delivered. | C23–C28 distinguish synthetic `PROVIDER_ACCEPTED`, retryable/permanent failures, and `UNKNOWN`; each receipt states `delivery_confirmed=false`. | No provider call or real delivery. Synthetic acceptance is not recipient receipt or delivery confirmation. |
| `P7-T11` | Per-node red/green/yellow/buzzer intent and receipt distinction. | C24 verifies a synthetic receipt is bound to the exact attempt, notification, destination reference, and scope digest; `receipt_scope_binding_bypass` fails C24. | No per-node inventory, color, buzzer, timer, durable device receipt, or indicator policy. CP04 remains pending and is not started. |
| `P7-T12` | Independent services and degradation. | The outbox is isolated, explicit-path, and synchronous in tests; C16 proves local transaction rollback and C17–C19 exercise process restart/concurrency. | No application service graph, optional-service orchestration, worker/scheduler deployment, health/degradation behavior, or integration is qualified. |
| `P7-T13` | Causal suppression/dedup/authorization mutants. | Six campaigns pass baseline, one intended assertion-only mutant failure, exact byte restoration, and restored-target pass: scope comparison (C03), recipient grant (C07), handoff dedup (C13), worker fence (C20), retry delay (C26), receipt scope binding (C24). All mutant runs had one `AssertionError`, zero errors/skips; all original/restored `cp03_outbox.py` SHA-256 values match `ec24cf4094c34df0081c24826a6c73fa1a7de516a56481da46a859961894a0f3`. | Six narrow causes are not a complete P7-T13 campaign and do not establish production authorization, delivery, or full-lane acceptance. |

## Acceptance boundary

CP03 is a bounded synthetic-development implementation with the named controls passing in the recorded runtime. It is not independently accepted. CP02's separate `ACCEPTED_BOUNDED` decision does not extend to CP03. P7-T01–T13 remain partial control coverage; no complete P7/G04, production principal/recipient/clock/recovery authority, shared storage adoption, production migration, route, worker/scheduler, live provider, delivery, Central integration, or physical operation is accepted or claimed. CP04 indicators/buzzer behavior is not implemented and must not begin in this checkpoint.

## Directive 09 CP03-R1 finite-correction crosswalk — current qualification

This addendum is current for the bounded candidate; the Directive 08 rows above remain historical and are not rewritten. CP03-R1 uses schema version 2 and policy `p7-cp03-synthetic-outbox-policy/2` on fresh disposable files only. It adds no production policy or authority and does not migrate version-1 files.

### Current bounded qualification results

The qualification used `PYTHONDONTWRITEBYTECODE=1` and `/tmp/p7-cp03-bounded/venv/bin/python` (CPython 3.11.2, SQLite 3.40.1, OpenSSL 3.0.20, `rfc8785==0.1.4`; approved wheel SHA-256 `520d690b448ecf0703691c76e1a34a24ddcd4fc5bc41d589cb7c58ec651bcd48`). The structured record is `R1/execution/qualification.json`; the current source/test identity record is `R1/execution/source_freeze.json`.

| Gate | Collected / passed | Failures | Errors | Skipped | Exit | Current JUnit SHA-256 |
|---|---:|---:|---:|---:|---:|---|
| CP03 controls C01–C32 | 32/32 | 0 | 0 | 0 | 0 | `8690006cbf7f64b8d88b5ee95ec5b41538bd6b8d73c21ab0ee1ead7209696361` |
| Preserved CP01/CP02 regression | 72/72 | 0 | 0 | 0 | 0 | `8719c763ee51e60b4ee8666d99c54928782917b9fa5ac2dc43043505731110bf` |
| CP03-R1 finite correction controls | 10/10 | 0 | 0 | 0 | 0 | `a9ddb3edab63f0d3780f44b7e7c89cc160765e16159a559bce53e09bf2ef60aa` |
| Dynamically discovered complete suite | 114/114 | 0 | 0 | 0 | 0 | `1dc2e12ca4241682671c2193a939d0e3d1b33f1587dc830d9cc9d501da1dc5f5` |
| Causal mutation campaigns | 11/11 | 0 | 0 | 0 | 0 | `6d2e412cd645b8270545f7e5082e9439a045ee88af6aaf8089b939244ca11eb8` (structured report) |

Every mutant produced exactly one intended `AssertionError`, with no errors or skips, and every source restore matched the original bytes. All eight frozen source/test identities matched before the gates, after mutation restore, and after complete discovery. The CP02 source identity remained `8a215cdbb954a890e4dbd20a5866260157ec7bd37c6cca9f79b727d87c36e589`. The execution-record timestamp is preserved verbatim in `qualification.json`; no new authenticated ref observation was performed.

### Finite corrections mapped to controls and mutations

| Correction | Current control evidence | Causal mutation | Boundary |
|---|---|---|---|
| R1-01 — delivery confirmation is a separate versioned synthetic evidence transition; forged, foreign, early, conflicting, or content-identity-mismatched confirmation is refused | `test_R1_01_confirmation_is_a_separate_versioned_synthetic_transition`; `test_R1_01_missing_forged_foreign_early_and_conflicting_confirmation_is_refused` | `r1_confirmation_evidence_identity_bypass` | `DELIVERED` is only a local state entered after durable eligible synthetic confirmation; not a real device receipt, open event, external-provider result, or live delivery. |
| R1-02 — CP02 handoff derives from a scoped source audit plus its event/projection; caller-supplied audit-shaped capabilities are rejected | `test_R1_02_cp02_scoped_source_handoff_covers_lifecycle_repeats_interactions_and_recovery`; `test_R1_02_forged_audit_capability_is_rejected_before_handoff` | `r1_source_derived_admission_bypass` | CP02/CP03 remain separate files and transactions; no cross-database atomicity or production source contract. |
| R1-03 — result time is bounded by claim, dispatch authorization, and lease; retry delay begins at result time | `test_R1_03_result_time_is_bounded_by_claim_dispatch_and_lease_fences`; `test_R1_03_retry_backoff_starts_at_result_time_and_has_no_early_claim` | `r1_provider_result_lower_time_bound_bypass` | Fixture clocks and retry constants only; no external provider or operational retry policy. |
| R1-04 — pre-dispatch revocation cancels and increments the lease generation; post-dispatch revocation/preference/mute closes as uncertain; history is retained | `test_R1_04_pre_dispatch_revocation_closes_fences_and_preserves_attempt_history`; `test_R1_04_preferences_and_mute_after_dispatch_mark_uncertain_and_fence_completion`; `test_R1_04_retry_attempt_can_be_cancelled_before_dispatch_without_losing_history` | `r1_suppression_lease_generation_fence_bypass` | Local worker fencing only; no deployed worker, scheduler, provider, or real dispatch. |
| R1-05 — recipient reads require an active scoped principal/recipient `read_notifications` grant and exact binding | `test_R1_05_recipient_reads_require_active_grant_scope_and_exact_recipient_binding` | `r1_recipient_read_grant_bypass` | Fixture-only principal and grants; not P5/G01, tenant authority, production disclosure, or recipient integration. |

The six original CP03 campaigns remain in the same 11/11 report: five-dimension scope comparison, recipient delivery grant, durable handoff deduplication, worker fencing token, deterministic retry delay, and receipt-scope binding. This is bounded candidate coverage only; P7-T01–T13 remain partial, CP03 independent review is pending, and CP04/CP05 remain unstarted.

## Directive 10 final recovery and scoped publication

No qualification was rerun during D10. The handoff verifier independently confirmed the historical qualification/source-freeze/mutation-report identities, all eight frozen D09 sources, all ten R1-01–R1-05 test names in both the dedicated and complete JUnit reports, and the five R1-specific baseline/mutant/restored triplets (each mutant had one intended `AssertionError`, with exact restoration). The complete 114/114 and 11/11 results remain historical bounded synthetic evidence, not new execution.

The authoritative handoff envelope is `CP03_R1_HANDOFF_MANIFEST.json`, its SHA-256 sidecar and verification receipt, and the CP03-local `CURRENT_HANDOFF_MANIFEST.json` pointer. Manifest entries carry byte count, SHA-256, Git blob identity and mode; the namespace inventory binds all three authorized docs/scripts/tests subtrees. The current CP02-R1 manifest and CP02-local pointer were preserved. Only the scoped increment was published by a normal non-force update to the execution ref; the official P7 ref remains at the accepted CP02 head. This publication does not change the partial P7-T01–T13 disposition or pending CP03 Independent Central review and does not imply Central integration, production, live-provider/device delivery, exactly-once delivery, CP04/CP05, or physical qualification.
